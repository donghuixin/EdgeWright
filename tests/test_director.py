"""Local simulators only. These tests never spawn a model."""
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from edgewright import director
from edgewright.company import Company
from edgewright.director import Director
from edgewright.web import Bench


def sample():
    return dict(name="联审", scope="仅评审", topics={
        "fit":dict(kind="physical", question="实物件号？"),
        "desk":dict(kind="team", question="汇总差异"),
    }, jobs=[
        dict(id="a", title="输入", role="architect", project="one", after=[], input={"n": 1}),
        dict(id="b", title="互配", role="flex", project="two", after=["a"], input={}),
        dict(id="c", title="汇总", role="review", project="one", after=["a","b"], input={}),
    ])


def answer(packet):
    return json.dumps(dict(outcome="revise", advice="差异", evidence=["实物待查"],
                           next_step="复查", issues=["fit","fit","desk","arbitrary"]))


class Scheduler(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.c = Company(tmp.name)
        self.d = Director(self.c)
        self.bench = Bench(self.c)
        self.a, self.b = [self.bench.resolve(n, True) for n in ("one", "two")]
        self.advice = patch("edgewright.worker.advise", side_effect=answer).start()
        self.addCleanup(patch.stopall)

    def start(self, n=5, spec=None):
        self.p = self.d.install(spec or sample(), 1, n)["plan"]

    def run_one(self):
        ticket = self.d.tick(self.p)
        self.assertTrue(ticket, self.d.status())
        self.d.execute(*ticket)
        return ticket[1]["packet"]

    def test_handoff_dedupe_answer_and_ownership(self):
        self.a.new("architect")
        self.a.assign("architect", "consult", title="manual")
        self.start()
        packet = self.run_one()
        self.assertNotIn("memory", packet["agent"])
        self.assertNotIn("conversation", packet)
        self.assertNotIn("manual", director.instruction(packet["director"]))
        second = self.run_one()["director"]
        self.assertEqual(second["upstream"]["a"]["outcome"], "revise")
        self.assertEqual(second["project"], "two")
        self.run_one()
        self.assertIsNone(self.d.tick(self.p))
        s = self.d.status()
        self.assertEqual(s["state"], "waiting")
        self.assertEqual(len(s["issues"]), 2)
        self.assertEqual(s["issues"][0]["jobs"], ["a", "b", "c"])
        self.assertEqual(self.a.status()["tasks"][0]["state"], "queued")
        with self.assertRaises(ValueError):
            self.a.decide(s["jobs"][0]["task"], "accept")
        with self.assertRaises(ValueError):
            self.d.control(self.p, "answer", "desk", "ok")
        self.d.control(self.p, "answer", "fit", "new")
        self.assertEqual(self.run_one()["director"]["replies"]["fit"], "new")
        self.d.tick(self.p)
        self.assertEqual(self.d.status()["state"], "finished")
        self.assertEqual(self.d.status()["spent"], 4)

    def test_exact_limit_restart_and_concurrent_watchers(self):
        spec = sample()
        spec["jobs"][1]["after"] = []
        self.start(1, spec)
        with ThreadPoolExecutor(max_workers=4) as e:
            tickets = list(filter(None, e.map(lambda _: Director(self.c).tick(self.p), range(6))))
        self.assertEqual(len(tickets), 1)
        self.d.execute(*tickets[0])
        self.assertIsNone(self.d.tick(self.p))
        s = Director(self.c).install(spec, 1, 1)
        self.assertEqual(s["state"], "exhausted")
        self.assertEqual(s["spent"], 1)
        with self.assertRaises(ValueError):
            self.d.install(spec, 1, 2)
        self.assertEqual(self.advice.call_count, 1)

    def test_pause_deadline_and_no_escape(self):
        self.start()
        self.run_one()
        s = self.d.control(self.p, "pause")
        self.assertIsNone(self.d.tick(self.p))
        self.assertEqual(self.d.control(self.p,"resume")["deadline"], s["deadline"])
        with patch("time.time", return_value=s["deadline"]+1):
            self.assertIsNone(self.d.tick(self.p))
            self.assertEqual(self.d.status()["state"], "expired")
        with self.assertRaises(ValueError):
            self.d.control("obsolete","pause")

    def test_tamper_isolates_descendants(self):
        self.start()
        packet = self.run_one()
        self.d.tick(self.p, take=False)
        (self.a.root/"runs"/packet["run"]/"result.json").write_text("{}")
        self.assertIsNone(self.d.tick(self.p))
        self.assertEqual(self.d.status()["jobs"][1]["state"], "failed")
        self.assertEqual(self.advice.call_count, 1)

    def test_cross_project_tamper_while_reviewing(self):
        self.start()
        packet = self.run_one()
        c, ticket = self.d.tick(self.p)
        (self.a.root/"runs"/packet["run"]/"result.json").write_text("{}")
        self.d.execute(c, ticket)
        self.assertIsNone(self.d.tick(self.p))
        self.assertEqual(self.d.status()["jobs"][1]["state"], "failed")

    def test_restart_keeps_finished_state(self):
        self.start()
        self.advice.side_effect = lambda p: json.dumps(dict(outcome="review", advice="ok",evidence="ok",next_step="ok"))
        result = self.d.watch(self.p, 0.01)
        with patch("time.time", return_value=result["deadline"]+1):
            self.assertEqual(Director(self.c).status()["state"], "finished")
        self.assertEqual(self.advice.call_count,3)

    def test_malformed_output_cannot_spawn_unbudgeted_child(self):
        self.start()
        self.advice.side_effect = lambda p: '{"ask":"more","to":"owner"}'
        self.run_one()
        self.d.tick(self.p)
        self.assertFalse(self.d.status()["issues"])
        self.assertEqual(len(self.a.status()["tasks"]), 1)
        with patch("time.time", return_value=self.d.status()["start"]+40):
            self.run_one()
            self.d.tick(self.p)
        self.assertEqual(self.d.status()["jobs"][0]["state"], "failed")
        self.assertEqual(self.d.status()["spent"], 2)

    def test_guard_and_manifest(self):
        for attr, value in (("after", ["c"]), ("project","../one"), ("action","route"), ("id","c")):
            spec = sample()
            spec["jobs"][0][attr] = value
            with self.assertRaises(ValueError):
                self.start(spec=spec)
        self.start()
        with patch.object(Company,"claim", return_value=None):
            self.assertIsNone(self.d.tick(self.p))
        self.assertIsNone(self.a.claim("host"))
        self.assertIsNone(self.a.claim("codex"))
        self.assertIsNone(self.a.claim("human", 1))
        self.assertEqual(self.d.status()["spent"], 0)
        self.run_one()
        self.d.control(self.p, "stop")
        self.assertIsNone(self.d.tick(self.p))
        self.assertEqual(self.d.status()["state"], "stopped")

    def test_draft_does_not_copy_unselected_inputs_or_run_models(self):
        self.a.put("board", {"project_note":"unselected content"})
        s = director.draft(self.c, "demo", "仅审查", [
            ("one","四层主板，带 WiFi 与电池"), ("two","FPC 转接板")])
        self.assertNotIn("unselected content", json.dumps(s))
        self.assertIn("interfaces", s["jobs"][-2]["id"])
        self.assertEqual(len(s["jobs"][-1]["after"]), 2)
        self.assertTrue(any(j["role"]=="flex" for j in s["jobs"]))
        self.assertFalse(self.advice.called)
        self.assertEqual(self.d.status()["state"],"empty")

    def test_paused_agent_does_not_block_another_project(self):
        spec=sample()
        spec["jobs"][1]["after"]=[]
        self.a.new("architect")
        self.a.member("architect", paused=True)
        self.start(spec=spec)
        self.assertEqual(self.run_one()["director"]["id"],"b")
        self.assertIsNone(self.d.tick(self.p))
        self.a.member("architect",paused=False)
        self.assertEqual(self.run_one()["director"]["id"],"a")

    def test_controls_and_history_are_bound_to_the_plan(self):
        self.start()
        with self.assertRaises(ValueError):
            self.bench.dispatch("director.watch",dict(plan=self.p))
        self.d.control(self.p, "stop")
        spec = sample()
        spec["name"] = "another"
        self.start(spec=spec)
        with self.assertRaises(ValueError):
            self.d.install(sample(),1,5)
        self.assertEqual(self.bench.dispatch("director.status",{})["name"], "another")
