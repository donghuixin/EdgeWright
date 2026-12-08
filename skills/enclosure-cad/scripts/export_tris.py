"""Export world-space triangles of every visible mesh in a .blend to an .npz (mm), one array per object name.

usage: blender -b model.blend --python export_tris.py -- out.npz      (or: python export_tris.py model.blend out.npz with the bpy module)
Each array has shape (N, 3, 3). Modifiers are applied (evaluated mesh). Scene units are assumed to be metres.
"""
import sys
import numpy as np
import bpy

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
if len(argv) == 2:
    bpy.ops.wm.open_mainfile(filepath=argv[0]); out = argv[1]
else:
    out = argv[0]
dg = bpy.context.evaluated_depsgraph_get(); res = {}
for o in bpy.context.scene.objects:
    if o.type != 'MESH' or o.hide_render: continue
    e = o.evaluated_get(dg); me = e.to_mesh(); me.calc_loop_triangles()
    v = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', v); v = v.reshape(-1, 3)
    M = np.array(o.matrix_world); v = (v @ M[:3, :3].T + M[:3, 3]) * 1000.0
    t = np.empty(len(me.loop_triangles) * 3, dtype=np.int64); me.loop_triangles.foreach_get('vertices', t)
    res[o.name] = v[t.reshape(-1, 3)].astype(np.float32); e.to_mesh_clear()
np.savez_compressed(out, **res); print('objects:', list(res))
