"""Minimum-crossing MCU pinmux assignment solver along package perimeter order."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any


MCU_DEFS_DIR = Path(__file__).resolve().parent / "mcu_defs"

MCU_ALIASES: dict[str, str] = {
    "STM32G431": "STM32G431_LQFP48",
    "STM32F103": "STM32F103_LQFP48",
    "STM32F103C8T6": "STM32F103_LQFP48",
    "ESP32-S3": "ESP32_S3_QFN56",
    "ESP32S3": "ESP32_S3_QFN56",
    "NRF52840": "NRF52840_QFN48",
    "RP2040": "RP2040_QFN56",
}


def load_mcu_profile(mcu: str) -> tuple[str, dict[str, dict[str, Any]]]:
    key = MCU_ALIASES.get(mcu.strip().upper(), mcu.strip().upper())
    if key in MCU_PROFILES:
        return key, dict(MCU_PROFILES[key])
    json_path = MCU_DEFS_DIR / f"{key.lower()}.json"
    if json_path.is_file():
        data = json.loads(json_path.read_text(encoding="utf-8"))
        pins = {}
        for pname, meta in (data.get("pins") or {}).items():
            pins[pname] = {
                "pin_no": meta.get("pin_no"),
                "angle_deg": float(meta["angle_deg"]),
                "funcs": set(meta.get("funcs") or []),
                "reserved": bool(meta.get("reserved", False)),
            }
        return str(data.get("mcu", key)), pins
    return key, {}


# Representative perimeter pin profiles: pin -> {angle_deg (CCW from +X), functions: set}
MCU_PROFILES: dict[str, dict[str, dict[str, Any]]] = {
    "STM32G431_LQFP48": {
        "PA0": {"pin_no": 10, "angle_deg": 205.0, "funcs": {"GPIO", "ADC", "UART2_CTS", "TIM2_CH1"}},
        "PA1": {"pin_no": 11, "angle_deg": 215.0, "funcs": {"GPIO", "ADC", "UART2_RTS", "TIM2_CH2"}},
        "PA2": {"pin_no": 12, "angle_deg": 225.0, "funcs": {"GPIO", "ADC", "UART2_TX", "TIM2_CH3"}},
        "PA3": {"pin_no": 13, "angle_deg": 235.0, "funcs": {"GPIO", "ADC", "UART2_RX", "TIM2_CH4"}},
        "PA4": {"pin_no": 14, "angle_deg": 245.0, "funcs": {"GPIO", "ADC", "SPI1_NSS", "DAC1"}},
        "PA5": {"pin_no": 15, "angle_deg": 252.0, "funcs": {"GPIO", "SPI1_SCK", "ADC"}},
        "PA6": {"pin_no": 16, "angle_deg": 260.0, "funcs": {"GPIO", "SPI1_MISO", "TIM3_CH1"}},
        "PA7": {"pin_no": 17, "angle_deg": 268.0, "funcs": {"GPIO", "SPI1_MOSI", "TIM3_CH2"}},
        "PB0": {"pin_no": 18, "angle_deg": 278.0, "funcs": {"GPIO", "ADC", "TIM3_CH3"}},
        "PB1": {"pin_no": 19, "angle_deg": 286.0, "funcs": {"GPIO", "ADC", "TIM3_CH4"}},
        "PB10": {"pin_no": 21, "angle_deg": 305.0, "funcs": {"GPIO", "UART3_TX", "SPI2_SCK"}},
        "PB11": {"pin_no": 22, "angle_deg": 315.0, "funcs": {"GPIO", "UART3_RX"}},
        "PB13": {"pin_no": 26, "angle_deg": 345.0, "funcs": {"GPIO", "SPI2_SCK", "UART3_CTS"}},
        "PB14": {"pin_no": 27, "angle_deg": 352.0, "funcs": {"GPIO", "SPI2_MISO", "UART3_RTS"}},
        "PB15": {"pin_no": 28, "angle_deg": 2.0, "funcs": {"GPIO", "SPI2_MOSI"}},
        "PA8": {"pin_no": 29, "angle_deg": 12.0, "funcs": {"GPIO", "I2C2_SDA", "TIM1_CH1"}},
        "PA9": {"pin_no": 30, "angle_deg": 22.0, "funcs": {"GPIO", "UART1_TX", "I2C2_SCL"}},
        "PA10": {"pin_no": 31, "angle_deg": 32.0, "funcs": {"GPIO", "UART1_RX"}},
        "PA13": {"pin_no": 34, "angle_deg": 55.0, "funcs": {"SWDIO"}, "reserved": True},
        "PA14": {"pin_no": 37, "angle_deg": 65.0, "funcs": {"SWCLK"}, "reserved": True},
        "PA15": {"pin_no": 38, "angle_deg": 75.0, "funcs": {"GPIO", "I2C1_SCL", "SPI1_NSS"}},
        "PB3": {"pin_no": 39, "angle_deg": 95.0, "funcs": {"GPIO", "SPI1_SCK", "TIM2_CH2"}},
        "PB4": {"pin_no": 40, "angle_deg": 105.0, "funcs": {"GPIO", "SPI1_MISO", "TIM3_CH1"}},
        "PB5": {"pin_no": 41, "angle_deg": 115.0, "funcs": {"GPIO", "SPI1_MOSI", "I2C1_SMBA"}},
        "PB6": {"pin_no": 42, "angle_deg": 125.0, "funcs": {"GPIO", "I2C1_SCL", "UART1_TX"}},
        "PB7": {"pin_no": 43, "angle_deg": 135.0, "funcs": {"GPIO", "I2C1_SDA", "UART1_RX"}},
        "PB8": {"pin_no": 45, "angle_deg": 150.0, "funcs": {"GPIO", "I2C1_SCL", "CAN_RX"}},
        "PB9": {"pin_no": 46, "angle_deg": 160.0, "funcs": {"GPIO", "I2C1_SDA", "CAN_TX"}},
    },
    "ESP32_S3_QFN56": {
        f"GPIO{idx}": {
            "pin_no": idx + 1,
            "angle_deg": round((idx * 360.0 / 24.0) % 360.0, 1),
            "funcs": {"GPIO", "I2C_SCL", "I2C_SDA", "SPI_SCK", "SPI_MOSI", "SPI_MISO", "UART_TX", "UART_RX", "PWM"}
            | ({"ADC"} if idx <= 10 else set()),
        }
        for idx in range(1, 22)
        if idx not in (19, 20)  # USB D-/D+ dedicated
    },
    "NRF52840_QFN48": {
        f"P0.{idx:02d}": {
            "pin_no": idx + 1,
            "angle_deg": round((idx * 360.0 / 24.0) % 360.0, 1),
            "funcs": {"GPIO", "I2C_SCL", "I2C_SDA", "SPI_SCK", "SPI_MOSI", "SPI_MISO", "UART_TX", "UART_RX", "PWM"}
            | ({"ADC"} if idx in (2, 3, 4, 5, 28, 29, 30, 31) else set()),
        }
        for idx in (2, 3, 4, 5, 6, 7, 8, 11, 12, 13, 14, 15, 16, 17, 20, 22, 24, 26, 27, 28, 29, 30, 31)
    },
}


def _norm_angle(deg: float) -> float:
    return float(deg) % 360.0


def _angular_dist(a: float, b: float) -> float:
    diff = abs(_norm_angle(a) - _norm_angle(b))
    return min(diff, 360.0 - diff)


def _target_angle(sig: dict[str, Any]) -> float:
    if "target_angle_deg" in sig:
        return _norm_angle(float(sig["target_angle_deg"]))
    dx = float(sig.get("target_dx_mm", 1.0))
    dy = float(sig.get("target_dy_mm", 0.0))
    return _norm_angle(math.degrees(math.atan2(dy, dx)))


def _chords_cross(p1_deg: float, t1_deg: float, p2_deg: float, t2_deg: float) -> bool:
    """
    Model MCU pin at inner circle and peripheral endpoint at outer circle along ray angle.
    Two connections cross iff their cyclic angular intervals invert order when projected onto perimeter,
    or one chord separates the endpoints of the other on the boundary circle.
    """
    # Map inner pin angle p_i slightly distinct from outer target angle t_i on a unified boundary
    # Specifically, in a planar annulus between MCU perimeter and outer targets:
    # Two radial-monotonic curves (p1 -> t1) and (p2 -> t2) can avoid crossing if and only if
    # their cyclic orientations match; using shortest-arc routing in the annulus, two nets cross
    # when (p1 - p2) and (t1 - t2) have opposite local ordering along their shortest angular span.
    def signed_delta(a: float, b: float) -> float:
        return ((a - b + 180.0) % 360.0) - 180.0

    dp = signed_delta(p2_deg, p1_deg)
    dt = signed_delta(t2_deg, t1_deg)
    if abs(dp) < 1e-6 or abs(dt) < 1e-6:
        return False
    # Check chord intersection on unit circle with distinct inner/outer radii projection
    # Map MCU pin at angle p to circle angle p, and outer target at angle t across the board:
    # if two signals head to nearby sectors (within 150 deg) and swap relative order, they cross!
    if _angular_dist(t1_deg, t2_deg) <= 165.0 or _angular_dist(p1_deg, p2_deg) <= 165.0:
        if dp * dt < 0:
            return True
    return False


def count_assignment_crossings(pairs: list[tuple[float, float]]) -> int:
    crossings = 0
    n = len(pairs)
    for i in range(n):
        for j in range(i + 1, n):
            if _chords_cross(pairs[i][0], pairs[i][1], pairs[j][0], pairs[j][1]):
                crossings += 1
    return crossings


def solve_pinmux(
    mcu: str,
    signals: list[dict[str, Any]],
    *,
    custom_pins: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Assign remappable MCU pins to signals to minimize PCB ratsnest crossings and angular detour.

    Each signal item:
      {
        "name": "SENS_SCL",
        "function": "I2C1_SCL" | "GPIO" | ...,
        "target_angle_deg": 130.0,   # or target_dx_mm / target_dy_mm
        "current_pin": "PA15",       # optional baseline pin
        "locked": false,             # optional pin lock
        "candidates": ["PB6", "PB8"] # optional explicit candidate override
      }
    """
    if not signals:
        raise ValueError("signals list must be non-empty")

    if custom_pins:
        resolved_mcu, profile = mcu, dict(custom_pins)
    else:
        resolved_mcu, profile = load_mcu_profile(mcu)
    if not profile:
        available = sorted(set(MCU_PROFILES) | {p.stem.upper() for p in MCU_DEFS_DIR.glob("*.json")})
        raise ValueError(f"Unknown MCU profile {mcu!r}; supply custom_pins or choose from {available}")
    mcu = resolved_mcu

    normalized_signals: list[dict[str, Any]] = []
    for sig in signals:
        sname = str(sig["name"]).strip()
        func = str(sig.get("function", "GPIO")).strip().upper()
        t_ang = _target_angle(sig)
        cur = str(sig.get("current_pin", "")).strip() or None
        locked = bool(sig.get("locked", False))
        if locked and not cur:
            raise ValueError(f"Signal {sname}: locked=True requires current_pin")

        if locked:
            cands = [cur]
        elif "candidates" in sig and sig["candidates"]:
            cands = [str(c).strip() for c in sig["candidates"] if str(c).strip() in profile]
        else:
            cands = [
                pname
                for pname, pmeta in profile.items()
                if not pmeta.get("reserved") and func in {f.upper() for f in pmeta.get("funcs", set())}
            ]
        if not cands:
            raise ValueError(f"Signal {sname} ({func}): no compatible candidate pins on {mcu}")
        normalized_signals.append(
            {
                "name": sname,
                "function": func,
                "target_angle_deg": t_ang,
                "current_pin": cur,
                "locked": locked,
                "candidates": sorted(cands, key=lambda p: _angular_dist(profile[p]["angle_deg"], t_ang)),
            }
        )

    # Establish baseline assignment (using current_pin where valid & unique, else greedy first available)
    used_base: set[str] = set()
    baseline_pins: list[str] = []
    for item in normalized_signals:
        cur = item["current_pin"]
        if cur and cur in profile and cur not in used_base:
            baseline_pins.append(cur)
            used_base.add(cur)
        else:
            pick = next((c for c in item["candidates"] if c not in used_base), None)
            if pick is None:
                raise ValueError(f"Signal {item['name']}: insufficient unique pins for baseline assignment")
            baseline_pins.append(pick)
            used_base.add(pick)

    baseline_pairs = [(profile[p]["angle_deg"], s["target_angle_deg"]) for p, s in zip(baseline_pins, normalized_signals)]
    baseline_crossings = count_assignment_crossings(baseline_pairs)
    baseline_detour = sum(_angular_dist(pa, ta) for pa, ta in baseline_pairs)

    # Order signals most-constrained first for branch-and-bound search
    order = sorted(range(len(normalized_signals)), key=lambda i: (len(normalized_signals[i]["candidates"]), i))

    best_assignment: list[str] = list(baseline_pins)
    best_cost = (baseline_crossings, round(baseline_detour, 4))

    chosen_by_idx: dict[int, str] = {}
    used_pins: set[str] = set()
    search_steps = 0
    MAX_STEPS = 25000

    def dfs(depth: int, partial_crossings: int, partial_detour: float) -> None:
        nonlocal best_assignment, best_cost, search_steps
        search_steps += 1
        if search_steps > MAX_STEPS:
            return
        if (partial_crossings, round(partial_detour, 4)) >= best_cost:
            return
        if depth == len(order):
            best_cost = (partial_crossings, round(partial_detour, 4))
            best_assignment = [chosen_by_idx[i] for i in range(len(normalized_signals))]
            return

        sig_idx = order[depth]
        sig = normalized_signals[sig_idx]
        t_ang = sig["target_angle_deg"]

        # Limit branching per level to top 8 angularly closest valid pins
        for cand in sig["candidates"][:8]:
            if cand in used_pins:
                continue
            p_ang = profile[cand]["angle_deg"]
            inc_cross = 0
            for prev_idx, prev_pin in chosen_by_idx.items():
                if _chords_cross(p_ang, t_ang, profile[prev_pin]["angle_deg"], normalized_signals[prev_idx]["target_angle_deg"]):
                    inc_cross += 1
                    if partial_crossings + inc_cross > best_cost[0]:
                        break
            else:
                used_pins.add(cand)
                chosen_by_idx[sig_idx] = cand
                dfs(depth + 1, partial_crossings + inc_cross, partial_detour + _angular_dist(p_ang, t_ang))
                del chosen_by_idx[sig_idx]
                used_pins.remove(cand)

    dfs(0, 0, 0.0)

    opt_pairs = [(profile[p]["angle_deg"], s["target_angle_deg"]) for p, s in zip(best_assignment, normalized_signals)]
    opt_crossings = count_assignment_crossings(opt_pairs)
    opt_detour = sum(_angular_dist(pa, ta) for pa, ta in opt_pairs)

    assignments = []
    for idx, sig in enumerate(normalized_signals):
        old_p = baseline_pins[idx]
        new_p = best_assignment[idx]
        assignments.append(
            {
                "signal": sig["name"],
                "function": sig["function"],
                "old_pin": old_p,
                "new_pin": new_p,
                "pin_no": profile[new_p].get("pin_no"),
                "pin_angle_deg": profile[new_p]["angle_deg"],
                "target_angle_deg": round(sig["target_angle_deg"], 2),
                "changed": old_p != new_p,
            }
        )

    return {
        "mcu": mcu,
        "signal_count": len(assignments),
        "baseline_crossings": baseline_crossings,
        "optimized_crossings": opt_crossings,
        "crossings_reduced": baseline_crossings - opt_crossings,
        "baseline_angular_detour_deg": round(baseline_detour, 2),
        "optimized_angular_detour_deg": round(opt_detour, 2),
        "assignments": assignments,
    }
