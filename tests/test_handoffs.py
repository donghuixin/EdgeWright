"""Handoff regressions. Never call an external model or edit a live design."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from edgewright.architect import preview, staff
from edgewright.company import Company
from edgewright.planning import wish
from edgewright.service import request


class Handoffs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.c = Company(Path(tmp.name) / "board-a")
        for role in ("layout", "mechanical", "review"):
            self.c.new(role)

    def meta(self, **progress):
        with self.c.db() as db:
            group = {"boards": [{"id":"board-a"}, {"id":"board-b"}], "progress":progress}
            db.execute("INSERT OR REPLACE INTO meta VALUES('studio_collection',?)", (json.dumps(group),))

    def answer(self, t, text):
        r = self.c.claim(task=t)
        self.assertIsNotNone(r)
        return self.c.complete(r["run"], r["token"], text)

    def test_snapshot_does_not_remove_or_redispatch_history(self):
        a, b, c = [self.c.assign("layout", title="同名") for _ in range(3)]
        d = self.c.assign("review", "audit", after=[a], title="旧评审")
        self.meta(priorQueue={"board-a":{str(a):"同名",str(b):"已改名",str(d):"旧评审"},
                              "board-b":{str(c):"同名"}})
        s = self.c.status()
        self.assertEqual(s["handoffs"]["historical"], [a, d])
        self.assertEqual(s["handoffs"]["ready"]["host"], [b,c])
        self.assertIsNone(self.c.claim(task=a))
        self.assertIsNone(self.c.claim("local", task=d))
        with self.assertRaises(ValueError):
            self.c.assign("review", "audit", after=[a])
        with self.assertRaises(ValueError):
            self.c.decide(a, "return")
        self.assertEqual(self.c.claim()["packet"]["task"]["id"], b)
        self.assertEqual(self.c.show(a)["task"]["state"], "queued")

    def test_waits_grouped_independent_ready_and_evidence(self):
        a = self.c.assign("layout", source="spec")
        b = self.c.assign("mechanical", source="spec")
        c = self.c.assign("review", "audit", after=[a,b])
        d = self.c.assign("review")
        h = self.c.status()["handoffs"]
        self.assertEqual(h["waits"], [dict(kind="input", reason="待输入 spec", tasks=[a,b], affected=[c])])
        self.assertEqual(h["unlinked"], [d])
        self.assertEqual(h["ready"]["host"], [d])
        self.answer(d, "只做题面分析")
        self.c.put("spec", {"x":1})
        p = self.c.claim(task=a)["packet"]["handoff"]
        self.assertEqual(p["recipients"], [dict(task=c, agent="review", action="audit")])
        self.assertEqual(p["revision"], 1)
        self.assertEqual(p["sha256"], self.c.status()["inputs"]["spec"]["sha256"])
        self.assertTrue(p["verify"])

    def test_fenced_question_survives_chat_noise_until_revision(self):
        self.c.put("spec", {"x":1})
        a = self.c.assign("layout", source="spec")
        q = self.answer(a, '```json\n{"ask":"插座位置","to":"mechanical","checkpoint":"已核对板框"}\n```')
        self.answer(q["child"], "左侧")
        for i in range(12):
            request(self.c, "post", {"room":"team","body":str(i)}, owner=True)
        r = self.c.claim(task=a)
        ctx = r["packet"]["conversation"]
        self.assertEqual(ctx["checkpoint"], "已核对板框")
        self.assertEqual(ctx["replies"][0]["answer"], "左侧")
        q = self.c.complete(r["run"],r["token"],'{"ask":"高度","to":"mechanical"}')
        self.c.put("spec", {"x":2})
        self.assertIsNone(self.c.claim(task=q["child"]))
        self.assertEqual(self.c.show(q["child"])["task"]["state"], "superseded")
        ctx = self.c.claim(task=a)["packet"]["conversation"]
        self.assertEqual(ctx["checkpoint"], "")
        self.assertEqual(ctx["replies"], [])

    def test_discussion_uses_selected_parent_and_rejects_stale_versions(self):
        self.c.put("spec", {"x":1})
        a = self.c.assign("layout", source="spec")
        self.answer(a, "按图纸核对")
        s = self.c.status()
        p = dict(body="请核对",source="spec",input_sha=s["inputs"]["spec"]["sha256"],
                 parent=a,expected=self.c.show(a)["task"]["run"])
        t = request(self.c,"post",dict(p, send=True, room="mechanical"),owner=True)["task"]
        self.assertEqual(self.c.show(t)["task"]["deps"], [a])
        members = dict(p,reviewers=["mechanical","review"])
        b,d = request(self.c,"discuss",members,owner=True)["created"]
        self.assertEqual(self.c.show(d)["task"]["deps"], [a,b])
        self.assertEqual(self.c.show(d)["task"]["source"],"spec")
        with self.assertRaises(ValueError):
            request(self.c,"discuss",dict(members,expected="wrong"),owner=True)
        self.c.put("spec", {"x":2})
        with self.assertRaises(ValueError):
            request(self.c,"discuss",members,owner=True)

    def test_inflight_child_protects_input(self):
        self.c.put("spec", {"x":1})
        a = self.c.assign("layout", source="spec")
        child = self.answer(a, '{"ask":"高度","to":"mechanical"}')["child"]
        self.assertIsNotNone(self.c.claim(task=child))
        with self.assertRaises(ValueError):
            self.c.put("spec", {"x":2})
        self.assertEqual(self.c.get("spec"), {"x":1})

    def test_revision_is_not_an_approval_or_a_global_pause(self):
        a = self.c.assign("layout")
        b = self.c.assign("mechanical", after=[a])
        review = self.c.assign("review", "audit", after=[a])
        self.assertEqual(self.answer(a,'{"outcome":"revise","advice":"壳体干涉"}')["verdict"], "block")
        r = self.c.claim(task=b)
        self.assertEqual(r["packet"]["handoff"]["blocked_upstream"], [a])
        self.c.complete(r["run"], r["token"], '{"outcome":"review","advice":"可继续核对","open_items":["待量尺寸"],"evidence":[],"next_step":""}')
        self.assertEqual(self.c.show(b)["evidence"]["result"]["data"]["open_items"], "待量尺寸")
        self.c.run()
        self.assertEqual(self.c.show(review)["task"]["verdict"], "block")
        with self.assertRaises(ValueError):
            self.c.decide(b,"accept")

    def test_archived_revision_matches_exact_run(self):
        a = self.c.assign("layout")
        self.answer(a, "检查")
        old = self.c.show(a)["task"]["run"]
        self.meta(review_outcomes={"board-a":{str(a):{"run":old,"outcome":"revise"}}})
        with self.assertRaises(ValueError):
            self.c.decide(a, "accept")
        self.c.decide(a, "return")
        self.answer(a, "已修改")
        self.assertEqual(self.c.decide(a, "accept")["accepted"], a)

    def test_removed_binding_does_not_starve_other_workers(self):
        with self.c.db() as db:
            db.execute("UPDATE agents SET profile='deleted-config' WHERE id='layout'")
        self.c.member("mechanical", profile="codex")
        a, b = self.c.assign("layout"), self.c.assign("mechanical")
        self.assertEqual(self.c.claim("bound")["packet"]["task"]["id"], b)
        self.assertEqual(self.c.show(a)["task"]["state"], "failed")
        self.assertEqual(self.c.show(a)["task"]["attempt"], 0)

    def test_plans_have_specialist_handoffs_and_early_validation(self):
        text = "六层 Wi-Fi 双板 FPC 控制板，电池供电 USB 数据导出"
        c = Company(self.c.workspace.parent / "new")
        plan = preview(c, text)
        jobs = plan["jobs"]
        def roles(role):
            return {jobs[i]["role"] for i in next(j["after"] for j in jobs if j["role"] == role)}
        self.assertTrue({"rf","embedded","flex","power","library"} <= roles("schematic"))
        self.assertTrue({"mechanical","schematic","flex"} <= roles("layout"))
        self.assertTrue({"layout","schematic","flex"} <= roles("routing"))
        self.assertTrue({"mechanical","layout","flex"} <= roles("assembly"))
        self.assertTrue({"embedded","schematic"} <= roles("firmware"))
        self.assertEqual(roles("test"), {"architect","product"})
        self.assertEqual(sum(j["action"] == "testplan" for j in jobs),2)
        staff(c, plan["fingerprint"], text)
        s = c.run()
        self.assertEqual([t["state"] for t in s["tasks"] if t["action"]=="testplan"], ["done","queued"])
        self.assertTrue(s["handoffs"]["ready"]["host"])
        self.assertTrue(preview(c,text)["applied"])

    def test_short_wish(self):
        ids = wish(self.c,"FPC 转接板布局和布线，原理图，USB 数据导出，测试")["tasks"]
        self.assertIn(ids["flex"],self.c.show(ids["schematic"])["task"]["deps"])
        self.assertIn(ids["mechanical"],self.c.show(ids["layout"])["task"]["deps"])
        self.assertNotIn(ids["routing"],self.c.show(ids["test"])["task"]["deps"])

    def test_cli_worker_receives_utf8_with_gbk_console(self):
        self.c.assign("layout", title="面积 mm²")
        p = subprocess.run([sys.executable,"-B","-m","edgewright","claim","-w",str(self.c.workspace),"--json"],
                           cwd=Path(__file__).resolve().parents[1], env=dict(os.environ,PYTHONIOENCODING="gbk"),
                           check=True, capture_output=True, timeout=30)
        self.assertEqual(json.loads(p.stdout)["packet"]["task"]["title"], "面积 mm²")
