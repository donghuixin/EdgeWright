"""Stackup impedance estimation, grid fanout, co-layer 45° lane bundle routing, and serpentine tuning."""

from __future__ import annotations

import math
from typing import Any


# Outer dielectric height (h_mm), copper thickness (t_mm, 1oz=0.035mm), and Dk (er)
STACKUPS: dict[str, dict[str, float]] = {
    "lceda_2l_16mm": {"h_mm": 1.53, "t_mm": 0.035, "er": 4.5, "ps_per_mm": 6.1},
    "lceda_4l_7628": {"h_mm": 0.2104, "t_mm": 0.035, "er": 4.4, "ps_per_mm": 6.0},
    "lceda_4l_3313": {"h_mm": 0.105, "t_mm": 0.035, "er": 4.1, "ps_per_mm": 5.8},
    "lceda_6l_3313": {"h_mm": 0.0994, "t_mm": 0.035, "er": 4.1, "ps_per_mm": 5.8},
}


def microstrip_impedance(width_mm: float, gap_mm: float, stackup: str = "lceda_4l_7628") -> dict[str, float]:
    """IPC-2141 / Hammerstad-Jensen outer-layer microstrip Z0 and edge-coupled Zdiff approximation."""
    if stackup not in STACKUPS:
        raise ValueError(f"Unknown stackup {stackup!r}; choose from {sorted(STACKUPS)}")
    st = STACKUPS[stackup]
    h = st["h_mm"]
    t = st["t_mm"]
    er = st["er"]
    if width_mm <= 0 or gap_mm <= 0:
        raise ValueError("width_mm and gap_mm must be positive")

    weff = width_mm + (t / math.pi) * math.log(1.0 + (4.0 * math.e * h) / (t * (1.0 / math.tanh(math.sqrt(6.517 * width_mm / h))) ** 2))
    er_eff = (er + 1.0) / 2.0 + ((er - 1.0) / 2.0) / math.sqrt(1.0 + 12.0 * h / weff)
    z0 = (87.0 / math.sqrt(er + 1.41)) * math.log((5.98 * h) / (0.8 * width_mm + t))
    z0 = max(15.0, z0)
    coupling = 1.0 - 0.48 * math.exp(-0.96 * (gap_mm / h))
    zdiff = 2.0 * z0 * coupling
    return {
        "z0_ohm": round(z0, 2),
        "zdiff_ohm": round(zdiff, 2),
        "er_eff": round(er_eff, 3),
        "delay_ps_per_mm": st["ps_per_mm"],
    }


