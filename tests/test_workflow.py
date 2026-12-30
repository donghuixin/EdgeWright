import asyncio
import json
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from edgewright.archive import archive
from edgewright.company import Company
from edgewright.planning import samples
from edgewright.service import request
from edgewright.workflow import propose, schedule


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.c = Company(tmp.name)

    def test_selective_plan(self):
        board = samples()["board"]
        self.c.put("board", board)
        p = propose(self.c)
        selected = [i for i, t in enumerate(p["jobs"]) if t["action"] == "fit"]
        r = schedule(self.c, p["fingerprint"], selected)
        self.assertEqual(len(r["created"]), 4)
        self.assertEqual(len(self.c.status()["agents"]), 3)
        r = schedule(self.c, p["fingerprint"], selected)
        self.assertEqual(len(r["reused"]), 4)
        self.assertEqual(self.c.run()["tasks"][-1]["verdict"], "pass")
        self.c.put("board", dict(board, board_height_mm=40))
        with self.assertRaises(ValueError):
            schedule(self.c, p["fingerprint"])
        p = propose(self.c)
        self.assertEqual(len(schedule(self.c, p["fingerprint"])["created"]), 2)
        s = self.c.run()
        self.assertEqual(s["tasks"][-1]["action"], "audit")
        self.assertEqual(s["tasks"][-1]["state"], "done")

    def test_route_includes_every_page_and_physical_handoff(self):
        data = samples()
        self.c.put("bus", data["bus"])
        self.assertNotIn("route", {job["action"] for job in propose(self.c)["jobs"]})
        self.c.put("board", data["board"])
        pages = [
            {"key": key, "type": "page", "title": key}
            for key in ("eda-a", "eda-b")
        ]
        pcb = {"key": "eda-layout", "type": "pcb", "title": "layout"}
        for doc in [*pages, pcb]:
            self.c.put(doc["key"], doc)
        self.c.put("eda-index", {"documents": [*pages, pcb]})
        engineer = self.c.new("schematic")
        old_review = self.c.assign(engineer, "page_review", source="eda-a")
        latest_review = self.c.assign(engineer, "page_review", source="eda-a")
        p = propose(self.c)
        selected = [i for i, job in enumerate(p["jobs"]) if job["action"] == "route"]
        self.assertEqual(len(selected), 1)
        schedule(self.c, p["fingerprint"], selected)
        tasks = {task["id"]: task for task in self.c.status()["tasks"]}
        route = next(task for task in tasks.values() if task["action"] == "route")
        self.assertIn(latest_review, route["deps"])
        self.assertNotIn(old_review, route["deps"])
        dependencies = {(tasks[i]["action"], tasks[i]["source"]) for i in route["deps"]}
        self.assertEqual(
            dependencies,
            {
                ("blueprint", "board"), ("page_review", "eda-a"), ("page_review", "eda-b"),
                ("placement_review", "eda-layout"),
                ("place", "board"), ("fit", ""), ("corridor", "bus"),
            },
        )

    def test_native_multilayer_layout_has_review_without_synthetic_router(self):
        pcb = {"key": "eda-layout", "type": "pcb", "title": "layout"}
        self.c.put(pcb["key"], pcb)
        self.c.put("eda-index", {"documents": [pcb]})
        self.c.put("bus", samples()["bus"])
        planned = {job["action"]: job["source"] for job in propose(self.c)["jobs"]}
        self.assertEqual(planned["placement_review"], "eda-layout")
        self.assertNotIn("pcb_review", planned)
        self.assertNotIn("route", planned)

    def test_opt_in_model_and_advice(self):
        a = self.c.new("layout")
        self.c.assign(a)
        self.c.assign(a)
        with patch("edgewright.worker.advise", return_value="资料不足，需要板框。") as model:
            self.c.run()
            model.assert_not_called()
            self.c.run(model="codex", max_turns=1)
            self.assertEqual(model.call_count, 1)
            self.assertTrue(model.call_args.args[0]["skills"])
            self.assertEqual(self.c.status()["tasks"][1]["state"], "queued")
            self.c.model_turn(2)
            self.assertEqual(model.call_count, 2)
        self.assertEqual(self.c.show(2)["task"]["verdict"], "review")
        with patch("edgewright.worker.advise", side_effect=RuntimeError("model unavailable")):
            with self.assertRaises(RuntimeError):
                self.c.model_turn(self.c.assign(a))
        self.assertEqual(self.c.show(3)["task"]["state"], "failed")

    def test_proposal_requires_owner_and_baseline(self):
        self.c.put("board", samples()["board"])
        self.c.assign(self.c.new("结构"), source="board")
        r = self.c.claim()
        current = self.c.status()["inputs"]["board"]["sha256"]
        value = dict(self.c.get("board"), keepouts_mm=[[37, 1, 41, 5]])
        self.c.complete(
            r["run"],
            r["token"],
            json.dumps({"advice": "复核角落", "proposal": {"source": "board", "value": value}}),
        )
        self.assertNotIn("keepouts_mm", self.c.get("board"))
        args = dict(task=1, expected=r["run"], previous=current)
        with self.assertRaises(ValueError):
            request(self.c, "adopt", args)
        with self.assertRaises(ValueError):
            self.c.adopt(**dict(args, previous=""))
        self.assertEqual(self.c.adopt(**args)["invalidated"], [1])
        self.assertIn("keepouts_mm", self.c.get("board"))
        self.assertIsNone(self.c.show(1)["task"]["decision"])

    def test_bulk_and_multiple_units(self):
        cli = AsyncMock()
        cli.active.return_value = [{"sessionId": "x", "headless": False, "origin": "user"}]
        with self.assertRaises(ValueError):
            asyncio.run(archive(self.c, cli, "x"))
        cli.active.return_value = [{"sessionId": "x", "headless": True, "origin": "cli"}]
        state = {"current": "A"}

        def script(name, args=None, session_id=None):
            if name == "documents.js":
                return dict(
                    project="board", active="A", documents=[dict(type="page", uuid=u, title=u) for u in "AB"]
                )
            if name == "select.js":
                state["current"] = args["document"]
                return {}
            return dict(
                project="board",
                document=state["current"],
                type="page",
                summary=dict(wire_count=0),
                geometry=dict(wires=[]),
                parts=[dict(reference="U1", subpart=i, uid="u1") for i in ["1", "2"]],
                pin_map={},
            )

        cli.run_script.side_effect = script
        result = asyncio.run(archive(self.c, cli, "x", False))
        self.assertEqual(len(result["documents"]), 2)
        self.assertEqual(state["current"], "A")
        self.c.new("schematic")
        self.c.new("schematic")
        schedule(self.c, propose(self.c)["fingerprint"])
        jobs = self.c.run()["tasks"]
        self.assertNotEqual(jobs[0]["agent"], jobs[1]["agent"])
        self.assertTrue(all(t["state"] == "done" for t in jobs))
        self.assertEqual(jobs[0]["verdict"], "review")
        self.assertEqual(self.c.show(1)["evidence"]["result"]["data"]["duplicate_or_missing"], [])
