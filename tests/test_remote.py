"""Two independent clients talking to an isolated single-work-order relay."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

from edgewright.company import Company
from edgewright.remote import exchange, make_relay

ROOT = Path(__file__).resolve().parents[1]


class RemoteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.company = c = Company(self.folder / "Broadleaf")
        self.agent = c.new("mechanical")
        self.task = c.assign(self.agent, title="复核开孔")
        self.second = c.assign(c.new("layout"), title="不应发给节点的另一张工单")
        c.member(self.agent, note="本岗工作记录")
        self.server = make_relay(c)
        self.port = self.server.server_port
        self.relay = self.server.relay
        self.addCleanup(self.server.server_close)
        thread = Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.02},
            daemon=True,
        )
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def call(self, token, action, **fields):
        return exchange(self.port, token, dict(action=action, **fields))

    def finished(self):
        ticket = self.company.claim(task=self.task)
        self.company.complete(ticket["run"], ticket["token"], "建议保留测试点")
        return self.relay.issue("mobile", self.task)

    def test_node_to_reviewer_two_clients(self):
        _, token = self.relay.issue("node", self.task)

        def worker(cmd, *args):
            p = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-X",
                    "utf8",
                    "-m",
                    "edgewright.remote",
                    cmd,
                    "--port",
                    str(self.port),
                    *args,
                ],
                cwd=ROOT,
                env=dict(os.environ, EDGEWRIGHT_NODE_TOKEN=token),
                capture_output=True,
                encoding="utf8",
                timeout=16,
                check=False,
            )
            self.assertNotIn(token, p.stdout + p.stderr)
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout)

        node = self.folder / "lab-01"
        receipt = worker("claim", "--out", str(node))
        packet = (node / "packet.json").read_text("utf8")
        self.assertNotIn(token, packet)
        self.assertNotIn("不应发给节点", packet)
        self.assertNotIn("token", json.loads(packet))
        self.assertEqual(json.loads(packet)["task"]["id"], self.task)
        run = receipt["run"]
        self.assertEqual(self.call(token, "claim")["run"], run)
        self.assertGreater(worker("heartbeat", "--run", run)["until"], time.time())
        self.assertRaises(ValueError, self.call, token, "review")
        self.assertRaises(
            ValueError, self.call, token, "complete", run="other", answer="No"
        )
        answer = node / "advice.md"
        answer.write_text("J1 定位需核对安装公差", encoding="utf8")
        self.assertEqual(
            worker("complete", "--run", run, "--answer", str(answer))["verdict"],
            "review",
        )
        self.assertRaises(ValueError, self.call, token, "claim")
        _, mobile = self.relay.issue("mobile", self.task)
        self.assertRaises(ValueError, self.call, mobile, "claim")
        result = self.call(mobile, "review")
        self.assertEqual(result["run"], run)
        self.assertNotIn("本岗工作记录", str(result))
        self.assertNotIn("packet", result)
        params = {"task": self.task, "agent": self.agent, "expected": run}
        for bad in ({"agent": "layout"}, {"expected": "stale"}, {"task": self.second}):
            self.assertRaises(
                ValueError, self.call, mobile, "accept", **{**params, **bad}
            )
        self.assertRaises(ValueError, self.call, mobile, "return", **params)
        self.assertEqual(self.call(mobile, "accept", **params)["accepted"], self.task)
        self.assertRaises(ValueError, self.call, mobile, "review")
        self.assertEqual(self.company.show(self.second)["task"]["state"], "queued")

    def test_return_and_stale_snapshot(self):
        _, token = self.finished()
        view = self.call(token, "review")
        fields = {"expected": view["run"], "agent": self.agent, "task": self.task}
        self.assertRaises(ValueError, self.call, token, "adopt", **fields)
        body = self.call(token, "return", reason="请复核定位", **fields)
        self.assertEqual(body["invalidated"], [self.task])
        self.assertRaises(ValueError, self.call, token, "accept", **fields)
        _, new_token = self.finished()
        self.company.decide(self.task, "return", "重做")
        self.assertRaises(ValueError, self.call, new_token, "review")

    def test_revoke_expire_other_host_and_origin(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        g, token = self.relay.issue("node", self.task)
        headers = {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + token,
        }
        for extra, url in (
            ({"Host": "evil.invalid"}, "/relay"),
            ({"Origin": "https://evil.invalid"}, "/relay"),
            ({}, "/relay?x=1"),
        ):
            conn = HTTPConnection("127.0.0.1", self.port, timeout=3)
            try:
                conn.request("POST", url, '{"action":"claim"}', headers | extra)
                self.assertEqual(conn.getresponse().status, 403)
            finally:
                conn.close()
        g.expires = time.time() - 1
        self.assertRaises(ValueError, self.call, token, "claim")
        g, token = self.relay.issue("node", self.task)
        ticket = self.call(token, "claim")
        self.relay.revoke(g.id)
        self.assertRaises(ValueError, self.call, token, "heartbeat", run=ticket["run"])
        self.assertEqual(self.company.show(self.task)["task"]["state"], "failed")

    def test_new_context_needs_new_grant(self):
        _, token = self.relay.issue("node", self.task)
        self.company.member(self.agent, note="新增资料")
        self.assertRaises(ValueError, self.call, token, "claim")
        self.assertRaises(ValueError, self.relay.issue, "mobile", self.task)
        self.assertEqual(self.company.show(self.task)["task"]["state"], "queued")

    def test_blocked_report_cannot_be_accepted(self):
        c = self.company
        c.put("design", json.loads((ROOT / "example/design-v2.json").read_text("utf8")))
        task = c.assign(c.new("architect"), "budget")
        c.run()
        _, token = self.relay.issue("mobile", task)
        item = self.call(token, "review")
        self.assertEqual(item["verdict"], "block")
        self.assertRaises(
            ValueError,
            self.call,
            token,
            "accept",
            task=task,
            agent=item["agent"],
            expected=item["run"],
        )
        self.assertFalse(c.show(task)["task"]["decision"])

    @unittest.skipUnless(
        os.environ.get("EDGEWRIGHT_CHROME"),
        "Set EDGEWRIGHT_CHROME to enable the Playwright mobile test",
    )
    def test_mobile_browser(self):
        from playwright.sync_api import expect, sync_playwright

        _, token = self.finished()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=os.environ["EDGEWRIGHT_CHROME"], headless=True
            )
            page = browser.new_page(
                viewport={"width": 375, "height": 740}, is_mobile=True, has_touch=True
            )
            page.set_default_timeout(4000)
            page.goto(f"http://127.0.0.1:{self.port}/")
            page.locator("#code").fill(token)
            page.locator("#connect").click()
            expect(page.locator("#summary")).to_contain_text("建议保留测试点")
            self.assertNotIn(token, page.url)
            self.assertTrue(
                page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            )
            page.on("dialog", lambda d: d.accept())
            page.locator("#accept").click()
            expect(page.locator("#notice")).to_contain_text("已接收")
            self.assertEqual(
                self.company.show(self.task)["task"]["decision"], "accepted"
            )
            browser.close()


if __name__ == "__main__":
    unittest.main()
