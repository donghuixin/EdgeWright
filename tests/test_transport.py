"""Exercise actual HTTP framing against loopback with disposable test values."""

import json
import threading
import traceback
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from edgewright.transport import generate, validate_base_url

KEY = "mock-key-for-loopback-only"
PROMPT = "复核连接器 J1 的限高与电源余量。"


class MockHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.requests.append((self.path, self.headers, body))
        status, reply, delay = self.server.reply
        if delay:
            self.server.release.wait(3)
        if not isinstance(reply, bytes):
            reply = json.dumps(reply, ensure_ascii=False).encode()
        try:
            self.send_response(status, "never expose " + KEY)
            if 300 <= status < 400:
                self.send_header("Location", "/redirected?secret=" + KEY)
            self.send_header("Content-Length", str(len(reply)))
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(reply)
        except ConnectionError:
            pass


class TransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}/gateway"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        self.server.requests = []
        self.server.release = threading.Event()
        self.addCleanup(self.server.release.set)

    def turn(self, provider, reply, *, status=200, key=KEY, delay=False, timeout=3):
        self.server.reply = status, reply, delay
        version = "v1beta" if provider == "gemini" else "v1"
        model = "models/tiny" if provider == "gemini" else "tiny"
        return generate(
            provider, self.base + "/" + version + "/", model, PROMPT, api_key=key, timeout=timeout
        )

    def request(self, endpoint):
        self.assertEqual(len(self.server.requests), 1)
        path, headers, body = self.server.requests[0]
        self.assertEqual(path, "/gateway/" + endpoint)
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertNotIn(KEY.encode(), body)
        return headers, json.loads(body)

    def test_responses_raw_rest(self):
        reply = {
            "status": "completed",
            "output": [
                {"type": "reasoning", "summary": "private"},
                {
                    "type": "message",
                    "content": [
                        {"type": "output_text", "text": "核对"},
                        {"type": "output_text", "text": "间隙"},
                    ],
                },
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "0.2 mm"}],
                },
            ],
        }
        self.assertEqual(self.turn("responses", reply), "核对间隙\n0.2 mm")
        headers, payload = self.request("v1/responses")
        self.assertEqual(headers["Authorization"], "Bearer " + KEY)
        self.assertEqual(payload, {"model": "tiny", "input": PROMPT, "store": False})

    def test_chat_completions(self):
        reply = {"choices": [{"message": {"content": " 核查 J1 "}, "finish_reason": "stop"}]}
        self.assertEqual(self.turn("chat", reply), "核查 J1")
        headers, payload = self.request("v1/chat/completions")
        self.assertEqual(headers["Authorization"], "Bearer " + KEY)
        self.assertEqual(payload, {"model": "tiny", "messages": [{"role": "user", "content": PROMPT}]})

    def test_local_no_token(self):
        reply = {"choices": [{"message": {"content": [{"type": "text", "text": "ok"}]}}]}
        self.assertEqual(self.turn("chat", reply, key=""), "ok")
        headers, _ = self.request("v1/chat/completions")
        self.assertNotIn("Authorization", headers)

    def test_anthropic(self):
        reply = {
            "content": [{"type": "thinking", "thinking": "private"}, {"type": "text", "text": "核查模型"}],
            "stop_reason": "end_turn",
        }
        self.assertEqual(self.turn("anthropic", reply), "核查模型")
        headers, payload = self.request("v1/messages")
        self.assertEqual(headers["x-api-key"], KEY)
        self.assertEqual(headers["anthropic-version"], "2023-06-01")
        self.assertNotIn("Authorization", headers)
        self.assertEqual(payload["messages"], [{"role": "user", "content": PROMPT}])
        self.assertEqual(payload["model"], "tiny")
        self.assertGreater(payload["max_tokens"], 0)

    def test_gemini(self):
        parts = [{"text": "private", "thought": True}, {"text": "检查 "}, {"text": "GND"}]
        reply = {"candidates": [{"finishReason": "STOP", "content": {"parts": parts}}]}
        self.assertEqual(self.turn("gemini", reply), "检查 GND")
        headers, payload = self.request("v1beta/models/tiny:generateContent")
        self.assertEqual(headers["x-goog-api-key"], KEY)
        self.assertNotIn("Authorization", headers)
        self.assertEqual(payload["contents"], [{"role": "user", "parts": [{"text": PROMPT}]}])

    def test_reject_potentially_unsafe_roots(self):
        for root in (
            "http://api.example.com/v1",
            "http://localhost.example.com/v1",
            "http://0.0.0.0:7000",
            "http://[::]/v1",
            "https://example.com?key=" + KEY,
            "https://example.com#" + KEY,
            "https://user:" + KEY + "@example.com/v1",
            "https://example.com:99999",
            "https://example.com:",
            "https://example.com/" + "\r\n" + KEY,
            "https://example.com\\@localhost",
            "file:///v1",
            "",
        ):
            with self.subTest(root=root), self.assertRaises(ValueError) as ctx:
                validate_base_url(root)
            self.assertNotIn(KEY, str(ctx.exception))
        for root in ("https://api.example.com/v1", "http://localhost:8080/v1", "http://[::1]/v1", self.base):
            self.assertEqual(validate_base_url(root + "/"), root)

    def test_reject_unsafe_inputs_before_connect(self):
        for args in [
            {"provider": "unknown"},
            {"api_key": KEY + "\nBad: secret"},
            {"model": ""},
            {"prompt": " "},
            {"timeout": 0},
            {"provider": "gemini", "model": "../other"},
        ]:
            params = {
                "provider": "chat",
                "base_url": self.base,
                "model": "model",
                "prompt": PROMPT,
                "api_key": KEY,
            }
            params.update(args)
            with self.assertRaises(ValueError) as ctx:
                generate(**params)
            self.assertNotIn(KEY, str(ctx.exception))
        self.assertEqual(self.server.requests, [])

    def test_errors_redacted_no_redirect_or_retry(self):
        for code in (301, 302, 307, 308, 400, 401, 403, 404, 429, 500):
            with self.subTest(code=code):
                self.server.requests.clear()
                with self.assertRaisesRegex(RuntimeError, str(code)) as ctx:
                    self.turn("chat", {"error": {"message": KEY}}, status=code)
                self.assertNotIn(KEY, str(ctx.exception))
                self.assertEqual(len(self.server.requests), 1)

    def test_incomplete_invalid_and_credential_echo(self):
        for protocol, response in [
            ("responses", {"status": "incomplete", "output_text": "partial"}),
            ("responses", {"error": KEY}),
            ("chat", {"choices": []}),
            ("chat", {"choices": [{"message": {"content": KEY}}]}),
            ("chat", {"choices": [{"message": {"content": "partial"}, "finish_reason": "length"}]}),
            ("chat", ("not json " + KEY).encode()),
            ("anthropic", {"content": [{"type": "text", "text": "partial"}], "stop_reason": "max_tokens"}),
            (
                "gemini",
                {"candidates": [{"finishReason": "SAFETY", "content": {"parts": [{"text": "partial"}]}}]},
            ),
            ("gemini", {"promptFeedback": {"blockReason": "SAFETY"}}),
        ]:
            with self.subTest(protocol=protocol):
                try:
                    self.turn(protocol, response)
                except RuntimeError:
                    self.assertNotIn(KEY, traceback.format_exc())
                else:
                    self.fail("response must not become a completed engineering handoff")

    def test_timeout(self):
        with self.assertRaisesRegex(RuntimeError, "超时"):
            self.turn("chat", {}, delay=True, timeout=1)
        self.assertEqual(len(self.server.requests), 1)
