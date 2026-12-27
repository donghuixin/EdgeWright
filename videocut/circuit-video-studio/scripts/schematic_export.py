"""Read a standalone EasyEDA Pro esch2 page, never modify it. Animation geometry only."""

import argparse
import hashlib
import json
import math
from pathlib import Path


def export(page, rect, origin, nets):
    library, attrs, components = {}, {}, []
    symbol = None
    active = False
    pages = 0
    lines, names = [], {}
    for row in page.read_text("utf-8-sig").splitlines():
        if "||" not in row:
            continue
        key, v = map(json.loads, row.rstrip("|").split("||", 1))
        typ = key["type"]
        if typ == "DOCHEAD":
            active = v.get("docType") == "SCH_PAGE"
            pages += int(active)
            symbol = v.get("uuid")
        if not active and symbol and typ in ("POLY", "RECT", "PIN") and v.get("partId"):
            library.setdefault((symbol, v["partId"]), []).append((typ, v))
        if active and typ == "COMPONENT":
            components.append((key["id"], v))
        if active and typ == "ATTR":
            attrs.setdefault(v["parentId"], {})[v["key"]] = v.get("value")
        if not active:
            continue
        if typ == "ATTR" and v.get("key") == "NET":
            names[v["parentId"]] = v["value"]
        if typ == "LINE" and v.get("lineGroup"):
            lines.append((v["lineGroup"], (v["startX"], v["startY"]), (v["endX"], v["endY"])))
    x, y, X, Y = rect
    if pages != 1 or x >= X or y >= Y:
        raise ValueError("Select one SCH_PAGE and a positive rectangle")
    edges = [
        (names[i], a, b)
        for i, a, b in lines
        if names.get(i)
        and a != b
        and (not nets or names[i] in nets)
        and all(x <= u <= X and y <= v <= Y for u, v in (a, b))
    ]
    if not edges or set(nets) - {n for n, a, b in edges}:
        raise ValueError("No complete segments for one or more selected nets")
    # Continue from a drawn endpoint on the same net before lifting the pen.
    cursor = origin or (x, Y)
    visited, paths = set(), []
    while edges:
        _, _, i, a, b = min(
            ((n, a) not in visited, math.dist(cursor, a), i, a, b)
            for i, (n, u, v) in enumerate(edges)
            for a, b in ((u, v), (v, u))
        )
        net = edges.pop(i)[0]
        visited.update(((net, a), (net, b)))
        cursor = b
        paths.append([net, [a[0], -a[1]], [b[0], -b[1]]])
    # Reuse symbol geometry only for supported transforms. No guessed footprints.
    symbols, skipped = [], []
    for cid, comp in components:
        props = attrs.get(cid, {})
        ref = props.get("Designator")
        cx, cy = comp["x"], comp["y"]
        if not ref or not (x <= cx <= X and y <= cy <= Y):
            continue
        if comp.get("isMirror") or comp["rotation"] % 90:
            skipped.append(ref)
            continue
        angle = math.radians(comp["rotation"])
        co, si = round(math.cos(angle)), round(math.sin(angle))

        def xy(u, v, cx=cx, cy=cy, co=co, si=si):
            return [cx + co * u - si * v, -(cy + si * u + co * v)]

        shapes = []
        for typ, v in library.get((props.get("Symbol"), comp["partId"]), []):
            if typ == "PIN":
                r = math.radians(v["rotation"])
                shape = [
                    xy(v["x"], v["y"]),
                    xy(v["x"] + v["length"] * math.cos(r), v["y"] + v["length"] * math.sin(r)),
                ]
            elif typ == "RECT":
                u, w, t, h = (v[key] for key in ("dotX1", "dotY1", "dotX2", "dotY2"))
                shape = [xy(u, w), xy(t, w), xy(t, h), xy(u, h), xy(u, w)]
            else:
                shape = [xy(pt["x"], pt["y"]) for pt in v["points"]]
                if shape and v.get("closed"):
                    shape.append(shape[0])
            if len(shape) > 1 and all(x <= u <= X and -Y <= v <= -y for u, v in shape):
                shapes.append(shape)
        if shapes:
            symbols.append([ref, shapes])
        else:
            skipped.append(ref)
    return dict(
        symbols=symbols,
        skipped=skipped,
        schema="sheet-lines/1",
        source=hashlib.sha256(page.read_bytes()).hexdigest(),
        bounds=[x, -Y, X, -y],
        paths=paths,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("page", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--rect", required=True, type=float, nargs=4)
    p.add_argument("--origin", type=float, nargs=2)
    p.add_argument("--net", action="append", default=[])
    args = p.parse_args()
    data = export(args.page, args.rect, args.origin, args.net)
    if args.output.suffix.lower() != ".json":
        p.error("Output must be a .json file")
    args.output.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    print(
        len(data["paths"]), "segments,", len(data["symbols"]), "symbols, skipped", data["skipped"]
    )
