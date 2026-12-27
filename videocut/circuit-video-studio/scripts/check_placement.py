"""Compare all component positions, sides and rotations on a saved EasyEDA Pro PCB."""

import argparse
import json
import math
from pathlib import Path
from full_project import placement, digest


def check(board, path, origin, tolerance=0.001):
    if not all(math.isfinite(x) for x in [*origin, tolerance]) or tolerance < 0:
        raise ValueError("Invalid origin or tolerance")
    refs = placement(board)["refs"]
    active = False
    count = 0
    items, names = {}, {}
    for line in path.read_text("utf-8-sig").splitlines():
        if "||" not in line:
            continue
        k, v = map(json.loads, line.rstrip("|").split("||", 1))
        if k["type"] == "DOCHEAD":
            active = v.get("docType") == "PCB"
            count += int(active)
        elif active and k["type"] == "COMPONENT":
            items[k["id"]] = v
        elif active and k["type"] == "ATTR" and v.get("key") == "Designator":
            names[v["parentId"]] = v["value"]
    if count != 1 or any(not names.get(i) for i in items):
        raise ValueError("Select one PCB with designators on every component")
    by_ref = {names[i]: v for i, v in items.items()}
    if len(items) != len(by_ref):
        raise ValueError("Duplicate PCB reference")
    delta = []
    for ref in sorted(refs.keys() & by_ref.keys()):
        a = board["parts"][refs[ref]]
        b = by_ref[ref]
        # epcb2 internal coordinates are mils, Y up. Board export uses mm, Y down.
        x = b["x"] * 0.0254 - origin[0]
        y = origin[1] - b["y"] * 0.0254
        error = math.hypot(x - a["x"], y - a["y"])
        angle = abs((a["rot"] - b["angle"] + 180) % 360 - 180)
        same_side = {1: "F.Cu", 2: "B.Cu"}.get(b["layerId"]) == a["side"]
        if not all(math.isfinite(n) for n in (angle, error)):
            raise ValueError(f"Invalid component coordinates: {ref}")
        delta.append(
            dict(
                ref=ref,
                xy_error_mm=error,
                angle_error_deg=angle,
                same_side=same_side,
                match=error <= tolerance and angle <= 0.001 and same_side,
            )
        )
    return dict(
        source=digest(path),
        board=board["sha256"],
        origin_mm=origin,
        tolerance_mm=tolerance,
        missing=sorted(refs.keys() - by_ref.keys()),
        extra=sorted(by_ref.keys() - refs.keys()),
        matched=sum(d["match"] for d in delta),
        expected=len(refs),
        details=delta,
        note="Placement only. No connectivity, package or DRC verdict.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("pcb", type=Path)
    parser.add_argument("--origin-mm", type=float, nargs=2, required=True)
    args = parser.parse_args()
    board = json.loads((args.project / "01_material/board.json").read_text("utf-8-sig"))
    result = check(board, args.pcb, args.origin_mm)
    out = args.project / "05_check"
    out.mkdir(exist_ok=True)
    (out / "placement-check.json").write_text(json.dumps(result, indent=2), "utf8")
    print(result["matched"], "/", result["expected"], "matches")
    if result["missing"] or result["extra"] or result["matched"] != result["expected"]:
        raise SystemExit("Review placement-check.json")
