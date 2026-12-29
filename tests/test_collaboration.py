"""Integration checks across real SQLite sessions, role handoffs and authorised worker boundaries."""

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from edgewright import usage
from edgewright.company import Company
from edgewright.planning import samples
from edgewright.runner import tick, watch
from edgewright.service import request
from edgewright.transport import TemporaryError


class Team(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.c = Company(self.path)
        for r in ("mechanical", "layout", "review", "components"):
            self.c.new(r)

    def op(self, operation, **values):
        return request(self.c, operation, values, owner=True)

    def finish(self, task, text):
        job = self.c.claim(task=task)
        self.assertTrue(job)
        return self.c.complete(job["run"], job["token"], text)

    def test_private_session_restart_and_group(self):
        self.op("post", room="team", body="所有人注意板边")
        tid = self.op("post", room="layout", body="仅布局的背景信息", send=True)["task"]
        self.finish(tid, "已标注布局基线")
        self.c = Company(self.path)
        other = self.c.claim(task=self.c.assign("components"))["packet"]["conversation"]
        self.assertIn("所有人注意板边", str(other))
        self.assertNotIn("仅布局", str(other))
        job = self.c.claim(task=self.c.assign("layout"))
        self.assertIn("已标注布局基线", str(job["packet"]["conversation"]))
        dest = self.op("space", agent="layout")
        self.assertIn(
            "仅布局", (Path(dest["workspace"]) / "session.json").read_text("utf8")
        )
        self.assertFalse(Company(self.path / "other").status()["agents"])

    def test_discussion_is_ordered_and_answers_are_shared(self):
        with self.assertRaises(ValueError):
            self.op("discuss", reviewers=["layout", "layout"], body="讨论板边")
        a, b = self.op("discuss", reviewers=["mechanical", "layout"], body="讨论板边")[
            "created"
        ]
        self.assertIsNone(self.c.claim(task=b))
        self.finish(a, "板边预留两毫米")
        job = self.c.claim(task=b)
        self.assertIn("板边预留两毫米", str(job["packet"]["conversation"]))
        self.c.complete(job["run"], job["token"], "已给 J1 留间距")
        group = self.op("hub", room="team")["messages"]
        self.assertEqual(len(group), 3)
        self.assertEqual(
            {m["author"] for m in group}, {"owner", "layout", "mechanical"}
        )

    def test_agent_asks_someone_then_resumes_from_checkpoint(self):
        t = self.c.assign("layout")
        q = self.finish(
            t, '{"ask":"J1 在哪里？","to":"mechanical","checkpoint":"先核对板框"}'
        )
        self.assertIsNone(self.c.claim(task=t))
        self.assertEqual(self.op("hub")["questions"][0]["id"], q["question"])
        self.finish(q["child"], "中心在板左下方")
        self.assertFalse(self.op("hub")["questions"])
        packet = Company(self.path).claim(task=t)["packet"]
        self.assertEqual(packet["conversation"]["checkpoint"], "先核对板框")
        self.assertIn("中心在板左下方", str(packet["conversation"]))

    def test_transfer_revokes_prior_lease_keeps_progress(self):
        t = self.c.assign("layout")
        before = self.c.claim(task=t)
        self.op(
            "checkpoint", run=before["run"], token=before["token"], body="J3 尚待确认"
        )
        self.op("transfer", task=t, agent="mechanical")
        with self.assertRaises(ValueError):
            self.c.complete(before["run"], before["token"], "旧成员回调")
        after = self.c.claim(task=t)
        self.assertEqual(after["packet"]["agent"]["id"], "mechanical")
        self.assertEqual(after["packet"]["conversation"]["checkpoint"], "J3 尚待确认")
        with self.assertRaises(ValueError):
            self.op(
                "transfer", task=self.c.assign("layout", "place"), agent="components"
            )

    def test_takeover_does_not_invoke_model(self):
        self.c.member("layout", profile="codex")
        t = self.c.assign("layout")
        self.op("takeover", task=t)
        self.assertIsNone(self.c.claim("bound"))
        self.op("human", task=t, body="人工检查后建议调整")
        self.assertEqual(self.c.show(t)["history"][-1]["worker"], "human")
        self.assertEqual(usage.report(self.c)["total"]["calls"], 0)

    def test_memory_version(self):
        self.c.put("board", {"a": 1})
        self.op("remember", body="铜皮例外已确认", source="board")
        self.c.put("board", {"a": 2})
        self.assertTrue(self.op("hub", q="铜皮")["memory"][0]["stale"])
        self.assertFalse(
            self.c.claim(task=self.c.assign("layout", source="board"))["packet"][
                "conversation"
            ]["decisions"]
        )

    def test_joint_review_requires_all_and_prohibits_self_signoff(self):
        t = self.c.assign("layout")
        self.finish(t, "布局完成")
        with self.assertRaises(ValueError):
            self.op("panel", task=t, reviewers=["layout", "review"])
        a, b = self.op("panel", task=t, reviewers=["mechanical", "review"])["created"]
        with self.assertRaises(ValueError):
            self.c.decide(t, "accept")
        self.finish(a, '{"vote":"approve","advice":"无机械干涉"}')
        self.finish(b, '{"vote":"revise","advice":"补充对照报告"}')
        with self.assertRaises(ValueError):
            self.c.decide(t, "accept")
        self.c.decide(b, "return", "已有对照报告")
        self.finish(b, '{"vote":"approve","advice":"已补充"}')
        self.assertEqual(self.c.decide(t, "accept")["accepted"], t)
        self.c.decide(t, "return", "布局变更")
        self.assertEqual(self.c.show(a)["task"]["state"], "superseded")
        self.assertTrue(all(v["stale"] for v in self.op("hub")["votes"]))
        self.finish(t, "调整后布局")
        with self.assertRaisesRegex(ValueError, "重新发起"):
            self.c.decide(t, "accept")
        self.op("panel", task=t, reviewers=["mechanical", "review"])

    def test_dedup_event_and_alarms_survive_restart(self):
        self.assertTrue(self.op("signal", key="evt-01")["new"])
        self.assertFalse(self.op("signal", key="evt-01")["new"])
        self.op("alarm", agent="mechanical", delay=0, body="查看开孔")
        loop = self.op("alarm", period=60, delay=0, body="检查项目")["id"]
        self.c = Company(self.path)
        self.assertTrue(tick(self.c)["awake"])
        tick(self.c)
        self.assertEqual(len(self.c.status()["tasks"]), 1)
        self.assertEqual(len(self.op("hub")["alarms"]), 1)
        self.op("cancel_alarm", id=loop)
        self.assertFalse(self.op("hub")["alarms"])
        with self.assertRaises(ValueError):
            watch(self.c, model="bound", once=True)

    def test_local_expiry_resumes_only_safe_calculations(self):
        self.c.put("board", samples()["board"])
        t = self.c.assign("layout", "place")
        self.c.claim("local", task=t)
        s = self.c.assign("review")
        self.c.claim(task=s)
        with self.c.db() as db:
            db.execute("UPDATE runs SET until=0")
        tick(self.c)
        self.assertEqual(self.c.show(t)["task"]["state"], "done")
        self.assertEqual(self.c.show(s)["task"]["state"], "failed")

    def test_backoff_and_budget(self):
        self.c.member("layout", profile="codex")
        t = self.c.assign("layout")
        with patch(
            "edgewright.worker.advise", side_effect=[TemporaryError("稍后", 73), "完成"]
        ) as adv:
            self.assertEqual(tick(self.c, model="bound", max_turns=2)["turns"], 1)
            hold = self.op("hub")["holds"][0]
            self.assertGreater(hold["until"] - time.time(), 65)
            self.assertIsNone(self.c.claim("bound", task=t))
            with self.c.db() as db:
                db.execute("UPDATE holds SET until=0")
            tick(self.c)
            self.assertEqual(adv.call_count, 1)
            tick(self.c, model="bound", max_turns=1, force=True)
            self.assertEqual(adv.call_count, 2)
            self.assertEqual(self.c.show(t)["task"]["state"], "done")
        self.op("limit", max_calls=2)
        task = self.c.assign("layout")
        with self.assertRaises(usage.QuotaExceeded):
            self.c.claim("bound", task=task)
        self.assertFalse(self.c.claim("bound"))
        self.assertIn("额度", self.c.status()["tasks"][-1]["waiting"])
        self.op("limit", scope="project")
        self.assertTrue(self.c.claim("bound", task=task))

    def test_host_no_owner_powers(self):
        for op in ("panel", "transfer", "takeover", "limit", "human", "alarm", "space"):
            with self.assertRaises(ValueError):
                request(self.c, op, {})

    def test_no_false_positive_when_no_limit(self):
        self.c.put("filter", {"r_ohm": 1000, "c_farad": 1e-6})
        self.c.put("fab", {"board": {}, "layers": 8})
        a = self.c.assign(self.c.new("analog"), "filter")
        b = self.c.assign(self.c.new("manufacturing"), "dfm")
        c = self.c.assign("review", "audit", after=[a, b])
        self.c.run()
        for n in [a, b, c]:
            self.assertNotEqual(self.c.show(n)["task"]["verdict"], "pass")

    def test_signed_quantity(self):
        self.c.put(
            "brief", {"wish": "尺寸小 USB 供电 预算低 验收好，-20℃，≥120h，−4dBm。"}
        )
        t = self.c.assign(self.c.new("product"), "requirements")
        self.c.run()
        data = self.c.show(t)["evidence"]["result"]["data"]
        self.assertEqual(data["mentions"], ["-20℃", "≥120h", "−4dBm"])
        self.assertTrue(data["questions"])
