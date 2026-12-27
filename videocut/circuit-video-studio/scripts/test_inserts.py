from pathlib import Path
import hashlib
import json
import tempfile
import unittest
from PIL import Image
from inserts import compile_cuts
from schematic_export import export


class InsertTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name)
        self.mat = self.p / "01_material"
        self.mat.mkdir()
        self.plan = self.mat / "studio.json"
        self.board = dict(sha256="test", tracks=[[0, "data"]])
        self.base = [
            dict(kind=k, beat=i, caption="") for i, k in enumerate(["intro", "place", "place"])
        ]

    def cut(self, *spec):
        self.plan.write_text(json.dumps(spec))
        return compile_cuts(self.p, self.board, self.base)

    def test_timeline(self):
        events, shots, chapters = self.cut()
        self.assertEqual([e["sourceBeat"] for e in events], [0, 1, 2])
        spec = dict(before="place", beats=3, kind="nets", nets=["data"])
        events, shots, chapters = self.cut(spec, spec)
        self.assertEqual(len(events), 9)
        self.assertEqual([e["beat"] for e in events], list(range(9)))
        self.assertEqual([e["sourceBeat"] for e in events if e["insert"] < 0], [0, 1, 2])
        self.assertEqual([i for _, i in chapters], [0, 1, 4, 7])
        for invalid in [
            dict(beats=0),
            dict(nets=["nonexistent"]),
            dict(before="unknown"),
            dict(kind="capture", id="../photo"),
        ]:
            with self.assertRaises(ValueError):
                self.cut(spec | invalid)

    def test_stale_capture(self):
        root = self.p / "02_capture"
        root.mkdir()
        f = root / "shot.png"
        Image.new("RGB", (400, 240)).save(f)
        info = dict(
            schema="window-capture/1",
            source="import",
            kind="still",
            width=400,
            height=240,
            file=f.name,
            sha256=hashlib.sha256(f.read_bytes()).hexdigest(),
        )
        (root / "shot.json").write_text(json.dumps(info))
        spec = dict(kind="capture", before="intro", id="shot", beats=2)
        self.assertEqual(self.cut(spec)[1][0]["urls"], ["../../02_capture/shot.png"])
        f.write_bytes(b"modified")
        with self.assertRaises(ValueError):
            self.cut(spec)

    def test_sheet_direction_and_crop(self):
        f = self.p / "test.esch2"
        rows = [
            ("DOCHEAD", dict(docType="SCH_PAGE")),
            ("LINE", dict(lineGroup="a", startX=5, startY=1, endX=2, endY=1)),
            ("LINE", dict(lineGroup="a", startX=5, startY=1, endX=5, endY=3)),
            ("ATTR", dict(parentId="a", key="NET", value="test")),
        ]
        f.write_text(
            "\n".join(json.dumps(dict(type=t)) + "||" + json.dumps(v) + "|" for t, v in rows)
        )
        data = export(f, [0, 0, 6, 2], (2, 1), ["test"])
        self.assertEqual(data["paths"], [["test", [2, -1], [5, -1]]])
        with self.assertRaises(ValueError):
            export(f, [0, 0, 6, 2], None, ["absent"])

    def test_stale_geometry(self):
        folder = self.mat / "solver"
        folder.mkdir()
        (folder / "report.json").write_text('{"geometry_sha256":"old"}')
        (self.mat / "board.json").write_text("{}")
        with self.assertRaises(ValueError):
            self.cut(dict(kind="flow", before="intro", beats=2))
        orbit = self.mat / "orbit"
        orbit.mkdir()
        (orbit / "camera.json").write_text('{"orbit":["U1","C1"],"source":"old"}')
        with self.assertRaises(ValueError):
            self.cut(dict(kind="orbit", before="intro", beats=2))
