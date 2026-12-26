"""Read-only MCP contracts and revision replay through the public sync command."""

import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from eda_mcp import capture
from eda_inputs import passive


def lceda():
    parts = [
        dict(reference=ref, value=value, x_mm=5, y_mm=10.1, rotation=0, fields={})
        for ref, value in [("R1", "10kΩ"), ("C1", "100nF"), ("J1", "USB"), ("U1", "radio")]
    ]
    return dict(project="proj", document="pcb1", type="pcb", parts=parts)


def kicad():
    parts = lceda()["parts"]
    return {
        "get_board_info": dict(name="dev", footprint_count=4),
        "get_bom": dict(board="dev", rows=[
            dict(references=[p["reference"]], value=p["value"], fields={}, dnp=False,
                 footprint="demo") for p in parts]),
        "list_footprints": dict(footprints=[
            dict(reference=p["reference"], value=p["value"], position=dict(x_mm=5, y_mm=10.1),
                 layer="F.Cu", rotation_degrees=0) for p in parts]),
        "get_board_stackup": dict(board="dev", total_thickness_mm=1.0),
    }


class SyncTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name) / "state.json"

    def invoke(self, source, payload, code, *args):
        command = [sys.executable, "-B", str(ROOT / "scripts/eda_sync.py"), source, "--stdin",
                   "--json", "--state", str(self.state), *args]
        result = subprocess.run(command, input=json.dumps(payload), text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        if code == 2:
            self.assertNotIn("Traceback", result.stderr)
            return result.stderr
        return json.loads(result.stdout)

    def test_auto_fields_no_seed(self):
        board = lceda()
        fields = board["parts"][-1]["fields"]
        fields.update(tx_dbm="0", radio_frequency_mhz="2440", sensitivity_dbm="-95")
        report = self.invoke("lceda", {"ok": True, "data": board}, 0,
                             "--input", "link.distance_m=30", "--input", "link.tx_gain_dbi=-2",
                             "--input", "link.rx_gain_dbi=0", "--input", "link.extra_loss_db=10",
                             "--input", "link.min_margin_db=10")
        self.assertAlmostEqual(report["checks"]["link.margin"]["value"], 13.262, places=3)
        fields["tx_dbm"] = "-8"
        report = self.invoke("lceda", board, 1)
        self.assertEqual(report["checks"]["link.margin"]["change"], "regression")
        before = self.state.read_bytes()
        del fields["tx_dbm"]
        self.assertIn("lost EDA field", self.invoke("lceda", board, 2))
        self.assertEqual(self.state.read_bytes(), before)

    def test_ki_revision(self):
        data = kicad()
        self.invoke("kicad", data, 0, "--seed", str(ROOT / "example/design-v1.json"),
                    "--input", "analog.AFE1.enbw_hz=@rc:R1:C1",
                    "--input", "mechanical.USB_y.offset_mm=@offset:J1:y:10",
                    "--input", "mechanical.battery_z.stack_mm=@stack:5.4")
        data["get_board_stackup"]["total_thickness_mm"] = 1.6
        data["list_footprints"]["footprints"][2]["position"]["y_mm"] = 10.5
        data["get_bom"]["rows"][1]["value"] = "1nF"
        data["list_footprints"]["footprints"][1]["value"] = "1nF"
        report = self.invoke("kicad", data, 1)
        self.assertEqual(set(report["failed"]), {"mechanical.battery_z.clearance",
                         "mechanical.USB_y.opening", "analog.AFE1.noise", "analog.AFE1.snr"})
        self.assertAlmostEqual(report["movement"]["J1"]["dy_mm"], 0.4)
        self.assertAlmostEqual(report["changes"]["analog.AFE1.enbw_hz"]["after"], 25000)
        before = self.state.read_bytes()
        data["get_bom"]["rows"][1]["dnp"] = True
        self.assertIn("unresolved", self.invoke("kicad", data, 2))
        self.assertEqual(self.state.read_bytes(), before)

    def test_capture_guards(self):
        data = kicad()
        data["get_bom"]["board"] = "other"
        self.assertIn("changed", self.invoke("kicad", data, 2))
        board = lceda()
        bare = self.invoke("lceda", board, 1)
        self.assertEqual(bare["status"], "incomplete")
        self.assertEqual(bare["candidates"]["R1"], {"ohm": 10000})
        before = self.state.read_bytes()
        board["document"] = "other"
        self.assertIn("changed", self.invoke("lceda", board, 2))
        self.assertIn("failed", self.invoke("lceda", {"ok": False}, 2))
        self.assertEqual(self.state.read_bytes(), before)

    def test_unambiguous_values(self):
        self.assertAlmostEqual(passive("R3", "4K7"), 4700)
        self.assertAlmostEqual(passive("C2", "2n2"), 2.2e-9)
        self.assertIsNone(passive("C3", "104"))
        self.assertIsNone(passive("R1", "10k ±5%"))

    def test_read_only_dispatch(self):
        calls = []

        async def call(name, args):
            calls.append(name)
            if name == "LCEDA-Pro.help":
                return {}
            if name == "LCEDA-Pro.call":
                if args["path"] == "session.list":
                    return {"ok": True, "data": [{"sessionId": "one", "status": "alive"}]}
                self.assertEqual(args["path"], "invoke")
                self.assertEqual(args["input"]["session"], "one")
                return {"ok": True, "data": lceda()}
            if name == "get_bom":
                self.assertEqual(args, dict(grouped=False, include_excluded=True, include_dnp=True))
            return kicad()[name]

        for source in ("lceda", "kicad"):
            self.assertEqual(len(asyncio.run(capture(call, source))["parts"]), 4)
        self.assertEqual(calls.count("get_board_info"), 2)


if __name__ == "__main__":
    unittest.main()
