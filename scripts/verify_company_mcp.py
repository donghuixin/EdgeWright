"""Real stdio protocol verification. Optional --session only reads a caller-selected live page."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def verify(workdir, session=None):
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "edgewright_mcp/server.py")],
                                   env={**os.environ, "PYTHONUTF8": "1"})
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
        await client.initialize()

        async def call(tool, **kwargs):
            reply = await client.call_tool(tool, dict(workdir=str(workdir), **kwargs))
            if reply.isError:
                raise RuntimeError(reply.content[0].text[:500])
            return reply.structuredContent or json.loads(reply.content[0].text)

        names = {x.name for x in (await client.list_tools()).tools}
        assert {"ew_company", "ew_lceda_cli", "ew_lceda_apply_pcb", "ew_studio"} <= names
        print(len(names), "MCP tools")
        await call("ew_company", action="demo", params={"size": "pair"})
        data = await call("ew_company", action="run")
        assert data["tasks"][2]["verdict"] == "pass"
        await call("ew_company", action="assign", params={"agent": "mechanical", "action": "consult",
                                                         "title": "协议验证", "after": [3]})
        job = await call("ew_company_claim")
        assert job["packet"]["upstream"][0]["result"]["data"]["count"] == 9
        credentials = {"run": job["run"], "token": job["token"]}
        await call("ew_company_heartbeat", **credentials)
        out = await call("ew_company_complete", answer="协议回环测试", **credentials)
        assert out["verdict"] == "review"
        print("pair / handoff / claim / heartbeat / complete OK")
        if session:
            doc = await call("ew_lceda_cli", action="snapshot", params={"session": session})
            assert doc["snapshot_hash"] and doc["type"] in ("pcb", "page")
            print("live snapshot", doc["type"], doc["summary"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--session")
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(verify(tmp, parser.parse_args().session))
