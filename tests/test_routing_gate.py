import asyncio
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from edgewright.archive import _commit_archive
from edgewright.collab import dispatch
from edgewright.company import Company
from edgewright.native_handoff import managed_workspace, native_write_guard
from edgewright.planning import samples
from edgewright.service import native
from edgewright_mcp.transaction import snapshot_fingerprint


class RoutingGateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.team = Company(folder.name)
        data = samples()
        self.team.put("board", data["board"])
        self.team.put("bus", data["bus"])
        self.schematic = self.team.new("schematic")
        self.layout = self.team.new("layout")
        self.router = self.team.new("routing")

    def task(self, ident):
        return next(row for row in self.team.status()["tasks"] if row["id"] == ident)

    def test_review_only_snapshot_stops_place_and_route_but_allows_page_review(self):
        page = self.page("pending")
        self.team.put("eda-index", dict(project="board-a", documents=[page], review_only=True, review_note="实物待核"))
        check = self.team.assign(self.schematic, "page_review", source=page["key"])
        place = self.team.assign(self.layout, "place")
        route = self.team.assign(self.router, "route", after=[place])
        self.team.run()
        self.assertEqual(self.task(check)["state"], "done")
        for task in (place, route):
            self.assertIn("实物待核", self.task(task)["waiting"])
            self.assertIsNone(self.team.claim("local", task=task))
        for field in ("move_parts", "add_tracks", "add_vias", "rebuild_copper"):
            with self.assertRaisesRegex(ValueError, "实物待核"):
                native_write_guard(self.team, "pcb", {field: [1]}, "other-pcb")

    def test_import_is_not_a_release_and_keeps_prior_evidence(self):
        page = self.page("pending")
        snap = dict(self.team.get(page["key"]), title="Input")
        self.team.put(page["key"], snap)
        page.update(title="Input")
        index = dict(project="board-a", documents=[page], review_only=True, review_note="实物待核",
                     source_revision="v1", verified_native_export_sha256="previous")
        self.team.put("eda-index", index)
        task = self.team.assign(self.schematic, "page_review", source=page["key"])
        self.team.run()
        delivery = self.task(task)["run"]
        def capture(snapshot, errors=None, project="board-a"):
            result = dict(project=project, documents=[], errors=errors or [])
            doc = dict(page, key="eda-import", hash=snapshot["snapshot_hash"])
            return _commit_archive(self.team, result, [(doc,snapshot)])
        self.assertEqual(capture(snap),index)
        with self.assertRaisesRegex(ValueError, "归档不完整"):
            capture(snap, ["timeout"])
        with self.assertRaisesRegex(ValueError, "核对项目"):
            capture(snap, project="board-b")
        self.assertEqual(self.team.get("eda-index"), index)
        updated = dict(snap, parts=[{"reference":"C1"}])
        updated["snapshot_hash"] = snapshot_fingerprint(updated)
        current = capture(updated)
        self.assertTrue(current["review_only"])
        self.assertNotIn("verified_native_export_sha256", current)
        self.assertNotEqual(current["documents"][0]["key"],page["key"])
        self.assertEqual(self.team.get(page["key"]), snap)
        self.assertEqual(self.task(task)["run"],delivery)
        with self.assertRaisesRegex(ValueError, "实物待核"):
            native_write_guard(self.team, "pcb", {"move_parts":[1]}, None)

    def page(self, ident, *, invalid=False):
        snap = dict(project="board-a", document=ident, type="page",
                    parts=[{"reference": "" if invalid else "U1"}], pin_map={},
                    summary={"wire_count": 0}, geometry={"wires": []})
        snap["snapshot_hash"] = snapshot_fingerprint(snap)
        self.team.put("eda-" + ident, snap)
        return dict(type="page", key="eda-" + ident, uuid=ident, hash=snap["snapshot_hash"])

    def pcb(self):
        snap = {
            "type": "pcb", "project": "board-a", "document": "pcb-one",
            "parts": [{"id": "component", "reference": "U1", "footprint": "QFN",
                       "x_mm": 8, "y_mm": 5, "layer": 1, "rotation": 0}],
            "geometry": {"pads": [{"id": "pad", "reference": "U1", "x_mm": 8,
                                   "y_mm": 5, "net": "GND"}], "tracks": []},
            "summary": {"pad_count": 1, "pin_read_errors": 0, "ratline_count": 1},
        }
        snap["snapshot_hash"] = snapshot_fingerprint(snap)
        self.team.put("eda-pcb-one", snap)
        return dict(type="pcb", key="eda-pcb-one", uuid="pcb-one", hash=snap["snapshot_hash"])

    def test_manual_route_waits_for_schematic_and_layout(self):
        route = self.team.assign(self.router, "route")
        self.assertIn("缺少同版原理图", self.task(route)["route_waiting"])
        self.assertIsNone(self.team.claim("local", task=route))
        review = self.team.assign(self.schematic, "blueprint")
        gated = self.team.assign(self.router, "route", after=[review])
        self.team.run()
        self.assertIn("缺少同版布局", self.task(gated)["route_waiting"])
        self.assertIsNone(self.team.claim("local", task=gated))

    def test_failed_page_allows_placement_and_blocks_routing_until_all_pages_signed(self):
        first = self.page("a")
        second = self.page("b", invalid=True)
        pcb = self.pcb()
        self.team.put("eda-index", dict(project="board-a", documents=[first, second, pcb]))
        a = self.team.assign(self.schematic, "page_review", source="eda-a")
        b = self.team.assign(self.schematic, "page_review", source="eda-b")
        place = self.team.assign(self.layout, "place")
        layout_review = self.team.assign(self.layout, "placement_review", source=pcb["key"])
        route = self.team.assign(self.router, "route", after=[a, b, place, layout_review])
        self.team.run()
        self.assertEqual(self.task(place)["verdict"], "pass")
        self.assertEqual(self.task(b)["verdict"], "block")
        self.team.decide(a, "accept", expected=self.task(a)["run"])
        self.assertIn(f"原理图复核 #{b} 未通过", self.task(route)["waiting"])
        self.assertIsNone(self.team.claim("local", task=route))

        second = self.page("b")
        self.team.put("eda-index", dict(project="board-a", documents=[first, second, pcb]))
        self.team.run()
        self.assertIn(f"原理图复核 #{b} 待签收", self.task(route)["waiting"])
        self.team.decide(b, "accept", expected=self.task(b)["run"])
        self.assertIn(f"布局复核 #{layout_review} 待签收", self.task(route)["waiting"])
        self.team.decide(layout_review, "accept", expected=self.task(layout_review)["run"])
        self.team.run()
        self.assertEqual(self.task(route)["state"], "done")
        self.page("b", invalid=True)
        self.assertEqual(self.task(route)["state"], "queued")
        self.assertIn("归档已变化", self.task(route)["waiting"])

    def test_workbench_copper_patches_cannot_bypass_review(self):
        board = self.pcb()
        pcb = dict(expected=board["hash"], patch={"add_tracks": [{"net": "GND"}]})
        # The backend constructor resolves the native executable before operate runs.
        with (patch("edgewright.service.CliLcedaBackend", autospec=True),
              patch("edgewright.service.operate", new_callable=AsyncMock) as run):
            with self.assertRaisesRegex(ValueError, "缺少同版嘉立创工程归档"):
                asyncio.run(native(self.team, "pcb", pcb))
            run.assert_not_called()
            place = dict(expected="board-baseline", patch={"move_parts": [{"reference": "U1"}]})
            asyncio.run(native(self.team, "pcb", place))
            run.assert_awaited_once()
            run.reset_mock()
            page = self.page("a")
            self.team.put("eda-index", dict(project="board-a", documents=[page, board]))
            review = self.team.assign(self.schematic, "page_review", source="eda-a")
            layout = self.team.assign(self.layout, "placement_review", source=board["key"])
            self.team.run()
            with self.assertRaisesRegex(ValueError, "待签收"):
                asyncio.run(native(self.team, "pcb", pcb))
            run.assert_not_called()
            self.team.decide(review, "accept", expected=self.task(review)["run"])
            with self.assertRaisesRegex(ValueError, "布局复核"):
                asyncio.run(native(self.team, "pcb", pcb))
            with self.assertRaisesRegex(ValueError, "布局复核"):
                native_write_guard(managed_workspace(self.team.workspace), "pcb", pcb["patch"], pcb["expected"])
            run.assert_not_called()
            self.team.decide(layout, "accept", expected=self.task(layout)["run"])
            asyncio.run(native(self.team, "pcb", pcb))
            run.assert_awaited_once()
            run.reset_mock()
            original = self.team.get(board["key"])
            copper = dict(original, geometry={**original["geometry"], "tracks": [{"id": "new"}]})
            copper["snapshot_hash"] = snapshot_fingerprint(copper)
            native_write_guard(self.team, "pcb", pcb["patch"], copper["snapshot_hash"])(copper)
            moved = dict(copper, parts=[dict(copper["parts"][0], x_mm=5)])
            moved["snapshot_hash"] = snapshot_fingerprint(moved)
            with self.assertRaisesRegex(ValueError, "布局或焊盘已变化"):
                native_write_guard(self.team, "pcb", pcb["patch"], moved["snapshot_hash"])(moved)
            with self.assertRaisesRegex(ValueError, "单独提交布铜补丁"):
                native_write_guard(self.team, "pcb", {**pcb["patch"], "move_parts": [{}]}, pcb["expected"])

            async def write_then_report_drift(*_, before_write, **kwargs):
                before_write({"type": "page", "project": "board-a", "document": "a"})
                raise RuntimeError("回读不一致")

            run.side_effect = write_then_report_drift
            schematic = dict(expected=page["hash"], patch={"wires": [{}]})
            with self.assertRaisesRegex(RuntimeError, "回读不一致"):
                asyncio.run(native(self.team, "schematic", schematic))
            self.assertEqual(self.task(review)["state"], "queued")
            with self.assertRaisesRegex(ValueError, "原理图已修改"):
                asyncio.run(native(self.team, "pcb", pcb))

    def test_schematic_change_detected_on_read_revokes_copper_permission(self):
        board, page = self.pcb(), self.page("a")
        self.team.put("eda-index", dict(project="board-a", documents=[page, board]))
        check = self.team.assign(self.schematic, "page_review", source=page["key"])
        layout = self.team.assign(self.layout, "placement_review", source=board["key"])
        self.team.run()
        for ident in (check, layout):
            self.team.decide(ident, "accept", expected=self.task(ident)["run"])
        saved = self.team.get(page["key"])
        params = {"session": "test"}
        new = dict(saved, snapshot_hash="manually-modified")
        with (patch("edgewright.service.CliLcedaBackend", autospec=True),
              patch("edgewright.service.operate", AsyncMock(side_effect=[saved, new])),
              patch("edgewright.service.render_page", AsyncMock(return_value="Page"))):
            asyncio.run(native(self.team, "snapshot", params))
            self.assertFalse(self.team.get("eda-index").get("schematic_changed"))
            asyncio.run(native(self.team, "snapshot", params))
        with self.assertRaisesRegex(ValueError, "原理图已修改"):
            native_write_guard(self.team, "pcb", {"add_vias": [{}]}, board["hash"])

    def test_technical_pass_does_not_bypass_an_open_joint_review(self):
        review = self.team.assign(self.schematic, "blueprint")
        placement = self.team.assign(self.layout, "place")
        reviewers = [self.team.new("review"), self.team.new("mechanical")]
        self.team.run()
        votes = dispatch(self.team, "panel", {"task": placement, "reviewers": reviewers})["created"]
        route = self.team.assign(self.router, "route", after=[review, placement])
        self.assertIn("联合评审未通过", self.task(route)["waiting"])
        self.assertIsNone(self.team.claim("local", task=route))
        ticket = self.team.claim("host", task=votes[0])
        self.team.complete(ticket["run"], ticket["token"], '{"vote":"approve","advice":"已复核"}')
        self.assertIsNone(self.team.claim("local", task=route))
        ticket = self.team.claim("host", task=votes[1])
        self.team.complete(ticket["run"], ticket["token"], '{"vote":"approve","advice":"已复核"}')
        self.assertIsNotNone(self.team.claim("local", task=route))


if __name__ == "__main__":
    unittest.main()
