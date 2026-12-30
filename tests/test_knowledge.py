"""Exercise the local retrieval path without a real workbench, PDF or model."""

from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from edgewright.company import Company
from edgewright.knowledge import Library, location, tokens
from edgewright.service import request
from edgewright.web import Bench
from edgewright.worker import prompt


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Company(tmp.name)
        self.hub = Company(self.root.root / "projects" / "hub")
        self.flex = Company(self.root.root / "projects" / "flex")
        self.folder = self.root.root / "knowledge"
        self.index = self.folder / "index.sqlite3"

    def publish(self):
        """Build a synthetic, two-role shelf with a board-specific supplement."""
        self.folder.mkdir()
        files = self.folder / "sources"
        files.mkdir()
        with closing(sqlite3.connect(self.index)) as db:
            db.executescript("""
                CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
                CREATE TABLE documents(code TEXT PRIMARY KEY, body TEXT);
                CREATE TABLE cards(id TEXT PRIMARY KEY, body TEXT);
                CREATE VIRTUAL TABLE passages USING fts5(
                  code UNINDEXED, page UNINDEXED, body UNINDEXED, terms);
            """)
            meta = dict(format=1, version="fixture", pages=2, sparse=0, passages=2)
            db.executemany("INSERT INTO meta VALUES (?,?)", meta.items())
            for code, title, role, scope in [
                ("SIG", "跨缝回流", "routing", {}),
                ("EM", "天线净空", "rf", {}),
                ("CASE", "U99 时钟", "routing", {"projects": ["hub"]}),
            ]:
                body = ("%PDF-test-" + code).encode()
                sha = hashlib.sha256(body).hexdigest()
                (files / (sha + ".pdf")).write_bytes(body)
                doc = dict(code=code, title=title, pages=1, sha256=sha,
                           indexed=not scope, url="", **scope)
                card = dict(id=code + "-01", title=title, roles=[role], tags=title.split(),
                            when="适用工况", action="工程操作", verify="复查证据",
                            sources=[dict(code=code, pages=[1])], **scope)
                db.execute("INSERT INTO documents VALUES (?,?)", (code, json.dumps(doc)))
                db.execute("INSERT INTO cards VALUES (?,?)", (card["id"], json.dumps(card)))
                if not scope:
                    db.execute("INSERT INTO passages VALUES (?,1,?,?)",
                               (code, title + " 原文占位", " ".join(tokens(title))))
            db.commit()

    def search(self, **params):
        return request(self.hub, "knowledge.search", params)

    def test_query_role_and_project_scope(self):
        self.publish()
        self.hub.specialize("signals", "routing", "高速互连", "核对参考面")
        member = self.hub.new("signals")
        data = request(self.hub, "knowledge.index")
        self.assertEqual(data["cards"], 3)
        self.assertEqual(data["roles"]["signals"]["members"][0]["id"], member)
        self.assertEqual(data["roles"]["signals"]["count"], 2)
        self.assertEqual(location(self.hub), self.index)
        self.assertEqual(request(self.flex, "knowledge.index")["cards"], 2)
        self.assertEqual(self.search(agent=member, query="U99")["items"][0]["id"], "CASE-01")
        self.assertEqual(self.search(role="rf", query="U99")["items"], [])
        self.assertEqual(request(self.flex, "knowledge.search", {"query": "U99"})["items"], [])
        elsewhere = Company(self.root.workspace / "unrelated" / "projects" / "hub")
        self.assertFalse(location(elsewhere).exists())
        job = self.hub.assign(member, title="检查 U99")
        ticket = self.hub.claim(task=job)
        self.assertEqual(ticket["packet"]["knowledge"]["role"], "routing")

    def test_host_receives_distillation_and_references_only(self):
        self.publish()
        self.hub.put("request", {"focus": "跨缝回流"})
        job = self.hub.assign(self.hub.new("routing"), title="检查", source="request")
        preview = self.search(task=job)
        self.assertIsNone(preview["captured"])
        self.assertIn("原文占位", preview["passages"][0]["text"])
        packet = self.hub.claim("host", job)["packet"]
        captured = packet["knowledge"]
        self.assertEqual(captured, preview["preview"])
        self.assertEqual(captured["version"], "fixture")
        self.assertEqual(captured["items"][0]["id"], "SIG-01")
        self.assertEqual(captured["items"][0]["sources"][0]["pages"], [1])
        message = prompt(packet)
        self.assertIn("SIG-01", message)
        self.assertIn("卡号", message)
        self.assertNotIn("原文占位", message)
        self.assertNotIn(str(self.folder), message)

    def test_local_tool_and_specific_duty(self):
        from edgewright.planning import samples

        self.publish()
        self.hub.put("board", dict(samples()["board"], net="U99"))
        member = self.hub.new("routing")
        schematic = self.hub.assign(self.hub.new("schematic"), "blueprint")
        placement = self.hub.assign(self.hub.new("layout"), "place")
        self.hub.run()
        job = self.hub.assign(member, "route", title="检查时钟", source="board",
                              after=[schematic, placement])
        local = self.hub.claim("local", job)["packet"]
        self.assertEqual(local["knowledge"]["items"][0]["id"], "CASE-01")
        # A merged team's effective duty takes precedence over its default role.
        other = self.hub.new("routing")
        job = self.hub.assign(other, title="天线净空")
        with self.hub.db() as db:
            db.execute("INSERT INTO rd_tasks VALUES (?, 'plan', 'rf', 1)", (job,))
        packet = self.hub.claim("host", job)["packet"]
        self.assertEqual(packet["knowledge"]["role"], "rf")
        self.assertEqual(packet["knowledge"]["items"][0]["id"], "EM-01")
        self.assertEqual(self.search(task=job)["captured"], packet["knowledge"])

    def test_legacy_runs_not_backfilled_and_snapshot_is_verified(self):
        job = self.hub.assign(self.hub.new("routing"), title="U99 时钟")
        first = self.hub.claim("host", job)
        self.assertNotIn("knowledge", first["packet"])
        self.hub.complete(first["run"], first["token"], "测试交付")
        self.publish()
        old = self.search(task=job, attempt=1)
        self.assertIsNone(old["captured"])
        self.assertEqual(old["preview"]["items"][0]["id"], "CASE-01")
        self.hub.decide(job, "return", "检查时钟")
        second = self.hub.claim("host", job)
        self.assertIsNone(self.search(task=job, attempt=1)["captured"])
        self.assertEqual(self.search(task=job, attempt=2)["captured"], second["packet"]["knowledge"])
        packet_path = self.hub.root / "runs" / second["run"] / "packet.json"
        packet_path.write_text("{}", encoding="utf8")
        with self.assertRaises(ValueError):
            self.search(task=job, attempt=2)

    def test_pdf_owner_scope_and_integrity(self):
        self.publish()
        bench = Bench(self.root)
        self.assertEqual(bench.dispatch("knowledge.pdf", {"code": "CASE"}, "hub"), b"%PDF-test-CASE")
        with self.assertRaises(ValueError):
            bench.dispatch("knowledge.pdf", {"code": "CASE"}, "flex")
        with self.assertRaises(ValueError):
            request(self.hub, "knowledge.pdf", {"code": "SIG"})
        lib = Library(self.hub)
        for code in ("../team.sqlite", None, "not-a-document"):
            with self.assertRaises(ValueError):
                lib.pdf(code)
        sha = lib.docs["SIG"]["sha256"]
        (self.folder / "sources" / (sha + ".pdf")).write_bytes(b"different")
        with self.assertRaises(ValueError):
            lib.pdf("SIG")

    def test_bad_search_parameters_and_no_match(self):
        self.publish()
        for params in ({"query": "a" * 601}, {"query": "x\0y"}, {"query": 66},
                       {"task": True}, {"task": 456}, {"role": "no-role"},
                       {"agent": "no-agent"}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                self.search(**params)
        self.assertEqual([x['id'] for x in self.search(query="case-01")["items"]], ["CASE-01"])
        self.assertEqual(self.search(query="CASE-01",role="rf")["items"], [])
        self.assertIsNone(Library(self.hub).packet("routing",{"title":"糖醋排骨"},{},{}))
        unknown = self.search(query="糖醋排骨")
        self.assertEqual(unknown["items"], [])
        self.assertEqual(unknown["passages"], [])
        job = self.hub.assign(self.hub.new("rf"), title="天线")
        for n in (0, False, 3):
            with self.assertRaises(ValueError):
                self.search(task=job, attempt=n)

    def test_broken_shelf_does_not_break_claim_or_fabricate_evidence(self):
        self.folder.mkdir()
        self.index.write_bytes(b"not a database")
        job = self.hub.assign(self.hub.new("rf"), title="天线净空")
        knowledge = self.hub.claim("host", job)["packet"]["knowledge"]
        self.assertEqual(knowledge["status"], "unavailable")
        self.assertEqual(knowledge["items"], [])

    def test_video_does_not_inherit_hardware_rules(self):
        self.publish()
        job = self.hub.assign(self.hub.new("cut"), title="剪辑天线净空演示")
        self.assertNotIn("knowledge", self.hub.claim("host", job)["packet"])


if __name__ == "__main__":
    unittest.main()
