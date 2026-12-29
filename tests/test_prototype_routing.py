import itertools
import json
import math
import unittest
from pathlib import Path

from modules.highspeed_hdi.fab_dfm import check_fabrication_dfm
from modules.highspeed_hdi.group_route import generate_group_routing


def track(net, a, b, layer=1):
    return {
        "net": net,
        "layer": layer,
        "width_mm": 0.15,
        "x1_mm": a[0],
        "y1_mm": a[1],
        "x2_mm": b[0],
        "y2_mm": b[1],
    }


def dfm(*tracks):
    return check_fabrication_dfm(
        {"tracks": tracks, "board_bbox_mm": [-50, -50, 50, 50]}
    )


class PrototypeRoutingTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "example" / "module-highspeed.json"
        self.spec = json.loads(path.read_text("utf8"))["group_route"]

    def test_old_pair_rejected(self):
        bad = dfm(
            track("USB_DP", (10.4379, 12), (15.4379, 17)),
            track("USB_DM", (10.5621, 12.3), (15.5621, 17.3)),
        )
        self.assertEqual(bad["status"], "fail")
        self.assertAlmostEqual(bad["clearance_violations"][0]["gap_mm"], -0.02569063)

    def test_rotations_reflections_and_order(self):
        for flip_x, flip_y, swap, reverse in itertools.product([False, True], repeat=4):

            def transform(p, flip_x=flip_x, flip_y=flip_y, swap=swap):
                x, y = p
                a, b = (-x if flip_x else x), (-y if flip_y else y)
                return [b, a] if swap else [a, b]

            lanes = [
                {
                    "net": t["net"],
                    "start": transform(t["start"]),
                    "end": transform(t["end"]),
                }
                for t in self.spec["lanes"]
            ]
            if reverse:
                lanes.reverse()
            data = generate_group_routing(dict(self.spec, lanes=lanes, fanout_pads=[]))
            self.assertEqual(data["clearance_violations"], [])
            self.assertEqual(dfm(*data["tracks"])["status"], "pass")
            a, b = [
                t
                for t in data["tracks"]
                if t["x1_mm"] != t["x2_mm"] and t["y1_mm"] != t["y2_mm"]
            ]
            dx, dy = a["x2_mm"] - a["x1_mm"], a["y2_mm"] - a["y1_mm"]
            distance = abs(
                dx * (b["y1_mm"] - a["y1_mm"]) - dy * (b["x1_mm"] - a["x1_mm"])
            ) / math.hypot(dx, dy)
            self.assertGreaterEqual(
                distance - self.spec["width_mm"], self.spec["gap_mm"]
            )
            self.assertLess(distance, 0.3001)

    def test_tuning_only_planned(self):
        data = generate_group_routing(self.spec)
        self.assertEqual(data["clearance_violations"], [])
        tune = data["serpentine_tuning"]["USB_DP"]
        self.assertFalse(tune["compensation_applied"])
        self.assertFalse(tune["target_met"])
        self.assertAlmostEqual(tune["base_length_mm"], 20.0711)
        self.assertAlmostEqual(tune["routed_delay_ps"], 120.43)
        self.assertGreater(tune["tuned_delay_ps"], tune["routed_delay_ps"])

    def test_missing_geometry_and_pair_limits(self):
        self.assertEqual(check_fabrication_dfm({}, layers=8)["status"], "review")
        a = track("A", (0, 0), (10, 0))
        for end in [
            track("B", (2, 0), (3, 0)),
            track("B", (5, 1), (5, -1)),
            track("B", (0, 0), (0, 1)),
            track("B", (10.23, 0), (12, 0)),
            track("B", (5, 0.2), (5, 0.2)),
        ]:
            self.assertEqual(dfm(a, end)["status"], "fail")
        self.assertEqual(
            dfm(a, track("B", (0, 0.245), (10, 0.245)))["status"], "review"
        )
        self.assertEqual(dfm(a, track("B", (0, 0.25), (10, 0.25)))["status"], "pass")
        self.assertEqual(dfm(a, track("B", (5, 1), (5, -1), layer=2))["status"], "pass")
        self.assertEqual(dfm(a, track("A", (5, 1), (5, -1)))["status"], "pass")
        self.spec["lanes"][1]["start"] = self.spec["lanes"][0]["start"]
        self.assertTrue(generate_group_routing(self.spec)["clearance_violations"])
