"""Create a separate Blender scene. Stylized placement proxy, never mechanical CAD.
Use bpy 4.3 or blender -b --python board_scene.py -- board.json outdir [--frames 36]."""

import sys, math, json, argparse
from pathlib import Path
import bpy
from mathutils import Vector, Euler

p = argparse.ArgumentParser()
p.add_argument("board")
p.add_argument("output")
p.add_argument("--frames", type=int, default=1)
p.add_argument("--fps", type=int, default=30)
p.add_argument("--width", type=int, default=1280)
p.add_argument("--samples", type=int, default=5)
p.add_argument("--save", action="store_true")
args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:])
src = Path(args.board)
D = Path(args.output).resolve()
D.mkdir(parents=True, exist_ok=True)
b = json.loads(src.read_text("utf8"))
assert b["schema"] == "pcb-motion/1"
x0, y0, x1, y1 = b["bounds"]
W = x1 - x0
H = y1 - y0
X = (x1 + x0) / 2
Y = (y1 + y0) / 2
S = bpy.data.scenes.new("Board presentation")
S.unit_settings.system = "METRIC"
S.unit_settings.scale_length = 0.001
if bpy.context.window:
    bpy.context.window.scene = S
S.render.engine = "CYCLES"
S.cycles.samples = args.samples
S.cycles.use_denoising = True
S.cycles.max_bounces = 3
S.render.resolution_x = args.width
S.render.resolution_y = round(args.width * 9 / 16)
S.render.resolution_percentage = 100
S.render.fps = args.fps
S.render.use_persistent_data = True
S.render.image_settings.file_format = "PNG"
S.render.image_settings.color_mode = "RGB"
S.world = bpy.data.worlds.new("Cool ambient")
S.world.color = (0.24, 0.29, 0.38)


def obj(name, data, pos=(0, 0, 0)):
    o = bpy.data.objects.new(name, data)
    S.collection.objects.link(o)
    o.location = pos
    return o


def mat(name, c, m=0, r=0.36):
    o = bpy.data.materials.new(name)
    o.use_nodes = True
    bs = o.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (*c, 1)
    bs.inputs["Metallic"].default_value = m
    bs.inputs["Roughness"].default_value = r
    return o


mask = mat("Ceramic white", (0.63, 0.71, 0.74), 0.23)
ic = mat("Graphite", (0.014, 0.019, 0.03), 0.16)
ink = mat("Laser marking", (0.5, 0.56, 0.61), 0.32)
silver = mat("Nickel", (0.47, 0.52, 0.55), 0.84, 0.26)
gold = mat("Gold", (0.79, 0.43, 0.08), 0.77, 0.23)
tan = mat("Ceramic", (0.41, 0.25, 0.11))
base = mat("Underfill", (0.045, 0.058, 0.064))
ground = mat("Midnight", (0.018, 0.029, 0.053), 0.03, 0.68)
verts = []
faces = []
mats = []
idx = []


def box(x, y, z, w, h, d, m):
    n = len(verts)
    verts.extend(
        [
            (x + i * w / 2, y + j * h / 2, z + k * d / 2)
            for k in (-1, 1)
            for i, j in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        ]
    )
    faces.extend(
        [
            tuple(n + i for i in ids)
            for ids in [
                (3, 2, 1, 0),
                (4, 5, 6, 7),
                (0, 1, 5, 4),
                (1, 2, 6, 5),
                (2, 3, 7, 6),
                (3, 0, 4, 7),
            ]
        ]
    )
    if m not in mats:
        mats.append(m)
    idx.extend([mats.index(m)] * 6)


def mark(tx, x, y, z, h):
    t = bpy.data.curves.new(tx, "FONT")
    t.body = tx
    t.align_x = "CENTER"
    t.align_y = "CENTER"
    t.size = h
    t.materials.append(ink)
    obj(tx, t, (x, y, z))


def loop(points):
    sp = outline.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for q, (x, y) in zip(sp.points, points):
        q.co = (x - X, Y - y, 0, 1)
    sp.use_cyclic_u = True


def circle(x, y, r):
    return [
        (x + math.cos(i * math.pi / 24) * r, y + math.sin(i * math.pi / 24) * r) for i in range(48)
    ]


def disk(x, y, z, r, m):
    if m not in mats:
        mats.append(m)
    n = len(verts)
    verts.extend([(a, t, z) for a, t in circle(x, y, r)])
    faces.append(tuple(range(n, n + 48)))
    idx.append(mats.index(m))


outline = bpy.data.curves.new("PCB outline", "CURVE")
outline.dimensions = "2D"
outline.fill_mode = "BOTH"
thick = b["thickness"] or 1.6
outline.extrude = thick / 2
outline.materials.append(mask)
obj("Board", outline, (0, 0, -thick / 2))
edges = b["edges"][:]
while edges:
    path = edges.pop()[:]
    while math.dist(path[0], path[-1]) > 0.005:
        match = next(
            (
                (i, rev)
                for i, e in enumerate(edges)
                for rev in [False, True]
                if math.dist(path[-1], e[-1 if rev else 0]) < 0.005
            ),
            None,
        )
        if match is None:
            raise ValueError("Open edge in outline. Supply corrected geometry.")
        i, rev = match
        e = edges.pop(i)
        path.extend((e[::-1] if rev else e)[1:])
    loop(path[:-1])
