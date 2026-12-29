"""IPC-7351B nominal-density SMD footprint pad & paste-window geometry calculator."""

from __future__ import annotations

import math
from typing import Any


CHIP_PRESETS_MM: dict[str, dict[str, float]] = {
    "0201": {"pad_x": 0.32, "pad_y": 0.32, "center_span": 0.58, "courtyard_x": 1.10, "courtyard_y": 0.60},
    "0402": {"pad_x": 0.56, "pad_y": 0.62, "center_span": 0.96, "courtyard_x": 1.80, "courtyard_y": 0.95},
    "0603": {"pad_x": 0.80, "pad_y": 0.95, "center_span": 1.50, "courtyard_x": 2.60, "courtyard_y": 1.45},
    "0805": {"pad_x": 1.05, "pad_y": 1.35, "center_span": 1.90, "courtyard_x": 3.30, "courtyard_y": 1.85},
    "1206": {"pad_x": 1.15, "pad_y": 1.75, "center_span": 3.00, "courtyard_x": 4.50, "courtyard_y": 2.25},
}

# IPC-7351B Nominal (Level B) fillet goals in mm
FILLETS = {
    "gullwing": {"toe": 0.35, "heel": 0.35, "side": 0.03, "courtyard_excess": 0.25},
    "qfn": {"toe": 0.30, "heel": 0.00, "side": -0.04, "courtyard_excess": 0.25},
}


def _round4(v: float) -> float:
    return round(float(v), 4)


def _subdivide_thermal_paste(ep_w: float, ep_h: float, target_coverage: float = 0.62) -> list[dict[str, float]]:
    """Split exposed thermal pad solder paste into segmented apertures (~60% coverage) to prevent reflow voiding."""
    cols = max(1, round(ep_w / 1.2))
    rows = max(1, round(ep_h / 1.2))
    scale = math.sqrt(max(0.45, min(0.75, target_coverage)))
    cell_w = ep_w / cols
    cell_h = ep_h / rows
    win_w = _round4(cell_w * scale)
    win_h = _round4(cell_h * scale)
    windows: list[dict[str, float]] = []
    for r in range(rows):
        cy = -0.5 * ep_h + (r + 0.5) * cell_h
        for c in range(cols):
            cx = -0.5 * ep_w + (c + 0.5) * cell_w
            windows.append({"x_mm": _round4(cx), "y_mm": _round4(cy), "width_mm": win_w, "height_mm": win_h})
    return windows


