import unittest

from edgewright.engineering import execute
from edgewright_mcp.transaction import snapshot_fingerprint


def review(parts, wires=(), texts=(), *, pin_read_errors=0):
    snapshot = {
        "type": "page", "project": "demo-board", "document": "schematic-a",
        "parts": parts, "summary": {"wire_count": len(wires), "pin_read_errors": pin_read_errors},
        "geometry": {"wires": list(wires), "texts": list(texts)}, "pin_map": {},
    }
    snapshot["snapshot_hash"] = snapshot_fingerprint(snapshot)
    return execute(
        {"task": {"action": "page_review"}, "inputs": {"page": snapshot}, "upstream": []},
        None,
    )


class SchematicReadabilityTests(unittest.TestCase):
    def test_reports_observed_geometry_without_inventing_segments(self):
        result = review(
            [{"reference": "U?", "pins": [
                {"n": str(i), "net": "", "nc": i != 1, "mapped": i != 2}
                for i in range(1, 42)
            ]}],
            wires=[
                {"id": "left", "line": [0, 10, 10, 10]},
                {"id": "right", "line": [10, 10, 20, 10]},
                {"id": "up-down", "line": [[10, 5, 10, 10], [10, 10, 10, 20]]},
                {"id": "diagonal", "line": [30, 30, 31, 31]},
                {"id": "ambiguous", "line": [31, 31, 33, 31, 35, 35, 35, 37]},
            ],
            texts=[{"text": "核查说明", "x": 5, "y": 10}, {"text": "空白区", "x": 40, "y": 30}],
        )
        self.assertEqual(result["verdict"], "review")
        data = result["data"]["readability"]
        findings = {item["rule"]: item for item in data["findings"]}
        self.assertEqual(findings["placeholder_reference"]["examples"], ["U?"])
        self.assertEqual(findings["large_symbol"]["examples"], [{"reference": "U?", "pins": 41}])
        self.assertEqual(findings["pin_without_nc"]["examples"], [{"reference": "U?", "pin": "1"}])
        self.assertEqual(findings["diagonal_wire"]["count"], 1)
        self.assertEqual(findings["diagonal_wire"]["examples"][0]["wire"], "diagonal")
        self.assertEqual(findings["four_way_crossing"]["examples"], [[10, 10]])
        self.assertEqual(findings["text_anchor_on_wire"]["examples"], [{"text": "核查说明", "at": [5, 10]}])
        self.assertEqual(data["metrics"], {"orthogonal_segments": 4, "ambiguous_wire_records": 1})
        self.assertTrue(any("100%" in item for item in data["manual_checks"]))

    def test_electrical_block_stays_block_with_no_advisory_findings(self):
        result = review([{"reference": "R1"}], pin_read_errors=1)
        self.assertEqual(result["verdict"], "block")
        data = result["data"]["readability"]
        self.assertEqual(data["findings"], [])
        self.assertTrue(data["manual_checks"])