for q in b["parts"]:
    if q["side"] != "F.Cu":
        continue
    x = q["x"] - X
    y = Y - q["y"]
    r = q["ref"]
    pads = q["pads"]
    if r.startswith(("MP", "MH")) and pads:
        rad = min(pads[0][2:4]) * 0.46
        disk(x, y, 0.021, rad, gold)
        disk(x, y, 0.023, rad * 0.71, ic)
        continue
    if not pads:
        continue
    dims = []
    for a, c, w, h, rot, shape, net, num in pads:
        if round(rot / 90) % 2:
            w, h = h, w
        dims.append((a - X, Y - c, w, h))
        if len(pads) < 30:
            if shape in ("circle", "oval") and abs(w - h) < 0.01:
                disk(a - X, Y - c, 0.016, w * 0.5, gold)
            else:
                box(a - X, Y - c, 0.017, w * 0.98, h * 0.98, 0.034, gold)
    if len(pads) < 2:
        continue
    w = max(a + u / 2 for a, c, u, v in dims) - min(a - u / 2 for a, c, u, v in dims)
    h = max(c + v / 2 for a, c, u, v in dims) - min(c - v / 2 for a, c, u, v in dims)
    if min(w, h) <= 0:
        continue
    if len(pads) == 2 and max(w, h) < 4.8:
        w *= 0.83
        h *= 0.83
        z = min(0.65, min(w, h) * 0.66)
        box(x, y, z / 2 + 0.05, w, h, z, tan if r.startswith("C") else ic)
        for k in [-1, 1]:
            box(
                x + (k * w * 0.4 if w > h else 0),
                y + (k * h * 0.4 if w <= h else 0),
                z / 2 + 0.05,
                w * (0.18 if w > h else 1.04),
                h * (1.04 if w > h else 0.18),
                z + 0.022,
                silver,
            )
    else:
        z = min(1.38, 0.4 + min(w, h) * 0.075)
        box(x, y, 0.12, w * 0.95, h * 0.95, 0.2, base)
        box(x, y, z / 2 + 0.22, w * 0.88, h * 0.88, z, ic)
        if min(w, h) > 3:
            disk(x - w * 0.36, y + h * 0.34, z + 0.225, 0.13, ink)
            mark(r, x, y, z + 0.23, min(w * 0.15, h * 0.14, 1.2))
            if r == b["main"]:
                mark(
                    "BGA   /   " + str(len(pads))
                    if len(pads) > 120
                    else "IC   /   " + str(len(pads)),
                    x,
                    y - 1.55,
                    z + 0.23,
                    0.58,
                )
for a, c, d, h, *_ in b["vias"]:
    disk(a - X, Y - c, 0.009, min(0.11, d / 3), base)
box(0, 0, -thick - W * 0.105, W * 12, W * 12, 0.3, ground)
mesh = bpy.data.meshes.new("Placement proxy")
mesh.from_pydata(verts, [], faces)
for m in mats:
    mesh.materials.append(m)
mesh.polygons.foreach_set("material_index", idx)
pieces = obj("Front side • simplified footprints", mesh)
bev = pieces.modifiers.new("Micro chamfer", "BEVEL")
bev.width = 0.024
bev.segments = 2


def light(name, pos, energy, color, size):
    d = bpy.data.lights.new(name, "AREA")
    d.energy = energy * (W / 55) ** 2
    d.shape = "DISK"
    d.size = size * W / 55
    d.color = color
    o = obj(name, d, tuple(x * W / 55 for x in pos))
    o.rotation_euler = (-o.location).to_track_quat("-Z", "Y").to_euler()


light("Key", (-44, 42, 62), 58000, (1, 0.89, 0.77), 33)
light("Rim", (32, 10, 31), 23000, (0.46, 0.76, 1), 27)
light("Fill", (-5, -38, 46), 13000, (0.77, 0.9, 1), 50)
cam = bpy.data.cameras.new("Shared orthographic camera")
cam.type = "ORTHO"
cam.clip_end = 50 * W
C = obj("Camera", cam)
S.camera = C
S.frame_end = args.frames
frames = []
full = max(W / 0.7, H * 16 / 9 / 0.76)
for j in range(args.frames):
    t = j / max(1, args.frames - 1) if args.frames > 1 else 1
    t = t * t * (3 - 2 * t)
    C.rotation_euler = Euler((t * 0.68, 0, t * -0.35), "XYZ")
    C.location = C.rotation_euler.to_matrix() @ Vector((0, 0, W * 3))
    cam.ortho_scale = full * (1 + 0.09 * t)
    C.keyframe_insert("location", frame=j + 1)
    C.keyframe_insert("rotation_euler", frame=j + 1)
    cam.keyframe_insert("ortho_scale", frame=j + 1)
    frames.append(
        dict(
            frame=j + 1,
            location=list(C.location),
            angles=list(C.rotation_euler),
            width_mm=cam.ortho_scale,
        )
    )
(D / "camera.json").write_text(
    json.dumps(
        dict(
            source=b["sha256"],
            model="front placement proxy",
            center_mm=[X, Y],
            fps=args.fps,
            width=args.width,
            frames=frames,
        ),
        indent=2,
    ),
    "utf8",
)
if args.save:
    blend = D / "assembly.blend"
    if blend.exists():
        raise FileExistsError(blend)
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Save in a fresh Blender background process with factory startup.")
    bpy.context.window.scene = S
    S.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True, copy=True)
for k in range(1, args.frames + 1):
    bpy.context.scene.frame_set(k)
    S.frame_set(k)
    S.render.filepath = str(D / f"{k:04}.png")
    bpy.ops.render.render(scene=S.name, write_still=True)
    if k == 3 and (D / "0001.png").read_bytes() == (D / "0003.png").read_bytes():
        raise RuntimeError("Camera did not advance")
