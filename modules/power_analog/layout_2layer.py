"""Annotated schematic block layout and 2-layer PCB edge-connector + master-satellite placement."""

from __future__ import annotations

import math
from typing import Any


def _estimate_box_mm(comp: dict[str, Any]) -> tuple[float, float]:
    if "width_mm" in comp and "height_mm" in comp:
        return float(comp["width_mm"]), float(comp["height_mm"])
    fp = str(comp.get("footprint", "")).upper()
    ref = str(comp.get("ref", "")).upper()
    if "0201" in fp:
        return 1.1, 0.6
    if "0402" in fp:
        return 1.8, 1.0
    if "0603" in fp:
        return 2.6, 1.5
    if "0805" in fp:
        return 3.3, 1.9
    if "USB" in fp or ref.startswith(("USB", "J", "CN")):
        return 9.2, 7.5
    if "SOT-23" in fp or "SOT23" in fp:
        return 3.4, 3.2
    pin_cnt = len(comp.get("pins") or {})
    side = max(3.5, 1.8 + 0.35 * math.sqrt(max(4, pin_cnt)) * 2.0)
    return round(side, 2), round(side, 2)


def _is_edge_connector(comp: dict[str, Any]) -> bool:
    ref = str(comp.get("ref", "")).upper()
    fp = str(comp.get("footprint", "")).upper()
    return bool(comp.get("edge_mount")) or ref.startswith(("J", "CN", "USB", "ANT", "SW")) or "USB" in fp


def _is_master_ic(comp: dict[str, Any]) -> bool:
    ref = str(comp.get("ref", "")).upper()
    return ref.startswith("U") and not _is_edge_connector(comp)


def _shared_signal_nets(a: dict[str, Any], b: dict[str, Any]) -> int:
    def nets_of(c: dict[str, Any]) -> set[str]:
        out = set()
        for p in (c.get("pins") or {}).values():
            net = str(p.get("net", "")).strip()
            if net and net.upper() not in ("GND", "AGND", "PGND", "NC"):
                out.add(net)
        return out

    return len(nets_of(a) & nets_of(b))


