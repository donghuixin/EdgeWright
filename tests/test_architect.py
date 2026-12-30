"""Exercise project staffing through the public planner, queue and collaboration APIs."""

import tempfile
import unittest
from unittest.mock import patch

from edgewright.architect import _jobs, preview, staff
from edgewright.catalog import ROLES
from edgewright.collab import dispatch
from edgewright.company import Company
from edgewright.planning import example, samples


class ArchitectTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.c = Company(root.name)

    def apply_plan(self, text="", **options):
        plan = preview(self.c, text, **options)
        applied = staff(self.c, plan["fingerprint"], text, **options)
        self.assertEqual(applied["plan"], plan["plan"])
        self.assertEqual(set(applied["agents"]), {job["role"] for job in plan["jobs"]})
        return applied

    def test_two_layers_one_engineer_two_stages(self):
        self.c.put("board", samples()["board"])
        owners = self.apply_plan("做 2 层传感板")["agents"]
        self.assertEqual(owners["layout"], owners["routing"])
        tasks = self.c.status()["tasks"]
        placement = next(t for t in tasks if t["action"] == "place")
        routing = next(t for t in tasks if t["duty"] == "routing")
        self.assertIn(placement["id"], routing["deps"])
        self.assertEqual(routing["agent"], placement["agent"])

    def test_eight_layers_split_even_without_bus_keywords(self):
        self.c.put("board", samples()["board"])
        owners = self.apply_plan("做 8 层传感板")["agents"]
        self.assertNotEqual(owners["layout"], owners["routing"])
        status = self.c.status()
        self.assertEqual(status["rd_plan"]["complexity"], "复杂")
        self.assertNotIn("place", {t["action"] for t in status["tasks"]})
        layout = next(t for t in status["tasks"] if t["duty"] == "layout")
        routing = next(t for t in status["tasks"] if t["duty"] == "routing")
        self.assertIn(layout["id"], routing["deps"])

    def test_native_multilayer_layout_plans_review_instead_of_automatic_placement(self):
        pcb = {"key": "eda-board", "type": "pcb", "title": "本机多层板"}
        self.c.put(pcb["key"], pcb)
        self.c.put("eda-index", {"documents": [pcb]})
        self.c.put("bus", samples()["bus"])
        self.apply_plan("做 8 层传感板")
        actions = {t["action"]: t["source"] for t in self.c.status()["tasks"]}
        self.assertEqual(actions["placement_review"], "eda-board")
        self.assertNotIn("pcb_review", actions)
        self.assertNotIn("place", actions)
        self.assertNotIn("route", actions)

    def test_route_dependency_changes_replace_issued_plan(self):
        data = samples()
        self.c.put("board", data["board"])
        self.c.put("bus", data["bus"])
        self.c.put("eda-a", {"type": "page"})
        self.c.put("eda-index", {"documents": [{"type": "page", "key": "eda-a"}]})
        text = "做 2 层传感板"

        def previously_issued(*args):
            jobs, gaps = _jobs(*args)
            route = next(job for job in jobs if job["action"] == "route")
            route["after"] = [
                i for i in route["after"] if jobs[i]["action"] != "page_review"
            ]
            return jobs, gaps

        with patch("edgewright.architect._jobs", side_effect=previously_issued):
            first = self.apply_plan(text)
        self.assertFalse(preview(self.c, text)["applied"])
        new = self.apply_plan(text)
        self.assertNotEqual(first["plan"], new["plan"])
        tasks = {task["id"]: task for task in self.c.status()["tasks"]}
        route = next(task for task in tasks.values() if task["active"] and task["action"] == "route")
        self.assertEqual(
            {tasks[i]["action"] for i in route["deps"]},
            {"charter", "blueprint", "page_review", "place", "fit", "corridor"},
        )

    def test_manual_grouping_preserves_each_duty_and_tool(self):
        text = "做个 BLE PPG 采集器"
        roles = [r for g in preview(self.c, text)["groups"] for r in g["roles"]]
        self.assertTrue(
            {"analog", "rf", "schematic", "mechanical", "routing"} <= set(roles)
        )
        cross = ["schematic", "mechanical"]
        groups = [cross] + [[r] for r in roles if r not in cross]
        owners = self.apply_plan(text, groups=groups)["agents"]
        self.assertEqual(owners["mechanical"], owners["schematic"])
        self.assertNotEqual(owners["layout"], owners["routing"])
        state = self.c.status()
        agent = next(a for a in state["agents"] if a["id"] == owners["schematic"])
        spec = state["roles"][agent["role"]]
        self.assertCountEqual(spec["duties"], cross)
        self.assertEqual(
            set(spec["tools"]), {tool for r in cross for tool in ROLES[r]["tools"]}
        )
        duties = {t["duty"] for t in state["tasks"] if t["agent"] == agent["id"]}
        self.assertEqual(duties, set(cross))
        for invalid in (groups[1:], groups + [cross]):
            with self.assertRaises(ValueError):
                preview(self.c, text, groups=invalid)

    def test_architect_and_reviewer_cannot_double_as_contributors(self):
        text = "做 2 层 PCB"
        roles = [r for g in preview(self.c, text)["groups"] for r in g["roles"]]
        for role in ("architect", "review"):
            pair = [role, "layout"]
            with self.subTest(role=role), self.assertRaises(ValueError):
                preview(
                    self.c, text, groups=[pair] + [[r] for r in roles if r not in pair]
                )
        owners = self.apply_plan(text)["agents"]
        tasks = self.c.status()["tasks"]
        audit = next(t for t in tasks if t["action"] == "audit")
        self.assertEqual(audit["agent"], owners["review"])
        self.assertNotIn(
            audit["agent"], {t["agent"] for t in tasks if t["id"] in audit["deps"]}
        )
        self.assertTrue(
            {t["id"] for t in tasks if t["duty"] in {"routing", "test"}}
            <= set(audit["deps"])
        )

    def test_reapplying_same_preview_reuses_people_and_work(self):
        text = "2 层 PCB"
        first = self.apply_plan(text)
        before = self.c.status()
        self.assertTrue(preview(self.c, text)["applied"])
        second = self.apply_plan(text)
        self.assertEqual(second["created"], [])
        self.assertEqual(second["reused"], first["created"])
        after = self.c.status()
        self.assertEqual(before["agents"], after["agents"])
        self.assertEqual(before["tasks"], after["tasks"])

    def test_stale_preview_rejected_even_when_duties_are_unchanged(self):
        board = samples()["board"]
        self.c.put("board", board)
        plan = preview(self.c)
        self.c.put("board", dict(board, board_height_mm=30))
        with self.assertRaises(ValueError):
            staff(self.c, plan["fingerprint"])
        self.assertEqual(self.c.status()["tasks"], [])
        self.assertEqual(self.c.status()["agents"], [])
        self.assertTrue(self.apply_plan()["created"])

    def test_changed_brief_retires_pending_questions_and_replans_from_new_text(self):
        self.c.put("brief", {"wish": "做 2 层 PCB"})
        first = self.apply_plan()
        task = next(
            t["id"] for t in self.c.status()["tasks"] if t["duty"] == "components"
        )
        dispatch(self.c, "ask", {"task": task, "body": "传感器选哪种封装？"})
        self.c.put("brief", {"wish": "做 8 层 PCB"})
        self.assertTrue(self.c.status()["rd_plan"]["stale"])
        self.assertFalse(dispatch(self.c, "hub", {})["questions"])
        self.assertFalse(dispatch(self.c, "hub", {})["holds"])
        self.assertIsNone(self.c.claim())
        self.assertEqual(preview(self.c)["text"], "做 8 层 PCB")
        second = self.apply_plan()
        self.assertNotEqual(first["plan"], second["plan"])
        self.assertNotEqual(second["agents"]["layout"], second["agents"]["routing"])

    def test_new_eight_layer_fab_prevents_obsolete_two_layer_placement(self):
        self.c.put("board", samples()["board"])
        old = self.apply_plan()
        placement = next(
            t["id"] for t in self.c.status()["tasks"] if t["action"] == "place"
        )
        self.c.put("fab", dict(samples()["fab"], layers=8))
        state = self.c.run()
        retired = next(t for t in state["tasks"] if t["id"] == placement)
        self.assertEqual(retired["attempt"], 0)
        self.assertFalse(retired["active"])
        self.assertTrue(state["rd_plan"]["stale"])
        new = self.apply_plan()
        self.assertNotEqual(old["plan"], new["plan"])
        self.assertNotEqual(new["agents"]["layout"], new["agents"]["routing"])
        active_actions = {t["action"] for t in self.c.status()["tasks"] if t["active"]}
        self.assertIn("dfm", active_actions)
        self.assertNotIn("place", active_actions)

    def test_answered_consultation_does_not_block_restaffing(self):
        text = "做 2 层 PCB"
        first = self.apply_plan(text)
        task = next(t["id"] for t in self.c.run()["tasks"] if t["duty"] == "components")
        question = dispatch(
            self.c,
            "ask",
            {
                "task": task,
                "target": first["agents"]["schematic"],
                "body": "供电是多少？",
            },
        )
        ticket = self.c.claim(task=question["child"])
        self.c.complete(ticket["run"], ticket["token"], "供电 1.8 V，需复核容差。")
        self.assertFalse(dispatch(self.c, "hub", {})["questions"])
        second = self.apply_plan(text, mode="split")
        self.assertNotEqual(first["plan"], second["plan"])
        self.assertNotEqual(second["agents"]["layout"], second["agents"]["routing"])
        self.assertFalse(self.c.show(task)["task"]["active"])
        self.assertIn("1.8 V", self.c.show(question["child"])["task"]["summary"])

    def test_independent_manual_dependencies_still_prevent_restaffing(self):
        text = "做 2 层 PCB"
        old = self.apply_plan(text)
        self.c.assign(old["agents"]["components"], "consult", after=[old["created"][0]])
        plan = preview(self.c, text, mode="split")
        with self.assertRaises(ValueError):
            staff(self.c, plan["fingerprint"], text, mode="split")
        self.assertEqual(self.c.status()["rd_plan"]["plan"], old["plan"])

    def test_selection_only_runs_small_independent_team(self):
        self.c.put("selection", example("selection"))
        members = self.apply_plan("只做元器件选型")["agents"]
        self.assertEqual(set(members), {"architect", "components", "review"})
        self.assertEqual(len(set(members.values())), 3)
        tasks = self.c.run()["tasks"]
        self.assertEqual(
            [t["action"] for t in tasks], ["charter", "select_parts", "audit"]
        )
        self.assertTrue(all(t["state"] == "done" for t in tasks))
        self.assertEqual(tasks[1]["verdict"], "review")
        self.assertIn(tasks[1]["id"], tasks[2]["deps"])

    def test_new_selection_replaces_advisory_even_with_same_engineers(self):
        first = self.apply_plan("做 2 层 PCB")
        consult = next(t for t in self.c.status()["tasks"] if t["duty"] == "components")
        self.assertEqual(consult["action"], "consult")
        self.c.put("selection", example("selection"))
        self.assertTrue(self.c.status()["rd_plan"]["stale"])
        self.assertFalse(self.c.show(consult["id"])["task"]["active"])
        second = self.apply_plan()
        self.assertEqual(first["agents"], second["agents"])
        self.assertNotEqual(first["plan"], second["plan"])
        task = next(
            t
            for t in self.c.run()["tasks"]
            if t["active"] and t["duty"] == "components"
        )
        self.assertEqual(
            (task["action"], task["source"]), ("select_parts", "selection")
        )
        self.assertEqual(task["verdict"], "review")

    def test_filling_expected_selection_reuses_tasks_and_refreshes_waiting(self):
        first = self.apply_plan("做 2 层 PCB，包含器件选型")
        before = preview(self.c)
        pending = next(
            t for t in self.c.run()["tasks"] if t["action"] == "select_parts"
        )
        self.assertIn("selection", pending["waiting"])
        self.c.put("selection", example("selection"))
        after = preview(self.c)
        self.assertTrue(after["applied"])
        self.assertNotEqual(before["fingerprint"], after["fingerprint"])
        self.assertFalse(any("selection" in gap for gap in after["gaps"]))
        self.assertFalse(
            next(j["waiting"] for j in after["jobs"] if j["action"] == "select_parts")
        )
        self.assertEqual(
            [j["after"] for j in before["jobs"]], [j["after"] for j in after["jobs"]]
        )
        self.assertEqual(self.apply_plan()["reused"], first["created"])
        self.c.run()
        self.assertEqual(self.c.show(pending["id"])["task"]["verdict"], "review")
        # A revision to this same source invalidates the result, not the staffing.
        change = self.c.put(
            "selection", dict(example("selection"), revision_note="复核温度范围")
        )
        self.assertIn(pending["id"], change["invalidated"])
        self.assertEqual(self.apply_plan()["reused"], first["created"])

    def test_eda_review_source_change_is_material_but_page_revision_is_not(self):
        for key in ("eda-a", "eda-b"):
            self.c.put(key, {"type": "page", "title": key})
        self.c.put("eda-index", {"documents": [{"type": "page", "key": "eda-a"}]})
        first = self.apply_plan()
        self.c.put("eda-a", {"type": "page", "title": "电源页"})
        self.assertEqual(self.apply_plan()["reused"], first["created"])
        self.c.put("eda-index", {"documents": [{"type": "page", "key": "eda-b"}]})
        self.assertTrue(self.c.status()["rd_plan"]["stale"])
        self.apply_plan()
        pages = [
            t["source"]
            for t in self.c.status()["tasks"]
            if t["active"] and t["action"] == "page_review"
        ]
        self.assertEqual(pages, ["eda-b"])

    def test_full_team_with_optional_record_and_cut(self):
        for source, value in samples().items():
            self.c.put(source, value)
        plain = preview(self.c, "做 8 层 PCB，不需要视频")
        self.assertTrue(
            {"cut", "record"}.isdisjoint(job["role"] for job in plain["jobs"])
        )
        owners = self.apply_plan("做 8 层 PCB，制作录屏和剪辑视频")["agents"]
        self.assertEqual(set(owners), set(ROLES))
        tasks = self.c.status()["tasks"]
        shots = next(t for t in tasks if t["action"] == "shotlist")
        cut = next(t for t in tasks if t["action"] == "timeline")
        self.assertEqual(shots["agent"], owners["record"])
        self.assertEqual(cut["agent"], owners["cut"])
        self.assertIn(shots["id"], cut["deps"])
        engineering = {
            t["id"] for t in tasks if t["duty"] in {"schematic", "layout", "routing"}
        }
        self.assertTrue(engineering <= set(shots["deps"]))
