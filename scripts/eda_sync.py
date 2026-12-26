# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=1.28,<2"]
# ///
"""Read an open PCB, refresh its budget inputs and compare with a pinned baseline."""

import argparse
import asyncio
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile

from design_review import DOMAINS, changes, parse, review
from eda_inputs import literal, ready_inputs
from eda_mcp import normalize, run_mcp


def fingerprint(value):
    data = json.dumps(value, allow_nan=False, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(data.encode()).hexdigest()[:16]


def atomic_save(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as out:
        tmp = Path(out.name)
        try:
            json.dump(state, out, ensure_ascii=False, indent=2, allow_nan=False)
            out.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def movements(reference, snapshot):
    if not reference or snapshot["info"]["type"] != "pcb":
        return {}
    old, new = reference["parts"], snapshot["parts"]
    moved = {}
    for ref in sorted(old.keys() & new.keys()):
        dx = new[ref]["x_mm"] - old[ref]["x_mm"]
        dy = new[ref]["y_mm"] - old[ref]["y_mm"]
        if dx or dy:
            moved[ref] = dict(dx_mm=dx, dy_mm=dy, distance_mm=math.hypot(dx, dy))
    return moved


def sync(snapshot, state, seed, rules):
    previous = state.get("snapshot")
    if previous and (snapshot["source"], snapshot["board"]) != (previous["source"], previous["board"]):
        raise ValueError("active project/document changed: select the original or use a new --state")
    revision = snapshot["source"] + "-" + fingerprint([snapshot, seed, rules])
    design, pending, origins, candidates = ready_inputs(snapshot, seed, rules, revision)
    for path, old in state.get("report", {}).get("bindings", {}).items():
        if isinstance(old, dict) and "ref" in old and path not in origins:
            raise ValueError(f"{old['ref']}: lost EDA field for {path}. Rebind before review.")
    baseline = state.get("baseline")
    if set(design).intersection(DOMAINS):
        report = review(design, baseline)
    else:
        report = dict(revision=revision, status="incomplete", unassessed=list(DOMAINS),
                      failed=[], warnings=[], checks={})
        if baseline:
            report["removed"] = sorted(review(baseline)["checks"])
    report.update(board=snapshot["board"], component_count=len(snapshot["parts"]),
                  pending=pending, bindings=origins, candidates=candidates)
    reference = state.get("baseline_snapshot") or previous
    report["eda_changes"] = changes(reference, snapshot) if reference else {}
    report["movement"] = movements(reference, snapshot)
    if report["eda_changes"]:
        report["warnings"].append("工程数据已变，核对器件工作点、连接、布局和外壳条件。")
    if (pending or report["warnings"]) and report["status"] == "pass":
        report["status"] = "review"
    updated = dict(state, snapshot=snapshot, seed=seed, rules=rules, current=design, report=report)
    if baseline is None and report["status"] == "pass":
        updated.update(baseline=design, baseline_snapshot=snapshot)
    return updated


def summary(report):
    lines = [f"{report['revision']} [{report['status']}] {report['component_count']} 个器件，"
             f"{len(report['candidates'])} 个阻容候选"]
    if report["unassessed"]:
        lines.append("待补工况或参数  " + ", ".join(report["unassessed"]))
    for name, reason in report["pending"].items():
        lines.append(f"待核  {name}  {reason}")
    for name in report["eda_changes"]:
        lines.append(f"工程变更  {name}")
    for ref, move in report["movement"].items():
        lines.append(f"{ref}  Δx {move['dx_mm']:+.4g} mm  Δy {move['dy_mm']:+.4g} mm")
    for key, test in report["checks"].items():
        label = test.get("change", "pass" if test["passed"] else "fail")
        lines.append(f"{key}  {test['value']:.6g} {test['unit']}  余量 {test['margin']:+.6g} [{label}]")
    lines.extend("删除项  " + name for name in report.get("removed", []))
    lines.extend(report["warnings"])
    lines.extend(report.get("retest", []))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=["lceda", "kicad"])
    parser.add_argument("--state", type=Path, help="project-local sync cache")
    parser.add_argument("--server", help="path to the stdio server executable")
    parser.add_argument("--session", help="LCEDA session ID when several editors are open")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--stdin", action="store_true", help="read host MCP results instead of stdio")
    mode.add_argument("--cached", action="store_true", help="apply new inputs to the last local snapshot")
    parser.add_argument("--watch", type=float, metavar="SECONDS", help="poll a live MCP connection")
    parser.add_argument("--seed", type=Path, help="import an existing design file once")
    parser.add_argument("--input", action="append", default=[], metavar="FIELD=VALUE")
    parser.add_argument("--unset", action="append", default=[], metavar="FIELD")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.watch is not None and (args.stdin or args.cached or not 1 <= args.watch <= 3600):
        parser.error("--watch requires a live server and an interval of 1 to 3600 seconds")
    path = args.state or Path(".edgewright") / (args.source + ".json")
    state = parse(path.read_bytes()) if path.exists() else {}
    if path.exists() and (not isinstance(state, dict) or "snapshot" not in state or "report" not in state):
        parser.error("state path already contains unrelated data")
    seed = state.get("seed", {})
    if args.seed:
        if args.seed.resolve() == path.resolve():
            parser.error("seed and state must be separate files")
        seed = parse(args.seed.read_bytes())
        review(seed)
    rules = state.get("rules", {}).copy()
    for name in args.unset:
        rules.pop(name, None)
    for arg in args.input:
        name, sep, value = arg.partition("=")
        if not sep or not value:
            parser.error("expected FIELD=VALUE")
        rules[name] = literal(value)

    def consume(snapshot):
        nonlocal state
        updated = sync(snapshot, state, seed, rules)
        atomic_save(path, updated)
        state = updated
        report = state["report"]
        print(json.dumps(report, ensure_ascii=False) if args.json else summary(report), flush=True)
        return int(report["status"] != "pass")

    if args.cached:
        if not state or state["snapshot"]["source"] != args.source:
            parser.error("no matching cached snapshot")
        print("使用上次缓存的快照，未读取编辑器", file=sys.stderr)
        return consume(state["snapshot"])
    if args.stdin:
        return consume(normalize(args.source, parse(sys.stdin.buffer.read())))
    return asyncio.run(run_mcp(args, consume))


def error_message(error):
    if hasattr(error, "exceptions"):
        return " / ".join(error_message(e) for e in error.exceptions)
    return f"{type(error).__name__}: {error}"


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as error:
        print(error_message(error), file=sys.stderr)
        sys.exit(2)
