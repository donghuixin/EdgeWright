"""Read-only PCB to visual geometry. KiCad 8/9 native text, or R20H-style geometry.json.
No routing, connectivity or DRC claim. Output uses mm, X right, Y down."""

import argparse, collections, hashlib, json, math, re
from pathlib import Path


def xy(s, key):
    m = re.search(r"\(" + key + r"\s+([-.0-9]+)\s+([-.0-9]+)(?:\s+([-.0-9]+))?", s)
    if not m:
        raise ValueError("Missing " + key + " in " + s[:80])
    return [float(m[1]), float(m[2]), float(m[3] or 0)]


def val(s, k, d=""):
    m = re.search(r"\(" + k + r'\s+(?:"([^"]*)"|([^() \t\n]+))', s)
    return (m[1] or m[2] or "") if m else d


def curve(a, b, m):
    z, u, v = map(lambda p: complex(*p), (a, m, b))
    w = (u - z) / (v - z)
    if abs(w.imag) < 1e-10:
        raise ValueError("Degenerate arc")
    center = z + (v - z) * (w - abs(w) ** 2) / (2j * w.imag)
    ang = lambda p: math.atan2((p - center).imag, (p - center).real)
    t = ang(z)
    s = (ang(v) - t) % math.tau
    if (ang(u) - t) % math.tau > s:
        s -= math.tau
    radius = abs(z - center)
    n = max(4, math.ceil(abs(s) * max(9, math.sqrt(radius / 0.016))))
    return (
        [a]
        + [
            [
                round(center.real + radius * math.cos(t + s * i / n), 6),
                round(center.imag + radius * math.sin(t + s * i / n), 6),
            ]
            for i in range(1, n)
        ]
        + [b]
    )


def ring(x, y, r):
    return [
        [x + r * math.cos(i * math.tau / 128), y + r * math.sin(i * math.tau / 128)]
        for i in range(129)
    ]


def load_kicad(s):
    # Match top-level native save blocks without building the full zone S-expression in RAM.
    if not s.lstrip().startswith("(kicad_pcb") or not re.search(r"\n\t\(layers\b", s):
        raise ValueError(
            "Use native tab-indented KiCad 8/9 Save As copy. No schematic or panel conversion."
        )
    layers = re.findall(r'\(\d+ "(\w+\.Cu)"', s[: s.index("\n\t(setup")])
    nets = dict(re.findall(r'^\t\(net (\d+) "([^"]*)"', s, re.M))
    fp = []
    vias = []
    tracks = []
    edges = []
    fills = []
    models = []
    issues = []

    def net(s):
        n = val(s, "net")
        return nets.get(n, n)

    for m in re.finditer(r"^\t\((footprint|segment|arc|via|zone|gr_\w+)\b.*?^\t\)", s, re.M | re.S):
        k, o = m[1], m[0]
        if k == "footprint":
            x, y, angle = xy(o, "at")
            theta = -math.radians(angle)
            co = math.cos(theta)
            si = math.sin(theta)
            ref = re.search(r'\(property "Reference" "([^"]*)"', o)
            ref = ref[1] if ref else "?" + str(len(fp))
            pads = []
            for pm in re.finditer(r'^\t\t\(pad "([^"]*)" \S+ (\w+).*?^\t\t\)', o, re.M | re.S):
                p = pm[0]
                dx, dy, rot = xy(p, "at")
                w, h, _ = xy(p, "size")
                pads.append(
                    [
                        round(x + co * dx - si * dy, 6),
                        round(y + si * dx + co * dy, 6),
                        w,
                        h,
                        rot,
                        pm[2],
                        net(p),
                        pm[1],
                    ]
                )
            if len(pads) != o.count("\n\t\t(pad "):
                raise ValueError("Unparsed pads on " + ref)
            models += [[ref, f] for f in re.findall(r'\(model "([^"]+)"', o)]
            fp.append(
                dict(
                    ref=ref, x=x, y=y, rot=angle, side=val(o, "layer"), pads=pads, id=val(o, "uuid")
                )
            )
        elif k == "via":
            span = re.search(r'\(layers "([^"]+)" "([^"]+)"', o)
            if not span:
                raise ValueError("Via layer span missing")
            vias.append(
                [
                    *xy(o, "at")[:2],
                    float(val(o, "size")),
                    float(val(o, "drill", 0)),
                    net(o),
                    layers.index(span[1]),
                    layers.index(span[2]),
                    val(o, "uuid"),
                ]
            )
        elif k == "zone":
            for f in re.findall(r"^\t\t\(filled_polygon\b.*?^\t\t\)", o, re.S | re.M):
                layer = val(f, "layer")
                if layer in layers:
                    pts = [
                        float(z)
                        for pt in re.findall(r"\(xy ([-.0-9]+) ([-.0-9]+)\)", f)
                        for z in pt
                    ]
                    if len(pts) >= 6:
                        fills.append([layers.index(layer), val(o[:600], "net_name"), pts])
        elif k.startswith("gr_") and val(o, "layer") != "Edge.Cuts":
            continue
        elif k == "gr_circle":
            x, y, _ = xy(o, "center")
            edges.append(ring(x, y, math.dist([x, y], xy(o, "end")[:2])))
        elif k == "gr_poly":
            pts = [[float(x), float(y)] for x, y in re.findall(r"\(xy ([-.0-9]+) ([-.0-9]+)\)", o)]
            if pts:
                edges.append(pts + pts[:1])
        elif k in ("gr_rect", "gr_line", "gr_arc", "segment", "arc"):
            a = xy(o, "start")[:2]
            b = xy(o, "end")[:2]
            mid = xy(o, "mid")[:2] if k.endswith("arc") else None
            pts = curve(a, b, mid) if mid else [a, b]
            if k == "gr_rect":
                edges.append([a, [b[0], a[1]], b, [a[0], b[1]], a])
            elif k.startswith("gr_"):
                edges.append(pts)
            else:
                tracks.append(
                    [
                        layers.index(val(o, "layer")),
                        net(o),
                        float(val(o, "width")),
                        pts,
                        mid,
                        val(o, "uuid"),
                    ]
                )
        else:
            raise ValueError("Unsupported Edge.Cuts " + k)
    counts = [len(tracks), len(vias), len(fp)]
    if counts != [
        len(re.findall(r"^\t\((?:segment|arc)\b", s, re.M)),
        s.count("\n\t(via"),
        s.count("\n\t(footprint "),
    ]:
        raise ValueError("Object count mismatch")
    if len(fills) != s.count("\n\t\t(filled_polygon"):
        issues.append("Some stored polygon fills were not decoded. Check layers against EDA.")
    if not fills:
        issues.append("No saved fills. No inferred planes.")
    return dict(
        layers=layers,
        parts=fp,
        vias=vias,
        tracks=tracks,
        edges=edges,
        fills=fills,
        models=models,
        thickness=float(val(s[:2000], "thickness", 0)),
        warnings=issues,
        rev=val(s[:1500], "rev"),
    )


