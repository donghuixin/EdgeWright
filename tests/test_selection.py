import json
import unittest
from copy import deepcopy
from pathlib import Path

from edgewright.selection import select_parts

SAMPLE = Path(__file__).resolve().parents[1] / "example" / "selection.json"


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(SAMPLE.read_text("utf8"))
        self.one, self.two = self.data["candidates"]

    def test_catalog_pair_and_unchanged_input(self):
        original = deepcopy(self.data)
        out = select_parts(self.data)
        self.assertEqual(self.data, original)
        self.assertEqual(out["status"], "review")
        self.assertEqual(out["shortlist"], ["TMP117AIDRVR"])
        low, high = out["candidates"]
        self.assertEqual((low["electrical"], low["supply"]), ("match", "unknown"))
        self.assertEqual(low["checks"][0]["margin"], 0.05)
        self.assertEqual(low["checks"][-1]["margin"], 30)
        self.assertEqual(high["checks"][0]["margin"], -0.15)
        self.assertEqual(high["checks"][-1]["status"], "unknown")
        self.assertEqual(high["verdict"], "excluded")
        self.assertEqual(high["datasheet"], self.two["datasheet"])
        self.assertEqual(
            high["checks"][0]["source"], self.two["ratings"]["vdd"]["source"]
        )
        self.data["candidates"].reverse()
        self.assertEqual(select_parts(self.data)["shortlist"], ["TMP117AIDRVR"])

    def test_high_temperature_invalidates_low_voltage_region(self):
        self.data["operating_conditions"]["ambient"]["max"] = 75
        out = select_parts(self.data)
        self.assertEqual(out["status"], "block")
        self.assertEqual(out["candidates"][0]["electrical"], "fail")
        self.assertEqual(out["candidates"][0]["checks"][3]["margin"], -5)

    def test_missing_basis_units_or_conditions_do_not_pass(self):
        for field, bad in (
            ("value", True),
            ("value", None),
            ("basis", "typical"),
            ("basis", "absolute"),
            ("unit", "mA"),
            ("when", "sleep"),
            ("source", ""),
        ):
            with self.subTest(field=field):
                d = deepcopy(self.data)
                d["candidates"][0]["specs"]["conversion"][field] = bad
                out = select_parts(d)
                self.assertEqual(out["status"], "block")
                self.assertEqual(out["candidates"][0]["electrical"], "unknown")
                self.assertEqual(out["candidates"][0]["verdict"], "pending")

    def test_missing_rating_and_assembly_evidence(self):
        for field in [
            "datasheet",
            "ratings",
            "specs",
            "manufacturer",
            "lifecycle",
            "assembly",
            "package",
        ]:
            with self.subTest(field=field):
                d = deepcopy(self.data)
                del d["candidates"][0][field]
                self.assertEqual(select_parts(d)["candidates"][0]["verdict"], "pending")
        self.one["assembly"]["process"] = "manual"
        row = select_parts(self.data)["candidates"][0]
        self.assertEqual((row["electrical"], row["verdict"]), ("match", "pending"))

    def test_wrong_footprint_or_lifecycle(self):
        self.one["package"] = "other"
        self.assertEqual(
            select_parts(self.data)["candidates"][0]["verdict"], "excluded"
        )
        self.one["package"] = self.data["packages"][0]
        self.one["lifecycle"]["state"] = "nrnd"
        self.assertEqual(
            select_parts(self.data)["candidates"][0]["verdict"], "excluded"
        )

    def test_quantity_price_date_orthogonal_to_electrical_match(self):
        self.data["sourcing"] = {
            "quantity": 10,
            "as_of": "2026-04-22",
            "max_age_days": 2,
            "max_unit_cny": 5,
        }
        # Purely synthetic supply records, used only to exercise the snapshot policy.
        self.one["offer"] = {
            "stock": 10,
            "moq": 10,
            "date": "2026-04-20",
            "unit_cny": 5,
            "source": "test fixture",
        }
        self.two["offer"] = self.one["offer"]
        out = select_parts(self.data)
        self.assertEqual(out["shortlist"], ["TMP117AIDRVR"])
        self.assertEqual(out["candidates"][1]["supply"], "available")
        self.assertEqual(out["candidates"][1]["electrical"], "fail")
        for k, v, state in (
            ("date", "2026-04-19", "unknown"),
            ("date", "2026-04-23", "unknown"),
            ("date", "oops", "unknown"),
            ("stock", 9, "insufficient"),
            ("moq", 11, "insufficient"),
            ("unit_cny", 5.1, "insufficient"),
            ("unit_cny", None, "unknown"),
            ("source", "", "unknown"),
        ):
            with self.subTest(k=k, v=v):
                d = deepcopy(self.data)
                d["candidates"][0]["offer"][k] = v
                row = select_parts(d)["candidates"][0]
                self.assertEqual(
                    (row["electrical"], row["supply"], row["verdict"]),
                    ("match", state, "pending"),
                )

    def test_reserve_and_lower_bound(self):
        rule = self.data["criteria"][0]
        rule.update(op=">=", limit=200, reserve=20)
        self.one["specs"]["conversion"]["basis"] = "min"
        self.assertEqual(
            select_parts(self.data)["candidates"][0]["checks"][-1]["margin"], 20
        )
        rule["reserve"] = 21
        self.assertEqual(select_parts(self.data)["status"], "block")

    def test_input_validation(self):
        for k, v in (
            ("candidates", []),
            ("candidates", [self.one, self.one]),
            ("process", None),
            ("reference", ""),
            ("sourcing", {}),
            ("packages", []),
            ("operating_conditions", {}),
            ("criteria", ["bad"]),
        ):
            with self.subTest(k=k), self.assertRaises(ValueError):
                select_parts({**self.data, k: v})
        self.data["operating_conditions"]["vdd"]["min"] = 1.95
        with self.assertRaises(ValueError):
            select_parts(self.data)


if __name__ == "__main__":
    unittest.main()
