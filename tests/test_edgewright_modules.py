"""Unit and integration tests for EdgeWright MCP core, transactions, and optional modules."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
for p in (str(REPO_ROOT), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from edgewright_mcp.align3d import align_coordinate_pairs  # noqa: E402
from edgewright_mcp.blueprint import check_blueprint  # noqa: E402
from edgewright_mcp.config import load_config, update_config  # noqa: E402
from edgewright_mcp.lceda_bridge import InMemoryLcedaBackend  # noqa: E402
from edgewright_mcp.ledger import ledger_path, verify_ledger  # noqa: E402
from edgewright_mcp.transaction import (  # noqa: E402
    apply_pcb_transaction,
    apply_schematic_transaction,
    capture_snapshot,
    compare_pin_connectivity,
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


def _sample_blueprint(*, add_i2c_pullups: bool = True, overvoltage: bool = False) -> dict:
    vbus_rail = "VBUS_5V"
    vdd_rail = "VDD_3V3"
    sensor_pull_rail = vbus_rail if overvoltage else vdd_rail
    comps = [
        {
            "ref": "J1",
            "part": "USB_C_16P",
            "value": "TYPE-C",
            "footprint": "USB-C-SMD",
            "edge_mount": True,
            "pins": {
                "A4": {"name": "VBUS", "dir": "power_out", "drive": "power", "v_min": 4.75, "v_max": 5.25, "net": vbus_rail},
                "A1": {"name": "GND", "dir": "ground", "net": "GND"},
            },
        },
        {
            "ref": "U1",
            "part": "XC6206P332MR",
            "value": "3.3V_LDO",
            "footprint": "SOT-23",
            "pins": {
                "3": {"name": "VIN", "dir": "power_in", "v_min": 3.6, "v_max": 6.0, "v_abs_max": 6.5, "net": vbus_rail},
                "2": {"name": "VOUT", "dir": "power_out", "drive": "power", "v_min": 3.23, "v_max": 3.37, "net": vdd_rail},
                "1": {"name": "VSS", "dir": "ground", "net": "GND"},
            },
        },
        {
            "ref": "U2",
            "part": "TMP117",
            "value": "TMP117",
            "footprint": "WSON-6",
            "pins": {
                "5": {"name": "V+", "dir": "power_in", "v_min": 1.8, "v_max": 3.6, "v_abs_max": 3.8, "net": vdd_rail},
                "2": {"name": "GND", "dir": "ground", "net": "GND"},
                "1": {"name": "SCL", "dir": "in", "drive": "open_drain", "protocol": "i2c_scl", "v_min": 0.0, "v_max": 3.6, "v_abs_max": 3.8, "net": "I2C_SCL"},
                "6": {"name": "SDA", "dir": "io", "drive": "open_drain", "protocol": "i2c_sda", "v_min": 0.0, "v_max": 3.6, "v_abs_max": 3.8, "net": "I2C_SDA"},
            },
        },
        {
            "ref": "C1",
            "part": "CL05A105",
            "value": "1uF",
            "footprint": "0402",
            "pins": {"1": {"dir": "passive", "net": vbus_rail}, "2": {"dir": "passive", "net": "GND"}},
        },
        {
            "ref": "C2",
            "part": "CL05B104",
            "value": "100nF",
            "footprint": "0402",
            "pins": {"1": {"dir": "passive", "net": vdd_rail}, "2": {"dir": "passive", "net": "GND"}},
        },
        {
            "ref": "R3",
            "part": "RC0402",
            "value": "330k",
            "footprint": "0402",
            "pins": {"1": {"dir": "passive", "net": vdd_rail}, "2": {"dir": "passive", "net": "VBAT_MON"}},
        },
        {
            "ref": "R4",
            "part": "RC0402",
            "value": "330k",
            "footprint": "0402",
            "pins": {"1": {"dir": "passive", "net": "VBAT_MON"}, "2": {"dir": "passive", "net": "GND"}},
        },
    ]
    if add_i2c_pullups:
        comps.extend(
            [
                {
                    "ref": "R1",
                    "part": "RC0402",
                    "value": "4.7k",
                    "footprint": "0402",
                    "pins": {"1": {"dir": "passive", "net": sensor_pull_rail}, "2": {"dir": "passive", "net": "I2C_SCL"}},
                },
                {
                    "ref": "R2",
                    "part": "RC0402",
                    "value": "4.7k",
                    "footprint": "0402",
                    "pins": {"1": {"dir": "passive", "net": sensor_pull_rail}, "2": {"dir": "passive", "net": "I2C_SDA"}},
                },
            ]
        )
    return {
        "name": "sensor_power_node",
        "annotation": "USB 5V 经 LDO 稳压至 3.3V 给传感器供电；I2C 上拉挂在 3.3V 域。",
        "rails": {
            vbus_rail: {"v_min": 4.75, "v_nom": 5.0, "v_max": 5.25, "always_on_in_sleep": False},
            vdd_rail: {"v_min": 3.23, "v_nom": 3.3, "v_max": 3.37, "always_on_in_sleep": True},
            "GND": {"v_min": 0.0, "v_nom": 0.0, "v_max": 0.0, "ground": True},
        },
        "components": comps,
    }


class BlueprintAndTransactionTests(unittest.TestCase):
    def test_blueprint_catches_missing_pullup_and_overvoltage(self):
        clean = check_blueprint(_sample_blueprint(add_i2c_pullups=True, overvoltage=False))
        self.assertTrue(clean["passed"], clean["errors"])
        # 3.3V / (330k + 330k) = 5.0 uA divider sleep leakage
        self.assertAlmostEqual(clean["sleep_leakage_ua"], 5.0, places=2)

        no_pull = check_blueprint(_sample_blueprint(add_i2c_pullups=False))
        self.assertFalse(no_pull["passed"])
        self.assertTrue(any("上拉电阻" in e for e in no_pull["errors"]))

        ov = check_blueprint(_sample_blueprint(add_i2c_pullups=True, overvoltage=True))
        self.assertFalse(ov["passed"])
        self.assertTrue(any("耐压上限" in e for e in ov["errors"]))

    def test_guarded_transaction_locks_drift_ledger_and_undo(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                backend = InMemoryLcedaBackend(
                    parts=[
                        {"reference": "CN1", "value": "BTB", "footprint": "BTB-10", "x_mm": 2.0, "y_mm": 10.0, "rotation": 0.0, "layer": 1, "locked": True},
                        {"reference": "C1", "value": "100nF", "footprint": "0402", "x_mm": 8.0, "y_mm": 10.0, "rotation": 0.0, "layer": 1, "locked": False},
                    ],
                    pin_map={"CN1.1": "VDD", "C1.1": "VDD", "C1.2": "GND"},
                )
                snap0 = await capture_snapshot(backend, tmp)

                # 1. Moving an editor-locked connector must be rejected before modifying anything
                with self.assertRaises(PermissionError):
                    await apply_pcb_transaction(
                        backend,
                        tmp,
                        {"move_parts": [{"reference": "CN1", "x_mm": 4.6, "y_mm": 10.0}]},
                        expected_hash=snap0["snapshot_hash"],
                    )

                # 2. Moving unlocked C1 succeeds, updates hash, and logs valid SHA-256 ledger
                tx = await apply_pcb_transaction(
                    backend,
                    tmp,
                    {"move_parts": [{"reference": "C1", "x_mm": 9.5, "y_mm": 11.2, "rotation": 90.0}], "rebuild_copper": True},
                    expected_hash=snap0["snapshot_hash"],
                )
                self.assertEqual(tx["status"], "committed")
                self.assertNotEqual(tx["baseline_hash"], tx["result_hash"])

                # 3. Stale baseline hash must be rejected
                with self.assertRaises(ValueError):
                    await apply_pcb_transaction(
                        backend,
                        tmp,
                        {"move_parts": [{"reference": "C1", "x_mm": 12.0, "y_mm": 12.0}]},
                        expected_hash=snap0["snapshot_hash"],
                    )

                # 4. review_only lock blocks mutations
                update_config(tmp, review_only=True)
                with self.assertRaises(PermissionError):
                    await apply_pcb_transaction(
                        backend,
                        tmp,
                        {"move_parts": [{"reference": "C1", "x_mm": 12.0, "y_mm": 12.0}]},
                    )
                update_config(tmp, review_only=False)

                # 5. Undo restores C1 to exact original coordinates (8.0, 10.0)
                undone = await undo_last_pcb_transaction(backend, tmp)
                self.assertEqual(undone["status"], "rolled_back")
                snap_end = await capture_snapshot(backend, tmp)
                c1 = next(p for p in snap_end["parts"] if p["reference"] == "C1")
                self.assertAlmostEqual(c1["x_mm"], 8.0)
                self.assertAlmostEqual(c1["y_mm"], 10.0)

                # 6. Verify ledger integrity and tamper detection
                ver = verify_ledger(tmp)
                self.assertTrue(ver["valid"])
                self.assertGreaterEqual(ver["count"], 3)

                # Tamper with ledger file and confirm detection
                lp = ledger_path(tmp)
                lines = lp.read_text(encoding="utf-8").splitlines()
                tampered = json.loads(lines[0])
                tampered["status"] = "forged"
                lines[0] = json.dumps(tampered)
                lp.write_text("\n".join(lines) + "\n", encoding="utf-8")
                self.assertFalse(verify_ledger(tmp)["valid"])

        asyncio.run(scenario())

    def test_pin_connectivity_equivalence(self):
        eq = compare_pin_connectivity(
            {"U1.1": "I2C_SCL", "R1.2": "I2C_SCL", "U1.2": "GND"},
            {"U1.1": "$1N04", "R1.2": "$1N04", "U1.2": "GND"},
        )
        self.assertTrue(eq["equivalent"])
        self.assertEqual(eq["renamed"], {"I2C_SCL": "$1N04"})


class PowerAnalogModuleTests(unittest.TestCase):
    def test_dual_channel_pinout_and_ipc7351(self):
        text_pins = [
            {"number": "1", "name": "~RESET"},
            {"number": "2", "name": "VDD"},
            {"number": "EP", "name": "ThermalPad"},
        ]
        vis_ok = [
            {"number": "1", "name": "RESET_N"},
            {"number": "2", "name": "VDD"},
            {"number": "PAD", "name": "EPAD"},
        ]
        matched = cross_check_pinout("SENSOR_IC", text_pins, vis_ok)
        self.assertTrue(matched["matched"])
        self.assertTrue(matched["has_exposed_pad"])

        vis_bad = [
            {"number": "1", "name": "VDD"},
            {"number": "2", "name": "RESET_N"},
        ]
        mismatch = cross_check_pinout("SENSOR_IC", text_pins, vis_bad)
        self.assertFalse(mismatch["matched"])
        self.assertGreaterEqual(len(mismatch["discrepancies"]), 2)

        qfn = generate_ipc7351_footprint(
            {
                "family": "qfn",
                "name": "QFN-16_3x3_P0.5",
                "pin_count": 16,
                "pitch_mm": 0.5,
                "body_x_mm": 3.0,
                "body_y_mm": 3.0,
                "lead_length_mm": 0.4,
                "lead_width_mm": 0.24,
                "ep_x_mm": 1.6,
                "ep_y_mm": 1.6,
            }
        )
        self.assertEqual(len(qfn["pads"]), 17)
        self.assertGreaterEqual(len(qfn["paste_windows"]), 1)

    def test_interval_budget_honesty_and_mlcc_derating(self):
        # Nominal-only inputs must return 'unknown', never fabricated 'pass'
        unk = verify_interval_circuit(
            "voltage_divider",
            {"vin": 5.0, "r_top": 10000, "r_bot": 10000, "target_v": {"min": 2.4, "max": 2.6}},
        )
        self.assertEqual(unk["verdict"], "unknown")
        self.assertTrue(unk["missing_bounds"])

        # 0402 X5R 10uF / 6.3V biased at 5.0V loses heavy capacitance -> fails 4.7uF requirement
        derate = verify_interval_circuit(
            "mlcc_derating",
            {
                "c_nom_uf": 10.0,
                "tol_pct": 20.0,
                "dielectric": "X5R",
                "package": "0402",
                "v_bias_max": 5.0,
                "v_rated": 6.3,
                "min_effective_uf": 4.7,
            },
        )
        self.assertEqual(derate["verdict"], "fail")

    def test_spice_enbw_and_2layer_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            # R=10k, C=25nF -> 1/(4RC) = 1000 Hz exact match with scripts/eda_inputs.py!
            ac = run_spice_verification(
                "rc_lowpass_ac",
                {"r_ohm": 10000.0, "c_farad": 25e-9, "max_enbw_hz": 1050.0},
                workdir=tmp,
            )
            self.assertEqual(ac["status"], "pass")
            self.assertAlmostEqual(ac["metrics"]["enbw_hz"], 1000.0, delta=15.0)

            step = run_spice_verification(
                "rail_load_step",
                {
                    "v_init_v": 3.3,
                    "r_source_ohm": 0.8,
                    "c_bulk_uf": 22.0,
                    "esr_ohm": 0.02,
                    "i_base_a": 0.005,
                    "i_step_a": 0.12,
                    "step_us": 150.0,
                    "min_allowed_v": 3.15,
                },
                workdir=tmp,
            )
            self.assertEqual(step["status"], "pass")

        bp = _sample_blueprint()
        plan = plan_two_layer_board(bp, board_width_mm=42.0, board_height_mm=28.0)
        self.assertEqual(plan["collisions"], [])
        self.assertEqual(len(plan["pcb_patch"]["move_parts"]), len(bp["components"]))


class EmbeddedAndHighspeedModuleTests(unittest.TestCase):
    def test_pinmux_reduces_crossings_and_exports_firmware(self):
        # Deliberately inverted baseline pins vs target angles
        res = solve_pinmux(
            "STM32G431_LQFP48",
            [
                {"name": "LED_NORTH", "function": "GPIO", "target_angle_deg": 95.0, "current_pin": "PA0"},
                {"name": "BTN_WEST", "function": "GPIO", "target_angle_deg": 205.0, "current_pin": "PB3"},
                {"name": "SENS_SCL", "function": "I2C1_SCL", "target_angle_deg": 130.0, "current_pin": "PA15"},
                {"name": "SENS_SDA", "function": "I2C1_SDA", "target_angle_deg": 140.0, "current_pin": "PB9"},
            ],
        )
        self.assertLess(res["optimized_crossings"], res["baseline_crossings"])
        self.assertEqual(res["optimized_crossings"], 0)

        with tempfile.TemporaryDirectory() as tmp:
            fw = generate_firmware_artifacts(res["assignments"], board_id="ble_logger", mcu="STM32G431", out_dir=tmp)
            self.assertEqual(len(fw["written_files"]), 3)
            self.assertIn("EW_PIN_SENS_SCL_PORT", fw["files"]["board_pins.h"])
            self.assertIn("ew_hal_i2c_probe", fw["files"]["bringup_selftest.c"])

    def test_smt_bom_and_cpl_rotation_calibration(self):
        rep = audit_bom_and_cpl(
            [
                {"reference": "R1", "value": "10k", "footprint": "0402", "lcsc": "C25744"},
                {"reference": "R2", "value": "10k", "footprint": "0603", "lcsc": "C25804"},
                {"reference": "U1", "value": "TMP117", "footprint": "WSON-6", "lcsc": "C527494"},
            ],
            cpl_rows=[
                {"reference": "U2", "footprint": "SOT-23-5", "rotation": 90.0},
                {"reference": "U3", "footprint": "LQFP-48", "rotation": 0.0},
            ],
        )
        self.assertEqual(rep["basic_count"], 2)
        self.assertEqual(rep["extended_count"], 1)
        self.assertTrue(rep["consolidation_hints"])
        rot_by_ref = {r["reference"]: r["rotation"] for r in rep["calibrated_cpl"]}
        self.assertEqual(rot_by_ref["U2"], 270.0)
        self.assertEqual(rot_by_ref["U3"], 270.0)

    def test_corridor_group_route_tracesurgeon_and_fab_dfm(self):
        corr = plan_corridors(
            [{"name": "FPC_NECK", "width_mm": 1.1, "edge_mm": 0.1, "trace_mm": 0.1, "gap_mm": 0.1, "groups": ["BUS_A"]}],
            [
                {
                    "name": "BUS_A",
                    "nets": ["SCL", "SDA", "INT", "RST", "VDD"],
                    "src_order": ["SCL", "SDA", "INT", "RST", "VDD"],
                    "dst_order": ["SDA", "SCL", "INT", "RST", "VDD"],
                    "via_budget": 1,
                }
            ],
        )
        # 1.1mm width -> 5 uniform 0.1/0.1 lanes, capacity passes, but 1 inversion implies 2 vias > budget 1
        self.assertEqual(corr["over_capacity"], [])
        self.assertEqual(corr["via_over_budget"], ["BUS_A"])

        routed = generate_group_routing(
            {
                "layer": 1,
                "width_mm": 0.15,
                "gap_mm": 0.15,
                "lanes": [
                    {"net": "USB_DP", "start": [5.0, 5.0], "end": [20.0, 10.0]},
                    {"net": "USB_DM", "start": [5.0, 5.3], "end": [20.0, 10.3]},
                ],
                "tune_target_length_mm": 22.0,
            },
            stackup="lceda_4l_7628",
        )
        self.assertGreater(len(routed["tracks"]), 0)
        self.assertIn("USB_DP", routed["serpentine_tuning"])

        locked_seg = {"net": "CLK", "layer": 1, "x1_mm": 0.0, "y1_mm": 0.0, "x2_mm": 5.0, "y2_mm": 0.0, "width_mm": 0.15}
        bad_import = exchange_tracesurgeon(
            "validate_import",
            {
                "locked_tracks": [locked_seg],
                "tracks": [{"net": "SIG", "layer": 1, "x1_mm": 0.0, "y1_mm": 0.0, "x2_mm": 3.0, "y2_mm": 1.0, "width_mm": 0.15}],
            },
        )
        self.assertFalse(bad_import["ok"])

        dfm_4l = check_fabrication_dfm(
            {
                "board_bbox_mm": [0.0, 0.0, 40.0, 30.0],
                "tracks": [{"net": "USB_DP", "x1_mm": 5.0, "y1_mm": 15.0, "x2_mm": 25.0, "y2_mm": 15.0, "width_mm": 0.15, "critical": True}],
                "reference_splits": [{"name": "AGND_SPLIT", "x1_mm": 15.0, "y1_mm": 0.0, "x2_mm": 15.0, "y2_mm": 30.0}],
                "vias": [{"x_mm": 10.0, "y_mm": 10.0, "hole_mm": 0.25, "diameter_mm": 0.45}],
                "smd_pads": [{"ref": "U1", "number": "1", "x_mm": 10.0, "y_mm": 10.0, "width_mm": 0.6, "height_mm": 0.6}],
            },
            layers=4,
        )
        self.assertEqual(dfm_4l["status"], "fail")
        self.assertTrue(any("参考面切缝" in b for b in dfm_4l["blockers"]))
        self.assertTrue(any("盘中孔" in b for b in dfm_4l["blockers"]))

        # On 6-layer boards, via-in-pad is resin-plugged by default -> downgraded to advisory
        dfm_6l = check_fabrication_dfm(
            {
                "vias": [{"x_mm": 10.0, "y_mm": 10.0, "hole_mm": 0.20, "diameter_mm": 0.40}],
                "smd_pads": [{"ref": "U1", "number": "1", "x_mm": 10.0, "y_mm": 10.0, "width_mm": 0.6, "height_mm": 0.6}],
            },
            layers=6,
        )
        self.assertEqual(dfm_6l["blockers"], [])

    def test_module_gating_in_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg0 = load_config(tmp)
            self.assertEqual(cfg0["enabled_modules"], [])
            cfg1 = update_config(tmp, enable=["embedded", "power-analog"], lock_refs=["CN1", "USB1"], pcb_layers=4)
            self.assertEqual(cfg1["enabled_modules"], ["embedded", "power-analog"])
            self.assertEqual(cfg1["locked_refs"], ["CN1", "USB1"])
            self.assertEqual(cfg1["pcb_layers"], 4)

    def test_align3d_schematic_tx_signoff_and_verify_modules_cli(self):
        import subprocess

        pairs = json.loads((REPO_ROOT / "example/assembly-pairs.json").read_text(encoding="utf-8"))
        aligned = align_coordinate_pairs(pairs, anchors=["A", "B", "C"])
        self.assertAlmostEqual(aligned["parts"]["CN1"]["residual_mm"], 2.6, places=3)
        self.assertAlmostEqual(aligned["parts"]["USB"]["residual_mm"], 1.6, places=3)

        parsed_pins = parse_pin_table_text("Pin Name Type\n1 SCL I\n2 SDA I/O\nEP PAD GND")
        self.assertEqual(len(parsed_pins), 3)

        rp = solve_pinmux(
            "RP2040",
            [
                {"name": "S_A", "function": "GPIO", "target_angle_deg": 20.0, "current_pin": "GPIO10"},
                {"name": "S_B", "function": "GPIO", "target_angle_deg": 285.0, "current_pin": "GPIO17"},
            ],
        )
        self.assertEqual(rp["optimized_crossings"], 0)

        async def sch_and_signoff():
            with tempfile.TemporaryDirectory() as tmp:
                sch_backend = InMemoryLcedaBackend(
                    doc_type="page",
                    parts=[{"reference": "U1", "value": "TMP117"}],
                    pin_map={"U1.1": "I2C_SCL", "U1.2": "GND"},
                )
                ok_tx = await apply_schematic_transaction(
                    sch_backend,
                    tmp,
                    {"annotations": [{"x": 100, "y": 100, "text": "3.3V sensor domain"}]},
                    expected_pin_map={"U1.1": "I2C_SCL", "U1.2": "GND"},
                )
                self.assertEqual(ok_tx["status"], "committed")

                # Netlist mismatch must raise RuntimeError and log failure
                with self.assertRaises(RuntimeError):
                    await apply_schematic_transaction(
                        sch_backend,
                        tmp,
                        {},
                        expected_pin_map={"U1.1": "I2C_SCL", "U1.2": "I2C_SCL"},
                    )

                pcb_backend = InMemoryLcedaBackend(doc_type="pcb", parts=[{"reference": "U1", "value": "IC", "x_mm": 5.0, "y_mm": 5.0}])
                pcb_backend.ratlines = [{"net": "VDD"}]
                fail_signoff = await run_native_signoff(pcb_backend, tmp)
                self.assertFalse(fail_signoff["passed"])
                pcb_backend.ratlines = []
                pass_signoff = await run_native_signoff(pcb_backend, tmp)
                self.assertTrue(pass_signoff["passed"])

        asyncio.run(sch_and_signoff())

        cli_res = subprocess.run(
            [sys.executable, "-B", str(REPO_ROOT / "scripts/verify_modules.py"), "all"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(cli_res.returncode, 0, cli_res.stderr or cli_res.stdout)
        self.assertIn("All 4 module suites passed.", cli_res.stdout)


if __name__ == "__main__":
    unittest.main()
