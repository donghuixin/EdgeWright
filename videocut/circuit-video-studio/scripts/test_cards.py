import tempfile
import unittest
from PIL import Image

import film
import studio
from portable import Project


class Cards(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Project(folder.name, "demo")
        self.project.prepare()
        self.image = Image.new("RGB", (240, 120), "red")
        self.image.save(self.project.mat / "frame.png")
        self.shot = dict(
            layout="card",
            file="frame.png",
            duration=2,
            evidence="fixture",
            masks=[[0.3, 0.3, 0.4, 0.4]],
            crop=[0.25, 0.25, 0.5, 0.5],
        )
        self.cfg = dict(format="wide", series="test", title="test", label="test", shots=[self.shot])

    def test_mask_precedes_crop_and_animation(self):
        plan = studio.plan(self.project, self.cfg)
        for variant in ("wide", "vertical"):
            plan["format"] = variant
            for frame in (0, 20, 59):
                output = film.paint(self.project, plan, 0, self.shot, self.image, frame)
                w, h = output.size
                self.assertLess(output.getpixel((w // 2, h // 2))[0], 25)
                self.assertLess(output.getpixel((int(0.69 * w), h // 2))[0], 25)
                self.assertGreater(
                    output.getpixel((int((0.79 if variant == "wide" else 0.87) * w), h // 2))[0],
                    235,
                )
        self.assertEqual(self.image.getpixel((120, 60)), (255, 0, 0))
        self.assertEqual(self.shot["caption"], "")

    def test_invalid_rectangles_and_path(self):
        for rect in ([0.8, 0, 0.3, 0.1], [0, 0, 0, 1], [0, -0.1, 0.1, 0.1]):
            self.shot["masks"] = [rect]
            with self.assertRaises(ValueError):
                studio.plan(self.project, self.cfg)
        with self.assertRaises(ValueError):
            studio.local(self.project, "../frame.png")


if __name__ == "__main__":
    unittest.main()