def load_geometry(g):
    # R20H normalized export has positive Y up and four explicit EasyEDA layer IDs.
    lm = {1: 0, 15: 1, 16: 2, 2: 3}
    parts = []
    for ref, o in g["parts"].items():
        pads = [
            [p[1], -p[2], p[3], p[4], p[5], p[6].lower(), p[7], p[0].split(".", 1)[-1]]
            for p in g["pads"]
            if p[0].startswith(ref + ".") and p[3] > 0 and p[4] > 0
        ]
        parts.append(
            dict(
                ref=ref,
                x=o["x"],
                y=-o["y"],
                side="F.Cu" if o["side"] == 1 else "B.Cu",
                rot=o["a"],
                pads=pads,
                id=ref,
            )
        )
    return dict(
        layers=["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"],
        parts=parts,
        tracks=[
            [lm[l], n, w, [[x, -y], [u, -v]], None, str(i)]
            for i, (l, n, x, y, u, v, w) in enumerate(g["traces"])
        ],
        vias=[[x, -y, d, h, n, 0, 3, str(i)] for i, (x, y, d, h, n) in enumerate(g["vias"])],
        edges=[ring(0, 0, g["diameter"] / 2)],
        thickness=0,
        models=[],
        fills=[],
        rev="",
        warnings=[
            "R20H geometry adapter. No fill or via span data. Spans for display only. Polygon pads omitted."
        ],
    )


