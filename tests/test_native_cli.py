import asyncio
import tempfile
import unittest
from unittest import mock

from edgewright.company import Company
from edgewright.service import request
from edgewright_mcp.lceda_bridge import InMemoryLcedaBackend, build_invoke_code
from edgewright_mcp.native import CliLcedaBackend, decode, exclusive, forward, operate
from edgewright_mcp.readback import validate, differences
from edgewright_mcp.transaction import run_native_signoff, snapshot_fingerprint


class TestNative(unittest.TestCase):
    def test_no_fallback(self):
        with self.assertRaises(ValueError):
            build_invoke_code("../other.js")
        with self.assertRaises(RuntimeError):
            decode(b'{"ok":false,"error":"failed"}')
        with self.assertRaises(RuntimeError):
            decode(b'{"ok":true,"value":1}', 1)
        self.assertEqual(decode(b'{"ok":true,"value":{"ok":false}}'), {"ok": False})

    def test_forward(self):
        with (
            mock.patch("edgewright_mcp.native.executable_path", return_value="cli"),
            mock.patch("edgewright_mcp.native.subprocess.call", return_value=37) as call,
        ):
            for args in [
                ["--mcp", "stdio"],
                ["open", "--path", "目录 with spaces/1.eprj3"],
                ["invoke", "--code-file", "-"],
                ["doc", "api", "--search", "net"],
            ]:
                self.assertEqual(forward(args), 37)
                self.assertEqual(call.call_args.args[0], ["cli", *args])

    def test_call(self):
        import sys

        cli = CliLcedaBackend(sys.executable)
        with mock.patch.object(cli, "request", new_callable=mock.AsyncMock) as call:
            with self.assertRaises(ValueError):
                asyncio.run(cli.run_script("snapshot_full.js"))
            with self.assertRaises(ValueError):
                asyncio.run(cli.run_script("unregistered.js", session_id="test"))
            with self.assertRaises(ValueError):
                asyncio.run(cli.run_script("schematic_apply.js", {"pinNetUpdates": {"x": "y"}}, "123"))
            call.assert_not_called()
            call.return_value = {"ok": False}
            with self.assertRaises(RuntimeError):
                asyncio.run(cli.run_script("snapshot_full.js", session_id="test"))
            self.assertEqual(call.call_args.args[-2:], ("--code-file", "-"))
            self.assertIn("getCurrentDocumentInfo", call.call_args.kwargs["source"])

    def test_lock(self):
        with exclusive("test"):
            with self.assertRaises(RuntimeError):
                with exclusive("test"):
                    self.fail("duplicate lock")
        with exclusive("test"):
            pass

    def test_signoff_unknown_is_never_pass(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmp:
                sim = InMemoryLcedaBackend()
                real = sim.run_script

                async def call(name, *args, **kwargs):
                    res = await real(name, *args, **kwargs)
                    if name == "export_fab.js":
                        res["drc"] = drc
                        res["native_erc_passed"] = None
                    return res

                sim.run_script = call
                for drc in [
                    None,
                    {},
                    {"state": "failed", "totalCount": 2},
                    {"state": "passed", "totalCount": 0, "failedItems": 1},
                ]:
                    self.assertFalse((await run_native_signoff(sim, tmp))["passed"])
                drc = {"state": "passed", "totalCount": 0, "failedItems": 0}
                self.assertTrue((await run_native_signoff(sim, tmp))["passed"])
                sim.doc_type = "page"
                self.assertFalse((await run_native_signoff(sim, tmp))["passed"])
                with self.assertRaises(ValueError):
                    await operate(sim, tmp, "save", "id")

        asyncio.run(run())

    def test_validation_and_readback(self):
        for payload in [
            {},
            {"bad": 1},
            {"move_parts": [{"reference": "R1", "x_mm": 1, "y_mm": float("inf")}]},
            {"add_vias": [{"x_mm": 2, "y_mm": 0, "hole_mm": 0.8, "diameter_mm": 0.5}]},
        ]:
            with self.assertRaises(ValueError):
                validate(payload, "pcb")
        patch = {"wires": [{"points": [[100, 100], [180, 100], [180, 70]], "net": "VCC"}]}
        validate(patch, "page")
        a = dict(project="qa", document="page", type="page", geometry=dict(texts=[], flags=[], wires=[]))
        b = dict(
            a,
            geometry=dict(
                texts=[],
                flags=[],
                wires=[dict(id="1", net="VCC", line=[180, 100, 100, 100, 180, 70, 180, 100])],
            ),
        )
        self.assertFalse(differences(a, b, patch))
        b["geometry"]["wires"][0]["net"] = "wrong"
        self.assertTrue(differences(a, b, patch))
        self.assertNotEqual(snapshot_fingerprint(a), snapshot_fingerprint(b))

    def test_company_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = Company(tmp)
            snap = dict(
                project="qa",
                document="demo",
                type="pcb",
                summary=dict(ratline_count=1),
                geometry=dict(tracks=[dict(net="N", x1_mm=0, y1_mm=0, x2_mm=3, y2_mm=4)]),
                parts=[],
            )
            snap["snapshot_hash"] = snapshot_fingerprint(snap)
            c.put("pcb", snap)
            i = c.assign(c.new("layout"), "pcb_review")
            self.assertEqual(c.run()["tasks"][0]["verdict"], "block")
            self.assertEqual(c.show(i)["evidence"]["result"]["data"]["straight_mm_by_net"]["N"], 5)
            with self.assertRaises(ValueError):
                request(c, "decide", {"task": i, "decision": "accept"})
