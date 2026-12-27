"""In-plane DC sheet finite volume solver and flux line tracer. Units mm, A, V."""

from pathlib import Path
import json, math, hashlib, sys
import numpy as np
from scipy import sparse, ndimage
from PIL import Image, ImageDraw

if not __debug__:
    raise RuntimeError("Do not disable the numerical checks")
if len(sys.argv) != 2:
    raise SystemExit("Usage: return_plane.py PROJECT")
P = Path(sys.argv[1])
M = P / "01_material"
D = M / "solver"
D.mkdir(exist_ok=True)
b = json.loads((M / "board.json").read_text("utf8"))
cfg = json.loads((M / "solver.json").read_text("utf8"))
vias = b["vias"]
x0, y0, x1, y1 = b["bounds"]
amps = cfg["current_mA"] / 1000
if cfg["copper_um"] <= 0 or b.get("schema") != "pcb-motion/1":
    raise ValueError("Expected a pcb-motion/1 board and positive copper thickness")
sheet = cfg["rho_ohm_m"] / (cfg["copper_um"] * 1e-6)
layer = b["layers"].index(cfg["layer"])
net = cfg["net"]
if cfg.get("geometry_checked") is not True or not net:
    raise ValueError("Check actual layer spans, voids, holes, units and plane boundaries first")
if len(cfg["grid_mm"]) != 2 or not 0 < cfg["grid_mm"][1] < cfg["grid_mm"][0]:
    raise ValueError("Supply two positive grids, coarse then fine")
if (
    not all(math.isfinite(v) and v > 0 for v in [amps, sheet, cfg["copper_um"], *cfg["grid_mm"]])
    or type(cfg["lines"]) != int
    or cfg["lines"] < 1
):
    raise ValueError("Invalid physical inputs")
if len(cfg["ports"]) != 2 or len(set(map(str, cfg["ports"]))) != 2:
    raise ValueError("Two distinct via IDs required")


def geometry():
    polygons = [
        [list(zip(q[::2], q[1::2])) for q in [outer, *holes]]
        for l, n, outer, *voids in b["fills"]
        if l == layer and n == net
        for holes in [voids[0] if voids else []]
    ]
    if not polygons:
        raise ValueError("No stored copper for the selected layer and net")
    return polygons, hashlib.sha256((M / "board.json").read_bytes()).hexdigest()


polys, digest = geometry()
ports = []
for k in cfg["ports"]:
    (via,) = [
        q
        for q in vias
        if q[4] == net and min(q[5:7]) <= layer <= max(q[5:7]) and str(q[-1]) == str(k)
    ]
    ports.append(via)
if math.dist(ports[0][:2], ports[1][:2]) <= sum(p[2] / 2 for p in ports):
    raise ValueError("Overlapping terminals")


def domain(h):
    ny, nx = math.ceil((y1 - y0) / h), math.ceil((x1 - x0) / h)
    mask = np.zeros((ny, nx), bool)
    for rings in polys:
        img = Image.new("L", (nx * 5, ny * 5))
        draw = ImageDraw.Draw(img)
        for j, ring in enumerate(rings):
            draw.polygon(
                [(round((x - x0) * 5 / h - 0.5), round((y - y0) * 5 / h - 0.5)) for x, y in ring],
                fill=0 if j else 255,
            )
        mask |= np.array(img)[2::5, 2::5] > 0

    def cells(v, d):
        x, y = v[:2]
        r = d / 2 / h
        u = (x - x0) / h - 0.5
        w = (y - y0) / h - 0.5
        j, i = np.mgrid[
            max(0, int(w - r)) : min(ny, int(w + r) + 1),
            max(0, int(u - r)) : min(nx, int(u + r) + 1),
        ]
        near = (j - w) ** 2 + (i - u) ** 2 <= r * r
        return j[near], i[near]

    for v in vias:
        if min(v[5:7]) <= layer <= max(v[5:7]):
            mask[cells(v, v[3])] = False
    for x, y, d in cfg["holes_mm"]:
        if d <= 0:
            raise ValueError("Hole diameters must be positive")
        mask[cells([x, y], d)] = False
    aa, bb = [cells(v, v[2]) for v in ports]
    labels, _ = ndimage.label(mask)
    ids = [
        max(np.unique(labels[t]), key=lambda j: (labels[t] == j).sum() if j else 0)
        for t in [aa, bb]
    ]
    assert ids[0] == ids[1] != 0, "Terminals disconnected in selected plane"
    live = labels == ids[0]
    term = np.zeros_like(labels)
    for i, g in enumerate([aa, bb]):
        term[g] = i + 1
    term[~live] = 0
    assert all((term == i).sum() >= 3 for i in [1, 2])
    return live, term


