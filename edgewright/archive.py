"""Snapshot an entire JLCEDA project from an isolated CLI session, one document at a time."""

import json
from pathlib import Path

from edgewright_mcp.native import exclusive
from edgewright_mcp.transaction import capture_snapshot
from .catalog import digest
from .service import render_page


def _commit_archive(company, result, captured):
    """Commit the snapshots and their index together. Importing is not a release decision."""
    with company.db() as db:
        row = db.execute("SELECT body FROM inputs WHERE id='eda-index'").fetchone()
        prior = json.loads(row["body"]) if row else {}
        held = prior.get("review_only") is True
        if held and result["errors"]:
            raise ValueError("归档不完整，保留原复核索引和工单")
        if held and prior.get("project") != result["project"]:
            raise ValueError("当前工作区的原生工程仅供复核，请核对项目后归档")
        existing = {d["uuid"]: d for d in prior.get("documents", []) if "uuid" in d} if held else {}
        changed = False
        for doc, snapshot in captured:
            old = existing.get(doc["uuid"])
            if held:
                if old and all(old.get(k) == doc[k] for k in ("type","hash","title")):
                    saved = db.execute("SELECT body FROM inputs WHERE id=?", (old["key"],)).fetchone()
                    if saved and json.loads(saved["body"]) == snapshot:
                        result["documents"].append(old)
                        continue
                changed = True
                doc["key"] = "eda-" + digest(snapshot)[:20]
            doc.update(company._put(db, doc["key"], snapshot))
            result["documents"].append(doc)
        if held:
            if not changed and len(existing) == len(captured) and not prior.get("errors"):
                return prior
            result.update(review_only=True, review_note=prior.get("review_note",""), schematic_changed=True)
        company._put(db, "eda-index", result)
    return result


async def archive(company, cli, session, preview=True):
    with exclusive("session:" + session), exclusive("project:" + str(Path(company.workspace).resolve())):
        running = await cli.active()
        own = next((s for s in running if s.get("sessionId") == session), None)
        if not own or not own.get("headless") or own.get("origin") != "cli":
            raise ValueError("批量读取需指定由 CLI 打开的独立无界面会话，避免切换用户编辑中的图页")
        tree = await cli.run_script("documents.js", session_id=session)
        project = tree["project"]
        documents = tree["documents"]
        if not documents:
            raise ValueError("没有找到可读取的文档")
        result = {"project": project, "title": tree.get("title"), "documents": [], "errors": []}
        captured = []
        active = tree.get("active")
        try:
            for doc in documents:
                try:
                    await cli.run_script("select.js", {"project": project, "document": doc["uuid"]}, session)
                    snap = await capture_snapshot(cli, company.workspace, session_id=session, persist=False)
                    if (snap["project"], snap["document"], snap["type"]) != (
                        project,
                        doc["uuid"],
                        doc["type"],
                    ):
                        raise ValueError("目标文档发生变化")
                    key = "eda-" + digest([project, doc["uuid"]])[:20]
                    row = {**doc, "key": key, "parts": len(snap["parts"]), "hash": snap["snapshot_hash"]}
                    if preview and doc["type"] == "page":
                        try:
                            row["preview"] = await render_page(cli, company, session, snap)
                        except (ValueError, RuntimeError, OSError, KeyError) as exc:
                            row["preview_error"] = str(exc)[:300]
                    snap["title"] = doc["title"]
                    captured.append((row, snap))
                except (RuntimeError, ValueError, OSError, KeyError) as exc:
                    result["errors"].append({"title": doc["title"], "error": str(exc)[:300]})
                    if "TIMEOUT" in str(exc).upper() or "超时" in str(exc):
                        active = None  # never issue another command into an indeterminate session
                        break
        finally:
            if active and any(doc["uuid"] == active for doc in documents):
                await cli.run_script("select.js", {"project": project, "document": active}, session)
        if captured:
            return _commit_archive(company, result, captured)
        return result
