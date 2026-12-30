import copy
import tempfile
import unittest

from edgewright.company import Company
from edgewright.engineering import inspect_native_placement
from edgewright_mcp.transaction import snapshot_fingerprint


def snapshot():
    data = {
        "type": "pcb",
        "project": "demo-board",
        "document": "pcb-1",
        "parts": [
            {"id": "part-a", "reference": "U1", "footprint": "QFN",
             "x_mm": 8, "y_mm": 5, "layer": 1, "rotation": 0},
            {"id": "part-b", "reference": "R1", "footprint": "0402",
             "x_mm": 9, "y_mm": 5, "layer": 2, "rotation": 90},
        ],
        "geometry": {
            "pads": [
                {"id": "pad-a", "reference": "U1", "x_mm": 8, "y_mm": 5, "net": "VCC"},
                {"id": "pad-b", "reference": "R1", "x_mm": 9, "y_mm": 5, "net": "VCC"},
            ],
            "tracks": [],
        },
        "summary": {"pad_count": 2, "pin_read_errors": 0, "ratline_count": 1},
    }
    data["snapshot_hash"] = snapshot_fingerprint(data)
    return data


class PlacementReviewTests(unittest.TestCase):
    def test_native_layout_review_waits_for_owner_even_with_readable_geometry(self):
        with tempfile.TemporaryDirectory() as folder:
            company = Company(folder)
            board = snapshot()
            company.put("pcb", board)
            job = company.assign(company.new("layout"), "placement_review")
            company.run()
            report = company.show(job)["evidence"]["result"]
            self.assertEqual(report["verdict"], "review")
            self.assertEqual(report["data"]["baseline"], board["snapshot_hash"])
            self.assertEqual(report["data"]["ratline_count"], 1)
            self.assertEqual(report["data"]["issues"], [])
            self.assertEqual([p["layer"] for p in report["data"]["positions"]], [1, 2])

    def test_fingerprint_tracks_placement_without_including_copper(self):
        board = snapshot()
        first = inspect_native_placement(board)["data"]["placement_fingerprint"]
        revised = copy.deepcopy(board)
        revised["geometry"]["tracks"] = [{"id": "track-c"}]
        revised["summary"]["ratline_count"] = 0
        revised["snapshot_hash"] = snapshot_fingerprint(revised)
        self.assertEqual(inspect_native_placement(revised)["data"]["placement_fingerprint"], first)
        revised["parts"][1]["layer"] = 1
        revised["snapshot_hash"] = snapshot_fingerprint(revised)
        self.assertNotEqual(inspect_native_placement(revised)["data"]["placement_fingerprint"], first)

    def test_malformed_missing_or_unread_placement_is_not_eligible_for_review(self):
        board = snapshot()
        with self.subTest("wrong snapshot identity"):
            changed = dict(board, project="different-board")
            with self.assertRaisesRegex(ValueError, "身份或指纹"):
                inspect_native_placement(changed)
        for changed in (
            dict(board, parts=[]),
            dict(board, summary=dict(board["summary"], pin_read_errors=1)),
            dict(board, parts=[dict(board["parts"][0], x_mm=None), board["parts"][1]]),
            dict(board, geometry=dict(board["geometry"], pads=[])),
        ):
            with self.subTest(changed=changed):
                changed["snapshot_hash"] = snapshot_fingerprint(changed)
                report = inspect_native_placement(changed)
                self.assertEqual(report["verdict"], "block")
                self.assertIsNone(report["data"]["placement_fingerprint"])
