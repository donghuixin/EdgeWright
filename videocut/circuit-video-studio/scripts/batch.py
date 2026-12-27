"""Build or review multiple explicit episode IDs sequentially, without stopping on the first error."""

from pathlib import Path
import sys, re, argparse, subprocess, json, time, os

sys.dont_write_bytecode = True
from studio import workspace


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ids", nargs="+")
    p.add_argument("--root")
    p.add_argument("--action", choices=["build", "preview", "check"], default="build")
    p.add_argument(
        "--formats", nargs="+", choices=["wide", "vertical"], default=["wide", "vertical"]
    )
    a = p.parse_args()
    root = workspace(a.root)
    report = root / "04_projects" / ("queue-" + time.strftime("%Y%m%d-%H%M%S") + ".json")
    results = []
    for name in dict.fromkeys(a.ids):
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
            p.error("Invalid episode id")
    for name in dict.fromkeys(a.ids):
        for fmt in dict.fromkeys(a.formats):
            print(name, fmt, a.action, flush=True)
            exists = (root / "04_projects" / name / "01_material/episode.json").is_file()
            if exists:
                cmd = [
                    sys.executable,
                    str(Path(__file__).with_name("studio.py")),
                    a.action,
                    name,
                    "--root",
                    str(root),
                    "--format",
                    fmt,
                ]
                status = subprocess.run(cmd, env=dict(os.environ, PYTHONUTF8="1")).returncode
            else:
                print("Missing episode:", name)
                status = 2
            results.append(dict(project=name, format=fmt, action=a.action, exit_code=status))
            report.write_text(json.dumps(results, indent=2), "utf8")
    print(report)
    if any(x["exit_code"] for x in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
