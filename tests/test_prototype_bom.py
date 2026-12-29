import json
import unittest
from pathlib import Path

from modules.embedded.smt_bom_cpl import audit_bom_and_cpl


def item(ref, **kw):
    return {"reference": ref, "footprint": "0402", "value": "10k", **kw}


class PrototypeBomTests(unittest.TestCase):
    def test_missing_and_extra_references(self):
        r = audit_bom_and_cpl([item("R1")], cpl_rows=[item("R2")])["reconciliation"]
        self.assertEqual(r["bom_only"], ["R1"])
        self.assertEqual(r["cpl_only"], ["R2"])
        self.assertEqual(r["status"], "block")
        self.assertTrue(r["blockers"])
        self.assertTrue(r["pending"])

    def test_variant_exceptions_and_normalisation(self):
        out = audit_bom_and_cpl(
            [
                item("R1", dnp=True),
                item("R2", assembly="不贴"),
                item("J1", assembly="manual"),
                item(" r3 ", dnp="false"),
            ],
            cpl_rows=[item("R3")],
        )
        r = out["reconciliation"]
        self.assertEqual(r["matched"], ["R3"])
        self.assertEqual(r["dnp"], ["R1", "R2"])
        self.assertEqual(r["manual"], ["J1"])
        self.assertEqual(r["blockers"] + r["pending"], [])
        self.assertEqual(out["populated_components"], 2)
        self.assertEqual(out["unique_parts"], 1)

    def test_conflict_when_machine_placing_dnp_or_hand_assembled(self):
        rows = [item("R1", dnp="true"), item("U2", assembly="手焊")]
        out = audit_bom_and_cpl(rows, cpl_rows=[item("R1"), item("U2")])
        self.assertEqual(out["reconciliation"]["conflicts"], ["R1", "U2"])
        self.assertEqual(out["reconciliation"]["status"], "block")
        ignored = audit_bom_and_cpl(rows, cpl_rows=rows)
        self.assertEqual(ignored["calibrated_cpl"], [])
        self.assertEqual(ignored["reconciliation"]["blockers"], [])

    def test_explicit_missing_smt_vs_partial_export(self):
        rows = [item("R1", assembly="smt")]
        self.assertEqual(
            audit_bom_and_cpl(rows, cpl_rows=[])["reconciliation"]["status"], "block"
        )
        self.assertEqual(audit_bom_and_cpl(rows)["reconciliation"]["status"], "review")
        fixture = json.loads(
            (
                Path(__file__).resolve().parents[1] / "example/module-embedded.json"
            ).read_text("utf8")
        )
        out = audit_bom_and_cpl(fixture["bom_rows"], cpl_rows=fixture["cpl_rows"])
        self.assertEqual(len(out["cpl_adjustments"]), 2)
        self.assertEqual(out["reconciliation"]["status"], "review")
        self.assertEqual(len(out["reconciliation"]["bom_only"]), 5)

    def test_duplicate_ambiguous_and_footprint_alias(self):
        r = audit_bom_and_cpl(
            [item("R1"), item("r1"), item("R2,R3")],
            cpl_rows=[item("R1"), item("R1", footprint="0603")],
        )["reconciliation"]
        self.assertEqual(r["duplicate_bom"], ["R1"])
        self.assertEqual(r["duplicate_cpl"], ["R1"])
        self.assertEqual(r["footprint_mismatch"], ["R1"])
        self.assertEqual(len(r["blockers"]), 3)


if __name__ == "__main__":
    unittest.main()