def solve(live, term):
    # Unit square finite volumes with insulating cut-outs, two equipotential ports.
    ids = np.full(live.shape, -1, dtype=np.int32)
    ids[live] = np.arange(live.sum())
    links = []
    for a, c in [(ids[:, :-1], ids[:, 1:]), (ids[:-1], ids[1:])]:
        ok = (a >= 0) & (c >= 0)
        links.append((a[ok], c[ok]))
    i, j = [np.concatenate(t) for t in zip(*links)]
    n = live.sum()
    adj = sparse.csr_matrix((np.ones(len(i)), (i, j)), shape=(n, n))
    adj = adj + adj.T
    L = sparse.diags(np.asarray(adj.sum(axis=1)).ravel()) - adj
    free = term[live] == 0
    val = (term[live] == 1).astype(float)
    mat = L[free, :][:, free].tocsr()
    rhs = -(L @ val)[free]
    if len(rhs) < 10000:
        val[free] = sparse.linalg.spsolve(mat, rhs)
    else:
        import pyamg

        np.random.seed(42)
        ml = pyamg.ruge_stuben_solver(mat, max_coarse=90)
        x, status = sparse.linalg.cg(
            mat, rhs, M=ml.aspreconditioner(cycle="V"), rtol=1.0e-12, atol=0, maxiter=200
        )
        assert status == 0, status
        val[free] = x
    balance = L @ val
    total = balance[term[live] == 1].sum()
    scale = amps * sheet / total
    assert np.isfinite(scale) and scale > 0
    voltage = np.zeros_like(live, dtype=float)
    voltage[live] = val * scale
    q = balance * amps / total
    report = dict(
        cells=int(n),
        resistance_mOhm=float(sheet / total * 1e3),
        drop_mV=float(scale * 1e3),
        source_A=float(q[term[live] == 1].sum()),
        sink_A=float(q[term[live] == 2].sum()),
        worst_KCL_A=float(abs(q[free]).max()),
        power_W=float(np.sum(((val[i] - val[j]) * scale) ** 2) / sheet),
    )
    assert abs(report["source_A"] + report["sink_A"]) < 1e-8 and report["worst_KCL_A"] < 1e-9
    assert abs(report["power_W"] / (amps * scale) - 1) < 1e-7
    return voltage, report


def trace(live, term, V, h):
    # In each cell interpolate the face-normal flux component linearly.
    # Solve x'=u0+(u1-u0)x, y'=v0+(v1-v0)y exactly to the next face.
    rx = np.zeros_like(V)
    ry = rx.copy()
    rx[:, :-1] = (V[:, :-1] - V[:, 1:]) / sheet * (live[:, :-1] & live[:, 1:])
    ry[:-1] = (V[:-1] - V[1:]) / sheet * (live[:-1] & live[1:])
    left = np.roll(rx, 1, axis=1)
    top = np.roll(ry, 1, axis=0)
    starts = []
    for j, i in zip(*np.where(term == 1)):
        for q, dx, dy in [
            (rx[j, i], 1, 0),
            (-left[j, i], -1, 0),
            (ry[j, i], 0, 1),
            (-top[j, i], 0, -1),
        ]:
            if q > 0:
                starts.append((q, i + dx, j + dy, dx, dy))
    weights = np.cumsum([s[0] for s in starts])
    assert abs(weights[-1] - amps) < 1e-8

    def cross(x, a, b):
        u = a + (b - a) * x
        end = 1 if u > 0 else 0
        target = b if end else a
        if abs(u) < 1e-17 or u * target <= 0:
            return 1e90, 0
        return (
            (end - x) / u if abs(b - a) < 1e-12 * abs(u) else math.log(target / u) / (b - a)
        ), end

    def step(x, a, b, t):
        k = b - a
        return max(0, min(1, x + (a + k * x) * (math.expm1(k * t) / k if k else t)))

    lines = []
    N = cfg["lines"]
    for sid in range(N):
        flux = (sid + 0.5) * amps / N
        k = np.searchsorted(weights, flux)
        val, i, j, dx, dy = starts[k]
        off = (weights[k] - flux) / val
        x, y = ((1 - dx) / 2, off) if dx else (off, (1 - dy) / 2)
        pts = [(i + x, j + y)]
        for it in range(5 * sum(live.shape)):
            if term[j, i] == 2:
                break
            assert live[j, i]
            l, r, t, d = map(float, (left[j, i], rx[j, i], top[j, i], ry[j, i]))
            xx, ex = cross(x, l, r)
            yy, ey = cross(y, t, d)
            if min(xx, yy) > 1e75:
                break
            if xx < yy:
                y = step(y, t, d, xx)
                i += 2 * ex - 1
                x = 1 - ex
            else:
                x = step(x, l, r, yy)
                j += 2 * ey - 1
                y = 1 - ey
            pts.append((i + x, j + y))
        if term[j, i] != 2:
            continue
        pts = np.array(pts) * h + np.array([x0, y0])
        lines.append(pts.round(5).tolist())
    assert len(lines) >= N * 0.98, len(lines)
    return lines, (left + rx) * 500 / h, (top + ry) * 500 / h, rx, ry


