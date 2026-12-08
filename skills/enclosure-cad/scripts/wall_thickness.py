"""Measure wall thickness of a shell by ray casting through its triangles (mm).

usage: python wall_thickness.py tris.npz PART  ox oy oz  dx dy dz
Casts a ray from (ox,oy,oz) along (dx,dy,dz), prints every hit distance and the thickness of the
first wall (2nd hit - 1st hit). Start the ray outside the part, pointing at the wall you want.
"""
import sys
import numpy as np


def hits(T, o, d):
    v0, v1, v2 = T[:, 0], T[:, 1], T[:, 2]; e1 = v1 - v0; e2 = v2 - v0
    p = np.cross(d, e2); det = (e1 * p).sum(1); ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1 / np.where(ok, det, 1), 0); s = o - v0
    u = (s * p).sum(1) * inv; q = np.cross(s, e1); v = (q * d).sum(1) * inv; t = (e2 * q).sum(1) * inv
    return np.sort(t[ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)])


if __name__ == '__main__':
    G = np.load(sys.argv[1]); key = [k for k in G.files if k.startswith(sys.argv[2]) or sys.argv[2] in k]
    T = np.concatenate([G[k] for k in key]).astype(np.float64)
    o = np.array(sys.argv[3:6], float); d = np.array(sys.argv[6:9], float); d /= np.linalg.norm(d)
    h = hits(T, o, d)
    print('hits (mm):', np.round(h, 3).tolist())
    if len(h) > 1: print('first wall: %.2f mm' % (h[1] - h[0]))
