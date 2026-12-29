"""TraceSurgeon local rerouting window export and post-reroute geometry/lock validator."""

from __future__ import annotations

import math
from typing import Any


SCHEMA_VERSION = "tracesurgeon-window/v1"


def _is_45_or_ortho(dx: float, dy: float, tol_deg: float = 1.0) -> bool:
    if math.hypot(dx, dy) < 1e-6:
        return True
    angle = abs(math.degrees(math.atan2(dy, dx))) % 45.0
    return angle <= tol_deg or (45.0 - angle) <= tol_deg


def exchange_tracesurgeon(mode: str, payload: dict[str, Any]) -> dict[str, Any]:
    """
    Interoperate with TraceSurgeon constraint-driven local rerouter:
      - mode="export_window": package bbox, locked corridor tracks, obstacles, and target nets
      - mode="validate_import": verify returned tracks respect locked segments, 45°/90° angles, and zero micro-stubs
    """
    action = mode.strip().lower()
    if action == "export_window":
        bbox = payload.get("bbox_mm")
        if not isinstance(bbox, list) or len(bbox) != 4:
            raise ValueError("bbox_mm must be [min_x, min_y, max_x, max_y]")
        x0, y0, x1, y1 = (float(v) for v in bbox)
        if x0 >= x1 or y0 >= y1:
            raise ValueError("invalid bbox_mm bounds")

        locked_tracks = payload.get("locked_tracks") or []
        target_nets = [str(n) for n in (payload.get("target_nets") or []) if str(n).strip()]
        if not target_nets:
            raise ValueError("target_nets must list at least one net to reroute")

        packet = {
            "schema": SCHEMA_VERSION,
            "bbox_mm": [x0, y0, x1, y1],
            "rules": {
                "min_width_mm": float(payload.get("min_width_mm", 0.127)),
                "min_clearance_mm": float(payload.get("min_clearance_mm", 0.127)),
                "enforce_octilinear_45": True,
            },
            "target_nets": target_nets,
            "locked_tracks": locked_tracks,
            "obstacles": payload.get("obstacles") or [],
            "terminals": payload.get("terminals") or [],
        }
        return {
            "ok": True,
            "mode": action,
            "packet": packet,
            "summary": f"已导出局部窗口 [{x0}, {y0}]–[{x1}, {y1}] mm（待重布 {len(target_nets)} 网，锁定保护线 {len(locked_tracks)} 段）",
        }

    if action == "validate_import":
        original_locked = payload.get("locked_tracks") or []
        rerouted = payload.get("tracks") or []
        min_w = float(payload.get("min_width_mm", 0.10))

        violations: list[str] = []
        micro_stubs = 0
        non_octilinear = 0

        # Ensure every locked track survived untouched
        def sig(tr: dict[str, Any]) -> tuple[Any, ...]:
            return (
                str(tr.get("net", "")),
                int(tr.get("layer", 1)),
                round(float(tr["x1_mm"]), 3),
                round(float(tr["y1_mm"]), 3),
                round(float(tr["x2_mm"]), 3),
                round(float(tr["y2_mm"]), 3),
            )

        present = {sig(t) for t in rerouted}
        for lk in original_locked:
            if sig(lk) not in present:
                violations.append(f"锁定车道线段被改动或丢失: {sig(lk)}")

        for idx, tr in enumerate(rerouted):
            dx = float(tr["x2_mm"]) - float(tr["x1_mm"])
            dy = float(tr["y2_mm"]) - float(tr["y1_mm"])
            length = math.hypot(dx, dy)
            w = float(tr.get("width_mm", min_w))
            if length < 0.005:
                micro_stubs += 1
                violations.append(f"线段 #{idx} ({tr.get('net')}): 存在 < 5 µm 微残桩 ({length * 1000:.2f} µm)")
            if w < min_w - 1e-6:
                violations.append(f"线段 #{idx} ({tr.get('net')}): 线宽 {w} mm 低于规则下限 {min_w} mm")
            if not _is_45_or_ortho(dx, dy):
                non_octilinear += 1
                violations.append(f"线段 #{idx} ({tr.get('net')}): 非 0°/45°/90° 走线")

        ok = len(violations) == 0
        return {
            "ok": ok,
            "mode": action,
            "track_count": len(rerouted),
            "micro_stubs": micro_stubs,
            "non_octilinear": non_octilinear,
            "violations": violations,
            "summary": (
                f"校验通过（共 {len(rerouted)} 段，锁定线全部保留，无微残桩与怪角）"
                if ok
                else f"检出 {len(violations)} 项违规，拒绝直接写回 PCB"
            ),
        }

    raise ValueError(f"Unsupported TraceSurgeon mode {mode!r}; use 'export_window' or 'validate_import'")
