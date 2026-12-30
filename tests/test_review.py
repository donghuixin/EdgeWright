"""Only temporary projects, local HTTP and small in-memory native board fixtures."""
import http.client
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from threading import Thread

from edgewright.company import Company
from edgewright.epcb import parse_epcb
from edgewright.review import Review, digest, members
from edgewright.web import make_server


def archive(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
        for name, content in files.items():
            out.writestr(name, content)
    return buf.getvalue()


def pcb(x=40, end=165, net="SIG", with_via=False):
    """One pad, a trace and one alternate via on a 200 by 100 mil test board."""
    rows = []

    def row(kind, token=None, **fields):
        head = {"type": kind}
        if token is not None:
            head["id"] = json.dumps(token) if isinstance(token, list) else token
        rows.append(json.dumps(head) + "||" + json.dumps(fields) + "|")

    row("DOCHEAD", docType="FOOTPRINT", uuid="fp")
    row("PAD", "p", layerId=1, num="1", centerX=0, centerY=0,
        defaultPad={"padType": "RECT", "width": 8, "height": 6})
    row("DOCHEAD", docType="PCB", uuid="pcb")
    row("META", "META", title="Prototype")
    for i, kind in [(1, "TOP"), (15, "SIGNAL"), (16, "SIGNAL"), (2, "BOTTOM")]:
        row("LAYER", ["LAYER", i], layerType=kind, use=True)
    row("LAYER_PHYS", ["LAYER_PHYS", 1], thickness=1.6)
    row("POLY", "outline", layerId=11, path=[0, 0, "L", 200, 0, 200, -100, 0, -100, 0, 0])
    row("COMPONENT", "r", layerId=1, x=x, y=-50, angle=0)
    for k, value in [("Designator", "R1"), ("Footprint", "fp"), ("Value", "100R")]:
        row("ATTR", k, parentId="r", **{"key": k, "value": value})
    row("PAD_NET", ["PAD_NET", "r", "1", "p"], padNet=net)
    row("LINE", "wire", layerId=1, startX=40, startY=-50, endX=end, endY=-50,
        width=4, netName="CLK_50M")
    if with_via:
        row("VIA", "v1", centerX=end, centerY=-50, holeDiameter=6,
            viaDiameter=12, netName="GND")
    row("POUR", "g", layerId=15, netName="GND")
    row("POURED", ["POURED", "g"], pourFill=[{
        "strokeWidth": 0,
        "fill": True,
        # Ground plane has a 30 mil opening under a 125 mil signal route.
        "path": [[0, 0, "L", 20, 0, 20, -10, 0, -10, 0, 0],
                 [8, -2, "L", 11, -2, 11, -8, 8, -8, 8, -2]],
    }])
    return "\n".join(rows).encode()


PCB = "pcb/Board.epcb2"
SCHEMATIC = "sch/Project/Overview.esch2"
SCHEMATIC_BODY = b'{"type":"DOCHEAD"}||{"docType":"SCH_PAGE","uuid":"top"}|'
FILES = {"Board.eprj3": b'{"name":"fixture"}', PCB: pcb(), SCHEMATIC: SCHEMATIC_BODY}


def publish(c):
    review = Review(c)
    board = parse_epcb(FILES[PCB])
    geom = review.store(json.dumps(board).encode())
    ref = review.store(archive(FILES))
    steps = ("placement", "routing", "pour")
    config = {
        "variants": {"rev": {"label": "Rev A", "checkpoints": {
            stage: {"file": ref, "geometry": geom} for stage in steps
        }}},
        "steps": {stage: {"downstream": list(steps[idx + 1:]) + ["drc"]}
                  for idx, stage in enumerate(steps)},
    }
    review.manifest.write_text(json.dumps(config), encoding="utf8")
    return review, ref


class ReviewUnitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.c = Company(temp.name)
        self.review, self.base = publish(self.c)

    def restore(self, **params):
        return self.review.dispatch("restore", dict({
            "stage": "routing", "variant": "rev", "focus": "CLK_50M",
            "reason": "Inspect discontinuity", "expected": self.base
        }, **params))

    def capture(self, branch, **params):
        return self.review.dispatch("capture", dict({
            "branch": branch["id"], "expected": branch["snapshots"][-1]["file"],
            "reason": "Rework trace"
        }, **params))

    def test_native_units_and_ground_opening(self):
        g = parse_epcb(pcb())
        self.assertEqual((g["width"], g["height"], g["layers"]), (5.08, 2.54, 4))
        self.assertEqual(g["pads"][0][:6], [1, "SIG", "R1", "1", 1.016, 1.27])
        self.assertEqual(g["gapSummary"]["CLK_50M"],
                         {"total_mm": 3.175, "uncovered_mm": 0.762})
        self.assertEqual(g["gapSegments"], [["CLK_50M", 1, 2, 2.032, 1.27, 2.794, 1.27]])
        self.assertEqual(parse_epcb(pcb(end=70))["gapSegments"], [])

    def test_archive_rejects_unregistered_documents(self):
        for key in ("../other.epcb2", "/other.epcb2", "C:/other.epcb2", "part/../test.esch2",
                    "part\\..\\Board.esch2", "other.txt", "part./test.ecfg", "PCB/board.epcb2",
                    "second.eprj3", "part//other.esch2"):
            with self.subTest(filename=key), self.assertRaises(ValueError):
                members(archive({**FILES, key: b"content"}))
        with self.assertRaises(ValueError):
            members(archive({PCB: b"empty"}))
        with self.assertRaises(ValueError):
            members(archive({**FILES, **{f"p{i}.esch2": b"empty" for i in range(201)}}))

    def test_unknown_checkpoint_and_stale_request_do_not_fork(self):
        for args in ({"stage": "unknown"}, {"variant": "other"}, {"reason": ""},
                     {"parent": "missing"}, {"expected": digest(b"stale")}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.restore(**args)
        self.assertEqual(self.review.dispatch("index", {})["branches"], [])
        self.assertFalse((self.review.dir / "work").exists())
        self.assertEqual(self.c.status()["tasks"], [])

    def test_rework_and_dependent_review(self):
        self.c.new("layout")
        self.c.new("routing")
        self.c.new("review")
        for stage, specialist in (("placement", "layout"), ("routing", "routing"), ("pour", "routing")):
            with self.subTest(stage=stage):
                branch = self.restore(stage=stage, assign=True)
                status = self.c.status()
                tasks = {t["id"]: t for t in status["tasks"]}
                analysis, audit = (tasks[branch[k]] for k in ("task", "review"))
                self.assertEqual(analysis["agent"], specialist)
                self.assertEqual(audit["agent"], "review")
                self.assertEqual(audit["deps"], [analysis["id"]])
                self.assertTrue(audit["waiting"])
                self.assertEqual(analysis["state"], "queued")
                self.assertIsNone(analysis["decision"])
                self.assertEqual(audit["source"], analysis["source"])
                context = self.c.get(analysis["source"])
                self.assertEqual(context["branch"], branch["id"])
                self.assertEqual(context["focus"], "CLK_50M")
                self.assertEqual(context["expected"], self.base)
                self.assertIn("drc", context["needs_review"])
                self.assertEqual(Path(context["path"]), Path(branch["path"]))

    def test_unavailable_reviewer_leaves_no_fork_or_task(self):
        self.c.new("layout")
        self.c.new("review")
        self.c.member("review", paused=True)
        with self.assertRaises(ValueError):
            self.restore(stage="placement", assign=True)
        self.assertEqual(self.review.dispatch("index", {})["branches"], [])
        self.assertFalse(list((self.review.dir / "work").glob("*")))
        self.assertEqual(self.c.status()["tasks"], [])
        self.assertEqual(self.c.status()["inputs"], {})

    def test_new_version_invalidates_deliveries_but_retains_history(self):
        self.c.new("routing")
        self.c.new("review")
        branch = self.restore(assign=True)
        for task in (branch["task"], branch["review"]):
            job = self.c.claim(task=task)
            self.assertIsNotNone(job)
            self.c.complete(job["run"], job["token"], "Fixture assessment")
        completed = self.c.status()["tasks"]
        self.assertEqual([t["state"] for t in completed], ["done", "done"])
        (Path(branch["path"]).parent / PCB).write_bytes(pcb(end=70))
        fork = self.capture(branch)
        head = fork["snapshots"][-1]
        todo = self.c.status()["tasks"]
        self.assertEqual([t["state"] for t in todo], ["queued", "queued"])
        self.assertTrue(todo[1]["waiting"])
        for previous, task in zip(completed, todo):
            old = self.c.show(task["id"], attempt=1)
            self.assertEqual(old["evidence"]["sha256"], previous["sha256"])
            context = self.c.get(task["source"])
            self.assertEqual(context["version"], 2)
            self.assertEqual(context["expected"], head["file"])
            self.assertFalse(context["delta"]["zones_changed"])
            self.assertEqual(context["delta"]["nets"], ["CLK_50M"])

    def test_snapshot_roundtrip_and_isolated_forks(self):
        a = self.restore()
        source = self.review.asset(self.base)
        f = Path(a["path"]).parent / PCB
        self.assertEqual(f.read_bytes(), FILES[PCB])
        with self.assertRaises(ValueError):
            self.capture(a)
        change = pcb(x=220, end=70, net="NEW", with_via=True)
        f.write_bytes(change)
        b = self.capture(a)
        self.assertEqual(len(b["snapshots"]), 2)
        version = b["snapshots"][-1]
        self.assertEqual(version["edited"], [PCB])
        delta = version["delta"]
        self.assertEqual(delta["moved"], ["R1"])
        self.assertEqual(delta["outside"], ["R1"])
        self.assertTrue(delta["pin_net_change"])
        self.assertEqual(delta["nets"], ["CLK_50M", "GND"])
        self.assertEqual((delta["removed_segments"], delta["added_segments"]), (1, 2))
        self.assertNotEqual(version["file"], self.base)
        self.assertNotEqual(version["geometry"], a["snapshots"][0]["geometry"])
        updated = json.loads(self.review.asset(version["geometry"]))
        self.assertEqual(updated["sha256"], digest(change))
        self.assertEqual(updated["gapSegments"], [])
        self.assertIn("DRC", version["check"])
        f.write_bytes(pcb(x=55))
        with self.assertRaises(ValueError):
            self.capture(a)  # Expected the initial file, but v2 is now current.
        with self.assertRaises(ValueError):
            self.restore(parent=a["id"], stage="placement")
        c = self.restore(parent=a["id"], expected=version["file"])
        d = self.restore(parent=a["id"], expected=self.base)
        self.assertEqual(len({a["path"], c["path"], d["path"]}), 3)
        self.assertEqual((Path(c["path"]).parent / PCB).read_bytes(), change)
        self.assertEqual((Path(d["path"]).parent / PCB).read_bytes(), FILES[PCB])
        self.assertEqual(f.read_bytes(), pcb(x=55))
        self.assertEqual(self.review.asset(self.base), source)
        self.assertEqual(members(self.review.asset(version["file"]))[PCB], change)
        self.assertEqual(self.c.status()["tasks"], [])
        reopened = Review(Company(self.c.workspace)).dispatch("index", {})["branches"]
        self.assertEqual(len(reopened), 3)
        self.assertEqual(next(x for x in reopened if x["id"] == a["id"])["snapshots"], b["snapshots"])

    def test_partial_documents_never_become_new_head(self):
        a = self.restore()
        workspace = Path(a["path"]).parent
        for file, bad in [(PCB, b""), (PCB, b"invalid"), (SCHEMATIC, b"partial"),
                          ("Board.eprj3", b"not-json"), ("extra.esch2", SCHEMATIC_BODY)]:
            with self.subTest(filename=file, data=bad):
                p = workspace / file
                p.write_bytes(bad)
                with self.assertRaises(ValueError):
                    self.capture(a)
                if file in FILES:
                    p.write_bytes(FILES[file])
        branches = self.review.dispatch("index", {})["branches"]
        self.assertEqual(len(branches[0]["snapshots"]), 1)
        self.assertEqual(members(self.review.asset(self.base)), FILES)

    def test_digest_tamper_rejected(self):
        obj = self.review.dir / "objects" / self.base
        obj.write_bytes(obj.read_bytes() + b"damaged")
        with self.assertRaises(ValueError):
            self.review.dispatch("asset", {"id": self.base})
        with self.assertRaises(ValueError):
            self.restore()
        self.assertEqual(self.review.dispatch("index", {})["branches"], [])


class ReviewHTTPTests(unittest.TestCase):
    def test_http_auth_project_scope_and_binary(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = Company(tmp)
            review, key = publish(c)
            with make_server(c) as server:
                server.bench.resolve("other", create=True)
                worker = Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    def call(operation, params=None, project="", authorized=True, origin=None):
                        conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=8)
                        headers = {"Content-Type": "application/json"}
                        if authorized:
                            headers["Authorization"] = "Bearer " + server.bench.token
                        if origin:
                            headers["Origin"] = origin
                        body = dict(action="review." + operation, params=params or {}, project=project)
                        conn.request("POST", "/api", json.dumps(body), headers)
                        result = conn.getresponse()
                        response = result.status, result.getheader("Content-Type"), result.read()
                        conn.close()
                        return response

                    for op in ("index", "restore", "asset", "capture"):
                        self.assertEqual(call(op, authorized=False)[0], 403)
                        self.assertEqual(call(op, origin="https://example.org")[0], 403)
                    self.assertEqual(call("index")[0], 200)
                    self.assertEqual(call("asset", {"id": key}, project="other")[0], 400)
                    for invalid in ("../team.sqlite", "0" * 64, "unknown", None, str(review.manifest)):
                        self.assertEqual(call("asset", {"id": invalid})[0], 400)
                    self.assertEqual(call("arbitrary", {})[0], 400)
                    status, mime, data = call("asset", {"id": key})
                    self.assertEqual(status, 200)
                    self.assertTrue(mime.startswith("application/octet-stream"))
                    self.assertEqual(members(data), FILES)
                    self.assertEqual(digest(data), key)
                finally:
                    server.shutdown()
                    worker.join(5)
