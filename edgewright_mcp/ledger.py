"""SHA-256 hash-chained operation ledger and inverse-patch undo stack."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from edgewright_mcp.config import atomic_write_json


GENESIS_HASH = "0" * 64


def canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def ledger_path(workdir: Path | str = ".") -> Path:
    return Path(workdir).resolve() / ".edgewright" / "ledger.jsonl"


def undo_stack_path(workdir: Path | str = ".") -> Path:
    return Path(workdir).resolve() / ".edgewright" / "undo_stack.json"


def read_ledger(workdir: Path | str = ".") -> list[dict[str, Any]]:
    path = ledger_path(workdir)
    if not path.exists():
        return []
    entries: list[dict[str, Any]] = []
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        text = raw.strip()
        if not text:
            continue
        item = json.loads(text)
        if not isinstance(item, dict):
            raise ValueError(f"{path}:{line_no}: expected JSON object")
        entries.append(item)
    return entries


def verify_ledger(workdir: Path | str = ".") -> dict[str, Any]:
    entries = read_ledger(workdir)
    prev = GENESIS_HASH
    for idx, entry in enumerate(entries, start=1):
        if entry.get("seq") != idx:
            return {"valid": False, "count": len(entries), "error": f"entry {idx}: expected seq {idx}, got {entry.get('seq')}"}
        if entry.get("prev_sha256") != prev:
            return {"valid": False, "count": len(entries), "error": f"entry {idx}: broken prev_sha256 link"}
        body = {k: v for k, v in entry.items() if k != "sha256"}
        expected = canonical_sha256(body)
        if entry.get("sha256") != expected:
            return {"valid": False, "count": len(entries), "error": f"entry {idx}: sha256 mismatch"}
        prev = expected
    return {"valid": True, "count": len(entries), "tail_sha256": prev}


def append_ledger(
    workdir: Path | str,
    *,
    action: str,
    target: str,
    status: str,
    baseline_hash: str = "",
    result_hash: str = "",
    summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    status_check = verify_ledger(workdir)
    if not status_check["valid"]:
        raise ValueError(f"refusing to append to corrupted ledger: {status_check['error']}")
    seq = status_check["count"] + 1
    prev = status_check["tail_sha256"]
    body = {
        "seq": seq,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "action": action,
        "target": target,
        "status": status,
        "baseline_hash": baseline_hash,
        "result_hash": result_hash,
        "summary": summary or {},
        "prev_sha256": prev,
    }
    entry = dict(body, sha256=canonical_sha256(body))
    path = ledger_path(workdir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n")
    return entry


def push_undo_checkpoint(workdir: Path | str, checkpoint: dict[str, Any], max_depth: int = 30) -> dict[str, Any]:
    path = undo_stack_path(workdir)
    stack: list[dict[str, Any]] = []
    if path.exists():
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, list):
            stack = loaded
    stack.append(checkpoint)
    if len(stack) > max_depth:
        stack = stack[-max_depth:]
    atomic_write_json(path, stack)
    return checkpoint


def pop_undo_checkpoint(workdir: Path | str) -> dict[str, Any] | None:
    path = undo_stack_path(workdir)
    if not path.exists():
        return None
    stack = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(stack, list) or not stack:
        return None
    checkpoint = stack.pop()
    atomic_write_json(path, stack)
    return checkpoint
