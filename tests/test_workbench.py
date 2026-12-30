import http.client
import json
import tempfile
from threading import Thread
import unittest

from edgewright.company import Company
from edgewright.web import make_server


class WorkbenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.server = make_server(Company(cls.tmp.name))
        cls.port = cls.server.server_port
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()
        cls.tmp.cleanup()

    def call(self, action, params=None, project="", **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        body = json.dumps(dict(action=action, params=params or {}, project=project))
        c.request(
            "POST",
            "/api",
            body=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.server.bench.token,
                **headers,
            },
        )
        reply = c.getresponse()
        result = json.loads(reply.read())
        c.close()
        return reply.status, result

    def test_activity_is_scoped_and_not_truncated(self):
        from edgewright.company import event

        name = "activity-test"
        company = self.server.bench.resolve(name, create=True)
        with company.db() as db:
            for n in range(141):
                event(db, "note", f"review {n}")
            db.execute("INSERT INTO chat(at,author,room,kind,body) VALUES(1,'owner','team','message','private')")
            db.execute("INSERT INTO tasks(id,title,action,deps,state) VALUES(1,'A','consult','[]','done')")
            db.execute("INSERT INTO runs(id,task,attempt,worker,secret) VALUES('r1',1,1,'local','hidden')")
        self.assertEqual(self.call("activity", project=name, Authorization="")[0], 403)
        code, response = self.call("activity", project=name)
        self.assertEqual(code, 200)
        log = response["data"]
        self.assertEqual(len(log["events"]), 141)
        self.assertEqual(log["messages"][0]["body"], "private")
        self.assertEqual(log["runs"][0]["attempt"], 1)
        self.assertNotIn("secret", log["runs"][0])
        self.assertNotIn("private", json.dumps(self.call("activity")[1]))
        self.assertTrue(self.call("status", project=name)[1]["data"]["activity_enabled"])

    def test_origin_and_capabilities(self):
        self.assertEqual(self.call("status", Authorization="")[0], 403)
        self.assertEqual(self.call("status", Origin="https://example.org")[0], 403)
        self.assertEqual(self.call("status", Host="invalid:8000")[0], 403)
        self.assertEqual(self.call("status", **{"Content-Type": "text/plain"})[0], 403)
        for op in ["eda.invoke", "eda.raw", "shell", "complete", "claim", "eda.save", "eda.undo"]:
            self.assertEqual(self.call(op)[0], 400)
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        for path in ["/", "/mark.svg", "/studio.css", "/app.js", "/board.js", "/../company.py"]:
            c.request("GET", path)
            r = c.getresponse()
            self.assertEqual(r.status, 404 if ".." in path else 200)
            self.assertNotIn(self.server.bench.token.encode(), r.read())
        c.close()

    def test_second_workbench_cannot_bind_same_port(self):
        with self.assertRaises(OSError):
            make_server(self.server.bench.main, self.port)

    def test_projects(self):
        self.assertEqual(self.call("create", {"id": "../x"})[0], 400)
        self.assertEqual(self.call("create", {"id": "wearable"})[0], 200)
        self.assertEqual(self.call("demo", {"size": "pair"}, "wearable")[0], 200)
        response = self.call("run", {}, "wearable")[1]["data"]
        self.assertTrue(response["tasks"][2]["verdict"] == "pass")
        self.assertEqual(self.call("status")[1]["data"]["agents"], [])
        self.assertEqual(self.call("decide", dict(task=3, decision="accept"), "wearable")[0], 400)
        args = dict(task=3, decision="accept", expected=response["tasks"][2]["run"])
        self.assertEqual(self.call("decide", args, "wearable")[0], 200)
