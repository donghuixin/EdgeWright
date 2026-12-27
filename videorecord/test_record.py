from pathlib import Path
import json
import tempfile
import unittest

from PIL import Image, ImageDraw
from record import record


class CaptureTest(unittest.TestCase):
    def test_receipt_and_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "source.png"
            im = Image.new("RGB", (400, 240))
            im.save(f)
            with self.assertRaises(ValueError):
                record(tmp, "blank", image=f)
            ImageDraw.Draw(im).rectangle((50, 40, 290, 120), fill="white")
            im.save(f)
            receipt = record(tmp, "pmic", image=f)
            data = json.loads(receipt.read_text())
            self.assertEqual(data["source"], "import")
            self.assertNotIn(str(f), receipt.read_text())
            with self.assertRaises(FileExistsError):
                record(tmp, "pmic", image=f)
            for name in ("duplicate", "../bad"):
                with self.assertRaises(ValueError):
                    record(tmp, name, image=f)
