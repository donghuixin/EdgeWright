"""Project-local configuration and module enablement state (.edgewright/config.json)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from typing import Any

from edgewright_mcp import AVAILABLE_MODULES


DEFAULT_CONFIG: dict[str, Any] = {
    "enabled_modules": [],
    "review_only": False,
    "locked_refs": [],
    "pcb_layers": 2,
    "board_name": "",
}


def config_path(workdir: Path | str = ".") -> Path:
    return Path(workdir).resolve() / ".edgewright" / "config.json"


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=path.parent, delete=False, mode="w", encoding="utf-8"
    ) as handle:
        tmp = Path(handle.name)
        try:
            json.dump(payload, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
            handle.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def load_config(workdir: Path | str = ".") -> dict[str, Any]:
    path = config_path(workdir)
    cfg = dict(DEFAULT_CONFIG)
    cfg["enabled_modules"] = []
    cfg["locked_refs"] = []
    if not path.exists():
        return cfg
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: expected a JSON object")
    enabled = [m for m in raw.get("enabled_modules", []) if m in AVAILABLE_MODULES]
    cfg["enabled_modules"] = sorted(set(enabled))
    cfg["review_only"] = bool(raw.get("review_only", False))
    locked = raw.get("locked_refs", [])
    if not isinstance(locked, list) or not all(isinstance(x, str) and x.strip() for x in locked):
        raise ValueError(f"{path}: locked_refs must be a list of non-empty strings")
    cfg["locked_refs"] = sorted({x.strip() for x in locked})
    layers = raw.get("pcb_layers", 2)
    if type(layers) is not int or layers not in (1, 2, 4, 6, 8, 10):
        raise ValueError(f"{path}: unsupported pcb_layers {layers!r}")
    cfg["pcb_layers"] = layers
    cfg["board_name"] = str(raw.get("board_name", ""))
    return cfg


def update_config(
    workdir: Path | str = ".",
    *,
    enable: list[str] | None = None,
    disable: list[str] | None = None,
    review_only: bool | None = None,
    lock_refs: list[str] | None = None,
    unlock_refs: list[str] | None = None,
    pcb_layers: int | None = None,
    board_name: str | None = None,
) -> dict[str, Any]:
    cfg = load_config(workdir)
    modules = set(cfg["enabled_modules"])
    if enable:
        unknown = sorted(set(enable) - AVAILABLE_MODULES.keys())
        if unknown:
            raise ValueError(f"unknown module(s): {unknown}; available: {sorted(AVAILABLE_MODULES)}")
        modules.update(enable)
    if disable:
        modules.difference_update(disable)
    cfg["enabled_modules"] = sorted(modules)

    if review_only is not None:
        cfg["review_only"] = bool(review_only)

    locked = set(cfg["locked_refs"])
    if lock_refs:
        for ref in lock_refs:
            if not isinstance(ref, str) or not ref.strip():
                raise ValueError("lock_refs entries must be non-empty designators")
            locked.add(ref.strip())
    if unlock_refs:
        locked.difference_update(r.strip() for r in unlock_refs if isinstance(r, str))
    cfg["locked_refs"] = sorted(locked)

    if pcb_layers is not None:
        if type(pcb_layers) is not int or pcb_layers not in (1, 2, 4, 6, 8, 10):
            raise ValueError(f"unsupported pcb_layers {pcb_layers!r}")
        cfg["pcb_layers"] = pcb_layers
    if board_name is not None:
        cfg["board_name"] = str(board_name)

    atomic_write_json(config_path(workdir), cfg)
    return cfg