def main():
    test = np.ones((8, 31), bool)
    ends = np.zeros(test.shape, int)
    ends[:, 0] = 1
    ends[:, -1] = 2
    ideal = sheet * 30 / 8 * 1000
    rect = solve(test, ends)[1]["resistance_mOhm"]
    assert abs(rect / ideal - 1) < 1e-9
    runs = []
    for h in cfg["grid_mm"]:
        live, term = domain(h)
        V, r = solve(live, term)
        runs.append(dict(h_mm=h, **r))
        print(r, flush=True)
    lines, jx, jy, fx, fy = trace(live, term, V, h)
    np.savez_compressed(
        D / "field.npz",
        mask=live,
        ports=term,
        potential_V=V,
        Kx_A_m=jx,
        Ky_A_m=jy,
        right_A=fx,
        down_A=fy,
        origin_mm=[x0, y0],
        step_mm=h,
    )

    def color(val, palette, out):
        rgb = np.stack(
            [np.interp(val, np.linspace(0, 1, len(palette)), c) for c in zip(*palette)], axis=-1
        )
        im = Image.fromarray(np.dstack((rgb, 255 * live)).astype("uint8"))
        im.save(D / out)

    color(
        V / V.max(),
        [(15, 65, 113), (23, 97, 130), (21, 53, 76), (57, 38, 54), (149, 59, 49), (222, 107, 61)],
        "potential.png",
    )
    K = np.hypot(jx, jy)
    kmax = float(np.percentile(K[live], 99.6))
    color(
        np.sqrt(np.clip(K / kmax, 0, 1)),
        [(9, 24, 40), (16, 49, 72), (33, 108, 124), (222, 107, 57), (255, 220, 141)],
        "current.png",
    )
    rep = dict(
        inputs=cfg,
        board_hash=b["sha256"],
        geometry_sha256=digest,
        layer=cfg["layer"],
        net=net,
        ports=ports,
        grid_tests=runs,
        grid_change_pct=100 * abs(runs[0]["drop_mV"] / runs[1]["drop_mV"] - 1),
        analytical_rectangle_mOhm=ideal,
        numerical_rectangle_mOhm=rect,
        lines=len(lines),
        scale_A_m=kmax,
        notes="Example two-port sheet DC only. No interlayer or AC coupling. Particle time is editorial.",
    )
    (D / "paths.json").write_text(json.dumps(lines, separators=(",", ":")), "utf8")
    rep["outputs"] = {
        n: hashlib.sha256((D / n).read_bytes()).hexdigest()
        for n in ["potential.png", "current.png", "paths.json"]
    }
    (D / "report.json").write_text(json.dumps(rep, indent=2), "utf8")
    print("lines", len(lines), "grid delta", rep["grid_change_pct"])


if __name__ == "__main__":
    main()
