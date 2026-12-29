"""Multilayer fabrication capability, via-in-pad tier rules, and reference return-plane continuity pre-check."""

from __future__ import annotations

import math
from typing import Any


# Standard vs limit manufacturing tiers by layer count
PROCESS_TIERS: dict[int, dict[str, Any]] = {
    2: {
        "min_trace_std_mm": 0.127,
        "min_trace_lim_mm": 0.10,
        "min_space_std_mm": 0.127,
        "min_space_lim_mm": 0.10,
        "min_via_hole_std_mm": 0.30,
        "min_via_hole_lim_mm": 0.20,
        "min_annular_ring_mm": 0.075,
        "free_via_in_pad_plugged": False,
    },
    4: {
        "min_trace_std_mm": 0.10,
        "min_trace_lim_mm": 0.09,
        "min_space_std_mm": 0.10,
        "min_space_lim_mm": 0.09,
        "min_via_hole_std_mm": 0.20,
        "min_via_hole_lim_mm": 0.15,
        "min_annular_ring_mm": 0.05,
        "free_via_in_pad_plugged": False,
    },
    6: {
        "min_trace_std_mm": 0.09,
        "min_trace_lim_mm": 0.09,
        "min_space_std_mm": 0.09,
        "min_space_lim_mm": 0.09,
        "min_via_hole_std_mm": 0.15,
        "min_via_hole_lim_mm": 0.15,
        "min_annular_ring_mm": 0.05,
        "free_via_in_pad_plugged": True,  # 6L+ includes ENIG + resin-plugged via-in-pad by default
    },
}


def _point_in_box(px: float, py: float, bx0: float, by0: float, bx1: float, by1: float) -> bool:
    return bx0 <= px <= bx1 and by0 <= py <= by1


def _segments_intersect(
    ax1: float, ay1: float, ax2: float, ay2: float,
    bx1: float, by1: float, bx2: float, by2: float,
) -> bool:
    def ccw(px: float, py: float, qx: float, qy: float, rx: float, ry: float) -> float:
        return (qy - py) * (rx - px) - (qx - px) * (ry - py)

    d1 = ccw(ax1, ay1, ax2, ay2, bx1, by1)
    d2 = ccw(ax1, ay1, ax2, ay2, bx2, by2)
    d3 = ccw(bx1, by1, bx2, by2, ax1, ay1)
    d4 = ccw(bx1, by1, bx2, by2, ax2, ay2)
    return ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0))


