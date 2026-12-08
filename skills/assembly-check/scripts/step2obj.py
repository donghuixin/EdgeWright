"""Tessellate a STEP assembly (with XCAF colours) into one OBJ + MTL, one material per colour.

usage: python step2obj.py board.step out/board      -> out/board.obj, out/board.mtl
needs: OCP (pip install cadquery-ocp)
Coordinates stay in the STEP units (mm).
"""
import sys
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ColorType
from OCP.TCollection import TCollection_ExtendedString
from OCP.Quantity import Quantity_Color
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCP.BRep import BRep_Tool
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.XCAFPrs import XCAFPrs_DocumentExplorer, XCAFPrs_DocumentExplorerFlags_None


def colour(ct, shape):
    c = Quantity_Color()
    for t in (XCAFDoc_ColorType.XCAFDoc_ColorSurf, XCAFDoc_ColorType.XCAFDoc_ColorGen):
        if ct.GetColor(shape, t, c):
            return (round(c.Red(), 3), round(c.Green(), 3), round(c.Blue(), 3))
    return None


def main(src, out, deflection=0.03):
    doc = TDocStd_Document(TCollection_ExtendedString('doc'))
    r = STEPCAFControl_Reader(); r.SetColorMode(True); r.SetNameMode(True)
    r.ReadFile(src); r.Transfer(doc)
    ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main()); st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    verts, faces = [], {}
    it = XCAFPrs_DocumentExplorer(doc, XCAFPrs_DocumentExplorerFlags_None)
    while it.More():
        node = it.Current(); lab = node.RefLabel
        if not st.IsAssembly_s(lab):
            proto = st.GetShape_s(lab); shape = proto.Moved(node.Location)
            base = colour(ct, proto)
            if base is None and node.Style.IsSetColorSurf():
                s = node.Style.GetColorSurf(); base = (s.Red(), s.Green(), s.Blue())
            BRepMesh_IncrementalMesh(shape, deflection, False, 0.3, True)
            ex = TopExp_Explorer(shape, TopAbs_FACE)
            while ex.More():
                f = TopoDS.Face_s(ex.Current()); fc = colour(ct, f) or base or (0.5, 0.5, 0.5)
                loc = TopLoc_Location(); tri = BRep_Tool.Triangulation_s(f, loc)
                if tri is not None:
                    tr = loc.Transformation(); o = len(verts)
                    for i in range(1, tri.NbNodes() + 1):
                        p = tri.Node(i).Transformed(tr); verts.append((p.X(), p.Y(), p.Z()))
                    rev = f.Orientation() == TopAbs_REVERSED
                    L = faces.setdefault(fc, [])
                    for i in range(1, tri.NbTriangles() + 1):
                        a, b, c = tri.Triangle(i).Get()
                        L.append((o + a, o + c, o + b) if rev else (o + a, o + b, o + c))
                ex.Next()
        it.Next()
    name = out.split('/')[-1]
    with open(out + '.mtl', 'w') as m:
        for k, c in enumerate(faces): m.write(f'newmtl c{k}\nKd {c[0]} {c[1]} {c[2]}\n')
    with open(out + '.obj', 'w') as o:
        o.write(f'mtllib {name}.mtl\n')
        for v in verts: o.write('v %.4f %.4f %.4f\n' % v)
        for k, (c, L) in enumerate(faces.items()):
            o.write(f'usemtl c{k}\n')
            for a, b, cc in L: o.write(f'f {a} {b} {cc}\n')
    print(f'{len(verts)} vertices, {sum(len(v) for v in faces.values())} triangles, {len(faces)} colours')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 0.03)
