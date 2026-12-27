import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from routing_review import capacity, connectivity, summarize


class RoutingReview(unittest.TestCase):
    def test_clearance_is_to_copper(self):
        self.assertEqual(capacity("1.1", ".1", ".1", ".1"), 5)
        self.assertEqual(capacity("1.0999", ".1", ".1", ".1"), 4)
        self.assertEqual(capacity(0.1, 0.1, 0.1, 0.1), 0)
        with self.assertRaises(ValueError):
            capacity(1, 0.1, 0, 0)

    def test_pin_partition(self):
        src = {"p": "a", "q": "a", "r": "b", "t": "", "missing": "b"}
        diff = connectivity(src, {"p": "x", "q": "x", "r": "b", "t": "b", "new": ""})
        self.assertEqual(diff["renamed"], {"a": "x"})
        self.assertEqual(diff["nc_changed"], ["t"])
        self.assertEqual(diff["missing"], ["missing"])
        self.assertEqual(diff["extra"], ["new"])
        self.assertEqual(diff["changed_source"], ["b"])
        before = {"p": "a", "q": "a", "r": "b"}
        after = {"p": "a", "q": "c", "r": "b"}
        self.assertEqual(connectivity(before, after)["changed_target"], ["a", "c"])
        self.assertEqual(connectivity(after, before)["changed_target"], ["a"])

    def test_fill_only_and_via_span(self):
        board = dict(
            schema="pcb-motion/1",
            sha256="test",
            layers=["top", "inner", "back"],
            tracks=[[0, "a", 0.1, [(0, 0), (3, 4), (3, 6)]]],
            vias=[[3, 6, 0.3, 0.1, "a", 0, 1]],
            fills=[[2, "b", []]],
        )
        groups = [dict(name="bundle", nets=["a", "b", "c"])]
        result = summarize(board, groups)["groups"]["bundle"]
        self.assertEqual(result["xy_mm"], {"1": 7})
        self.assertEqual(result["vias"], {"1-2": 1})
        self.assertEqual(result["fill_records"], {"3": 1})
        self.assertEqual(result["no_copper_records"], ["c"])
        board["vias"][0][-1] = 3
        with self.assertRaises(ValueError):
            summarize(board, groups)
