import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from edgewright import models
from edgewright.catalog import ROOT
from edgewright.company import Company
from edgewright.web import Bench


class LocalProvider(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.sent.append((self.path, self.headers["Authorization"], body))
        text = "请复核连接器与外壳的装配公差"
        data = (
            {"choices": [{"message": {"content": text}}]}
            if "messages" in body
            else {"output_text": text}
        )
        payload = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), LocalProvider)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}/v1"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        self.server.sent = []
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.project = self.path / "projects" / "battery"
        self.config = self.path / "trusted" / "models.json"
        self.secret = "example-private-credential"
        env = patch.dict(
            os.environ,
            EDGEWRIGHT_MODELS_FILE=str(self.config),
            EW_TEST_KEY=self.secret,
            PYTHONUTF8="1",
        )
        env.start()
        self.addCleanup(env.stop)

    def cli(self, *args):
        p = subprocess.run(
            [sys.executable, "-m", "edgewright", *args, "--json"],
            check=False,
            cwd=ROOT,
            capture_output=True,
            timeout=20,
            encoding="utf8",
        )
        self.assertNotIn(self.secret, p.stdout + p.stderr)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def add(self, name="lab"):
        return models.add(
            name, "chat", "unit", base_url=self.base, key_env="EW_TEST_KEY"
        )

    def test_official_profiles_are_local_and_do_not_expose_roots(self):
        cases = [
            ("responses", "oai", "gpt-4.1", "responses", "openai"),
            ("chat", "oai-chat", "gpt-4.1-mini", "chat", "openai"),
            ("deepseek", "ds", "deepseek-chat", "chat", "deepseek"),
        ]
        with (
            patch.dict(os.environ, OPENAI_API_KEY="", DEEPSEEK_API_KEY=self.secret),
            patch("edgewright.transport.generate") as generate,
        ):
            for kind, profile, model, protocol, family in cases:
                result = models.add_official(kind, profile, model)
                self.assertEqual(result, {"id": profile})
                cfg = models.resolve(profile)
                self.assertEqual(cfg["provider"], protocol)
                self.assertEqual(cfg["model"], model)
                root = (
                    "https://api.deepseek.com"
                    if family == "deepseek"
                    else "https://api.openai.com/v1"
                )
                self.assertEqual(cfg["base_url"], root)
                self.assertEqual(cfg["key_env"], family.upper() + "_API_KEY")
            listed = models.available(enable_models=True)
            self.assertEqual([m["family"] for m in listed[2:]], [c[-1] for c in cases])
            self.assertEqual([m["ready"] for m in listed[2:]], [False, False, True])
            self.assertNotIn("base_url", json.dumps(listed))
            self.assertNotIn("https://", json.dumps(listed))
            self.assertNotIn(self.secret, json.dumps(listed))
            self.assertNotIn(self.secret, self.config.read_text("utf8"))
            self.assertEqual(models.available(details=True)[-1]["base_url"], root)
            generate.assert_not_called()

    def test_official_creation_rejects_sensitive_inputs_and_replacement(self):
        self.add()
        before = self.config.read_bytes()
        for invalid in [
            "sk-example",
            "SK_proj_EXAMPLE",
            "ghp_example",
            "github_pat_example",
            "AIzaExample",
            "bearer-test",
            "DEEPSEEK_API_KEY",
            "x" * 32,
            "https://example.com",
            "q?secret",
            "../bad",
            "a b",
            "a\n",
            "",
            None,
            [],
        ]:
            for args in (("chat", "lab2", invalid), ("chat", invalid, "model")):
                with self.assertRaises(ValueError) as error:
                    models.add_official(*args)
                if invalid:
                    self.assertNotIn(str(invalid), str(error.exception))
        for kind in ("anthropic", "other", "openai", {}, None):
            with self.assertRaises(ValueError):
                models.add_official(kind, "new", "model")
        for profile in ("lab", "host", "codex", "USER", "123"):
            with self.assertRaises(ValueError):
                models.add_official("chat", profile, "unit")
        for option in ("replace", "base_url", "key_env", "api_key"):
            with self.assertRaises(TypeError):
                models.add_official("chat", "new", "unit", **{option: "x"})
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual(self.server.sent, [])

    def test_api_family_requires_exact_protocol_and_root(self):
        cases = [
            ("chat", "https://api.openai.com.example.org/v1"),
            ("responses", "https://api.openai.com/v1/proxy"),
            ("anthropic", "https://api.openai.com/v1"),
            ("responses", "https://api.deepseek.com"),
            ("chat", "https://api.deepseek.com/v1"),
            ("chat", self.base),
        ]
        for i, (provider, root) in enumerate(cases):
            models.add(
                "openai-" + str(i),
                provider,
                "deepseek-chat",
                base_url=root,
                key_env="EW_TEST_KEY",
            )
        choices = Bench(Company(self.project)).dispatch("status", {})["models"][2:]
        self.assertEqual([m["family"] for m in choices], ["other"] * len(cases))
        for _, url in cases:
            self.assertNotIn(url, json.dumps(choices))

    def test_cli_from_profile_to_verified_report(self):
        self.cli(
            "models",
            "add",
            "lab",
            "--provider",
            "chat",
            "--base-url",
            self.base,
            "--key-env",
            "EW_TEST_KEY",
            "--model",
            "pcb-v1",
        )
        self.assertTrue(self.cli("models", "test", "lab")["received_text"])
        self.assertNotIn("agent", json.dumps(self.server.sent[0][2]))
        root = ["-w", str(self.project)]
        self.cli("new", "结构工程师", "--profile", "lab", *root)
        self.cli("assign", "mechanical", "consult", "--title", "复核结构方案", *root)
        self.assertEqual(self.cli("run", *root)["tasks"][0]["state"], "queued")
        self.assertEqual(len(self.server.sent), 1)
        self.cli("run", "--model", "bound", *root)
        report = self.cli("show", "1", *root)
        self.assertEqual(report["history"][0]["worker"], "lab")
        self.assertEqual(report["task"]["verdict"], "review")
        self.assertIn("装配公差", report["evidence"]["result"]["data"]["advice"])
        uri, auth, body = self.server.sent[-1]
        self.assertEqual(uri, "/v1/chat/completions")
        self.assertEqual(auth, "Bearer " + self.secret)
        self.assertIn("enclosure-cad", body["messages"][0]["content"])
        for f in self.path.rglob("*"):
            if f.is_file():
                self.assertNotIn(self.secret.encode(), f.read_bytes(), f)
        self.assertEqual(
            self.cli("bind", "mechanical", "host", *root)["profile"], "host"
        )

    def test_parallel_roles_and_offline_host(self):
        self.add()
        models.add("alt", "responses", "power-v2", base_url=self.base, key_env="")
        c = Company(self.project)
        for r, p in [("layout", "lab"), ("mechanical", "alt"), ("power", "host")]:
            c.assign(c.new(r, profile=p))
        self.assertIsNone(c.claim(task=1))
        ready = c.run(jobs=3, model="bound", max_turns=2)["tasks"]
        self.assertEqual([row["state"] for row in ready], ["done", "done", "queued"])
        self.assertEqual(
            {b[2]["model"] for b in self.server.sent}, {"power-v2", "unit"}
        )
        self.assertEqual(c.claim()["packet"]["agent"]["id"], "power")
        with self.assertRaises(ValueError):
            c.member("power", profile="lab")

    def test_named_api_does_not_take_host_work(self):
        self.add()
        c = Company(self.project)
        c.assign(c.new("mechanical"))
        c.assign(c.new("layout", profile="lab"))
        results = c.run(model="lab")["tasks"]
        self.assertEqual([t["state"] for t in results], ["queued", "done"])
        self.assertEqual(len(self.server.sent), 1)

    def test_broken_api_config_preserves_offline_tools(self):
        self.add()
        self.config.write_text("bad config", encoding="utf8")
        c = Company(self.project)
        dashboard = Bench(c).dispatch("status", {})
        self.assertTrue(dashboard["models_error"])
        self.assertEqual([m["id"] for m in dashboard["models"]], ["host", "codex"])
        self.assertIn("envelope", dashboard["solvers"])
        c.new("mechanical")
        self.assertEqual(c.run()["agents"][0]["profile"], "host")
        with self.assertRaises(ValueError):
            models.resolve("lab")

    def test_no_web_call_without_owner_opt_in(self):
        self.add()
        c = Company(self.project)
        task = c.assign(c.new("layout", profile="lab"))
        b = Bench(c)
        data = {"confirm": "lab", "task": task}
        self.assertFalse(b.dispatch("status", {})["models"][-1]["enabled"])
        for mode in [False, True]:
            b.enable_codex = mode
            with self.assertRaises(ValueError):
                b.dispatch("model", data)
        b.enable_models = True
        with self.assertRaises(ValueError):
            b.dispatch("model", dict(data, confirm="codex"))
        self.assertFalse(self.server.sent)
        self.assertEqual(b.dispatch("model", data)["verdict"], "review")
        self.assertEqual(len(self.server.sent), 1)
        with self.assertRaises(ValueError):
            b.dispatch("model", data)

    def test_configuration_and_missing_secret_fail_closed(self):
        for bad in ["host", "codex", "bound", "../bad"]:
            with self.assertRaises(ValueError):
                self.add(bad)
        with self.assertRaises(ValueError):
            models.add("gateway", "chat", "example", base_url="https://example.com/v1")
        with self.assertRaises(ValueError):
            models.add("gateway", "chat", "example", key_env="")
        self.add()
        with self.assertRaises(ValueError):
            self.add()
        del os.environ["EW_TEST_KEY"]
        self.assertFalse(models.available()[-1]["ready"])
        c = Company(self.project)
        c.assign(c.new("layout", profile="lab"))
        self.assertEqual(c.run(model="bound")["tasks"][0]["state"], "failed")
        self.assertFalse(self.server.sent)
        models.remove("lab")
        self.assertNotIn("lab", models.profiles())

    def test_existing_project_defaults_to_host(self):
        root = self.project / ".edgewright" / "company"
        root.mkdir(parents=True)
        with sqlite3.connect(root / "team.sqlite") as db:
            db.execute(
                "CREATE TABLE agents (id TEXT PRIMARY KEY, role TEXT, name TEXT UNIQUE, paused INTEGER, memory TEXT)"
            )
            db.execute(
                "INSERT INTO agents VALUES ('layout','layout','原有成员',0,'keep')"
            )
        db.close()
        c = Company(self.project)
        a = c.status()["agents"][0]
        self.assertEqual((a["profile"], a["memory"]), ("host", "keep"))
        self.assertEqual(Company(self.project).member("layout")["profile"], "host")