def organize(b, main):
    pts = sum(b["edges"], [])
    if not pts or not b["parts"] or not b["tracks"]:
        raise ValueError("Need outline, placed parts and copper tracks")
    b["bounds"] = [
        min(p[0] for p in pts),
        min(p[1] for p in pts),
        max(p[0] for p in pts),
        max(p[1] for p in pts),
    ]
    if min(b["bounds"][2] - b["bounds"][0], b["bounds"][3] - b["bounds"][1]) <= 0:
        raise ValueError("Invalid outline dimensions")
    parts = b["parts"]
    chips = [o for o in parts if re.match(r"^(U|IC)\d", o["ref"])]
    focus = (
        max(chips or parts, key=lambda p: len(p["pads"]))
        if not main
        else next((p for p in parts if p["ref"] == main), None)
    )
    if focus is None:
        raise ValueError("Unknown focus " + str(main))
    b["main"] = focus["ref"]

    def priority(i):
        p = parts[i]
        r = p["ref"]
        if p == focus or (p in chips and len(p["pads"]) >= 100):
            return 0
        if re.match(r"^(J|P|CN|USB|SW|X)\d", r):
            return 1
        if re.match(r"^(U|IC|L|FB|F|D|Q|BT)\d", r):
            return 2
        return 3

    b["place"] = [
        sorted(
            [i for i in range(len(parts)) if priority(i) == k],
            key=lambda i: (parts[i]["x"], parts[i]["y"]),
        )
        for k in range(4)
    ]
    # Orient individual segments from real pad seeds over same-net, same-layer edges.
    # Dijkstra assigns a branch start distance, not an electrical delay.
    import heapq

    adj = collections.defaultdict(list)
    seeds = set()
    position = collections.defaultdict(set)

    def key(n, l, p):
        return (n, l, round(p[0], 6), round(p[1], 6))

    links = []
    for i, (l, n, w, ps, m, uid) in enumerate(b["tracks"]):
        a, z = key(n, l, ps[0]), key(n, l, ps[-1])
        length = sum(math.dist(x, y) for x, y in zip(ps, ps[1:]))
        links.append((a, z, length))
        for x, y in [(a, z), (z, a)]:
            adj[x].append((y, length))
            position[(n, *x[2:])].add(l)
    for x, y, d, h, n, u, v, _ in b["vias"]:
        keys = [
            key(n, l, [x, y])
            for l in position[(n, round(x, 6), round(y, 6))]
            if min(u, v) <= l <= max(u, v)
        ]
        for a in keys:
            for z in keys:
                if a != z:
                    adj[a].append((z, 0.25))
    for p in focus["pads"]:
        n = p[6]
        if n and n != "NC" and focus["side"] in b["layers"]:
            a = key(n, b["layers"].index(focus["side"]), p)
            if a in adj:
                seeds.add(a)
            elif b["source"].endswith(".json"):
                # R20H CSV rounds pad centres. Never weld adjacent track nodes.
                near = [k for k in adj if k[:2] == a[:2] and math.dist(k[2:], a[2:]) <= 0.002]
                if len(near) == 1:
                    seeds.add(near[0])
    dist = {k: 0 for k in seeds}
    q = [(0, k) for k in seeds]
    heapq.heapify(q)
    while q:
        d, k = heapq.heappop(q)
        if d != dist[k]:
            continue
        for v, c in adj[k]:
            if dist.get(v, math.inf) > d + c:
                dist[v] = d + c
                heapq.heappush(q, (d + c, v))
    # Non-CPU components use a separate visual origin per connected component.
    # Preserve which paths truly reached a CPU pad before assigning these origins.
    seeded = set(dist)
    for start in sorted(adj, key=lambda k: math.dist(k[2:], [focus["x"], focus["y"]])):
        if start in dist:
            continue
        dist[start] = 0
        q = [(0, start)]
        while q:
            d, k = heapq.heappop(q)
            if d != dist[k]:
                continue
            for node, cost in adj[k]:
                if dist.get(node, math.inf) > d + cost:
                    dist[node] = d + cost
                    heapq.heappush(q, (d + cost, node))
    fan = []
    bylayer = collections.defaultdict(lambda: collections.defaultdict(list))
    for i, (a, z, L) in enumerate(links):
        tr = b["tracks"][i]
        l, n = tr[:2]
        if dist.get(a, math.inf) > dist.get(z, math.inf):
            tr[3].reverse()
            a, z = z, a
        near = min(math.dist([focus["x"], focus["y"]], p) for p in (tr[3][0], tr[3][-1]))
        tr.extend([round(dist[a], 6), round(L, 6), a in seeded])
        if a in seeds:
            fan.append(i)
        else:
            bylayer[l][re.sub(r"_[PN]$", "", n) or "@" + str(i)].append((near, i))
    b["fan"] = fan
    b["routing"] = []
    for l in sorted({tr[0] for tr in b["tracks"]}):
        groups = sorted(bylayer[l].values(), key=lambda items: min(d for d, i in items))
        b["routing"].append([l, [[i for d, i in sorted(g)] for g in groups]])
    flat = fan + [i for l, groups in b["routing"] for g in groups for i in g]
    if sorted(flat) != list(range(len(b["tracks"]))):
        raise ValueError("Lost or duplicated track")
    b["summary"] = dict(
        parts=len(parts),
        pads=sum(len(p["pads"]) for p in parts),
        copper=len(b["layers"]),
        routes=[b["layers"][l] for l, g in b["routing"]],
        segments=sum(not t[4] for t in b["tracks"]),
        arcs=sum(bool(t[4]) for t in b["tracks"]),
        vias=len(b["vias"]),
        fanout=len(fan),
        seeded=sum(t[8] for t in b["tracks"]),
        fills=len(b["fills"]),
        model_refs=len(b["models"]),
    )
    return b


def export(src, out, main=None):
    src, out = Path(src), Path(out)
    if src.resolve() == out.resolve() or out.suffix != ".json":
        raise ValueError("Use a separate .json output")
    raw = src.read_bytes()
    s = raw.decode("utf-8-sig").replace("\r\n", "\n")
    if src.suffix == ".kicad_pcb":
        b = load_kicad(s)
    elif src.suffix == ".json":
        b = load_geometry(json.loads(s))
    else:
        raise ValueError("Use .kicad_pcb or normalized R20H geometry.json")
    b.update(
        schema="pcb-motion/1",
        source=src.name,
        sha256=hashlib.sha256(raw).hexdigest(),
        history="reconstructed",
        drc=None,
    )
    organize(b, main)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(b, ensure_ascii=False, separators=(",", ":"), allow_nan=False), "utf8"
    )
    print(b["summary"])
    return b


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source")
    p.add_argument("out")
    p.add_argument("--main")
    args = p.parse_args()
    export(args.source, args.out, args.main)
