"""Use the same board-transition checks for browser and MCP editor writes."""

import json
from pathlib import Path

from . import protection
from .collab import gate
from .company import Company, invalidate, rows, tasks
from .routing_gate import native_review_wait, review_only_reason


def managed_workspace(workdir):
    """The stand-alone editor tools also work without a team database."""
    workspace = Path(workdir).resolve()
    if (workspace / ".edgewright/company/team.sqlite").is_file():
        return Company(workspace)
    return None


def note_schematic_change(company, snapshot, *, before_edit=False):
    if company is None or snapshot.get("type") != "page":
        return
    with company.db() as db:
        row = db.execute("SELECT body FROM inputs WHERE id='eda-index'").fetchone()
        if not row:
            return
        index = json.loads(row["body"])
        if index.get("project") != snapshot["project"]:
            return
        pages = [d for d in index.get("documents", [])
                 if d.get("type") == "page" and d.get("uuid") == snapshot["document"]]
        if not before_edit and any(d.get("hash") == snapshot["snapshot_hash"] for d in pages):
            return
        if before_edit:
            keys = {page.get("key") for page in pages}
            affected = {t["id"] for t in tasks(db).values()
                        if t["action"] == "page_review" and t["source"] in keys}
            invalidate(db, affected, "嘉立创原理图修改，需重新归档和复核")
        company._put(db, "eda-index", dict(index, schematic_changed=True))


def native_write_guard(company, action, patch, expected):
    if company is None:
        return None
    if action == "schematic":
        return lambda snapshot: note_schematic_change(company, snapshot, before_edit=True)
    if action != "pcb" or not isinstance(patch, dict):
        return None
    copper = any(patch.get(k) for k in ("add_tracks", "add_vias", "rebuild_copper"))
    if not copper and not patch.get("move_parts"):
        return None
    if copper and patch.get("move_parts"):
        raise ValueError("请先完成并签收布局位移，再单独提交布铜补丁")

    def require_review(snapshot=None):
        with company.db() as db:
            def verify(t):
                company._evidence(db, t)
                gate(db, t["id"], t["run"])

            sources = {s["id"]: s for s in rows(db, "SELECT * FROM inputs WHERE id LIKE 'eda-%'")}
            hold = review_only_reason(sources)
            if hold:
                raise ValueError(hold)
            if not copper:
                return
            missing = protection.hold(protection.report(db))
            if missing:
                raise ValueError(missing)
            if snapshot is None and expected and "eda-index" in sources:
                docs = json.loads(sources["eda-index"]["body"]).get("documents", [])
                if not any(d.get("hash") == expected for d in docs if d.get("type") == "pcb"):
                    # A copper-only edit changes the full hash. Compare the actual
                    # placement once the editor has verified this transaction's baseline.
                    return
            reason = native_review_wait(
                tasks(db), sources, pcb_hash=expected or "", pcb=snapshot, verify=verify
            )
        if reason:
            raise ValueError("布线未放行。 " + reason)

    require_review()
    return require_review
