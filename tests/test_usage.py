"""Only in-process mock API responses, no external requests or user profiles."""

import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from edgewright import models, transport, usage
from edgewright.company import Company


class ResponseCounterTests(unittest.TestCase):
    def test_counter_semantics(self):
        cases = [
            ("responses", {"input_tokens": 10, "output_tokens": 4, "total_tokens": 14}),
            ("chat", {"prompt_tokens": 10, "completion_tokens": 4}),
            (
                "gemini",
                {
                    "promptTokenCount": 8,
                    "toolUsePromptTokenCount": 2,
                    "cachedContentTokenCount": 3,
                    "candidatesTokenCount": 3,
                    "thoughtsTokenCount": 1,
                    "totalTokenCount": 14,
                },
            ),
            (
                "anthropic",
                {
                    "input_tokens": 4,
                    "cache_creation_input_tokens": 1,
                    "cache_read_input_tokens": 5,
                    "output_tokens": 4,
                },
            ),
        ]
        for provider, counters in cases:
            with self.subTest(provider=provider):
                k = "usageMetadata" if provider == "gemini" else "usage"
                self.assertEqual(
                    usage.parse(provider, {k: counters}),
                    {"input_tokens": 10, "output_tokens": 4, "total_tokens": 14},
                )

    def test_absent_is_unknown_not_zero(self):
        self.assertEqual(usage.parse("chat", {}), {})
        bad = usage.parse(
            "chat", {"usage": {"prompt_tokens": True, "completion_tokens": -1}}
        )
        self.assertIsNone(bad["total_tokens"])
        zero = usage.parse(
            "chat", {"usage": {"prompt_tokens": 0, "completion_tokens": 0}}
        )
        self.assertEqual(zero["total_tokens"], 0)
        self.assertEqual(
            usage.parse("responses", {"usage": {"input_tokens": 2, "total_tokens": 1}}),
            {},
        )

    def test_temporary_error_status_only_without_body_or_credential(self):
        for status, header, delay in [
            (429, "17", 17),
            (503, "invalid", 60),
            (529, None, 60),
        ]:
            with (
                self.subTest(code=status),
                patch("edgewright.transport.http.client.HTTPSConnection") as conn,
            ):
                client = conn.return_value
                reply = client.getresponse.return_value.__enter__.return_value
                reply.status = status
                reply.getheader.return_value = header
                with self.assertRaises(transport.TemporaryError) as caught:
                    transport.generate(
                        "chat",
                        "https://example.org/v1",
                        "test",
                        "hello",
                        api_key="test-secret",
                    )
                self.assertEqual(caught.exception.retry_after, delay)
                self.assertNotIn("test-secret", str(caught.exception))
                reply.read.assert_not_called()
                self.assertEqual(client.request.call_count, 1)
        with patch("edgewright.transport.time.time", return_value=0):
            self.assertEqual(
                transport._retry_seconds("Thu, 01 Jan 1970 00:00:45 GMT"), 45
            )


class LedgerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        env = patch.dict(
            os.environ,
            EDGEWRIGHT_MODELS_FILE=str(self.path / "models.json"),
            EW_LOCAL_TEST_KEY="demo-only",
        )
        env.start()
        self.addCleanup(env.stop)
        self.company = Company(self.path / "project")
        self.add("lab")
        self.company.new("layout", profile="lab")
        self.company.new("rf", profile="lab")

    def add(self, profile, **kwargs):
        rates = {"input_per_million": 2, "output_per_million": 4, "currency": "USD"}
        rates.update(kwargs)
        return models.add(profile, "chat", "demo", key_env="EW_LOCAL_TEST_KEY", **rates)

    def turn(self, agent="layout", counters=None, finish="stop"):
        c = self.company
        n = c.assign(agent)
        profile = next(a["profile"] for a in c.status()["agents"] if a["id"] == agent)
        body = {
            "choices": [
                {"message": {"content": "需要核对器件间距。"}, "finish_reason": finish}
            ]
        }
        if counters is not None:
            body["usage"] = counters
        with patch("edgewright.transport._post", return_value=body):
            return c.model_turn(n, profile=profile)

    def test_known_usage_estimate_and_rate_freeze(self):
        c = self.company
        self.turn(
            counters={
                "prompt_tokens": 100,
                "completion_tokens": 25,
                "total_tokens": 125,
            }
        )
        self.add("lab", input_per_million=50, replace=True)
        report = usage.report(Company(c.workspace))
        self.assertEqual(report["agents"]["layout"], report["profiles"]["lab"])
        self.assertEqual(report["total"]["costs"], {"USD": 0.0003})
        self.assertEqual(report["total"]["total_tokens"], 125)
        self.assertEqual(report["total"]["unknown_tokens"], 0)
        self.assertEqual(report["entries"][0]["cost_kind"], "estimated")
        self.assertNotIn("demo-only", json.dumps(report))
        self.assertNotIn("需要核对器件间距", json.dumps(report, ensure_ascii=False))
        for key, value in [("max_tokens", 125), ("max_cost", 0.0003)]:
            with self.subTest(limit=key):
                usage.set_limit(c, scope="agent", target="layout", **{key: value})
                with c.db() as db:
                    usage.check(db, "rf", "lab")
                    with self.assertRaises(usage.QuotaExceeded):
                        usage.check(db, "layout", "lab")

    def test_currency_not_added_across_profiles_and_unknowns_visible(self):
        c = self.company
        self.turn(
            counters={
                "prompt_tokens": 3,
                "completion_tokens": 7,
                "cost": 0.035,
                "currency": "CNY",
            }
        )
        self.add("second")
        c.member("rf", profile="second")
        self.turn(agent="rf", counters={"prompt_tokens": 10, "completion_tokens": 0})
        self.turn(agent="rf")
        report = usage.report(c)
        self.assertEqual(report["total"]["costs"], {"CNY": 0.035, "USD": 0.00002})
        self.assertEqual(report["total"]["calls"], 3)
        self.assertEqual(report["total"]["unknown_tokens"], 1)
        self.assertEqual(report["total"]["unknown_cost"], 1)
        self.assertIn("reported", [r["cost_kind"] for r in report["entries"]])
        usage.set_limit(c, max_cost=1)
        with c.db() as db, self.assertRaises(usage.QuotaExceeded):
            usage.check(db, "rf", "second")

    def test_limited_measurement_pending_and_missing(self):
        c = self.company
        usage.set_limit(c, scope="profile", target="lab", max_tokens=200)
        n = c.assign("layout")
        ticket = c.claim("lab", task=n)
        self.assertTrue(ticket)
        m = c.assign("rf")
        with self.assertRaises(usage.QuotaExceeded):
            c.claim("lab", task=m)
        c.complete(ticket["run"], ticket["token"], "未返回计量，需人工检查")
        with self.assertRaises(usage.QuotaExceeded):
            c.claim("lab", task=m)
        report = usage.set_limit(c, scope="profile", target="lab")
        self.assertEqual(report["limits"], [])
        self.assertEqual(report["total"]["calls"], 1)
        self.assertIsNone(report["total"]["total_tokens"])

    def test_two_competing_workers_one_admission(self):
        c = self.company
        usage.set_limit(c, max_calls=1)
        ids = [c.assign("layout"), c.assign("rf")]

        def claim(i):
            try:
                return bool(Company(c.workspace).claim("lab", task=i))
            except usage.QuotaExceeded:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(claim, ids)), 1)
        self.assertEqual(usage.report(c)["total"]["active"], 1)

    def test_host_and_cli_unknown_local_excluded(self):
        c = self.company
        c.new("mechanical")
        c.put("board", {"board_width_mm": 20, "board_height_mm": 30})
        c.assign("mechanical", "envelope")
        c.run()
        self.assertEqual(usage.report(c)["entries"], [])
        n = c.assign("mechanical")
        ticket = c.claim(task=n)
        c.complete(ticket["run"], ticket["token"], "未测，等待实物")
        c.member("mechanical", profile="codex")
        i = c.assign("mechanical")
        with patch("edgewright.worker.advise", return_value="待复核"):
            c.model_turn(i, profile="codex")
        report = usage.report(c)
        self.assertEqual(set(report["profiles"]), {"host", "codex"})
        self.assertEqual(report["total"]["unknown_tokens"], 2)
        self.assertEqual(report["total"]["unknown_cost"], 2)
        usage.set_limit(c, max_tokens=100)
        with c.db() as db, self.assertRaises(usage.QuotaExceeded):
            usage.check(db, "mechanical", "codex")

    def test_usage_retained_if_answer_cannot_be_accepted(self):
        with self.assertRaisesRegex(RuntimeError, "完整文本"):
            self.turn(
                counters={"prompt_tokens": 1, "completion_tokens": 9}, finish="length"
            )
        self.assertEqual(usage.report(self.company)["total"]["total_tokens"], 10)

    def test_invalid_limits_and_rates(self):
        for args in (
            {"max_calls": True},
            {"max_cost": -1},
            {"max_tokens": 0.5},
            {"currency": "¥"},
            {"scope": "profile", "target": "unknown", "max_calls": 1},
            {"scope": "agent", "target": "unknown", "max_calls": 1},
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                usage.set_limit(self.company, **args)
        with self.assertRaises(ValueError):
            models.add("one", "chat", "demo", input_per_million=1)
        with self.assertRaises(ValueError):
            self.add("human")


if __name__ == "__main__":
    unittest.main()
