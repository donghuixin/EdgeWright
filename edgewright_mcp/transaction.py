"""Guarded LCEDA transactions: baseline hash lock, locked-ref immunity, readback check, and undo."""

from __future__ import annotations

from collections.abc import Callable
import math
from pathlib import Path
import sys
from typing import Any

from edgewright_mcp.config import atomic_write_json, load_config
from edgewright_mcp.lceda_bridge import LcedaBackend
from edgewright_mcp.readback import differences, validate
from edgewright_mcp.ledger import (
    append_ledger,
    canonical_sha256,
    pop_undo_checkpoint,
    push_undo_checkpoint,
)

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from routing_review import connectivity  # noqa: E402


POSITION_TOLERANCE_MM = 0.015


def snapshot_fingerprint(snapshot: dict[str, Any]) -> str:
    core = {
        "project": snapshot.get("project"),
        "document": snapshot.get("document"),
        "type": snapshot.get("type"),
        "parts": snapshot.get("parts"),
        "pin_map": snapshot.get("pin_map", {}),
        "summary": snapshot.get("summary", {}),
        "geometry": snapshot.get("geometry", {}),
    }
    return canonical_sha256(core)[:24]


def last_snapshot_path(workdir: Path | str = ".") -> Path:
    return Path(workdir).resolve() / ".edgewright" / "last_snapshot.json"


async def capture_snapshot(
    backend: LcedaBackend,
    workdir: Path | str = ".",
    *,
    session_id: str | None = None,
    persist: bool = True,
) -> dict[str, Any]:
    raw = await backend.run_script("snapshot_full.js", {}, session_id=session_id)
    snap_hash = snapshot_fingerprint(raw)
    enriched = dict(raw, snapshot_hash=snap_hash)
    if persist:
        atomic_write_json(last_snapshot_path(workdir), enriched)
    return enriched


def compare_pin_connectivity(expected_pin_map: dict[str, str], actual_pin_map: dict[str, str]) -> dict[str, Any]:
    """Compare pin connectivity partitions using EdgeWright's pin-set equivalence semantics."""
    def to_tuples(mapping: dict[str, str]) -> dict[tuple[str, str], str]:
        out: dict[tuple[str, str], str] = {}
        for key, net in mapping.items():
            ref, sep, pin = key.partition(".")
            if not sep:
                raise ValueError(f"expected 'REF.PIN' key, got {key!r}")
            out[(ref, pin)] = net
        return out

    diff = connectivity(to_tuples(expected_pin_map), to_tuples(actual_pin_map))
    clean = not (
        diff["missing"]
        or diff["extra"]
        or diff["changed_source"]
        or diff["changed_target"]
        or diff["nc_changed"]
    )
    return {
        "equivalent": clean,
        "missing": [f"{r}.{p}" for r, p in diff["missing"]],
        "extra": [f"{r}.{p}" for r, p in diff["extra"]],
        "renamed": diff["renamed"],
        "changed_source": diff["changed_source"],
        "changed_target": diff["changed_target"],
        "nc_changed": [f"{r}.{p}" for r, p in diff["nc_changed"]],
    }