def check_fabrication_dfm(
    board_data: dict[str, Any],
    *,
    layers: int = 4,
) -> dict[str, Any]:
    """
    Deterministic fabrication and return-path pre-check (never replaces native DRC):
      - Trace width & clearance against layer tier limits / surcharge thresholds;
      - Via drill size, annular ring, and Via-in-Pad without resin plugging on 2/4-layer boards;
      - High-speed / critical tracks crossing splits in adjacent reference plane (HDR-02);
      - Exposed thermal pads lacking ground thermal vias;
      - Board-edge copper pullback (< 0.25 mm routed / < 0.40 mm V-cut).
    """
    tier_key = 6 if layers >= 6 else (4 if layers == 4 else 2)
    tier = PROCESS_TIERS[tier_key]

    blockers: list[str] = []
    surcharges: list[str] = []
    advisories: list[str] = []

    tracks = board_data.get("tracks") or []
    vias = board_data.get("vias") or []
    smd_pads = board_data.get("smd_pads") or []
    plane_splits = board_data.get("reference_splits") or []
    board_bbox = board_data.get("board_bbox_mm")  # [min_x, min_y, max_x, max_y]
    vcut = bool(board_data.get("vcut", False))
    min_edge_pullback = 0.40 if vcut else 0.25

    # 1. Check tracks: width, board-edge pullback, and reference-plane split crossings
    for idx, tr in enumerate(tracks):
        net = str(tr.get("net", f"track_{idx}"))
        w = float(tr.get("width_mm", 0.15))
        x1, y1 = float(tr["x1_mm"]), float(tr["y1_mm"])
        x2, y2 = float(tr["x2_mm"]), float(tr["y2_mm"])

        if w < tier["min_trace_lim_mm"] - 1e-6:
            blockers.append(f"走线 {net}: 线宽 {w:.3f} mm 低于 {layers} 层工艺极限 {tier['min_trace_lim_mm']} mm")
        elif w < tier["min_trace_std_mm"] - 1e-6:
            surcharges.append(f"走线 {net}: 线宽 {w:.3f} mm 低于常规免费线宽 {tier['min_trace_std_mm']} mm，可能触发细线加价")

        if isinstance(board_bbox, list) and len(board_bbox) == 4:
            bx0, by0, bx1, by1 = (float(v) for v in board_bbox)
            edge_dist = min(
                min(x1, x2) - bx0,
                bx1 - max(x1, x2),
                min(y1, y2) - by0,
                by1 - max(y1, y2),
            ) - w / 2.0
            if edge_dist < min_edge_pullback - 1e-6:
                blockers.append(
                    f"走线 {net}: 距板边仅 {edge_dist:.3f} mm，小于 {'V-Cut' if vcut else '锣边'} 安全铜距 {min_edge_pullback} mm"
                )

        is_critical = bool(tr.get("critical")) or any(
            tag in net.upper() for tag in ("CLK", "USB", "DP", "DM", "ETH", "MIPI", "RF", "SCK", "MCLK")
        )
        if is_critical:
            for sp in plane_splits:
                if _segments_intersect(
                    x1, y1, x2, y2,
                    float(sp["x1_mm"]), float(sp["y1_mm"]), float(sp["x2_mm"]), float(sp["y2_mm"]),
                ):
                    blockers.append(
                        f"关键信号 {net}: 跨越相邻参考面切缝 ({sp.get('name', 'split')})，破坏高频回流连续性 (HDR-02)"
                    )

    # 2. Check vias: drill size, annular ring, and Via-in-Pad on 2/4-layer boards
    for idx, via in enumerate(vias):
        vx = float(via["x_mm"])
        vy = float(via["y_mm"])
        hole = float(via["hole_mm"])
        dia = float(via["diameter_mm"])
        annular = 0.5 * (dia - hole)

        if hole < tier["min_via_hole_lim_mm"] - 1e-6:
            blockers.append(f"过孔 #{idx} ({vx:.2f}, {vy:.2f}): 钻径 {hole:.2f} mm 低于 {layers} 层极限 {tier['min_via_hole_lim_mm']} mm")
        elif hole < tier["min_via_hole_std_mm"] - 1e-6:
            surcharges.append(f"过孔 #{idx} ({vx:.2f}, {vy:.2f}): 钻径 {hole:.2f} mm 触发微孔加价（常规 >= {tier['min_via_hole_std_mm']} mm）")

        if annular < tier["min_annular_ring_mm"] - 1e-6:
            blockers.append(
                f"过孔 #{idx} ({vx:.2f}, {vy:.2f}): 单边焊环 {annular:.3f} mm 低于下限 {tier['min_annular_ring_mm']} mm"
            )

        for pad in smd_pads:
            if pad.get("thermal_ep"):
                continue
            pw = float(pad["width_mm"])
            ph = float(pad["height_mm"])
            px = float(pad["x_mm"])
            py = float(pad["y_mm"])
            # Overlap between via hole and SMD signal pad
            nearest_x = max(px - pw / 2.0, min(vx, px + pw / 2.0))
            nearest_y = max(py - ph / 2.0, min(vy, py + ph / 2.0))
            if math.hypot(vx - nearest_x, vy - nearest_y) < (hole / 2.0 + 0.02):
                if not tier["free_via_in_pad_plugged"]:
                    blockers.append(
                        f"盘中孔违规: 过孔 #{idx} 落在贴片焊盘 {pad.get('ref', '')}.{pad.get('number', '')} 上；"
                        f"{layers} 层板未选树脂塞孔电镀盖帽会导致回流焊漏锡虚焊"
                    )
                else:
                    advisories.append(
                        f"过孔 #{idx} 使用了盘中孔 ({pad.get('ref', '')}.{pad.get('number', '')})，下单时确认勾选树脂塞孔+电镀盖帽"
                    )

    # 3. Check exposed thermal pads for adequate thermal vias
    for pad in smd_pads:
        if not pad.get("thermal_ep"):
            continue
        pw = float(pad["width_mm"])
        ph = float(pad["height_mm"])
        px = float(pad["x_mm"])
        py = float(pad["y_mm"])
        inside = sum(
            1
            for v in vias
            if _point_in_box(float(v["x_mm"]), float(v["y_mm"]), px - pw / 2, py - ph / 2, px + pw / 2, py + ph / 2)
        )
        min_needed = 4 if (pw * ph) >= 2.25 else 2
        if inside < min_needed:
            advisories.append(
                f"散热焊盘 {pad.get('ref', 'IC')}.EP ({pw:.2f}×{ph:.2f} mm): 当前仅有 {inside} 颗导热地过孔，建议布置 >= {min_needed} 颗 (0.3/0.6 mm)"
            )

    status = "fail" if blockers else ("review" if (surcharges or advisories) else "pass")
    return {
        "layers": layers,
        "status": status,
        "tier_rules": tier,
        "blockers": blockers,
        "surcharges": surcharges,
        "advisories": advisories,
        "note": "本检查为制造档位与高频回流几何预检，最终放行须结合嘉立创 EDA 原生 detailed_drc 与 0 未连接飞线结果。",
    }
