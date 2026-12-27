import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from check_placement import check
from full_project import placement, native
from inserts import compile_cuts


class WholeProject(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.mat = self.root / "01_material"
        (self.mat / "sheets").mkdir(parents=True)
        self.board = dict(
            sha256="v1",
            bounds=[0, 0, 20, 20],
            place=[[1], [0, 2]],
            parts=[
                dict(ref="U1", side="F.Cu", x=2.54, y=5.08, rot=90),
                dict(ref="C9", side="B.Cu", x=2.54, y=2.54, rot=0),
                dict(ref="test", side="B.Cu", foot="free pad"),
            ],
        )

    def test_partition_and_refusal(self):
        layout = placement(self.board)
        self.assertEqual(layout["top"], [0])
        self.assertEqual(layout["back"], [1])
        self.assertEqual(layout["free"], [2])
        for bad in [[[1], [2]], [[0, 1], [1, 2]]]:
            with self.assertRaises(ValueError):
                placement(self.board | dict(place=bad))
        self.board["parts"][1]["ref"] = "U1"
        with self.assertRaises(ValueError):
            placement(self.board)

    def page(self, kind, rows):
        f = self.root / "source"
        rows = [("DOCHEAD", "id", dict(docType=kind))] + rows
        f.write_text(
            "\n".join(
                json.dumps(dict(type=t, id=i)) + "||" + json.dumps(v) + "|" for t, i, v in rows
            )
        )
        return f

    def test_saved_placement(self):
        f = self.page(
            "PCB",
            [
                ("COMPONENT", "u", dict(x=100, y=0, layerId=1, angle=90)),
                ("COMPONENT", "c", dict(x=100, y=100, layerId=2, angle=360)),
                ("ATTR", "a", dict(parentId="u", key="Designator", value="U1")),
                ("ATTR", "b", dict(parentId="c", key="Designator", value="C9")),
            ],
        )
        self.assertEqual(check(self.board, f, [0, 5.08])["matched"], 2)
        self.assertEqual(check(self.board, f, [0, 5])["matched"], 0)
        self.board["parts"][1]["side"] = "F.Cu"
        self.assertEqual(check(self.board, f, [0, 5.08])["matched"], 1)

    def test_multiunit_and_unnamed_wire(self):
        f = self.page(
            "SCH_PAGE",
            [
                ("COMPONENT", "a", dict(partId="A", x=5, y=0)),
                ("COMPONENT", "b", dict(partId="B", x=20, y=30)),
                ("ATTR", "j", dict(parentId="a", key="Designator", value="U1")),
                ("ATTR", "k", dict(parentId="b", key="Designator", value="U1")),
                ("LINE", "line", dict(startX=2, startY=8, endX=6, endY=8)),
            ],
        )
        units, lines = native(f)
        self.assertEqual([a[1] for a in units], ["A", "B"])
        self.assertEqual(lines, [[2, 8, 6, 8]])

    def test_complete_timeline(self):
        base = [
            dict(beat=i, kind=k, caption="")
            for i, k in enumerate(["intro", "place", "place", "fan"])
        ]
        raw = json.dumps(self.board).encode()
        (self.mat / "board.json").write_bytes(raw)
        sig = hashlib.sha256(raw).hexdigest()
        layout = placement(self.board)
        page = dict(image=sig, title="page", wires=[], units=[["U1", 1, 2], ["C9", 2, 2]])
        data = dict(
            schema="full-project/1",
            board=sig,
            layout=layout,
            pages=[page],
            links={"U1": [[1, "1"]], "C9": [[1, "1"]]},
        )
        (self.mat / "full-project.json").write_text(json.dumps(data))
        file = self.mat / "sheets/001.png"
        file.write_bytes(raw)
        events, shots, chapters = compile_cuts(self.root, self.board, base)
        self.assertEqual(
            [e["kind"] for e in events], ["book"] * 6 + ["intro"] + ["layout"] * 20 + ["fan"]
        )
        self.assertEqual([c[1] for c in chapters], [0, 6, 7, 27])
        file.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            compile_cuts(self.root, self.board, base)
