"""Fix the substrate thickness of an EDA-exported flex PCB and bend it along its length (Blender / bpy).

EDA tools usually export a flex board with a rigid-board thickness (1.6-1.8 mm). This script
1) squeezes the substrate to the real thickness while keeping the parts on both faces intact, and
2) bends chosen zones (trace-only regions, never under parts) around the neutral plane.

usage: python flex_thin_bend.py flex.obj out.obj --board-bottom -1.8 --thick 0.1 --bend 5:6:55 --bend 11:7:-55 [--axis x]
  --board-bottom  z of the substrate bottom face in the export (top face assumed at z = 0), mm
  --bend X0:L:DEG bend zone starting at X0 (mm along --axis), length L, total angle DEG (+ = curl toward +z)
The geometry is cut every 0.2 mm inside the bend zones first, so long thin triangles bend smoothly.
"""
import sys, math, argparse
import numpy as np
import bpy, bmesh

ap = argparse.ArgumentParser()
ap.add_argument('src'); ap.add_argument('out')
ap.add_argument('--board-bottom', type=float, default=-1.8); ap.add_argument('--thick', type=float, default=0.1)
ap.add_argument('--bend', action='append', default=[]); ap.add_argument('--axis', default='x')
a = ap.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:])
AX = 'xyz'.index(a.axis)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=a.src, forward_axis='Y', up_axis='Z')
objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
segs = [tuple(float(v) for v in b.split(':')) for b in a.bend]
ZB, TH = a.board_bottom, a.thick
for o in objs:
    bm = bmesh.new(); bm.from_mesh(o.data)
    for x0, L, _ in segs:                                   # densify inside bend zones
        for c in np.arange(x0 - 0.4, x0 + L + 0.41, 0.2):
            no = [0, 0, 0]; no[AX] = 1; co = [0, 0, 0]; co[AX] = float(c)
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no)
    bm.to_mesh(o.data); bm.free()
    n = len(o.data.vertices); v = np.empty(n * 3); o.data.vertices.foreach_get('co', v); v = v.reshape(-1, 3)
    z = v[:, 2].copy()                                       # 1) thickness: squeeze only the substrate slab
    v[:, 2] = np.where(z <= ZB, z - ZB - TH, np.where(z < 0, z * (TH / -ZB), z))
    if segs:                                                 # 2) bend around the neutral plane
        zn = -TH / 2; s = np.arange(v[:, AX].min() - 1, v[:, AX].max() + 1, 0.01)
        ang = sum(math.radians(d) * np.clip((s - x0) / L, 0, 1) for x0, L, d in segs)
        px = np.concatenate([[s[0]], s[0] + np.cumsum(np.cos(ang[:-1]) * 0.01)])
        pz = np.concatenate([[zn], zn + np.cumsum(np.sin(ang[:-1]) * 0.01)])
        x = v[:, AX]; h = v[:, 2] - zn; A = np.interp(x, s, ang)
        v[:, AX] = np.interp(x, s, px) - h * np.sin(A); v[:, 2] = np.interp(x, s, pz) + h * np.cos(A)
    o.data.vertices.foreach_set('co', v.ravel()); o.data.update()
bpy.ops.wm.obj_export(filepath=a.out, forward_axis='Y', up_axis='Z', export_materials=True)
print('done:', a.out)
