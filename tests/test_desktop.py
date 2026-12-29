"""MCP desktop snippets are parseable, portable, and never mutate existing client profiles."""

import io
import json
import os
import sys
import tempfile
import tomllib
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from edgewright import desktop


class DesktopSetupTests(unittest.TestCase):
    def test_codex_uses_a_toml_table_and_escapes_paths(self):
        spec = {
            "command": r"E:\app space\工具\python.exe",
            "args": ["-B", 'file "name" in 例子.py'],
            "env": {"SECRET": "must-not-leak"},
        }
        text = desktop.render("codex", spec)
        self.assertNotIn("must-not-leak", text)
        entry = tomllib.loads(text)["mcp_servers"]["edgewright"]
        self.assertEqual(entry["command"], spec["command"])
        self.assertEqual(entry["args"], spec["args"])
        self.assertGreaterEqual(entry["tool_timeout_sec"], 90)

    def test_json_clients_differ_on_group_and_transport(self):
        spec = desktop.launch_spec(sys.executable)
        self.assertTrue(os.path.isabs(spec["command"]))
        self.assertTrue(Path(spec["args"][-1]).is_file())
        for client in ("antigravity", "claude", "vscode", "vscode-local"):
            with self.subTest(client=client):
                group = "servers" if client == "vscode-local" else "mcpServers"
                config = json.loads(desktop.render(client, spec))
                entry = config[group]["edgewright"]
                self.assertEqual(entry["args"], spec["args"])
                self.assertEqual(entry["command"], spec["command"])
                if client.startswith("vscode"):
                    self.assertEqual(entry["type"], "stdio")
                else:
                    self.assertNotIn("type", entry)
        self.assertNotIn("type", spec)
        with self.assertRaises(ValueError):
            desktop.render("invalid", spec)

    def test_uv_and_interpreter_selection(self):
        with (
            mock.patch.object(desktop, "_has_sdk", return_value=False),
            mock.patch.object(desktop.shutil, "which", return_value=sys.executable) as which,
        ):
            uv = desktop.launch_spec()
            which.assert_called_once_with("uv")
            self.assertEqual(uv["args"][:3], ["run", "--no-project", "--script"])
            self.assertEqual(uv["args"][-1], str(desktop.SERVER))
        with (
            mock.patch.object(desktop, "_has_sdk", return_value=True),
            mock.patch.object(desktop.shutil, "which", return_value=sys.executable),
        ):
            spec = desktop.launch_spec()
            self.assertEqual(spec["args"][:3], ["-B", "-X", "utf8"])
            self.assertIn("--script", desktop.launch_spec(uv=True)["args"])
        with self.assertRaises(ValueError):
            desktop.launch_spec(sys.executable, uv=True)
        with (
            mock.patch.object(desktop.shutil, "which", return_value=None),
            self.assertRaises(FileNotFoundError),
        ):
            desktop.launch_spec(uv=True)

    def test_generation_is_print_only_and_separates_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp) / "config.toml"
            profile.write_text("# Preserve this", encoding="utf8")
            out, err = io.StringIO(), io.StringIO()
            with (
                mock.patch.dict(os.environ, CODEX_HOME=tmp),
                mock.patch.object(desktop, "check", return_value=31) as check,
                redirect_stdout(out),
                redirect_stderr(err),
            ):
                self.assertEqual(desktop.main(["codex", "--python", sys.executable]), 0)
                check.assert_not_called()
                self.assertEqual(desktop.main(["codex", "--python", sys.executable, "--check"]), 0)
                check.assert_called_once()
            self.assertIn("31", err.getvalue())
            self.assertNotIn("握手", out.getvalue())
            self.assertEqual(profile.read_text(encoding="utf8"), "# Preserve this")
            self.assertEqual(list(Path(tmp).iterdir()), [profile])

    def test_probe_uses_mcp_initialize_and_never_calls_tools(self):
        source = """
import json, sys
def reply(i, result):
    print(json.dumps({'jsonrpc':'2.0','id':i,'result':result}), flush=True)
def read(method):
    packet = json.loads(input())
    assert packet['method'] == method
    return packet.get('id')
reply(read('initialize'), {'capabilities':{'tools':{}}, 'protocolVersion':'2025-06-18'})
assert read('notifications/initialized') is None
reply(read('tools/list'), {'tools':[{'name':t} for t in sys.argv[1:]]})
"""
        launch = {"command": sys.executable, "args": ["-c", source, *desktop.EXPECTED]}
        self.assertEqual(desktop.check(launch, timeout=10), len(desktop.EXPECTED))
        launch["args"] = ["-c", source, "other"]
        with self.assertRaisesRegex(RuntimeError, "缺少工具"):
            desktop.check(launch, timeout=10)

    def test_failure_does_not_emit_a_partial_configuration(self):
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(desktop, "check", side_effect=RuntimeError("unavailable")),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            self.assertEqual(desktop.main(["codex", "--python", sys.executable, "--check"]), 2)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("unavailable", err.getvalue())


if __name__ == "__main__":
    unittest.main()
