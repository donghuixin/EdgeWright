"""Run the public CLIs on synthetic fixtures, including expected failures."""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(expected, script, *args, payload=None):
    result = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", script, *args], cwd=ROOT,
        input=json.dumps(payload) if payload is not None else None,
        capture_output=True, encoding="utf-8", timeout=30,
    )
    require(result.returncode == expected,
            f"{script}: expected exit {expected}, got {result.returncode}: "
            f"{(result.stderr or result.stdout).strip()[:300]}")
    return result


def metric(report, name, expected):
    value = report["checks"][name]["value"]
    require(math.isclose(value, expected, abs_tol=0.0005),
            f"{name}: expected {expected}, got {value}")
    return value


def budget():
    script = "scripts/design_review.py"
    base = "example/design-v1.json"
    first = run(0, script, base, "--json")
    second = run(1, script, "example/design-v2.json", "--baseline", base, "--json")
    old, new = json.loads(first.stdout), json.loads(second.stdout)
    require(old["status"] == "pass" and len(old["checks"]) == 8 and not old["failed"],
            "v1 must pass all eight checks")
    failures = {"power.life", "power.peak_input", "analog.AFE1.noise", "analog.AFE1.snr",
                "mechanical.USB_y.opening", "mechanical.FPC.bend"}
    require(new["status"] == "fail" and new["baseline"] == old["revision"]
            and len(new["changes"]) == 5 and set(new["failed"]) == failures
            and all(new["checks"][key]["change"] == "regression" for key in failures),
            "v2 must flag the six expected regressions against v1")
    print(f"v1  exit {first.returncode}   {len(old['checks'])} checks passed")
    print(f"v2  exit {second.returncode}   {len(new['changes'])} inputs changed, "
          f"{len(new['failed'])} regressions")
    for name, before, after, digits in [
        ("link.margin", 13.262, 17.262, 2),
        ("power.life", 163.221, 113.723, 1),
        ("mechanical.USB_y.opening", 0.35, -0.05, 2),
    ]:
        v1, v2 = metric(old, name, before), metric(new, name, after)
        print(f"{name:25} {v1:6.{digits}f} -> {v2:6.{digits}f} {new['checks'][name]['unit']}")


def mating():
    script = "skills/schematic-capture/scripts/check_mating.py"
    path = ROOT / "example/mating.json"
    bad = run(1, script, path)
    require(sorted(bad.stdout.splitlines()) == [
        "flex.2: expected SDA, got SCL", "flex.3: expected SCL, got SDA",
    ], "wrong connector diagnostics")
    print(f"Original  exit {bad.returncode}")
    print(bad.stdout.strip())
    data = json.loads(path.read_text(encoding="utf-8"))
    pins = data["flex"]
    pins["2"], pins["3"] = pins["3"], pins["2"]
    with tempfile.TemporaryDirectory() as folder:
        fixed = Path(folder) / "fixed.json"
        fixed.write_text(json.dumps(data), encoding="utf-8")
        good = run(0, script, fixed)
    require(good.stdout.strip() == "Matched 4 contact pairs.", "repair did not match four pairs")
    print(f"Swap flex.2 / flex.3 in temp copy  exit {good.returncode}")
    print(good.stdout.strip())


def lceda():
    board = json.loads((ROOT / "example/lceda-radio.json").read_text(encoding="utf-8"))
    fields = board["parts"][0]["fields"]
    with tempfile.TemporaryDirectory() as folder:
        state = Path(folder) / "state.json"
        command = ("scripts/eda_sync.py", "lceda", "--stdin", "--json", "--state", state)
        initial = run(0, *command, "--input", "link.distance_m=30",
                      "--input", "link.tx_gain_dbi=-2", "--input", "link.rx_gain_dbi=0",
                      "--input", "link.extra_loss_db=10", "--input", "link.min_margin_db=10",
                      payload=board)
        base = json.loads(initial.stdout)
        require(base["bindings"]["radio.tx_dbm"] == {"ref": "U1", "field": "tx_dbm"},
                "U1 transmit power was not bound")
        margin = metric(base, "link.margin", 13.262)
        print(f"LCEDA offline  U1.tx_dbm = {fields['tx_dbm']}   "
              f"{margin:.2f} dB   exit {initial.returncode}")

        fields["tx_dbm"] = "-8"
        lower = run(1, *command, payload=board)
        report = json.loads(lower.stdout)
        require(report["failed"] == ["link.margin"]
                and report["checks"]["link.margin"]["change"] == "regression"
                and report["baseline"] == base["revision"], "missing link margin regression")
        margin = metric(report, "link.margin", 5.262)
        print(f"Lower power    U1.tx_dbm = {fields['tx_dbm']}   "
              f"{margin:.2f} dB   exit {lower.returncode}")

        before = state.read_bytes()
        del fields["tx_dbm"]
        missing = run(2, *command, payload=board)
        diagnostic = "U1: lost EDA field for radio.tx_dbm"
        require(diagnostic in missing.stderr and "Traceback" not in missing.stderr,
                "expected a missing field diagnostic for U1")
        require(state.read_bytes() == before, "invalid snapshot overwrote saved state")
        print(f"Missing field  exit {missing.returncode}   {diagnostic}")
        print("State file unchanged (byte comparison)")

        fields["tx_dbm"] = "0"
        retry = run(0, *command, payload=board)
        recovered = json.loads(retry.stdout)
        require(recovered["baseline"] == recovered["revision"] == base["revision"]
                and recovered["status"] == "pass", "failed to restore baseline")
        margin = metric(recovered, "link.margin", 13.262)
        print(f"Restore field  U1.tx_dbm = {fields['tx_dbm']}   "
              f"{margin:.2f} dB   exit {retry.returncode}")


def main():
    cases = {"budget": budget, "mating": mating, "lceda": lceda}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", choices=[*cases, "all"], default="all")
    selected = parser.parse_args().case
    for name in cases if selected == "all" else [selected]:
        try:
            cases[name]()
        except (OSError, ValueError, LookupError, TypeError, subprocess.SubprocessError) as exc:
            print(f"{name} FAIL: {exc}", file=sys.stderr)
            return 1
        print(f"{name} PASS")
    if selected == "all":
        print(f"All {len(cases)} examples passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
