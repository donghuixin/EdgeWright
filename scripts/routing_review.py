"""Read-only corridor and net-group review. Geometry evidence, never a DRC verdict."""

import argparse
import collections
import json
import math
from decimal import Decimal
from pathlib import Path


def capacity(width, edge, trace, gap):
    """Uniform parallel lines, edge measured to the nearest copper edge."""
    width, edge, trace, gap = (Decimal(str(x)) for x in (width, edge, trace, gap))
    if not all(x.is_finite() for x in (width, edge, trace, gap)):
        raise ValueError("Non-finite dimension")
    if trace <= 0 or min(width, edge, gap) < 0:
        raise ValueError("Invalid corridor dimensions")
    return max(0, int((width - 2 * edge + gap) // (trace + gap)))


def connectivity(src, dst):
    """Compare {(ref,pin):net} partitions. Expose extras and NC changes separately."""

    def groups(table):
        acc = collections.defaultdict(set)
        for k in src.keys() & dst.keys():
            if table[k]:
                acc[table[k]].add(k)
        return {frozenset(pins): net for net, pins in acc.items()}

    a, b = groups(src), groups(dst)
    return dict(
        missing=sorted(src.keys() - dst.keys()),
        extra=sorted(dst.keys() - src.keys()),
        renamed={a[k]: b[k] for k in a.keys() & b.keys() if a[k] != b[k]},
        changed_source=sorted(a[k] for k in a.keys() - b.keys()),
        changed_target=sorted(b[k] for k in b.keys() - a.keys()),
        nc_changed=sorted(k for k in src.keys() & dst.keys() if bool(src[k]) != bool(dst[k])),
    )


def summarize(board, groups):
    if board.get("schema") != "pcb-motion/1":
        raise ValueError("Expected pcb-motion/1")
    layers = board["layers"]

    def layer(i):
        if type(i) is not int or not 0 <= i < len(layers):
            raise ValueError(f"Unknown layer {i}")
        return str(i + 1)

    out = {}
    for g in groups:
        nets = set(g["nets"])
        if not nets or "" in nets or len(nets) != len(g["nets"]) or g["name"] in out:
            raise ValueError("Expected uniquely named groups with nonempty, unique nets")
        length = collections.Counter()
        objects = collections.Counter()
        spans = collections.Counter()
        fills = collections.Counter()
        seen = set()
        for i, net, width, pts, *_ in board["tracks"]:
            if net in nets:
                seen.add(net)
                objects[layer(i)] += 1
                length[layer(i)] += sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
        for x, y, dia, drill, net, i, j, *_ in board["vias"]:
            if net in nets:
                seen.add(net)
                spans[f"{layer(i)}-{layer(j)}"] += 1
        for i, net, *_ in board["fills"]:
            if net in nets:
                seen.add(net)
                fills[layer(i)] += 1
        out[g["name"]] = dict(
            nets=sorted(nets),
            no_copper_records=sorted(nets - seen),
            track_records=objects,
            xy_mm={k: round(v, 4) for k, v in length.items()},
            vias=spans,
            fill_records=fills,
        )
    return dict(
        board_sha256=board["sha256"],
        layers=layers,
        groups=out,
        warnings=board.get("warnings", []),
        drc="not evaluated",
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("board", type=Path)
    ap.add_argument("groups", type=Path)
    ap.add_argument("--corridor", type=str, nargs=4, metavar=("W", "EDGE", "TRACE", "GAP"))
    args = ap.parse_args()
    report = summarize(*(json.loads(f.read_text("utf-8-sig")) for f in (args.board, args.groups)))
    if args.corridor:
        report["uniform_capacity"] = capacity(*args.corridor)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
