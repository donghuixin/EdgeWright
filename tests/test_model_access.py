"""Model setup belongs to the local workbench, never the project or an MCP caller."""

import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import get_args, get_type_hints
from unittest.mock import Mock, patch

from edgewright import models
from edgewright.company import Company
from edgewright.web import Bench
from edgewright_mcp.team_tools import register


class ModelAccessTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name) / "board"
        self.config = Path(temp.name) / "private" / "models.json"
        self.secret = "sk-unit-test-placeholder"
        env = patch.dict(
            os.environ,
            EDGEWRIGHT_MODELS_FILE=str(self.config),
            OPENAI_API_KEY=self.secret,
            DEEPSEEK_API_KEY=self.secret,
        )
        env.start()
        self.addCleanup(env.stop)
        transport = patch(
            "edgewright.transport.generate",
            side_effect=AssertionError("unexpected model call"),
        )
        generate = transport.start()
        self.addCleanup(transport.stop)
        self.addCleanup(generate.assert_not_called)
        self.bench = Bench(Company(self.project))
        self.params = {"kind": "deepseek", "profile": "ds", "model": "deepseek-chat"}

    def test_create_without_calling_or_enabling_model(self):
        specs = [
            ("deepseek", "ds", "deepseek-chat", "deepseek"),
            ("responses", "review-api", "gpt-4.1", "openai"),
            ("chat", "layout-api", "gpt-4.1-mini", "openai"),
        ]
        for kind, name, model, _ in specs:
            result = self.bench.dispatch(
                "add_official", {"kind": kind, "profile": name, "model": model}
            )
            self.assertEqual(result, {"id": name})
        self.assertNotIn(self.secret, self.config.read_text("utf8"))
        status = self.bench.dispatch("status", {})
        self.assertFalse(status["model_enabled"])
        self.assertFalse(status["models_error"])
        rows = {item["id"]: item for item in status["models"]}
        for kind, name, model, family in specs:
            row = rows[name]
            self.assertEqual(row["model"], model)
            self.assertEqual(row["provider"], "chat" if kind == "deepseek" else kind)
            self.assertEqual(row["family"], family)
            self.assertTrue(row["ready"])
            self.assertFalse(row["enabled"])
            self.assertTrue({"base_url", "key_env", "file", "api_key"}.isdisjoint(row))
        response = json.dumps(status)
        for hidden in (
            self.secret,
            "api.openai.com",
            "api.deepseek.com",
            "models.json",
        ):
            self.assertNotIn(hidden, response)
        project = self.bench.main.status()
        self.assertFalse(project["agents"])
        self.assertFalse(project["tasks"])
        self.assertNotIn("deepseek-chat", json.dumps(project))

    def test_duplicate_clicks_cannot_replace_the_first_profile(self):
        def create():
            try:
                return self.bench.dispatch("add_official", self.params.copy())
            except ValueError:
                return None

        with ThreadPoolExecutor(2) as workers:
            results = [workers.submit(create) for _ in range(2)]
            self.assertCountEqual([f.result() for f in results], [{"id": "ds"}, None])
        before = self.config.read_bytes()
        with self.assertRaises(ValueError):
            self.bench.dispatch(
                "add_official", dict(self.params, kind="chat", model="gpt-4.1")
            )
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual(models.resolve("ds")["model"], "deepseek-chat")

    def test_extra_fields_and_credential_like_values_fail_without_writes(self):
        for field, value in (
            ("base_url", "https://example.invalid/v1"),
            ("endpoint", "http://127.0.0.1:8000"),
            ("key_env", "CUSTOM_ENV"),
            ("api_key", self.secret),
            ("replace", True),
            ("kind", "custom"),
            ("profile", self.secret),
            ("model", self.secret),
            ("model", "https://example.invalid"),
        ):
            with self.subTest(field=field):
                with self.assertRaises(ValueError) as error:
                    self.bench.dispatch("add_official", {**self.params, field: value})
                self.assertNotIn(self.secret, str(error.exception))
                self.assertFalse(self.config.exists())

    def test_mcp_cannot_create_profiles_even_if_schema_is_bypassed(self):
        tools = {}
        registrar = Mock()
        registrar.tool.return_value = lambda fn: tools.setdefault(fn.__name__, fn)
        register(registrar)
        self.assertNotIn("add_official", tools)
        company = tools["ew_company"]
        actions = get_args(get_type_hints(company)["action"])
        self.assertIn("member", actions)
        self.assertNotIn("add_official", actions)
        with self.assertRaises(ValueError):
            company(str(self.project), "add_official", self.params)
        self.assertFalse(self.config.exists())
        self.assertNotIn("models", company(str(self.project), "status"))
