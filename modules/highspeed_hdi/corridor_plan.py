"""Bottleneck corridor lane capacity, endpoint pin-order inversion analysis, and via budget checks."""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from routing_review import capacity  # noqa: E402


def _count_inversions(seq: list[int]) -> int:
    inv = 0
    for i in range(len(seq)):
        for j in range(i + 1, len(seq)):
            if seq[i] > seq[j]:
                inv += 1
    return inv


def plan_corridors(
    corridors: list[dict[str, Any]],
    net_groups: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Evaluate narrow routing bottlenecks and net-group lane ordering (HDR-04, HDR-05, HDR-08).

    corridors item:
      {
        "name": "FPC_NECK",
        "width_mm": 2.4,
        "edge_mm": 0.2,
        "trace_mm": 0.1,
        "gap_mm": 0.1,
        "groups": ["I2C_BUS", "PDM_AUDIO"],
        "guard_lanes": 1
      }
    net_groups item:
      {
        "name": "I2C_BUS",
        "layer": "L1",
        "nets": ["SCL1", "SDA1"],
        "src_order": ["SCL1", "SDA1"],
        "dst_order": ["SDA1", "SCL1"],
        "via_budget": 2,
        "actual_vias": 4
      }
    """
    groups_by_name = {str(g["name"]): g for g in net_groups}
    group_reports: list[dict[str, Any]] = []
    via_over_budget: list[str] = []

    for g in net_groups:
        gname = str(g["name"])
        nets = [str(n) for n in (g.get("nets") or [])]
        if not nets:
            raise ValueError(f"Net group {gname}: nets list must be non-empty")
        src_order = [str(n) for n in (g.get("src_order") or nets)]
        dst_order = [str(n) for n in (g.get("dst_order") or src_order)]

        rank_in_dst = {net: idx for idx, net in enumerate(dst_order)}
        projected = [rank_in_dst[n] for n in src_order if n in rank_in_dst]
        inversions = _count_inversions(projected)
        min_vias_needed = 2 * inversions if inversions > 0 else 0

        via_budget = int(g.get("via_budget", max(2, len(nets) * 2)))
        actual_vias = int(g.get("actual_vias", min_vias_needed))
        if actual_vias > via_budget:
            via_over_budget.append(gname)

        group_reports.append(
            {
                "name": gname,
                "layer": str(g.get("layer", "L1")),
                "lane_order": src_order,
                "endpoint_inversions": inversions,
                "implied_jump_vias": min_vias_needed,
                "via_budget": via_budget,
                "evaluated_vias": actual_vias,
                "over_via_budget": actual_vias > via_budget,
                "pin_swap_recommendation": (
                    f"两端排列存在 {inversions} 处逆序，建议在原理图阶段交换连接器或可复用 IO 顺序以省去底层跳线"
                    if inversions > 0
                    else "两端顺序一致，可同层平行直通"
                ),
            }
        )

    corridor_reports: list[dict[str, Any]] = []
    over_capacity: list[str] = []

    for c in corridors:
        cname = str(c["name"])
        max_lanes = capacity(c["width_mm"], c["edge_mm"], c["trace_mm"], c["gap_mm"])
        guard_lanes = int(c.get("guard_lanes", 0))
        assigned_names = [str(x) for x in (c.get("groups") or [])]
        ordered_lanes: list[str] = []
        for idx, gname in enumerate(assigned_names):
            grp = groups_by_name.get(gname)
            if not grp:
                raise ValueError(f"Corridor {cname} references unknown net group {gname!r}")
            if idx > 0 and guard_lanes > 0:
                ordered_lanes.append("GND_GUARD")
            ordered_lanes.extend(str(n) for n in grp["nets"])

        required_lanes = len(ordered_lanes)
        exceeded = required_lanes > max_lanes
        if exceeded:
            over_capacity.append(cname)

        corridor_reports.append(
            {
                "name": cname,
                "width_mm": float(c["width_mm"]),
                "trace_mm": float(c["trace_mm"]),
                "gap_mm": float(c["gap_mm"]),
                "max_uniform_lanes": max_lanes,
                "required_lanes": required_lanes,
                "spare_lanes": max_lanes - required_lanes,
                "ordered_lane_table": ordered_lanes,
                "passed": not exceeded,
            }
        )

    return {
        "corridors": corridor_reports,
        "groups": group_reports,
        "over_capacity": over_capacity,
        "via_over_budget": via_over_budget,
        "passed": not over_capacity and not via_over_budget,
    }
