#!/usr/bin/env python3
"""Offline standard-library verification for EdgeWright core transactions and the three domain modules."""

from __future__ import annotations

import argparse
import asyncio
from copy import deepcopy
import json
import math
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
for p in (str(ROOT), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from edgewright_mcp.align3d import align_coordinate_pairs  # noqa: E402
from edgewright_mcp.blueprint import check_blueprint  # noqa: E402
from edgewright_mcp.lceda_bridge import InMemoryLcedaBackend  # noqa: E402
from edgewright_mcp.ledger import verify_ledger  # noqa: E402
from edgewright_mcp.transaction import (  # noqa: E402
    apply_pcb_transaction,
    capture_snapshot,
    run_native_signoff,
    undo_last_pcb_transaction,
)
from modules.embedded.firmware_pins import generate_firmware_artifacts  # noqa: E402
from modules.embedded.pinmux import solve_pinmux  # noqa: E402
from modules.embedded.smt_bom_cpl import audit_bom_and_cpl  # noqa: E402
from modules.highspeed_hdi.corridor_plan import plan_corridors  # noqa: E402
from modules.highspeed_hdi.fab_dfm import check_fabrication_dfm  # noqa: E402
from modules.highspeed_hdi.group_route import generate_group_routing  # noqa: E402
from modules.highspeed_hdi.tracesurgeon_io import exchange_tracesurgeon  # noqa: E402
from modules.power_analog.interval_budget import verify_interval_circuit  # noqa: E402
from modules.power_analog.ipc_footprint import generate_ipc7351_footprint  # noqa: E402
from modules.power_analog.layout_2layer import plan_two_layer_board  # noqa: E402
from modules.power_analog.pinout_verify import cross_check_pinout, parse_pin_table_text  # noqa: E402
from modules.power_analog.spice_check import run_spice_verification  # noqa: E402


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def verify_core() -> None:
    pa = json.loads((ROOT / "example/module-power-analog.json").read_text(encoding="utf-8"))
    bp = pa["blueprint"]

    # 1. Faulty blueprint without I2C pull-ups must fail static check
    bad_bp = deepcopy(bp)
    bad_bp["components"] = [c for c in bad_bp["components"] if c["ref"] not in ("R1", "R2")]
    bad_res = check_blueprint(bad_bp)
    require(not bad_res["passed"] and any("上拉电阻" in e for e in bad_res["errors"]),
            "missing I2C pull-up was not caught by blueprint check")

    # 2. Valid blueprint passes and computes exact 5.0 uA divider sleep leakage
    good_res = check_blueprint(bp)
    require(good_res["passed"] and math.isclose(good_res["sleep_leakage_ua"], 5.0, abs_tol=0.01),
            f"blueprint check failed: {good_res}")

    # 3. Pure-Python 3D Kabsch alignment reproduces exact CN1 (2.600 mm) and USB (1.600 mm) shifts
    pairs = json.loads((ROOT / "example/assembly-pairs.json").read_text(encoding="utf-8"))
    aligned = align_coordinate_pairs(pairs, anchors=["A", "B", "C"])
    require(math.isclose(aligned["parts"]["CN1"]["residual_mm"], 2.6, abs_tol=0.002),
            f"expected CN1 2.600 mm offset, got {aligned['parts']['CN1']}")
    require(math.isclose(aligned["parts"]["USB"]["residual_mm"], 1.6, abs_tol=0.002),
            f"expected USB 1.600 mm offset, got {aligned['parts']['USB']}")

    # 4. Guarded PCB transaction + lock immunity + undo + signoff + SHA-256 ledger
    async def run_tx() -> None:
        with tempfile.TemporaryDirectory() as tmp:
            backend = InMemoryLcedaBackend(
                parts=[
                    {"reference": "CN1", "value": "BTB", "footprint": "BTB", "x_mm": 2.0, "y_mm": 10.0, "rotation": 0.0, "layer": 1, "locked": True},
                    {"reference": "C2", "value": "10uF", "footprint": "0805", "x_mm": 12.0, "y_mm": 14.0, "rotation": 0.0, "layer": 1, "locked": False},
                ]
            )
            snap = await capture_snapshot(backend, tmp)
            blocked = False
            try:
                await apply_pcb_transaction(backend, tmp, {"move_parts": [{"reference": "CN1", "x_mm": 4.6, "y_mm": 10.0}]})
            except PermissionError:
                blocked = True
            require(blocked, "locked connector CN1 move was not blocked")

            tx = await apply_pcb_transaction(
                backend,
                tmp,
                {"move_parts": [{"reference": "C2", "x_mm": 13.5, "y_mm": 14.5}], "rebuild_copper": True},
                expected_hash=snap["snapshot_hash"],
            )
            require(tx["status"] == "committed", "unlocked PCB move did not commit")
            undone = await undo_last_pcb_transaction(backend, tmp)
            require(undone["status"] == "rolled_back" and undone["result_hash"] != tx["result_hash"], "undo failed")
            signoff = await run_native_signoff(backend, tmp)
            require(signoff["passed"], "clean board signoff should pass")
            require(verify_ledger(tmp)["valid"], "SHA-256 operation ledger failed verification")

    asyncio.run(run_tx())
    print(f"Blueprint {good_res['component_count']} parts OK · STEP CN1={aligned['parts']['CN1']['residual_mm']:.3f}mm · Ledger VALID")


def verify_power_analog() -> None:
    fixture = json.loads((ROOT / "example/module-power-analog.json").read_text(encoding="utf-8"))
    text_pins = parse_pin_table_text(fixture["datasheet_pin_text"])
    pin_check = cross_check_pinout("TMP117_EP", text_pins, fixture["visual_pins"])
    require(pin_check["matched"] and pin_check["has_exposed_pad"], f"pinout mismatch: {pin_check}")

    fp = generate_ipc7351_footprint(fixture["package_spec"])
    require(len(fp["pads"]) == 17 and len(fp["paste_windows"]) >= 1, "QFN-16 IPC-7351 pad count error")

    unk = verify_interval_circuit("voltage_divider", {"vin": 5.0, "r_top": 10000, "r_bot": 10000, "target_v": {"min": 2.4, "max": 2.6}})
    require(unk["verdict"] == "unknown", "nominal-only input must yield unknown")

    bad_mlcc = verify_interval_circuit("mlcc_derating", fixture["mlcc_bad_0402"])
    good_mlcc = verify_interval_circuit("mlcc_derating", fixture["mlcc_good_0805"])
    require(bad_mlcc["verdict"] == "fail" and good_mlcc["verdict"] == "pass", "MLCC DC-bias derating check failed")

    with tempfile.TemporaryDirectory() as tmp:
        ac = run_spice_verification("rc_lowpass_ac", fixture["rc_filter"], workdir=tmp)
        step = run_spice_verification("rail_load_step", fixture["load_step"], workdir=tmp)
        require(ac["status"] == "pass" and math.isclose(ac["metrics"]["enbw_hz"], 1000.0, abs_tol=15.0),
                f"unexpected RC ENBW: {ac}")
        require(step["status"] == "pass", f"load step failed: {step}")

    layout = plan_two_layer_board(
        fixture["blueprint"],
        board_width_mm=fixture["board_width_mm"],
        board_height_mm=fixture["board_height_mm"],
    )
    require(not layout["collisions"] and len(layout["pcb_patch"]["move_parts"]) == 9,
            f"2-layer placement collisions: {layout['collisions']}")
    print(f"Pinout {pin_check['pin_count']}p OK · MLCC 0402->FAIL / 0805->PASS · ENBW={ac['metrics']['enbw_hz']:.1f}Hz · 2L 0 collisions")


def verify_embedded() -> None:
    fixture = json.loads((ROOT / "example/module-embedded.json").read_text(encoding="utf-8"))
    solved = solve_pinmux(fixture["mcu"], fixture["signals"])
    require(solved["baseline_crossings"] > 0 and solved["optimized_crossings"] == 0,
            f"expected crossings reduced to 0, got {solved}")

    with tempfile.TemporaryDirectory() as tmp:
        fw = generate_firmware_artifacts(solved["assignments"], board_id=fixture["board_id"], mcu=fixture["mcu"], out_dir=tmp)
        require(len(fw["written_files"]) == 3 and "EW_PIN_SENS_SCL_PORT" in fw["files"]["board_pins.h"],
                "firmware artifacts incomplete")

    smt = audit_bom_and_cpl(fixture["bom_rows"], cpl_rows=fixture["cpl_rows"])
    require(smt["basic_count"] == 4 and smt["extended_count"] == 2 and len(smt["consolidation_hints"]) == 1,
            f"unexpected SMT BOM audit: {smt}")
    require(len(smt["cpl_adjustments"]) == 2, "expected 2 CPL rotation adjustments for LQFP-48 and SOT-23")
    print(f"Pinmux crossings {solved['baseline_crossings']} -> {solved['optimized_crossings']} · Firmware 3 files · SMT basic={smt['basic_count']}/ext={smt['extended_count']}")


def verify_highspeed() -> None:
    fixture = json.loads((ROOT / "example/module-highspeed.json").read_text(encoding="utf-8"))
    corr = plan_corridors(fixture["corridors"], fixture["net_groups"])
    require(corr["over_capacity"] == [] and corr["via_over_budget"] == ["PDM_MIC"],
            f"unexpected corridor report: {corr}")

    routed = generate_group_routing(fixture["group_route"], stackup=fixture["stackup"])
    require(len(routed["tracks"]) >= 4 and len(routed["vias"]) == 1 and "USB_DP" in routed["serpentine_tuning"],
            f"group routing incomplete: {routed}")

    exported = exchange_tracesurgeon(
        "export_window",
        {"bbox_mm": [0.0, 0.0, 25.0, 20.0], "target_nets": ["USB_DP", "USB_DM"], "locked_tracks": routed["tracks"][:1]},
    )
    validated = exchange_tracesurgeon(
        "validate_import",
        {"locked_tracks": routed["tracks"][:1], "tracks": routed["tracks"]},
    )
    require(exported["ok"] and validated["ok"], f"TraceSurgeon exchange failed: {validated}")

    dfm4 = check_fabrication_dfm(fixture["dfm_board_faulty_4l"], layers=4)
    require(dfm4["status"] == "fail" and len(dfm4["blockers"]) == 2, f"expected 2 DFM blockers on 4L: {dfm4}")
    print(f"Corridor {corr['corridors'][0]['max_uniform_lanes']} lanes · Zdiff={routed['impedance']['zdiff_ohm']}Ω · 4L DFM caught {len(dfm4['blockers'])} blockers")


def main() -> int:
    cases = {
        "core": verify_core,
        "power-analog": verify_power_analog,
        "embedded": verify_embedded,
        "highspeed-hdi": verify_highspeed,
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", choices=[*cases, "all"], default="all")
    selected = parser.parse_args().case
    for name in cases if selected == "all" else [selected]:
        try:
            cases[name]()
        except Exception as exc:
            print(f"{name} FAIL: {exc}", file=sys.stderr)
            return 1
        print(f"{name} PASS")
    if selected == "all":
        print(f"All {len(cases)} module suites passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