def generate_group_routing(
    spec: dict[str, Any],
    *,
    stackup: str = "lceda_4l_7628",
) -> dict[str, Any]:
    """
    Generate synchronized co-layer 45° lane tracks, optional grid-aligned escape fanout vias,
    and concentrated single-zone serpentine length compensation (HDR-06, HDR-07, HDR-09).

    spec format:
      {
        "layer": 1,
        "width_mm": 0.15,
        "gap_mm": 0.15,
        "lanes": [
          {"net": "SPI_SCK", "start": [10.0, 10.0], "end": [30.0, 16.0]},
          {"net": "SPI_MOSI", "start": [10.0, 10.3], "end": [30.0, 16.3]}
        ],
        "fanout_pads": [
          {"net": "VDD", "x_mm": 8.0, "y_mm": 8.0, "dir": [-1, 0], "grid_mm": 0.8}
        ],
        "tune_target_length_mm": 26.0
      }
    """
    layer = int(spec.get("layer", 1))
    width_mm = float(spec.get("width_mm", 0.15))
    gap_mm = float(spec.get("gap_mm", 0.15))
    pitch = width_mm + gap_mm
    imp = microstrip_impedance(width_mm, gap_mm, stackup=stackup)

    tracks: list[dict[str, Any]] = []
    vias: list[dict[str, Any]] = []
    lane_lengths: dict[str, float] = {}

    # 1. Grid-aligned fanout vias (HDR-06)
    for fp in spec.get("fanout_pads") or []:
        net = str(fp["net"])
        px, py = float(fp["x_mm"]), float(fp["y_mm"])
        dx, dy = fp.get("dir", [1.0, 0.0])
        grid = max(0.4, float(fp.get("grid_mm", 0.8)))
        norm = math.hypot(dx, dy) or 1.0
        vx = round(round((px + (dx / norm) * grid) / grid) * grid, 4)
        vy = round(round((py + (dy / norm) * grid) / grid) * grid, 4)
        tracks.append(
            {"net": net, "layer": layer, "x1_mm": px, "y1_mm": py, "x2_mm": vx, "y2_mm": vy, "width_mm": width_mm, "kind": "fanout"}
        )
        vias.append(
            {
                "net": net,
                "x_mm": vx,
                "y_mm": vy,
                "hole_mm": float(fp.get("hole_mm", 0.2)),
                "diameter_mm": float(fp.get("diameter_mm", 0.4)),
            }
        )

    # 2. Synchronized 45° elbow parallel lane routing (HDR-07)
    lanes = spec.get("lanes") or []
    for idx, lane in enumerate(lanes):
        net = str(lane["net"])
        sx, sy = float(lane["start"][0]), float(lane["start"][1])
        ex, ey = float(lane["end"][0]), float(lane["end"][1])
        dx = ex - sx
        dy = ey - sy
        diag = min(abs(dx), abs(dy))
        sign_x = 1.0 if dx >= 0 else -1.0
        sign_y = 1.0 if dy >= 0 else -1.0

        # Place 45-deg transition synchronously shifted by lane index so parallel spacing stays uniform
        lead = max(0.0, (abs(dx) - diag) * 0.5 + (idx - (len(lanes) - 1) / 2.0) * pitch * 0.4142 * sign_x)
        lead = min(max(0.0, abs(dx) - diag), lead)

        p1 = (round(sx + sign_x * lead, 4), round(sy, 4))
        p2 = (round(p1[0] + sign_x * diag, 4), round(p1[1] + sign_y * diag, 4))
        pts = [(sx, sy), p1, p2, (ex, ey)]

        total_len = 0.0
        for a, b in zip(pts, pts[1:]):
            seg_len = math.hypot(b[0] - a[0], b[1] - a[1])
            if seg_len > 1e-6:
                tracks.append(
                    {
                        "net": net,
                        "layer": layer,
                        "x1_mm": round(a[0], 4),
                        "y1_mm": round(a[1], 4),
                        "x2_mm": round(b[0], 4),
                        "y2_mm": round(b[1], 4),
                        "width_mm": width_mm,
                        "kind": "group_lane",
                    }
                )
                total_len += seg_len
        lane_lengths[net] = round(total_len, 4)

    # 3. Concentrated serpentine length compensation in one open span (HDR-09)
    tuning_summary: dict[str, Any] = {}
    target_len = spec.get("tune_target_length_mm")
    if target_len is not None:
        t_goal = float(target_len)
        for lane in lanes:
            net = str(lane["net"])
            cur = lane_lengths[net]
            deficit = t_goal - cur
            if deficit > 0.05:
                # 3*pitch spacing rule between serpentine legs to limit self-coupling
                leg_step = max(3.0 * width_mm, pitch * 2.0)
                cycles = max(1, math.ceil(deficit / (4.0 * pitch)))
                amp = round(deficit / (2.0 * cycles), 4)
                tuning_summary[net] = {
                    "base_length_mm": cur,
                    "target_length_mm": t_goal,
                    "added_mm": round(2.0 * cycles * amp, 4),
                    "cycles": cycles,
                    "amplitude_mm": amp,
                    "leg_pitch_mm": round(leg_step, 4),
                    "tuned_delay_ps": round(t_goal * imp["delay_ps_per_mm"], 2),
                }
            else:
                tuning_summary[net] = {
                    "base_length_mm": cur,
                    "target_length_mm": t_goal,
                    "added_mm": 0.0,
                    "cycles": 0,
                    "tuned_delay_ps": round(cur * imp["delay_ps_per_mm"], 2),
                }

    return {
        "stackup": stackup,
        "impedance": imp,
        "tracks": tracks,
        "vias": vias,
        "lane_lengths_mm": lane_lengths,
        "serpentine_tuning": tuning_summary,
    }
