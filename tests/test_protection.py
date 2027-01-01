"""All parts, bench readings and references in these tests are synthetic."""
import json
import os
import tempfile
import threading
import unittest

from edgewright.company import Company
from edgewright.handoff import unpack
from edgewright.native_handoff import native_write_guard
from edgewright.planning import samples
from edgewright.protection import validate
from edgewright.web import make_server
from edgewright.worker import prompt
from edgewright_mcp.transaction import snapshot_fingerprint


def example(ref="U3", model="Mock1"):
    return dict(ref=ref, model=model, type="protection",
                fault="模拟电源不稳导致误复位", existing="模拟 U1 的 PG 缺失",
                reuse=dict(PG="未引出 PG", EN="EN 只作输入", RESET="复位已占用", ADC="掉电时不可采样"),
                removal="低压时模拟负载可能提前启动",
                impact=dict(area_mm2=4.8, power_mw=0.01, cost_cny=0.5, basis="假设含两颗电阻，模拟工况",
                            new_faults="假设输出卡低导致无法启动"),
                evidence=dict(kind="datasheet", source="虚构手册 Rev.A", locator="表 4"))


class ProtectionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.c = Company(tmp.name)

    def archive(self, *sheets):
        docs = []
        for i, parts in enumerate(sheets):
            key = f"eda-sheet-{i}"
            page = dict(project="demo", type="page", document=key, parts=parts, pin_map={},
                        geometry={"wires": []}, summary={"wire_count": 0})
            page["snapshot_hash"] = snapshot_fingerprint(page)
            self.c.put(key, page)
            docs.append(dict(type="page", uuid=key, key=key, hash=page["snapshot_hash"]))
        self.c.put("eda-index", dict(project="demo", documents=docs))

    def test_questions_per_part_and_zero_vs_missing(self):
        value = example()
        for field in ("fault", "existing", "removal", "impact", "evidence", "reuse"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "U3"):
                validate({"parts": [dict(value, **{field: "待定"})]})
        for signal in ("PG", "EN", "RESET", "ADC"):
            with self.subTest(signal=signal), self.assertRaisesRegex(ValueError, signal):
                validate({"parts": [dict(value, reuse=dict(value["reuse"], **{signal: "?"}))]})
        for field, bad in (("area_mm2", True), ("power_mw", -0.1), ("cost_cny", float("nan")),
                           ("cost_cny", None), ("basis", "TBD"), ("new_faults", "")):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "U3"):
                validate({"parts": [dict(value, impact=dict(value["impact"], **{field: bad}))]})
        value["impact"]["cost_cny"] = 0
        self.assertTrue(validate({"parts": [value]}))
        value["evidence"]["kind"] = "test"
        with self.assertRaisesRegex(ValueError, "实测"):
            validate({"parts": [value]})
        value["evidence"]["conditions"] = "模拟台架工况 1"
        self.assertTrue(validate({"parts": [value]}))
        with self.assertRaisesRegex(ValueError, "重复"):
            validate({"parts": [value, dict(value, ref="u3")]})
        with self.assertRaisesRegex(ValueError, "IC4"):
            unpack(json.dumps({"advice": "示例", "proposal": {"source": "protection",
                "value": {"parts": [value, dict(value, ref="IC4", existing="未知")]}}}))

    def test_budget_only_is_advisory_isolated_and_not_a_rebase(self):
        self.c.put("board", samples()["board"])
        self.archive([dict(reference="U1", mpn="A"), dict(reference="TP1", dnp=True)],
                     [dict(reference="U1", mpn="A"), dict(reference="C1")])
        self.c.put("eda-previous", dict(parts=[{"reference": "X1"}]))
        self.c.put("pcb", {"parts": [{"reference": "J5"}]})
        r = self.c.protection_review([1, 2])
        self.assertEqual((r["count"], r["baseline"], r["excluded"], r["target"]), (3, 3, 1, [1, 2]))
        self.assertTrue(r["advisory"])
        self.assertFalse(r["pending"])
        self.assertIsNone(Company(self.c.workspace / "second").status()["protection"]["target"])
        with self.assertRaises(ValueError):
            self.c.protection_review([500, 10])
        self.archive([dict(reference="U1", mpn="B")])
        self.assertIn("U1", self.c.protection_review([250, 300])["pending"])
        self.assertEqual(Company(self.c.workspace).status()["protection"]["baseline"], 3)
        self.c.put("eda-index", dict(self.c.get("eda-index"), errors=["partial"]))
        self.assertIsNone(self.c.status()["protection"]["count"])

    def test_native_gate_recheck_and_scoped_invalidation(self):
        old = [dict(reference="U1", mpn="A")]
        unchanged = [dict(reference="TP1")]
        self.archive(old, unchanged)
        self.c.protection_review([250, 300])
        self.archive(old + [dict(reference="U3", mpn="Mock1")], unchanged)
        self.c.put("bus", samples()["bus"])
        sch = self.c.new("schematic")
        first, second = [self.c.assign(sch, "page_review", source=f"eda-sheet-{i}") for i in range(2)]
        audit = self.c.assign(self.c.new("review"), "audit", after=[first, second])
        route = self.c.assign(self.c.new("routing"), "route", after=[first, second])
        self.c.run()
        self.assertEqual(self.c.show(first)["task"]["verdict"], "block")
        self.assertEqual(self.c.show(audit)["task"]["verdict"], "block")
        self.c.decide(second, "accept")
        with self.assertRaisesRegex(ValueError, "U3"):
            self.c.decide(first, "accept")
        self.assertIn("U3", self.c.status()["tasks"][-1]["route_waiting"])
        self.assertIsNone(self.c.claim("local", task=route))
        for patch in ({"add_tracks": [1]}, {"add_vias": [1]}, {"rebuild_copper": True}):
            with self.assertRaisesRegex(ValueError, "保护六问"):
                native_write_guard(self.c, "pcb", patch, None)
        native_write_guard(self.c, "pcb", {"move_parts": [1]}, None)
        saved = self.c.put("protection", {"parts": [example()]}, previous="")
        self.assertEqual(saved["invalidated"], [first, audit, route])
        with self.assertRaisesRegex(ValueError, "输入已变化"):
            self.c.put("protection", {"parts": []}, previous="")
        self.assertFalse(self.c.protection_review()["pending"])
        self.assertEqual(self.c.show(second)["task"]["decision"], "accepted")
        self.c.run()
        self.assertEqual(self.c.show(first)["task"]["verdict"], "review")
        self.assertIn("protection_review", self.c.show(first)["evidence"]["result"]["data"])
        self.c.decide(first, "accept")
        self.assertIn("布局", self.c.status()["tasks"][-1]["route_waiting"])
        self.archive(old + [dict(reference="U3", mpn="Mock2")], unchanged)
        self.assertIn("U3", self.c.protection_review()["pending"])

    def test_blueprint_first_declaration_and_repopulation(self):
        board = samples()["board"]
        chip = next(c for c in board["blueprint"]["components"] if c["ref"] == "U1")
        chip["protection"] = True
        self.c.put("board", board)
        self.assertIn("U1", self.c.status()["protection"]["pending"])
        with self.assertRaisesRegex(ValueError, "必须回答"):
            self.c.put("protection", {"parts": [dict(ref="U1", model=chip["part"], type="other", reason="用途说明")]})
        self.c.put("protection", {"parts": [example("U1", chip["part"])]})
        self.assertFalse(self.c.protection_review()["pending"])
        self.archive([dict(reference="IC1", mpn="Mock2", dnp=True)])
        self.archive([dict(reference="IC1", mpn="Mock2"), dict(reference="A9", mpn="Mock3",
                      fields={"EW.Protection": "yes"})])
        self.assertEqual(set(self.c.protection_review()["pending"]), {"IC1", "A9"})
        self.c.put("protection", {"parts": [dict(ref="IC1", model="Mock2", type="other", reason="主控通信"),
                                            example("A9", "Mock3")]})
        self.assertFalse(self.c.protection_review()["pending"])

    def test_worker_packet_and_proposal_adoption(self):
        self.c.put("board", samples()["board"])
        self.c.protection_review([250, 300])
        board = self.c.get("board")
        board["blueprint"]["components"].append({"ref": "U3", "part": "Mock1"})
        self.c.put("board", board)
        task = self.c.assign(self.c.new("power"), title="复核新增芯片")
        ticket = self.c.claim(task=task)
        packet = ticket["packet"]
        brief = packet["protection_review"]
        self.assertEqual(brief["advisory_target"], [250, 300])
        self.assertEqual(brief["pending"], {"U3": "Mock1"})
        self.assertEqual(len(brief["questions"]), 6)
        self.assertIn("逐颗回答六问", prompt(packet))
        msg = {"advice": "测试建议", "proposal": {"source": "protection", "value": {"parts": [example()]}}}
        self.c.complete(ticket["run"], ticket["token"], json.dumps(msg))
        self.assertIn("U3", self.c.protection_review()["pending"])
        self.c.adopt(task, ticket["run"], "")
        self.assertFalse(self.c.protection_review()["pending"])
        cut = self.c.assign(self.c.new("cut"), title="剪辑")
        self.assertNotIn("protection_review", self.c.claim(task=cut)["packet"])

    @unittest.skipUnless(os.environ.get("EDGEWRIGHT_CHROME"), "Set EDGEWRIGHT_CHROME for browser tests")
    def test_review_form(self):
        from playwright.sync_api import expect, sync_playwright

        self.archive([dict(reference="C1")])
        self.c.protection_review([250, 300])
        self.archive([dict(reference="C1"), dict(reference="U3", mpn="Mock1")])
        with make_server(self.c) as server, sync_playwright() as pw:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                browser = pw.chromium.launch(executable_path=os.environ["EDGEWRIGHT_CHROME"], headless=True,
                                             args=["--disable-background-networking", "--no-first-run"])
                page = browser.new_page(viewport={"width": 1280, "height": 820})
                page.set_default_timeout(5500)
                errors = []
                page.on("pageerror", lambda err: errors.append(err.message))
                page.goto(f"http://127.0.0.1:{server.server_port}/#{server.bench.token}/journal")
                button = page.locator('.jr-tools [data-op="protection"]')
                expect(button).to_contain_text("1 颗待补充")
                button.click()
                expect(page.locator(".protection-questions li")).to_have_count(6)
                page.locator('[data-op="protection-part"]').first.click()
                f = page.locator("#dialogForm")
                self.assertEqual(f.locator('[name="ref"]').input_value(), "U3")
                f.locator('[name="kind"]').select_option("other")
                expect(f.locator('[name="reason"]')).to_be_visible()
                f.locator('[name="kind"]').select_option("protection")
                f.locator('[name="evidence"]').select_option("test")
                expect(f.locator('[name="conditions"]')).to_be_visible()
                f.locator('[name="evidence"]').select_option("datasheet")
                row = example()
                values = {**row["reuse"], **{k: row[k] for k in ("fault", "existing", "removal")},
                          "area": "1.2", "cost": "0.35", "power": "0", "basis": row["impact"]["basis"],
                          "risks": row["impact"]["new_faults"], "record": "模拟测试手册", "locator": "待定"}
                for k, v in values.items():
                    f.locator(f'[name="{k}"]').fill(v)
                f.locator('[type="submit"]').click()
                expect(page.locator("#dialogError")).to_contain_text("手册出处")
                f.locator('[name="locator"]').fill("表 4")
                f.locator('[type="submit"]').click()
                expect(page.locator("#modal")).not_to_be_visible()
                expect(button).to_contain_text("目标 250～300")
                self.assertEqual(self.c.get("protection")["parts"][0]["impact"]["power_mw"], 0)
                self.assertFalse(self.c.status()["protection"]["pending"])
                self.assertEqual(errors, [])
                browser.close()
            finally:
                server.shutdown()
                worker.join()