def plan_two_layer_board(
    blueprint: dict[str, Any],
    *,
    board_width_mm: float,
    board_height_mm: float,
    margin_mm: float = 1.2,
) -> dict[str, Any]:
    """
    Synthesize:
      1. Schematic block placements + required module design annotation text;
      2. 2-layer PCB placement:
         - Edge connectors pinned flush on left/right edges facing outward;
         - Master ICs spaced along central signal-flow axis;
         - Satellite passives clustered around their tightest-coupled master IC without courtyard overlap;
         - Bottom layer reserved for continuous ground pour (`rebuild_copper: True`).
    """
    if board_width_mm < 10 or board_height_mm < 10:
        raise ValueError("board_width_mm and board_height_mm must be >= 10 mm")

    components = [c for c in (blueprint.get("components") or []) if not c.get("dnp")]
    if not components:
        raise ValueError("blueprint has no populated components to place")

    annotation = str(blueprint.get("annotation", "")).strip() or (
        f"[{blueprint.get('name', 'Module')}] 供电与信号流说明：板边接口输入经保护/稳压后供给核心器件，底层保持完整地铺铜回流。"
    )

    edges = [c for c in components if _is_edge_connector(c)]
    masters = [c for c in components if _is_master_ic(c)]
    satellites = [c for c in components if not _is_edge_connector(c) and not _is_master_ic(c)]

    placed: list[dict[str, Any]] = []
    boxes: list[tuple[str, float, float, float, float]] = []  # ref, min_x, min_y, max_x, max_y

    def overlaps(min_x: float, min_y: float, max_x: float, max_y: float, gap: float = 0.30) -> bool:
        if min_x < 0.2 or min_y < 0.2 or max_x > board_width_mm - 0.2 or max_y > board_height_mm - 0.2:
            return True
        for _, bx0, by0, bx1, by1 in boxes:
            if not (max_x + gap <= bx0 or min_x >= bx1 + gap or max_y + gap <= by0 or min_y >= by1 + gap):
                return True
        return False

    def commit(comp: dict[str, Any], cx: float, cy: float, rot: float, role: str) -> None:
        w, h = _estimate_box_mm(comp)
        if int(rot) % 180 == 90:
            w, h = h, w
        ref = str(comp["ref"])
        boxes.append((ref, cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2))
        placed.append(
            {
                "reference": ref,
                "x_mm": round(cx, 3),
                "y_mm": round(cy, 3),
                "rotation": float(rot),
                "layer": 1,
                "role": role,
                "width_mm": round(w, 2),
                "height_mm": round(h, 2),
            }
        )

    # 1. Pin edge connectors flush to left/right board edges.
    for idx, conn in enumerate(edges):
        w, h = _estimate_box_mm(conn)
        on_left = (idx % 2 == 0)
        slot = idx // 2
        cx = w / 2.0 + 0.25 if on_left else board_width_mm - w / 2.0 - 0.25
        span_count = max(1, (len(edges) + 1) // 2)
        cy = board_height_mm * (slot + 1) / (span_count + 1)
        cy = max(margin_mm + h / 2, min(board_height_mm - margin_mm - h / 2, cy))
        commit(conn, cx, cy, 0.0 if on_left else 180.0, "edge_connector")

    # 2. Place master ICs along the horizontal center corridor.
    usable_x0 = margin_mm + (9.5 if edges else 2.0)
    usable_x1 = board_width_mm - margin_mm - (9.5 if len(edges) > 1 else 2.0)
    if usable_x1 <= usable_x0 + 4.0:
        usable_x0 = board_width_mm * 0.25
        usable_x1 = board_width_mm * 0.75

    master_centers: dict[str, tuple[float, float, float, float]] = {}
    for idx, ic in enumerate(masters):
        w, h = _estimate_box_mm(ic)
        frac = (idx + 1) / (len(masters) + 1)
        cx = usable_x0 + frac * (usable_x1 - usable_x0)
        cy = board_height_mm * 0.5
        commit(ic, cx, cy, 0.0, "master_ic")
        master_centers[str(ic["ref"])] = (cx, cy, w, h)

    # 3. Cluster satellite passives around their strongest-coupled anchor (master IC or connector).
    anchors = [*masters, *edges]
    anchor_pos = {p["reference"]: (p["x_mm"], p["y_mm"], p["width_mm"], p["height_mm"]) for p in placed}

    unplaced: list[str] = []
    for sat in satellites:
        w, h = _estimate_box_mm(sat)
        best_anchor = None
        best_score = -1
        for anc in anchors:
            sc = _shared_signal_nets(sat, anc)
            if sc > best_score:
                best_score = sc
                best_anchor = str(anc["ref"])
        if best_anchor and best_anchor in anchor_pos:
            ax, ay, aw, ah = anchor_pos[best_anchor]
        else:
            ax, ay, aw, ah = board_width_mm * 0.5, board_height_mm * 0.5, 2.0, 2.0

        found = False
        # Spiral candidate offsets around the anchor IC perimeter
        for ring in range(1, 14):
            rx = aw / 2 + w / 2 + 0.55 * ring
            ry = ah / 2 + h / 2 + 0.55 * ring
            candidates = [
                (ax, ay + ry, 0.0),
                (ax, ay - ry, 0.0),
                (ax - rx, ay, 90.0),
                (ax + rx, ay, 90.0),
                (ax - rx, ay + ry * 0.7, 0.0),
                (ax + rx, ay + ry * 0.7, 0.0),
                (ax - rx, ay - ry * 0.7, 0.0),
                (ax + rx, ay - ry * 0.7, 0.0),
            ]
            for cx, cy, rot in candidates:
                cw, ch = (h, w) if int(rot) % 180 == 90 else (w, h)
                if not overlaps(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2):
                    commit(sat, cx, cy, rot, f"satellite_of_{best_anchor or 'board'}")
                    found = True
                    break
            if found:
                break
        if not found:
            unplaced.append(str(sat["ref"]))

    # Final pairwise verification
    collisions: list[str] = []
    for i in range(len(boxes)):
        r1, x10, y10, x11, y11 = boxes[i]
        for j in range(i + 1, len(boxes)):
            r2, x20, y20, x21, y21 = boxes[j]
            if not (x11 <= x20 or x10 >= x21 or y11 <= y20 or y10 >= y21):
                collisions.append(f"{r1} 与 {r2} 装配外框重叠")
    for ref in unplaced:
        collisions.append(f"{ref}: 当前板框尺寸不足以无碰撞落位")

    # Schematic block layout (grid coordinates for clean left-to-right flow)
    sch_blocks = []
    for idx, comp in enumerate([*edges, *masters, *satellites]):
        col = idx % 5
        row = idx // 5
        sch_blocks.append(
            {
                "reference": str(comp["ref"]),
                "x_grid": 200 + col * 240,
                "y_grid": 200 + row * 180,
            }
        )

    return {
        "name": str(blueprint.get("name", "two_layer_board")),
        "board_width_mm": board_width_mm,
        "board_height_mm": board_height_mm,
        "layer_plan": {
            "L1_Top": "元件落位 + 关键电源与信号短直连",
            "L2_Bottom": "整面连续 GND 铺铜（仅允许短跳线并就近打回流地过孔）",
        },
        "schematic_plan": {
            "annotations": [{"x": 160, "y": 100, "text": annotation}],
            "placements": sch_blocks,
        },
        "pcb_patch": {
            "move_parts": [
                {
                    "reference": p["reference"],
                    "x_mm": p["x_mm"],
                    "y_mm": p["y_mm"],
                    "rotation": p["rotation"],
                    "layer": p["layer"],
                }
                for p in placed
            ],
            "rebuild_copper": True,
        },
        "placement_details": placed,
        "collisions": collisions,
    }
