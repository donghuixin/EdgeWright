"""Outline of one or more parts projected onto a view plane, as polylines in mm.

usage: python silhouette.py tris.npz VIEW part1 [part2 ...] [--px 20] [--json out.json]
VIEW: XZ (front), YZ (side), XY (top). Part names are keys of the npz from export_tris.py
(prefix match is fine). Outer contour first, then holes. Use it to get the real envelope of the
board, battery and shell for sketches and clearance checks.
"""
import sys, json
import numpy as np
from PIL import Image, ImageDraw
from skimage import measure

AX = {'XZ': (0, 2), 'YZ': (1, 2), 'XY': (0, 1)}


def outline(tris, view, px=20.0, tol=0.6):
    P = tris[:, :, list(AX[view])]
    lo = P.reshape(-1, 2).min(0) - 1; hi = P.reshape(-1, 2).max(0) + 1
    w, h = ((hi - lo) * px).astype(int) + 1
    im = Image.new('L', (w, h), 0); d = ImageDraw.Draw(im)
    for tri in (P - lo) * px: d.polygon([tuple(p) for p in tri], fill=255)
    cs = sorted(measure.find_contours((np.asarray(im) > 0).astype(float), 0.5), key=len, reverse=True)
    return [[[float(x / px + lo[0]), float(y / px + lo[1])] for y, x in measure.approximate_polygon(c, tol)] for c in cs]


if __name__ == '__main__':
    a = sys.argv[1:]; px = float(a[a.index('--px') + 1]) if '--px' in a else 20.0
    G = np.load(a[0]); view = a[1].upper(); names = [x for x in a[2:] if not x.startswith('--') and not x.replace('.', '').isdigit() and not x.endswith('.json')]
    keys = [k for k in G.files if any(k.startswith(n) or n in k for n in names)]
    cs = outline(np.concatenate([G[k] for k in keys]), view, px)
    c = np.array(cs[0]); span = c.max(0) - c.min(0)
    print('parts:', keys); print('contours:', len(cs), ' outer extent %.2f x %.2f mm' % tuple(span))
    if '--json' in a: json.dump(cs, open(a[a.index('--json') + 1], 'w'))
