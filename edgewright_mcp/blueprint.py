"""Compile-time typed circuit blueprint validator and quiescent leakage estimator."""

from __future__ import annotations

import collections
import math
from pathlib import Path
import sys
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from eda_inputs import passive  # noqa: E402


PIN_DIRS = {"in", "out", "io", "power_in", "power_out", "ground", "passive", "nc"}
DRIVE_MODES = {"push_pull", "open_drain", "open_collector", "tristate", "analog", "passive", "power"}


def _finite_pair(obj: dict[str, Any], lo_key: str, hi_key: str, ctx: str) -> tuple[float, float] | None:
    if lo_key not in obj and hi_key not in obj:
        return None
    if lo_key not in obj or hi_key not in obj:
        raise ValueError(f"{ctx}: supply both {lo_key} and {hi_key}")
    lo, hi = obj[lo_key], obj[hi_key]
    if type(lo) not in (int, float) or type(hi) not in (int, float):
        raise ValueError(f"{ctx}: voltage bounds must be numbers")
    if not (math.isfinite(lo) and math.isfinite(hi)) or lo > hi:
        raise ValueError(f"{ctx}: invalid bounds [{lo}, {hi}]")
    return float(lo), float(hi)


def check_blueprint(blueprint: dict[str, Any]) -> dict[str, Any]:
    """
    Validate a circuit module or board blueprint before touching the EDA canvas.

    Expected structure:
    {
      "name": "sensor_front_end",
      "annotation": "Why this module exists, power sequencing and domain notes.",
      "rails": {
        "VDD_3V3": {"v_min": 3.135, "v_nom": 3.3, "v_max": 3.465},
        "VBUS_5V": {"v_min": 4.75, "v_nom": 5.0, "v_max": 5.25},
        "GND": {"v_min": 0.0, "v_nom": 0.0, "v_max": 0.0, "ground": true}
      },
      "components": [
        {
          "ref": "U1",
          "part": "TMP117",
          "value": "TMP117AIDRVR",
          "footprint": "WSON-6",
          "dnp": false,
          "pins": {
            "1": {"name": "SCL", "dir": "in", "drive": "open_drain", "v_min": 0.0, "v_max": 3.6, "v_abs_max": 4.0, "net": "I2C_SCL"},
            "2": {"name": "GND", "dir": "ground", "net": "GND"},
            ...
          }
        }
      ],
      "mating": { ... optional cross-board mating definition ... }
    }
    """
    if not isinstance(blueprint, dict):
        raise ValueError("blueprint must be a JSON object")
    name = str(blueprint.get("name", "")).strip()
    if not name:
        raise ValueError("blueprint.name is required")

    errors: list[str] = []
    warnings: list[str] = []

    annotation = str(blueprint.get("annotation", "")).strip()
    if not annotation:
        warnings.append(f"{name}: 缺少模块设计注解（建议写明上电顺序、供电隔离或电平转换依据）")

    rails_raw = blueprint.get("rails", {})
    if not isinstance(rails_raw, dict):
        raise ValueError("blueprint.rails must be an object")
    rails: dict[str, dict[str, Any]] = {}
    for rail_name, spec in rails_raw.items():
        if not isinstance(spec, dict):
            raise ValueError(f"rails.{rail_name}: expected an object")
        bounds = _finite_pair(spec, "v_min", "v_max", f"rails.{rail_name}")
        if bounds is None:
            raise ValueError(f"rails.{rail_name}: v_min and v_max are required")
        v_nom = float(spec.get("v_nom", 0.5 * (bounds[0] + bounds[1])))
        if not (bounds[0] <= v_nom <= bounds[1]):
            raise ValueError(f"rails.{rail_name}: v_nom {v_nom} outside [{bounds[0]}, {bounds[1]}]")
        rails[rail_name] = {
            "v_min": bounds[0],
            "v_nom": v_nom,
            "v_max": bounds[1],
            "ground": bool(spec.get("ground", v_nom == 0.0 and bounds[1] == 0.0)),
            "always_on_in_sleep": bool(spec.get("always_on_in_sleep", True)),
        }

    components = blueprint.get("components", [])
    if not isinstance(components, list) or not components:
        raise ValueError("blueprint.components must be a non-empty list")

    seen_refs: set[str] = set()
    net_endpoints: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    resistors: dict[str, tuple[float, list[str]]] = {}
    pin_partition: dict[tuple[str, str], str] = {}

    for comp in components:
        if not isinstance(comp, dict):
            raise ValueError("component entry must be an object")
        ref = str(comp.get("ref", "")).strip()
        if not ref or "?" in ref:
            raise ValueError(f"invalid component ref {ref!r}")
        if ref in seen_refs:
            errors.append(f"重复位号: {ref}")
            continue
        seen_refs.add(ref)
        dnp = bool(comp.get("dnp", False))
        pins = comp.get("pins", {})
        if not isinstance(pins, dict) or not pins:
            errors.append(f"{ref}: 未定义任何引脚")
            continue

        connected_nets: list[str] = []
        for pin_no, pinfo in pins.items():
            pin_id = str(pin_no).strip()
            if not isinstance(pinfo, dict):
                raise ValueError(f"{ref}.{pin_id}: pin spec must be an object")
            pdir = str(pinfo.get("dir", "passive"))
            if pdir not in PIN_DIRS:
                raise ValueError(f"{ref}.{pin_id}: unsupported dir {pdir!r}")
            drive = str(pinfo.get("drive", "passive" if pdir == "passive" else "push_pull"))
            if drive not in DRIVE_MODES:
                raise ValueError(f"{ref}.{pin_id}: unsupported drive {drive!r}")
            net = str(pinfo.get("net", "")).strip()
            pin_partition[(ref, pin_id)] = net

            if dnp:
                continue

            if pdir == "nc":
                if net and net.upper() != "NC":
                    warnings.append(f"{ref}.{pin_id} ({pinfo.get('name', '')}): 声明为 NC 但连接到了网络 {net}")
                continue

            if not net or net.upper() == "NC":
                if pdir in ("in", "power_in", "ground"):
                    errors.append(f"{ref}.{pin_id} ({pinfo.get('name', '')}): {pdir} 引脚悬空未连接")
                elif pdir == "io" and not pinfo.get("allow_floating", False):
                    warnings.append(f"{ref}.{pin_id} ({pinfo.get('name', '')}): IO 引脚未连接，请确认内部上下拉或显式标记 NC")
                continue

            connected_nets.append(net)
            bounds = _finite_pair(pinfo, "v_min", "v_max", f"{ref}.{pin_id}")
            v_abs_max = pinfo.get("v_abs_max")
            if v_abs_max is not None and (type(v_abs_max) not in (int, float) or not math.isfinite(v_abs_max)):
                raise ValueError(f"{ref}.{pin_id}: v_abs_max must be finite")
            net_endpoints[net].append(
                {
                    "ref": ref,
                    "pin": pin_id,
                    "name": str(pinfo.get("name", pin_id)),
                    "dir": pdir,
                    "drive": drive,
                    "bounds": bounds,
                    "v_abs_max": float(v_abs_max) if v_abs_max is not None else None,
                    "protocol": str(pinfo.get("protocol", "")).lower(),
                }
            )

        if not dnp and ref.startswith("R") and len(pins) == 2 and len(connected_nets) == 2:
            ohm = passive(ref, str(comp.get("value", "")))
            if ohm is not None and ohm > 0:
                resistors[ref] = (ohm, connected_nets)

    # Map pull-up / pull-down resistors tied to known rails.
    net_pullups: dict[str, list[tuple[str, str, float]]] = collections.defaultdict(list)
    net_pulldowns: dict[str, list[tuple[str, str, float]]] = collections.defaultdict(list)
    sleep_leakage_ua = 0.0
    leakage_breakdown: list[dict[str, Any]] = []

    for r_ref, (ohm, r_nets) in resistors.items():
        n0, n1 = r_nets
        r0, r1 = rails.get(n0), rails.get(n1)
        if r0 and r1 and not (r0["ground"] and r1["ground"]):
            # Direct divider / bleed resistor across two rails!
            dv = abs(r0["v_nom"] - r1["v_nom"])
            if dv > 0 and (r0["always_on_in_sleep"] or r1["always_on_in_sleep"]):
                i_ua = (dv / ohm) * 1e6
                sleep_leakage_ua += i_ua
                leakage_breakdown.append(
                    {"refs": [r_ref], "path": f"{n0} -> {n1}", "current_ua": round(i_ua, 4)}
                )
        elif r0 and not r1:
            if r0["ground"]:
                net_pulldowns[n1].append((r_ref, n0, ohm))
            else:
                net_pullups[n1].append((r_ref, n0, ohm))
        elif r1 and not r0:
            if r1["ground"]:
                net_pulldowns[n0].append((r_ref, n1, ohm))
            else:
                net_pullups[n0].append((r_ref, n1, ohm))

    # Also detect 2-resistor voltage dividers from a power rail through a mid-node to ground.
    for mid_net in set(net_pullups.keys()) & set(net_pulldowns.keys()):
        for up_ref, up_rail, r_up in net_pullups[mid_net]:
            for dn_ref, dn_rail, r_dn in net_pulldowns[mid_net]:
                rail_info = rails[up_rail]
                if rail_info["always_on_in_sleep"] and (r_up + r_dn) > 0:
                    i_ua = (rail_info["v_nom"] / (r_up + r_dn)) * 1e6
                    sleep_leakage_ua += i_ua
                    leakage_breakdown.append(
                        {
                            "refs": [up_ref, dn_ref],
                            "path": f"{up_rail} -> {mid_net} -> {dn_rail}",
                            "current_ua": round(i_ua, 4),
                        }
                    )

    # Check electrical safety on each net.
    for net, eps in sorted(net_endpoints.items()):
        rail = rails.get(net)
        power_outs = [e for e in eps if e["dir"] == "power_out"]
        grounds = [e for e in eps if e["dir"] == "ground"]

        if rail and rail["ground"] and power_outs:
            refs = ", ".join(f"{e['ref']}.{e['pin']}" for e in power_outs)
            errors.append(f"网络 {net}: 电源输出脚 ({refs}) 直接短接到地网络")

        if len(power_outs) > 1:
            out_bounds = [e["bounds"] for e in power_outs if e["bounds"] is not None]
            if len(out_bounds) > 1 and len({b for b in out_bounds}) > 1:
                refs = ", ".join(f"{e['ref']}.{e['pin']}" for e in power_outs)
                errors.append(f"网络 {net}: 多个不同电压规格的电源输出脚直接并联 ({refs})")

        if grounds and not (rail and rail["ground"]) and any(
            e["dir"] in ("out", "power_out") for e in eps
        ):
            refs = ", ".join(f"{e['ref']}.{e['pin']}" for e in grounds)
            errors.append(f"网络 {net}: 地引脚 ({refs}) 接入了非地驱动网络")

        # Determine effective maximum driven voltage on this net.
        driven_v_max: float | None = rail["v_max"] if rail else None
        driven_v_min: float | None = rail["v_min"] if rail else None
        driver_source = f"rail:{net}" if rail else ""

        for up_ref, up_rail, _ in net_pullups.get(net, []):
            up_vmax = rails[up_rail]["v_max"]
            if driven_v_max is None or up_vmax > driven_v_max:
                driven_v_max = up_vmax
                driver_source = f"pullup:{up_ref}->{up_rail}"

        for ep in eps:
            if ep["dir"] in ("out", "io", "power_out") and ep["drive"] in ("push_pull", "power", "tristate"):
                if ep["bounds"] is not None:
                    if driven_v_max is None or ep["bounds"][1] > driven_v_max:
                        driven_v_max = ep["bounds"][1]
                        driver_source = f"{ep['ref']}.{ep['pin']}"
                    if driven_v_min is None or ep["bounds"][0] < driven_v_min:
                        driven_v_min = ep["bounds"][0]

        # Check all receivers / sinks against driven voltage.
        if driven_v_max is not None:
            for ep in eps:
                limit = ep["v_abs_max"]
                if limit is None and ep["bounds"] is not None and ep["dir"] in ("in", "power_in", "io"):
                    limit = ep["bounds"][1]
                if limit is not None and driven_v_max > limit + 1e-9:
                    errors.append(
                        f"网络 {net}: {ep['ref']}.{ep['pin']} 耐压上限 {limit:g} V 低于驱动源 ({driver_source}) 最高电压 {driven_v_max:g} V"
                    )
                if ep["dir"] == "power_in" and ep["bounds"] is not None and driven_v_min is not None:
                    if driven_v_min < ep["bounds"][0] - 1e-9:
                        errors.append(
                            f"网络 {net}: {ep['ref']}.{ep['pin']} 最低工作电压 {ep['bounds'][0]:g} V 高于电源轨下限 {driven_v_min:g} V"
                        )

        # Open-drain / I2C pull-up verification.
        is_open_drain_bus = any(
            ep["drive"] in ("open_drain", "open_collector") or ep["protocol"] in ("i2c_sda", "i2c_scl")
            for ep in eps
        )
        has_push_pull_driver = any(
            ep["dir"] in ("out", "power_out") and ep["drive"] in ("push_pull", "power")
            for ep in eps
        )
        if is_open_drain_bus and not has_push_pull_driver and not rail:
            if not net_pullups.get(net):
                errors.append(f"网络 {net}: 开漏/I2C 信号缺少连接至有效电源轨的上拉电阻")

    # Optional cross-board connector mating verification.
    mating_cfg = blueprint.get("mating")
    mating_checked = 0
    if isinstance(mating_cfg, dict):
        pairs = mating_cfg.get("pairs", [])
        left_nets = mating_cfg.get("left", {})
        right_nets = mating_cfg.get("right", {})
        for left_pin, right_pin, expected_net in pairs:
            mating_checked += 1
            actual_l = left_nets.get(str(left_pin), "?")
            actual_r = right_nets.get(str(right_pin), "?")
            if actual_l != expected_net:
                errors.append(f"跨板配针 left.{left_pin}: 期望 {expected_net}, 实为 {actual_l}")
            if actual_r != expected_net:
                errors.append(f"跨板配针 right.{right_pin}: 期望 {expected_net}, 实为 {actual_r}")

    return {
        "name": name,
        "passed": len(errors) == 0,
        "status": "pass" if not errors and not warnings else ("fail" if errors else "review"),
        "component_count": len(seen_refs),
        "net_count": len(net_endpoints),
        "mating_pairs_checked": mating_checked,
        "sleep_leakage_ua": round(sleep_leakage_ua, 4),
        "leakage_paths": leakage_breakdown,
        "pin_partition": {f"{r}.{p}": n for (r, p), n in sorted(pin_partition.items())},
        "errors": errors,
        "warnings": warnings,
    }
