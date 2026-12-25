"""Exercise the public CLI with independent reference cases and revision failures."""

import copy
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
COMMAND = [sys.executable, "-B", str(ROOT / "scripts/design_review.py")]
V1 = json.loads((ROOT / "example/design-v1.json").read_text(encoding="utf-8"))
V2 = json.loads((ROOT / "example/design-v2.json").read_text(encoding="utf-8"))


class ReviewTest(unittest.TestCase):
    def run_cli(self, design, expected=0, baseline=None):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "design.json"
            path.write_text(design if isinstance(design, str) else json.dumps(design))
            command = COMMAND + [str(path), "--json"]
            if baseline is not None:
                old = path.with_name("old.json")
                old.write_text(json.dumps(baseline))
                command.extend(["--baseline", str(old)])
            result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        if expected == 2:
            self.assertNotIn("Traceback", result.stderr)
            return result.stderr
        return json.loads(result.stdout)

    def test_radio_tradeoff(self):
        new = copy.deepcopy(V1)
        new.update(revision="radio-only", radio=V2["radio"])
        report = self.run_cli(new, 1, V1)
        self.assertEqual(set(report["failed"]), {"power.life", "power.peak_input"})
        self.assertAlmostEqual(report["metrics"]["power.average_ma"], 1.0552)
        self.assertAlmostEqual(report["metrics"]["power.average_mw"], 1.0552 * 3.7)
        self.assertAlmostEqual(report["checks"]["power.life"]["value"], 120 / 1.0552)
        self.assertAlmostEqual(report["checks"]["power.peak_input"]["value"], 2.992)
        self.assertAlmostEqual(report["checks"]["link.margin"]["delta"], 4)
        self.assertAlmostEqual(report["metrics"]["power.required_eol_v"], 3.108)
        self.assertAlmostEqual(report["metrics"]["power.required_usable_mah"], 126.624)
        self.assertAlmostEqual(report["metrics"]["link.required_tx_dbm"], -3.262, places=3)
        self.assertAlmostEqual(report["metrics"]["link.fspl_db"], 69.738, places=3)
        self.assertEqual(report["checks"]["analog.AFE1.noise"]["delta"], 0)

    def test_partial_link_and_double_distance(self):
        one = dict(revision="a", radio={"tx_dbm": 0}, link=V1["link"])
        two = dict(one, revision="b", link=dict(one["link"], distance_m=60))
        report = self.run_cli(two, 1, one)
        self.assertAlmostEqual(report["checks"]["link.margin"]["delta"], -6.02059991)
        self.assertEqual(report["unassessed"], ["power", "analog", "mechanical"])

    def test_input_referred_noise(self):
        channel = dict(V1["analog"]["AFE1"], source_ohm=0, enbw_hz=10000,
                       voltage_nv_sqrt_hz=3, gain=10, adc_noise_uv_rms=4)
        del channel["adc_bits"], channel["adc_span_v"]
        report = self.run_cli({"revision": "a", "analog": {"X": channel}})
        self.assertAlmostEqual(report["checks"]["analog.X.noise"]["value"], 0.5)
        self.assertAlmostEqual(report["checks"]["analog.X.snr"]["value"], 46.02059991)

    def test_noise_terms_and_mechanics(self):
        report = self.run_cli(V2, 1, V1)
        self.assertEqual(len(report["failed"]), 6)
        metrics = report["metrics"]
        self.assertAlmostEqual(metrics["analog.AFE1.thermal_uv"], 0.811557, places=6)
        self.assertAlmostEqual(metrics["analog.AFE1.adc_uv"], 0.344128, places=6)
        self.assertAlmostEqual(metrics["analog.AFE1.current_uv"], 0.316228, places=6)
        checks = report["checks"]
        self.assertAlmostEqual(checks["mechanical.FPC.bend"]["value"], 6 / math.pi - 0.1)
        self.assertAlmostEqual(checks["mechanical.USB_y.opening"]["value"], -0.05)
        self.assertAlmostEqual(checks["mechanical.battery_z.clearance"]["value"], 0.4)
        self.assertEqual(checks["analog.AFE1.snr"]["change"], "regression")

    def test_relaxation_and_missing_checks(self):
        new = copy.deepcopy(V1)
        new["revision"] = "relaxed"
        del new["analog"]
        new["power"]["min_life_h"] = 60
        result = self.run_cli(new, 1, V1)
        self.assertEqual(result["status"], "review")
        self.assertEqual(result["removed"], ["analog.AFE1.noise", "analog.AFE1.snr"])
        self.assertTrue(result["warnings"])

    def test_limit_equality_and_recovery(self):
        before = {"revision": "a", "mechanical": {"x": V2["mechanical"]["USB_y"]}}
        after = copy.deepcopy(before)
        after["revision"] = "b"
        after["mechanical"]["x"]["offset_mm"] = -0.25
        result = self.run_cli(after, 0, before)
        check = result["checks"]["mechanical.x.opening"]
        self.assertEqual(check["margin"], 0)
        self.assertEqual(check["change"], "recovered")
        relaxed = copy.deepcopy(before)
        relaxed["revision"] = "c"
        relaxed["mechanical"]["x"].update(offset_mm=0.4, min_gap_mm=0.01)
        result = self.run_cli(relaxed, 1, before)
        self.assertEqual(result["checks"]["mechanical.x.opening"]["change"], "relaxed_pass")

    def test_changed_tx_without_current_and_missing_state(self):
        new = copy.deepcopy(V1)
        new["revision"] = "incomplete"
        new["radio"]["tx_dbm"] = 4
        del new["power"]["states"]["sample"]
        result = self.run_cli(new, 1, V1)
        self.assertEqual(result["status"], "review")
        self.assertEqual(len(result["warnings"]), 2)

    def test_bad_inputs(self):
        for bad in [
            '{"revision":"v1","revision":"v2"}',
            dict(V1, power=dict(V1["power"], min_life_h=True)),
            dict(V1, radio={"tx_dbm": 0}),
            dict(V1, link=dict(V1["link"], distance_m=0)),
            dict(V1, link=dict(V1["link"], frequency_mhz=float("nan"))),
            dict(V1, analog={"a": dict(V1["analog"]["AFE1"], adc_noise_uv_rms=1)}),
            dict(V1, analog={"a": dict(V1["analog"]["AFE1"], enbw_hz=-2)}),
            dict(V1, mechanical={"a": dict(V1["mechanical"]["FPC"], angle_deg=0)}),
            dict(V1, power=dict(V1["power"], states={})),
        ]:
            with self.subTest(bad=bad):
                self.run_cli(bad, 2)


if __name__ == "__main__":
    unittest.main()
