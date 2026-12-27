"""Run offline. Optional argument points to the current rendered comparison project."""

import csv, json, sys, unittest, tempfile
from pathlib import Path
from fractions import Fraction
import compare_edit as e
from PIL import Image

PROJECT = (
    Path(sys.argv.pop(1)).resolve()
    if __name__ == "__main__" and len(sys.argv) > 1 and not sys.argv[1].startswith("-")
    else None
)


class Conform(unittest.TestCase):
    def test_anchors(self):
        s = {"clock": [[0, 0], [2, 20], [3, 60]]}
        a = {"map": [[0, 7], [10, 12], [25, 40]]}
        self.assertEqual(e.finish(s, a), 64)
        self.assertEqual(e.clock(0.5, s, a), (5.0, 9.5, False))
        self.assertFalse(e.clock(63 / 30, s, a)[2])
        self.assertEqual(e.clock(64 / 30, s, a)[1:], (40.0, True))
        self.assertEqual(e.clock(3, s, a)[1:], (40.0, True))
        self.assertEqual(e.timestamp(8299), "2:18:19")
        for bad in [[[0, 0], [2, 1], [1, 2]], [[0, 0], [2, 1], [3, 1]], [[0, 0], [2, -1]]]:
            with self.assertRaises(ValueError):
                e.validate_map(bad)

    def test_pts(self):
        with tempfile.TemporaryDirectory() as t:
            for rate in [24, 30, 60]:
                p = Path(t) / f"{rate}.mp4"
                with e.av.open(str(p), "w") as mux:
                    st = mux.add_stream("libx264", rate=rate)
                    st.width = st.height = 64
                    for i in [0, 1, 3, 4, 5, 9, 12]:
                        f = e.av.VideoFrame.from_image(Image.new("RGB", (64, 64), (i * 18, 20, 40)))
                        f.pts = i
                        f.time_base = Fraction(1, rate)
                        for pkt in st.encode(f):
                            mux.mux(pkt)
                    for pkt in st.encode():
                        mux.mux(pkt)
                r = e.Reader(p)
                try:
                    for target, expected in [(0, 0), (2.9, 1), (3, 3), (7.5, 5), (12, 12)]:
                        self.assertAlmostEqual(r.at(target / rate)[1], expected / rate)
                    with self.assertRaises(ValueError):
                        r.at(2)
                finally:
                    r.close()

    def test_rejections(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)
            Image.new("RGB", (90, 80)).save(p / "a.png")
            s = dict(
                type="table",
                evidence="test",
                duration=3,
                rows=[[1, "x", [1, 2, 3]]],
                same_scale=True,
                items=[dict(image="a.png", px_mm=v) for v in [1, 2, 1]],
            )
            cfg = {"scenes": [s]}
            with self.assertRaisesRegex(ValueError, "比例"):
                e.validate(p, cfg)
            s["items"][1]["px_mm"] = 1
            cfg["captions"] = [[0, 2, "A"], [1, 3, "B"]]
            with self.assertRaisesRegex(ValueError, "字幕"):
                e.validate(p, cfg)
            with self.assertRaises(ValueError):
                e.getpath(p, "../x")

    @unittest.skipUnless(PROJECT, "需要工程目录")
    def test_export(self):
        d = PROJECT / "03_edit"
        cfg = json.loads((d / "compare.json").read_text("utf8"))
        N, _ = e.validate(PROJECT, cfg)
        q = json.loads((PROJECT / "05_check/quality.json").read_text("utf8"))
        self.assertEqual(q["frames"], N)
        with (d / "conform.csv").open(encoding="utf-8-sig") as fp:
            rows = list(csv.DictReader(fp))
        events = json.loads((d / "events.json").read_text("utf8"))
        sounds = json.loads((d / "cues.json").read_text("utf8"))["cues"]
        for s in cfg["scenes"]:
            if s["type"] != "race":
                continue
            for j, a in enumerate(s["lanes"]):
                lane = [
                    r
                    for r in rows
                    if r["type"] == "race"
                    and int(r["lane"]) == j
                    and s["at"] <= int(r["frame"]) < s["at"] + e.frame(s["duration"])
                ]
                self.assertEqual(len(lane), e.frame(s["duration"]))
                done = next(int(r["frame"]) for r in lane if r["done"] == "1")
                self.assertEqual(done, s["at"] + e.finish(s, a))
                self.assertIn([done, "finish", j], events)
                self.assertTrue(any(c["sound"] == "bell" and c["at"] == done / 30 for c in sounds))
                self.assertEqual(len({r["pts_s"] for r in lane if int(r["frame"]) >= done}), 1)
                self.assertTrue(
                    all(float(r["pts_s"]) <= float(r["request_s"]) + 1e-6 for r in lane)
                )
                self.assertTrue(
                    all(float(a["pts_s"]) <= float(b["pts_s"]) for a, b in zip(lane, lane[1:]))
                )


if __name__ == "__main__":
    unittest.main()
