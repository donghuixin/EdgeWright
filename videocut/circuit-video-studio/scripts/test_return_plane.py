"""Small synthetic plane: analytical sanity checks, linear scaling and isolated ports."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class SheetTest(unittest.TestCase):
    def test_plane(self):
        with tempfile.TemporaryDirectory() as tmp:
            mat = Path(tmp) / "01_material"
            mat.mkdir()
            board = dict(
                schema="pcb-motion/1",
                sha256="synthetic",
                bounds=[0, 0, 8, 4],
                layers=["ground"],
                vias=[[1, 2, 1, 0.2, "G", 0, 0, "a"], [7, 2, 1, 0.2, "G", 0, 0, "b"]],
                fills=[[0, "G", [0, 0, 8, 0, 8, 4, 0, 4], []]],
            )
            cfg = dict(
                geometry_checked=True,
                layer="ground",
                net="G",
                ports=["a", "b"],
                current_mA=50,
                copper_um=35,
                rho_ohm_m=1.72e-8,
                grid_mm=[0.2, 0.1],
                lines=16,
                holes_mm=[],
            )
            script = Path(__file__).with_name("return_plane.py")

            def run():
                (mat / "board.json").write_text(json.dumps(board))
                (mat / "solver.json").write_text(json.dumps(cfg))
                return subprocess.run(
                    [sys.executable, str(script), tmp], capture_output=True, text=True
                )

            def drop():
                proc = run()
                self.assertEqual(proc.returncode, 0, proc.stderr)
                report = json.loads((mat / "solver/report.json").read_text())
                self.assertAlmostEqual(
                    report["analytical_rectangle_mOhm"], report["numerical_rectangle_mOhm"]
                )
                self.assertEqual(report["lines"], 16)
                return report["grid_tests"][-1]["drop_mV"]

            initial = drop()
            self.assertGreater(initial, 0)
            cfg["current_mA"] = 100
            self.assertAlmostEqual(drop(), 2 * initial)
            board["fills"][0][3] = [[3, 0, 5, 0, 5, 4, 3, 4]]
            proc = run()
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("Terminals disconnected", proc.stderr)
