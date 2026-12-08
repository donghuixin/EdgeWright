"""List every leaf part of a STEP assembly with its name and bounding box (mm).

usage: python step_parts.py board.step [--json parts.json]
EDA exports usually name each part by its reference designator (U12, CN1, CARD1 ...),
so this gives the refdes -> position table used by align_by_refdes.py.
"""
import sys, json
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.TCollection import TCollection_ExtendedString
from OCP.XCAFPrs import XCAFPrs_DocumentExplorer, XCAFPrs_DocumentExplorerFlags_None
from OCP.TDataStd import TDataStd_Name
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib


def parts(src):
    doc = TDocStd_Document(TCollection_ExtendedString('doc'))
    r = STEPCAFControl_Reader(); r.SetNameMode(True); r.ReadFile(src); r.Transfer(doc)
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    it = XCAFPrs_DocumentExplorer(doc, XCAFPrs_DocumentExplorerFlags_None); out = []
    while it.More():
        n = it.Current(); lab = n.RefLabel
        if not st.IsAssembly_s(lab):
            att = TDataStd_Name(); name = ''
            if n.Label.FindAttribute(TDataStd_Name.GetID_s(), att) or lab.FindAttribute(TDataStd_Name.GetID_s(), att):
                name = att.Get().ToExtString()
            b = Bnd_Box(); BRepBndLib.Add_s(st.GetShape_s(lab).Moved(n.Location), b)
            if not b.IsVoid():
                x0, y0, z0, x1, y1, z1 = b.Get()
                out.append(dict(name=name, min=[x0, y0, z0], max=[x1, y1, z1], center=[(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2]))
        it.Next()
    return out


if __name__ == '__main__':
    ps = parts(sys.argv[1])
    for p in ps:
        print('%-24s center=(%8.3f %8.3f %8.3f)  size=(%6.2f %6.2f %6.2f)' % (p['name'][:24], *p['center'], *[b - a for a, b in zip(p['min'], p['max'])]))
    if '--json' in sys.argv:
        json.dump(ps, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1)