def generate_ipc7351_footprint(spec: dict[str, Any]) -> dict[str, Any]:
    """
    Generate pad coordinates, dimensions, courtyard box, and thermal paste windows.

    Supported `family`:
      - "chip": {"family": "chip", "code": "0402" | "0603" | ...}
      - "dual": {"family": "dual", "name": "SOIC-8", "pin_count": 8, "pitch_mm": 1.27,
                 "span_mm": 6.0, "lead_length_mm": 0.7, "lead_width_mm": 0.42, "body_x_mm": 3.9, "body_y_mm": 4.9}
      - "qfn" / "qfp": {"family": "qfn"|"qfp", "name": "QFN-16_3x3", "pin_count": 16, "pitch_mm": 0.5,
                        "body_x_mm": 3.0, "body_y_mm": 3.0, "lead_length_mm": 0.4, "lead_width_mm": 0.25,
                        "ep_x_mm": 1.65, "ep_y_mm": 1.65}
    """
    family = str(spec.get("family", "")).strip().lower()
    if family == "chip":
        code = str(spec.get("code", "0402")).strip()
        if code not in CHIP_PRESETS_MM:
            raise ValueError(f"Unsupported chip code {code!r}; supported: {sorted(CHIP_PRESETS_MM)}")
        p = CHIP_PRESETS_MM[code]
        half = p["center_span"] / 2.0
        pads = [
            {"number": "1", "x_mm": _round4(-half), "y_mm": 0.0, "width_mm": p["pad_x"], "height_mm": p["pad_y"]},
            {"number": "2", "x_mm": _round4(half), "y_mm": 0.0, "width_mm": p["pad_x"], "height_mm": p["pad_y"]},
        ]
        return {
            "name": str(spec.get("name") or f"CHIP_{code}_IPC_N"),
            "family": "chip",
            "pads": pads,
            "paste_windows": [],
            "courtyard_mm": {"width_mm": p["courtyard_x"], "height_mm": p["courtyard_y"]},
            "min_pad_gap_mm": _round4(p["center_span"] - p["pad_x"]),
        }

    if family in ("dual", "soic", "tssop", "dfn2"):
        pin_count = int(spec["pin_count"])
        if pin_count < 2 or pin_count % 2 != 0:
            raise ValueError("dual-row package pin_count must be an even integer >= 2")
        pitch = float(spec["pitch_mm"])
        span = float(spec["span_mm"])
        lead_len = float(spec["lead_length_mm"])
        lead_w = float(spec["lead_width_mm"])
        fillet = FILLETS["qfn" if family == "dfn2" else "gullwing"]
        pad_len = _round4(lead_len + fillet["toe"] + fillet["heel"])
        pad_w = _round4(max(0.18, lead_w + 2 * fillet["side"]))
        row_x = _round4((span - lead_len) / 2.0 + (fillet["toe"] - fillet["heel"]) / 2.0)

        per_side = pin_count // 2
        pads = []
        # Left side pins 1..per_side top-to-bottom (-X)
        for i in range(per_side):
            y = ((per_side - 1) / 2.0 - i) * pitch
            pads.append({"number": str(i + 1), "x_mm": -row_x, "y_mm": _round4(y), "width_mm": pad_len, "height_mm": pad_w})
        # Right side pins per_side+1..pin_count bottom-to-top (+X)
        for i in range(per_side):
            y = (-(per_side - 1) / 2.0 + i) * pitch
            pads.append(
                {
                    "number": str(per_side + i + 1),
                    "x_mm": row_x,
                    "y_mm": _round4(y),
                    "width_mm": pad_len,
                    "height_mm": pad_w,
                }
            )
        min_gap = _round4(pitch - pad_w)
        if min_gap < 0.12:
            raise ValueError(f"Generated pad gap {min_gap} mm violates 0.12 mm minimum solder-mask bridge")
        body_y = float(spec.get("body_y_mm", per_side * pitch))
        cy_w = _round4(2 * (row_x + pad_len / 2.0 + fillet["courtyard_excess"]))
        cy_h = _round4(max(body_y, (per_side - 1) * pitch + pad_w) + 2 * fillet["courtyard_excess"])
        return {
            "name": str(spec.get("name") or f"DUAL_{pin_count}_P{pitch}mm"),
            "family": family,
            "pads": pads,
            "paste_windows": [],
            "courtyard_mm": {"width_mm": cy_w, "height_mm": cy_h},
            "min_pad_gap_mm": min_gap,
        }

    if family in ("qfn", "qfp"):
        pin_count = int(spec["pin_count"])
        if pin_count < 8 or pin_count % 4 != 0:
            raise ValueError(f"{family} pin_count must be a multiple of 4 (>= 8)")
        pitch = float(spec["pitch_mm"])
        body_x = float(spec["body_x_mm"])
        body_y = float(spec["body_y_mm"])
        lead_len = float(spec["lead_length_mm"])
        lead_w = float(spec["lead_width_mm"])
        span_x = float(spec.get("span_x_mm", body_x))
        span_y = float(spec.get("span_y_mm", body_y))
        fillet = FILLETS["qfn" if family == "qfn" else "gullwing"]

        pad_len = _round4(lead_len + fillet["toe"] + fillet["heel"])
        pad_w = _round4(max(0.18, lead_w + 2 * fillet["side"]))
        cx_edge = _round4((span_x - lead_len) / 2.0 + (fillet["toe"] - fillet["heel"]) / 2.0)
        cy_edge = _round4((span_y - lead_len) / 2.0 + (fillet["toe"] - fillet["heel"]) / 2.0)

        per_side = pin_count // 4
        pads = []
        # Side 1 (Left, -X, top to bottom)
        for i in range(per_side):
            y = ((per_side - 1) / 2.0 - i) * pitch
            pads.append({"number": str(i + 1), "x_mm": -cx_edge, "y_mm": _round4(y), "width_mm": pad_len, "height_mm": pad_w})
        # Side 2 (Bottom, -Y, left to right)
        for i in range(per_side):
            x = (-(per_side - 1) / 2.0 + i) * pitch
            pads.append(
                {
                    "number": str(per_side + i + 1),
                    "x_mm": _round4(x),
                    "y_mm": -cy_edge,
                    "width_mm": pad_w,
                    "height_mm": pad_len,
                }
            )
        # Side 3 (Right, +X, bottom to top)
        for i in range(per_side):
            y = (-(per_side - 1) / 2.0 + i) * pitch
            pads.append(
                {
                    "number": str(2 * per_side + i + 1),
                    "x_mm": cx_edge,
                    "y_mm": _round4(y),
                    "width_mm": pad_len,
                    "height_mm": pad_w,
                }
            )
        # Side 4 (Top, +Y, right to left)
        for i in range(per_side):
            x = ((per_side - 1) / 2.0 - i) * pitch
            pads.append(
                {
                    "number": str(3 * per_side + i + 1),
                    "x_mm": _round4(x),
                    "y_mm": cy_edge,
                    "width_mm": pad_w,
                    "height_mm": pad_len,
                }
            )

        min_gap = _round4(pitch - pad_w)
        if min_gap < 0.12:
            raise ValueError(f"Generated pad gap {min_gap} mm violates 0.12 mm minimum bridge")

        paste_windows: list[dict[str, float]] = []
        ep_x = float(spec.get("ep_x_mm", 0.0) or 0.0)
        ep_y = float(spec.get("ep_y_mm", 0.0) or 0.0)
        if ep_x > 0 and ep_y > 0:
            ep_to_pad_x = (cx_edge - pad_len / 2.0) - ep_x / 2.0
            ep_to_pad_y = (cy_edge - pad_len / 2.0) - ep_y / 2.0
            if min(ep_to_pad_x, ep_to_pad_y) < 0.15:
                raise ValueError(
                    f"Exposed pad clearance ({min(ep_to_pad_x, ep_to_pad_y):.3f} mm) < 0.15 mm minimum to perimeter pads"
                )
            pads.append({"number": "EP", "x_mm": 0.0, "y_mm": 0.0, "width_mm": _round4(ep_x), "height_mm": _round4(ep_y)})
            paste_windows = _subdivide_thermal_paste(ep_x, ep_y)

        cy_w = _round4(2 * (cx_edge + pad_len / 2.0 + fillet["courtyard_excess"]))
        cy_h = _round4(2 * (cy_edge + pad_len / 2.0 + fillet["courtyard_excess"]))
        return {
            "name": str(spec.get("name") or f"{family.upper()}_{pin_count}_{body_x}x{body_y}_P{pitch}"),
            "family": family,
            "pads": pads,
            "paste_windows": paste_windows,
            "courtyard_mm": {"width_mm": cy_w, "height_mm": cy_h},
            "min_pad_gap_mm": min_gap,
        }

    raise ValueError(f"Unsupported package family {family!r}; use 'chip', 'dual', 'qfn', or 'qfp'")
