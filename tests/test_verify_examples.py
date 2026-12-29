"""Exercise the offline runner from outside the checkout."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
RUNNER = Path("scripts/verify_examples.py")


class VerifyExamplesTest(unittest.TestCase):
    def test_default_runs_all_without_changing_fixtures(self):
        fixtures = [ROOT / "example" / name for name in
                    ("design-v1.json", "design-v2.json", "mating.json", "lceda-radio.json")]
        before = [file.read_bytes() for file in fixtures]
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, "-B", str(ROOT / RUNNER)], cwd=folder,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(Path(folder).iterdir()), [])
        self.assertEqual([file.read_bytes() for file in fixtures], before)
        self.assertEqual([line for line in result.stdout.splitlines() if line.endswith(" PASS")],
                         ["budget PASS", "mating PASS", "lceda PASS"])
        self.assertIn("All 3 examples passed.", result.stdout)

    def test_unexpected_connector_errors_fail_even_with_expected_exit_code(self):
        checker = Path("skills/schematic-capture/scripts/check_mating.py")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for path in (RUNNER, checker, Path("example/mating.json")):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / path, root / path)
            fixture = root / "example/mating.json"
            bad = fixture.read_text(encoding="utf-8").replace("GND", "OTHER", 1)
            fixture.write_text(bad, encoding="utf-8")
            result = subprocess.run([sys.executable, "-B", str(RUNNER), "mating"], cwd=root,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("mating FAIL: wrong connector diagnostics", result.stderr)
            self.assertNotIn("PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