async def apply_pcb_transaction(
    backend: LcedaBackend,
    workdir: Path | str,
    patch: dict[str, Any],
    *,
    expected_hash: str | None = None,
    session_id: str | None = None,
    before_write: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    cfg = load_config(workdir)
    if cfg["review_only"]:
        raise PermissionError("当前处于只读复核模式 (review_only=True)，禁止写入画布。")

    before = await capture_snapshot(backend, workdir, session_id=session_id, persist=False)
    if getattr(backend, "native", False):
        if not expected_hash:
            raise ValueError("原生 PCB 写入必须提供已读取的基线指纹")
        validate(patch, "pcb")
    if before.get("type") != "pcb":
        raise ValueError("当前活动文档不是 PCB，请先切换到目标 PCB 页。")

    base_hash = before["snapshot_hash"]
    if expected_hash and expected_hash != base_hash:
        append_ledger(
            workdir,
            action="pcb_apply",
            target=f"{before['project']}/{before['document']}",
            status="rejected_stale_baseline",
            baseline_hash=base_hash,
            summary={"expected_hash": expected_hash, "actual_hash": base_hash},
        )
        raise ValueError(
            f"编辑器内容已变化（预期基线 {expected_hash}，当前为 {base_hash}）。请先重新同步快照核对差异。"
        )

    parts_by_ref = {p["reference"]: p for p in before["parts"]}
    locked_refs = set(cfg["locked_refs"])
    for ref, p in parts_by_ref.items():
        if p.get("locked"):
            locked_refs.add(ref)

    move_requests = patch.get("move_parts") or []
    inverse_moves: list[dict[str, Any]] = []
    for mv in move_requests:
        ref = mv["reference"]
        if sum(1 for p in before["parts"] if p["reference"] == ref) > 1:
            raise ValueError(f"目标位号重复 {ref}")
        if ref not in parts_by_ref:
            raise ValueError(f"目标位号 {ref} 不在当前 PCB 中。")
        if ref in locked_refs:
            append_ledger(
                workdir,
                action="pcb_apply",
                target=f"{before['project']}/{before['document']}",
                status="rejected_locked_ref",
                baseline_hash=base_hash,
                summary={"blocked_ref": ref},
            )
            raise PermissionError(
                f"器件 {ref} 已被锁定（结构基准或编辑器锁定）。若确需移动，请先显式解锁并触发外壳开孔与 STEP 装配复核。"
            )
        orig = parts_by_ref[ref]
        inverse_moves.append(
            {
                "reference": ref,
                "x_mm": orig["x_mm"],
                "y_mm": orig["y_mm"],
                "rotation": orig.get("rotation", 0.0),
                "layer": orig.get("layer", 1),
            }
        )

    invoke_args = {
        "expectedProject": before["project"],
        "expectedDocument": before["document"],
        "lockedRefs": sorted(locked_refs),
        "moveParts": move_requests,
        "addTracks": patch.get("add_tracks") or [],
        "addVias": patch.get("add_vias") or [],
        "rebuildCopper": bool(patch.get("rebuild_copper", False)),
    }

    if before_write is not None:
        before_write(before)
    exec_res = await backend.run_script("pcb_apply.js", invoke_args, session_id=session_id)
    readback = exec_res.get("readback_parts", {})
    drifts: list[str] = []
    for mv in move_requests:
        ref = mv["reference"]
        actual = readback.get(ref)
        if not actual:
            drifts.append(f"{ref}: 回读缺失")
            continue
        dist = math.hypot(actual["x_mm"] - float(mv["x_mm"]), actual["y_mm"] - float(mv["y_mm"]))
        if dist > POSITION_TOLERANCE_MM:
            drifts.append(
                f"{ref}: 目标 ({mv['x_mm']}, {mv['y_mm']}) mm，回读 ({actual['x_mm']}, {actual['y_mm']}) mm，偏差 {dist:.4f} mm"
            )

    after = await capture_snapshot(backend, workdir, session_id=session_id, persist=True)
    post_hash = after["snapshot_hash"]

    if getattr(backend, "native", False):
        drifts.extend(differences(before, after, patch))
    if drifts:
        append_ledger(
            workdir,
            action="pcb_apply",
            target=f"{before['project']}/{before['document']}",
            status="readback_drift",
            baseline_hash=base_hash,
            result_hash=post_hash,
            summary={"drifts": drifts},
        )
        raise RuntimeError("PCB 写入后回读坐标不匹配: " + "; ".join(drifts))

    if inverse_moves and not (patch.get("add_tracks") or patch.get("add_vias")):
        push_undo_checkpoint(
            workdir,
            {
                "project": before["project"],
                "document": before["document"],
                "pre_hash": base_hash,
                "post_hash": post_hash,
                "inverse_moves": inverse_moves,
                "rebuild_copper": bool(patch.get("rebuild_copper")),
            },
        )

    ledger_entry = append_ledger(
        workdir,
        action="pcb_apply",
        target=f"{before['project']}/{before['document']}",
        status="committed",
        baseline_hash=base_hash,
        result_hash=post_hash,
        summary=exec_res.get("applied", {}),
    )
    return {
        "status": "committed",
        "baseline_hash": base_hash,
        "result_hash": post_hash,
        "applied": exec_res.get("applied", {}),
        "ledger_seq": ledger_entry["seq"],
    }


async def undo_last_pcb_transaction(
    backend: LcedaBackend,
    workdir: Path | str,
    *,
    session_id: str | None = None,
) -> dict[str, Any]:
    cfg = load_config(workdir)
    if cfg["review_only"]:
        raise PermissionError("当前处于只读复核模式 (review_only=True)，禁止执行回退写入。")

    current = await capture_snapshot(backend, workdir, session_id=session_id, persist=False)
    checkpoint = pop_undo_checkpoint(workdir)
    if checkpoint is None:
        raise ValueError("没有可回退的事务记录。")

    if current["snapshot_hash"] != checkpoint["post_hash"]:
        # Restore checkpoint so user doesn't lose undo metadata, but refuse clobbering manual edits.
        push_undo_checkpoint(workdir, checkpoint)
        raise ValueError(
            f"当前画布哈希 ({current['snapshot_hash']}) 与上次事务落盘哈希 ({checkpoint['post_hash']}) 不一致，存在后续改动，已停止自动回退以免覆盖手工操作。"
        )

    invoke_args = {
        "expectedProject": checkpoint["project"],
        "expectedDocument": checkpoint["document"],
        "lockedRefs": cfg["locked_refs"],
        "moveParts": checkpoint["inverse_moves"],
        "addTracks": [],
        "addVias": [],
        "rebuildCopper": checkpoint.get("rebuild_copper", False),
    }
    try:
        exec_res = await backend.run_script("pcb_apply.js", invoke_args, session_id=session_id)
        after = await capture_snapshot(backend, workdir, session_id=session_id, persist=True)
    except Exception:
        push_undo_checkpoint(workdir, checkpoint)
        raise
    by_ref = {p["reference"]: p for p in after["parts"]}
    for original in checkpoint["inverse_moves"]:
        p = by_ref.get(original["reference"])
        if not p or any(abs(original[k] - p[k]) > POSITION_TOLERANCE_MM for k in ("x_mm", "y_mm")) or (
            original["layer"] != p.get("layer", 1) or abs(math.remainder(original["rotation"]-p.get("rotation", 0), 360)) > .01):
            raise RuntimeError("回退后器件位置、层或角度不匹配")
    if not checkpoint.get("rebuild_copper") and after["snapshot_hash"] != checkpoint["pre_hash"]:
        raise RuntimeError("回退后的设计与原始快照不一致，请人工核对")
    entry = append_ledger(
        workdir,
        action="pcb_undo",
        target=f"{checkpoint['project']}/{checkpoint['document']}",
        status="rolled_back",
        baseline_hash=current["snapshot_hash"],
        result_hash=after["snapshot_hash"],
        summary={"restored_refs": [m["reference"] for m in checkpoint["inverse_moves"]]},
    )
    return {
        "status": "rolled_back",
        "baseline_hash": current["snapshot_hash"],
        "result_hash": after["snapshot_hash"],
        "applied": exec_res.get("applied", {}),
        "ledger_seq": entry["seq"],
    }


async def apply_schematic_transaction(
    backend: LcedaBackend,
    workdir: Path | str,
    patch: dict[str, Any],
    *,
    expected_pin_map: dict[str, str] | None = None,
    expected_hash: str | None = None,
    session_id: str | None = None,
    before_write: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Apply schematic annotations, wires, and net flags, then verify pin-partition equivalence on readback."""
    cfg = load_config(workdir)
    if cfg["review_only"]:
        raise PermissionError("当前处于只读复核模式 (review_only=True)，禁止写入原理图画布。")

    before = await capture_snapshot(backend, workdir, session_id=session_id, persist=False)
    if getattr(backend, "native", False):
        if not expected_hash:
            raise ValueError("原生原理图写入必须提供已读取的基线指纹")
        validate(patch, "page")
    if before.get("type") != "page":
        raise ValueError("当前活动文档不是原理图页，请先切换到目标原理图页。")

    base_hash = before["snapshot_hash"]
    if expected_hash and expected_hash != base_hash:
        append_ledger(
            workdir,
            action="sch_apply",
            target=f"{before['project']}/{before['document']}",
            status="rejected_stale_baseline",
            baseline_hash=base_hash,
            summary={"expected_hash": expected_hash, "actual_hash": base_hash},
        )
        raise ValueError(
            f"原理图页内容已变化（预期基线 {expected_hash}，当前为 {base_hash}）。请先重新采集快照。"
        )

    invoke_args = {
        "expectedProject": before["project"],
        "expectedDocument": before["document"],
        "annotations": patch.get("annotations") or [],
        "wires": patch.get("wires") or [],
        "netFlags": patch.get("net_flags") or [],
        "pinNetUpdates": patch.get("pin_net_updates") or {},
    }
    if before_write is not None:
        before_write(before)
    exec_res = await backend.run_script("schematic_apply.js", invoke_args, session_id=session_id)
    after = await capture_snapshot(backend, workdir, session_id=session_id, persist=True)
    post_hash = after["snapshot_hash"]

    if getattr(backend, "native", False):
        drift = differences(before, after, patch)
        if drift:
            append_ledger(workdir, action="sch_apply", target=f"{before['project']}/{before['document']}",
                          status="readback_drift", baseline_hash=base_hash, result_hash=post_hash,
                          summary={"drifts": drift})
            raise RuntimeError("原理图已写入，回读不一致，请检查画布 · " + ", ".join(drift))
    connectivity_report = None
    if expected_pin_map:
        if after.get("summary", {}).get("pin_read_errors") or after.get("summary", {}).get("unmapped_pins"):
            raise RuntimeError("网表存在未解析引脚，不能确认连通性")
        connectivity_report = compare_pin_connectivity(expected_pin_map, after.get("pin_map", {}))
        if not connectivity_report["equivalent"]:
            append_ledger(
                workdir,
                action="sch_apply",
                target=f"{before['project']}/{before['document']}",
                status="netlist_mismatch",
                baseline_hash=base_hash,
                result_hash=post_hash,
                summary=connectivity_report,
            )
            raise RuntimeError(
                "原理图回读引脚连通集合与蓝图不一致: "
                f"漏脚 {connectivity_report['missing']}, 拓扑差异 {connectivity_report['changed_target']}"
            )

    entry = append_ledger(
        workdir,
        action="sch_apply",
        target=f"{before['project']}/{before['document']}",
        status="committed",
        baseline_hash=base_hash,
        result_hash=post_hash,
        summary={"applied": exec_res.get("applied", {}), "connectivity_verified": bool(expected_pin_map)},
    )
    return {
        "status": "committed",
        "baseline_hash": base_hash,
        "result_hash": post_hash,
        "applied": exec_res.get("applied", {}),
        "connectivity": connectivity_report,
        "ledger_seq": entry["seq"],
    }


async def run_native_signoff(
    backend: LcedaBackend,
    workdir: Path | str,
    *,
    export_files: bool = False,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Execute native LCEDA ERC/DRC + unrouted ratline check and record sign-off verdict in ledger."""
    snap = await capture_snapshot(backend, workdir, session_id=session_id, persist=True)
    fab = await backend.run_script("export_fab.js", {"exportFiles": export_files,
        "expectedProject": snap["project"], "expectedDocument": snap["document"]}, session_id=session_id)
    if (fab.get("project"), fab.get("document")) != (snap["project"], snap["document"]):
        raise ValueError("工程或文档已变化，检查结果无效")

    doc_type = fab.get("type", snap.get("type"))
    if doc_type == "page":
        erc_ok = fab.get("native_erc_passed") is True
        passed = erc_ok
        summary = {"type": "page", "native_erc_passed": fab.get("native_erc_passed")}
    else:
        ratlines = fab.get("ratline_count")
        drc_obj = fab.get("drc")
        if isinstance(drc_obj, dict) and "error_count" in drc_obj:
            drc_errors = int(drc_obj["error_count"])
        elif isinstance(drc_obj, bool):
            drc_errors = 0 if drc_obj else 1
        elif isinstance(drc_obj, dict) and "totalCount" in drc_obj:
            drc_errors = drc_obj["totalCount"]
        else:
            drc_errors = None
        valid = not isinstance(drc_obj, dict) or (
            drc_obj.get("state", "passed") == "passed" and drc_obj.get("failedItems", 0) == 0)
        passed = (valid and type(ratlines) is int and type(drc_errors) is int and ratlines == 0 and drc_errors == 0)
        summary = {
            "type": "pcb",
            "drc_error_count": drc_errors,
            "ratline_count": ratlines,
            "export_requested": export_files,
        }

    entry = append_ledger(
        workdir,
        action="native_signoff",
        target=f"{snap['project']}/{snap['document']}",
        status="signoff_pass" if passed else "signoff_fail",
        baseline_hash=snap["snapshot_hash"],
        result_hash=snap["snapshot_hash"],
        summary=summary,
    )
    return {
        "passed": passed,
        "snapshot_hash": snap["snapshot_hash"],
        "details": fab,
        "summary": summary,
        "ledger_seq": entry["seq"],
    }
