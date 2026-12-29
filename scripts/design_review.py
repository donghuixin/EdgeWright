#!/usr/bin/env python3
"""Review a design JSON once, against a baseline, or whenever it changes."""

import argparse
import json
import sys
import time
from pathlib import Path

if __package__:
    from .budgets import compute
else:
    from budgets import compute


DOMAINS = ("power", "link", "analog", "mechanical")
RETEST = {
    "radio": "按新发射档位核对电池侧电流、接收电平及发射期间的前端噪声。",
    "power": "按同一周期积分电池电流，捕获负载重合时的最低输入电压与复位信号。",
    "link": "按目标距离、姿态和 PHY 复测接收电平与丢包率。",
    "analog": "在目标带宽下复测输入等效噪声，对比无线静默与发射工况。",
    "mechanical": "复核装配、窗口和弯折，若天线或传感器周边改变，重测链路与原始信号。",
    "sources": "核实新版资料的测试条件，更新受影响的输入。",
}


def unique_fields(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate field: {key}")
        result[key] = value
    return result


def parse(raw):
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)


def changes(old, new, prefix=""):
    """Keep arrays together so reordered layers are visible in the review."""
    result = {}
    for key in sorted(old.keys() | new.keys()):
        path = prefix + key
        before, after = old.get(key), new.get(key)
        if isinstance(before, dict) and isinstance(after, dict):
            result.update(changes(before, after, path + "."))
        elif before != after:
            result[path] = {"before": before, "after": after}
    return result


def review(design, baseline=None):
    metrics, checks = compute(design)
    report = {
        "revision": design["revision"],
        "sources": design.get("sources", {}),
        "unassessed": [domain for domain in DOMAINS if domain not in design],
        "metrics": metrics,
        "checks": checks,
        "failed": [name for name, test in checks.items() if not test["passed"]],
        "warnings": [],
    }
    if baseline is not None:
        previous, old_checks = compute(baseline)
        diff = changes(baseline, design)
        diff.pop("revision", None)
        affected = {key.split(".")[0] for key in diff}
        report.update(
            baseline=baseline["revision"], changes=diff,
            retest=[message for domain, message in RETEST.items() if domain in affected],
            removed=sorted(old_checks.keys() - checks.keys()),
            metric_delta={name: value - previous[name] for name, value in metrics.items()
                          if name in previous and previous[name] != value},
        )
        for name, test in checks.items():
            old = old_checks.get(name)
            if old is None:
                test["change"] = "added"
                continue
            test["previous"] = old
            test["delta"] = test["value"] - old["value"]
            test["margin_delta"] = test["margin"] - old["margin"]
            relaxed = (test["limit"] < old["limit"] if test["direction"] == "min"
                       else test["limit"] > old["limit"])
            if relaxed:
                report["warnings"].append(f"{name}: 放宽门限，需确认")
            if old["passed"] and not test["passed"]:
                test["change"] = "regression"
            elif not old["passed"] and test["passed"]:
                test["change"] = "relaxed_pass" if relaxed else "recovered"
            elif not test["passed"]:
                test["change"] = "still_failing"
            else:
                test["change"] = "still_passing"
        if diff and design["revision"] == baseline["revision"]:
            report["warnings"].append("设计输入已变，版本号相同")
        old_states = baseline.get("power", {}).get("states", {})
        states = design.get("power", {}).get("states", {})
        for name in sorted(old_states.keys() - states.keys()):
            report["warnings"].append(f"power.states.{name}: 工作状态已移除，核对周期覆盖")
        if "radio.tx_dbm" in diff and "radio.tx_ma" not in diff and any(
                state["tx"] for state in states.values()):
            report["warnings"].append("发射功率已改，需核对新档位对应的电流")
    report["status"] = "pass"
    if report["warnings"] or report.get("removed"):
        report["status"] = "review"
    if report["failed"]:
        report["status"] = "fail"
    return report


def render(report):
    title = report["revision"]
    if "baseline" in report:
        title = report["baseline"] + " → " + title
    lines = [f"{title}  [{report['status']}]"]
    if report["unassessed"]:
        lines.append("未评估  " + ", ".join(report["unassessed"]))
    for key, item in report.get("changes", {}).items():
        lines.append(f"输入  {key}  {item['before']} → {item['after']}")
    for key, test in report["checks"].items():
        symbol = ">=" if test["direction"] == "min" else "<="
        label = "pass" if test["passed"] else "fail"
        if "change" in test:
            label += " " + test["change"]
        line = (f"[{label}] {key}  {test['value']:.6g} {test['unit']}"
                f"  目标 {symbol} {test['limit']:.6g}  余量 {test['margin']:+.6g}")
        if "previous" in test:
            line += (f"  原值 {test['previous']['value']:.6g}"
                     f"  余量变化 {test['margin_delta']:+.6g}")
        lines.append(line)
    for key in report.get("removed", []):
        lines.append(f"[removed] {key}  检查已移除，需确认")
    for name, value in report["metrics"].items():
        delta = report.get("metric_delta", {}).get(name)
        suffix = "" if delta is None else f"  Δ {delta:+.6g}"
        lines.append(f"  {name} = {value:.6g}{suffix}")
    lines.extend("注意  " + item for item in report["warnings"])
    lines.extend("复测  " + item for item in report.get("retest", []))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", type=Path)
    parser.add_argument("--baseline", type=Path, help="previous accepted design JSON")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--watch", action="store_true", help="recheck on save until Ctrl+C")
    args = parser.parse_args()
    baseline = None
    if args.baseline:
        try:
            if args.design.resolve() == args.baseline.resolve():
                raise ValueError("use separate current and baseline files")
            baseline = parse(args.baseline.read_bytes())
            compute(baseline)
        except (OSError, ValueError, ArithmeticError) as exc:
            parser.error(f"{args.baseline}: {exc}")

    last = None
    last_error = None
    while True:
        try:
            raw = args.design.read_bytes()
            last_error = None
            if raw != last:
                last = raw
                design = parse(raw)
                report = review(design, baseline)
                if args.json:
                    print(json.dumps(report, ensure_ascii=False, allow_nan=False), flush=True)
                else:
                    print(render(report), flush=True)
                if not args.watch:
                    return int(report["status"] != "pass")
                if baseline is None:
                    baseline = design
        except (OSError, ValueError, ArithmeticError) as exc:
            message = f"{args.design}: {exc}"
            if not args.watch:
                parser.error(message)
            if isinstance(exc, OSError):
                last = None
            if message != last_error:
                print(message, file=sys.stderr, flush=True)
                last_error = message
        time.sleep(0.5)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
