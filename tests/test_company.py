from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from edgewright.catalog import ACTIONS, ROLES, ROOT, SKILLS, skills_for
from edgewright.company import Company
from edgewright.planning import demo, samples, suggest, wish


class TeamTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.c = Company(self.path)

    def test_skills_aliases_and_identity(self):
        self.assertEqual({s for r in ROLES.values() for s in r["skills"]}, set(SKILLS))
        self.assertEqual({a for r in ROLES.values() for a in r["tools"]}, set(ACTIONS) - {"consult"})
        for spec in ROLES.values():
            self.assertTrue(all(s["text"] for s in skills_for(spec)))
        self.assertEqual(self.c.new("结构工程师"), "mechanical")
        self.assertEqual(self.c.new("LAYOUT工程师"), "layout")
        self.assertEqual(self.c.new("layout"), "layout-2")
        self.c.specialize("thermal", "结构", "热设计", "核对散热界面")
        a = self.c.new("热设计")
        self.c.member(a, note="热源 A")
        self.assertEqual(Company(self.path).status()["agents"][-1]["memory"], "热源 A")
        self.assertEqual(self.c.roles()[a]["tools"], ROLES["mechanical"]["tools"])
        with self.assertRaises(ValueError):
            self.c.assign(a, "bom")
        with self.assertRaises(ValueError):
            self.c.specialize("ceo", "layout", "CEO", "不允许")
        with self.assertRaises(ValueError):
            self.c.put("../oops", {})

    def test_full(self):
        demo(self.c, "full")
        s = self.c.run(6)
        self.assertEqual(len(s["agents"]), len(ROLES))
        self.assertEqual(set(a["id"] for a in s["agents"]), set(t["agent"] for t in s["tasks"]))
        ts = {t["action"]: t for t in s["tasks"]}
        self.assertTrue(
            all(t["state"] == "done" for t in s["tasks"] if t["action"] != "route"),
            s["tasks"],
        )
        self.assertEqual(ts["route"]["state"], "queued")
        self.assertIn(f"#{ts['corridor']['id']}", ts["route"]["waiting"])

        def result(k):
            return self.c.show(ts[k]["id"])["evidence"]["result"]["data"]

        self.assertEqual(len(result("audit")["blocked"]), 6)
        self.assertEqual(len(result("firmware")["files"]), 3)
        self.assertEqual(result("alignment")["parts"]["CN1"]["residual_mm"], 2.6)
        with self.assertRaises(ValueError):
            self.c.decide(ts["audit"]["id"], "accept")
        with self.assertRaises(ValueError):
            self.c.decide(ts["route"]["id"], "accept")
        before = ts["link"]["run"]
        changed = self.c.put("board", dict(self.c.get("board"), board_height_mm=30))
        self.assertNotIn(ts["link"]["id"], changed["invalidated"])
        self.assertIn(ts["audit"]["id"], changed["invalidated"])
        self.assertEqual(self.c.show(ts["link"]["id"])["task"]["run"], before)
        with self.assertRaises(ValueError):
            demo(self.c, "solo")

    def test_pair_change_and_history(self):
        demo(self.c, "pair")
        first = self.c.run()["tasks"]
        self.c.decide(3, "accept", expected=first[2]["run"])
        board = self.c.get("board")
        self.assertFalse(self.c.put("board", board)["invalidated"])
        board["keepouts_mm"] = [[3, 10, 6, 15]]
        self.assertEqual(self.c.put("board", board)["invalidated"], [1, 2, 3])
        self.assertIsNone(self.c.status()["tasks"][2]["decision"])
        new = self.c.run()["tasks"]
        self.assertEqual(new[2]["verdict"], "block")
        self.assertEqual(self.c.show(3, 1)["task"]["verdict"], "pass")
        self.assertEqual(len(self.c.show(3)["history"]), 2)
        with self.assertRaises(ValueError):
            self.c.decide(3, "accept", expected=first[2]["run"])
        self.assertEqual(self.c.decide(2, "return", "避让")["invalidated"], [2, 3])

    def test_missing_failed_and_retry(self):
        agent = self.c.new("layout")
        self.c.assign(agent, "place")
        self.assertTrue(self.c.run()["tasks"][0]["waiting"])
        self.c.put("board", {})
        self.assertEqual(self.c.run()["tasks"][0]["state"], "failed")
        self.c.decide(1, "retry")
        self.c.put("board", samples()["board"])
        self.assertEqual(self.c.run()["tasks"][0]["verdict"], "pass")
        with self.assertRaises(ValueError):
            self.c.assign(agent, "place", after=[20])

    def test_leases_and_resource(self):
        for role in ["layout", "mechanical"]:
            self.c.new(role)
            self.c.assign(role, resource="pcb")
        with ThreadPoolExecutor(4) as pool:
            tickets = [t for t in pool.map(lambda _: Company(self.path).claim(), range(4)) if t]
        self.assertEqual(len(tickets), 1)
        r = tickets[0]
        self.assertTrue(self.c.heartbeat(r["run"], r["token"]))
        with self.assertRaises(ValueError):
            self.c.complete(r["run"], "forged", "pass")
        with self.c.db() as db:
            db.execute("UPDATE runs SET until=0")
        self.assertEqual(self.c.status()["tasks"][0]["state"], "failed")
        with self.assertRaises(ValueError):
            self.c.complete(r["run"], r["token"], "late")
        self.assertEqual(self.c.claim()["packet"]["task"]["id"], 2)

    def test_process_and_model_contract(self):
        self.c.new("layout")
        self.c.member("layout", paused=True, note="J1 贴左边")
        self.c.assign("layout", title="提案", source="board")
        self.c.put("board", samples()["board"])
        self.assertIsNone(self.c.claim())
        self.c.member("layout", paused=False)
        args = [sys.executable, "-m", "edgewright", "claim", "-w", str(self.path), "--json"]
        procs = [subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE) for _ in range(2)]
        won = [r for r in (json.loads(p.communicate(timeout=30)[0]) for p in procs) if "token" in r]
        self.assertEqual(len(won), 1)
        r = won[0]
        self.assertEqual(r["packet"]["agent"]["memory"], "J1 贴左边")
        self.assertEqual(len(r["packet"]["skills"]), 3)
        with self.assertRaises(ValueError):
            self.c.put("board", {})
        done = self.c.complete(r["run"], r["token"], '{"decision":"accept","verdict":"pass"}')
        self.assertEqual(done["verdict"], "review")
        self.assertIsNone(self.c.show(1)["task"]["decision"])
        with self.assertRaises(ValueError):
            self.c.complete(r["run"], r["token"], "replay")

    def test_corrupt_and_self_review(self):
        demo(self.c, "solo")
        agent = self.c.new("review")
        audit = self.c.assign(agent, "audit", after=[1])
        with self.assertRaises(ValueError):
            self.c.assign(agent, "audit", after=[audit])
        task = self.c.run()["tasks"][0]
        result = self.c.root / "runs" / task["run"] / "result.json"
        result.write_text("{}", "utf8")
        with self.assertRaises(ValueError):
            self.c.decide(audit, "accept")
        self.c.decide(audit, "return", "检查")
        self.assertEqual(self.c.run()["tasks"][-1]["state"], "failed")

    def test_wish(self):
        txt = "设计一块 42×28 mm 蓝牙采集板，低功耗，外壳限高 3mm"
        self.assertIn("rf", suggest(txt))
        w = wish(self.c, txt)
        self.assertIn("mechanical", w["team"])
        self.assertEqual(len(self.c.status()["inputs"]), 1)
        self.c.run()
        r = self.c.claim()
        self.assertTrue(r["packet"]["upstream"])
        self.assertEqual(r["packet"]["inputs"]["wish-1"]["wish"], txt)
        second = wish(self.c, "只要结构", ["mechanical"])
        self.assertEqual(second["team"], {"mechanical": "mechanical"})
        self.assertNotEqual(w["input"], second["input"])


if __name__ == "__main__":
    unittest.main()
