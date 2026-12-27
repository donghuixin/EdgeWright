"""Fast template checks plus optional verification of an exported demonstration."""

import unittest, sys, tempfile
from pathlib import Path
import sequence as seq

EXAMPLE = (
    Path(sys.argv.pop(1))
    if __name__ == "__main__" and len(sys.argv) > 1 and not sys.argv[1].startswith("-")
    else None
)


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bank = {}
        for tag, baked in [("showcase", False), ("motion", True)]:
            self.bank[tag] = dict(
                file=tag + ".mp4",
                audio=True,
                parts=[
                    dict(
                        id=tag + ".01",
                        title="主控位置",
                        start=0,
                        end=90,
                        evidence="位置记录",
                        captions=[[0, 90, "主控"]],
                        baked=baked,
                    )
                ],
            )

    def compile(self, text):
        p = self.root / "script.md"
        seq.write(p, text)
        return seq.compile_script(self.root, self.bank, "story", p)

    def test_order(self):
        c = self.compile("# 片名\n## 起点\n@motion\n## 落点\n@showcase.01 | 改文案")
        self.assertEqual(c["frames"], 180)
        self.assertEqual(c["chapters"], [[0, "起点"], [90, "落点"]])
        self.assertEqual(c["shots"][-1]["captions"][0][2], "改文案")

    def test_invalid(self):
        for text in [
            "@待补画面",
            "@motion.01 | 双层字幕",
            "@不存在",
            "## 空章节",
            "@showcase.01\n## 未完成",
            "@showcase.01 motion.01 | 文案",
        ]:
            with self.assertRaises(ValueError):
                self.compile(text)

    def test_draft(self):
        p = self.root / "input.md"
        seq.write(p, "主控位置记录\n读数无关测试")
        d = seq.draft(p, seq.lookup(self.root, self.bank))
        self.assertIn("@待补画面", d)
        self.assertIn("> 主控位置记录", d)

    def test_step(self):
        s = self.root / "01_material/lesson.md"
        seq.write(s, "## 一步\n@motion.01 1 5\n操作\n结果\n> 来源")
        c = self.compile("@lesson")
        self.assertEqual(c["frames"], 150)
        self.assertEqual(c["shots"][0]["at"], 30)
        seq.write(s, "## 一步\n@motion.01 3 5\n操作\n结果\n> 来源")
        with self.assertRaises(ValueError):
            self.compile("@lesson")

    @unittest.skipUnless(EXAMPLE, "optional browser round trip")
    def test_roundtrip(self):
        bank = seq.read(EXAMPLE / "01_material/library.json")
        a = seq.compile_script(EXAMPLE, bank, "story", EXAMPLE / "01_material/story.md")
        b = seq.compile_script(EXAMPLE, bank, "story", EXAMPLE / "05_check/export.md")
        for field in ("title", "frames", "shots", "chapters"):
            self.assertEqual(a[field], b[field])
        for mode in [*seq.TEMPLATES, "story"]:
            q = seq.read(EXAMPLE / "05_check" / mode / "quality.json")
            file = EXAMPLE / "04_export" / mode / "film.mp4"
            self.assertEqual(q["sha256"], seq.sha(file))
            self.assertEqual(
                q["frames"], seq.read(EXAMPLE / "03_edit" / mode / "timeline.json")["frames"]
            )


if __name__ == "__main__":
    unittest.main()
