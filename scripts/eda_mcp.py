"""Read-only adapters for LCEDA Pro and HackInvent/kicad-mcp over stdio."""

import asyncio
import json
import math
from pathlib import Path
import shutil
import sys

from design_review import unique_fields


LCEDA_SCRIPT = Path(__file__).with_name("read_lceda.js")


def unwrap(value):
    if not isinstance(value, dict):
        raise ValueError("expected an MCP object")
    if "ok" in value:
        if value["ok"] is not True:
            raise ValueError(f"LCEDA: {value.get('error', 'command failed')}")
        return value.get("data", value.get("value"))
    return value


def normalize(source, payload):
    """Accept both direct MCP replies and the host's captured read-only responses."""
    raw = unwrap(payload)
    if source == "lceda":
        if not raw["project"] or not raw["document"] or raw["type"] not in ("pcb", "page"):
            raise ValueError("missing LCEDA document identity")
        board = f"{raw['project']}/{raw['document']}"
        info = {"type": raw["type"]}
        rows = raw["parts"]
    else:
        info = raw["get_board_info"]
        if raw.get("get_board_info_after", info) != info:
            raise ValueError("KiCad board changed during capture")
        board = info["name"]
        bom = raw["get_bom"]
        stack = raw["get_board_stackup"]
        footprints = raw["list_footprints"]["footprints"]
        if not board or board != bom["board"] or board != stack["board"]:
            raise ValueError("KiCad board changed during capture")
        if len(footprints) != info["footprint_count"] or len(bom["rows"]) != len(footprints):
            raise ValueError("incomplete KiCad snapshot: include DNP and excluded footprints")
        by_ref = {item["reference"]: item for item in footprints}
        rows = []
        for item in bom["rows"]:
            ref, = item["references"]
            part = by_ref[ref]
            if item["value"] != part["value"]:
                raise ValueError(f"{ref}: conflicting values during capture")
            fields = {k: v for k, v in item["fields"].items() if v != ""}
            rows.append(dict(reference=ref, value=part["value"], fields=fields,
                             footprint=item["footprint"], dnp=item["dnp"],
                             mpn=fields.get("MPN") or fields.get("Manufacturer Part Number", ""),
                             x_mm=part["position"]["x_mm"], y_mm=part["position"]["y_mm"],
                             layer=part["layer"], rotation=part["rotation_degrees"]))
        info = dict(info, thickness_mm=stack["total_thickness_mm"], type="pcb")
    parts = {}
    for row in rows:
        ref = row["reference"]
        if not isinstance(ref, str) or not ref.strip() or ref in parts or "?" in ref:
            raise ValueError(f"missing, ambiguous or duplicate reference {ref!r}")
        if not isinstance(row["fields"], dict):
            raise ValueError(f"{ref}: invalid fields")
        if info["type"] == "pcb":
            for axis in ("x_mm", "y_mm", "rotation"):
                if type(row[axis]) not in (int, float) or not math.isfinite(row[axis]):
                    raise ValueError(f"{ref}: invalid {axis}")
        parts[ref] = {k: v for k, v in row.items() if k != "reference"}
    if not parts:
        raise ValueError("empty document: open the target design")
    return {"source": source, "board": board, "info": info, "parts": parts}


async def capture(call, source, session_id=None):
    if source == "lceda":
        await call("LCEDA-Pro.help", {})
        sessions = unwrap(await call("LCEDA-Pro.call", {"path": "session.list", "input": {}}))
        active = [s["sessionId"] for s in sessions if s["status"] == "alive"]
        if session_id is None and len(active) == 1:
            session_id = active[0]
        if session_id not in active:
            raise ValueError(f"select an active LCEDA --session from {active} or use host MCP")
        payload = await call("LCEDA-Pro.call", {
            "path": "invoke",
            "input": {"session": session_id, "code": LCEDA_SCRIPT.read_text(encoding="utf-8")},
        })
    else:
        info = await call("get_board_info", {})
        payload = {
            "get_board_info": info,
            "list_footprints": await call("list_footprints", {}),
            "get_bom": await call("get_bom", dict(grouped=False, include_dnp=True,
                                                   include_excluded=True)),
            "get_board_stackup": await call("get_board_stackup", {}),
        }
        if info != await call("get_board_info", {}):
            raise ValueError("KiCad board changed during capture")
    return normalize(source, payload)


async def run_mcp(args, consume):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    if args.source == "lceda":
        command = args.server or shutil.which("lceda-pro")
        mac = Path("/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro")
        if not command and mac.is_file():
            command = str(mac)
        argv = ["--mcp", "stdio"]
    else:
        command = args.server or shutil.which("kicad-mcp")
        argv = ["serve", "--transport", "stdio", "--read-only"]
    if not command:
        raise ValueError("MCP executable not found: supply --server or use the host connection")
    params = StdioServerParameters(command=command, args=argv)
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
        await asyncio.wait_for(client.initialize(), 30)

        async def call(name, inputs):
            result = await asyncio.wait_for(client.call_tool(name, inputs), 45)
            if result.isError:
                raise ValueError(f"{name}: {result.content[0].text[:400]}")
            if result.structuredContent is not None:
                return result.structuredContent
            return json.loads(result.content[0].text, object_pairs_hook=unique_fields)

        last = None
        while True:
            try:
                snapshot = await capture(call, args.source, args.session)
                if snapshot != last:
                    status = consume(snapshot)
                    last = snapshot
            except (ValueError, KeyError, TypeError, ArithmeticError, TimeoutError) as error:
                if not args.watch:
                    raise
                last = None
                print(f"capture skipped: {error}", file=sys.stderr, flush=True)
            if not args.watch:
                return status
            await asyncio.sleep(args.watch)
