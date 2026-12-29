"""LCEDA Pro stdio MCP bridge and deterministic in-memory simulator for offline verification."""

from __future__ import annotations

import asyncio
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
from typing import Any, Protocol

from edgewright_mcp import JS_DIR


class LcedaBackend(Protocol):
    async def run_script(self, script_name: str, args: dict[str, Any] | None = None, session_id: str | None = None) -> dict[str, Any]:
        ...


def find_lceda_executable(explicit: str | None = None) -> str | None:
    explicit = explicit or os.environ.get("EDGEWRIGHT_LCEDA_EXE")
    if explicit:
        path = Path(explicit)
        return str(path.resolve()) if path.is_file() else shutil.which(explicit)
    found = shutil.which("lceda-pro") or shutil.which("LCEDA-Pro")
    if found:
        return found
    candidates = [
        Path("/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro"),
        Path("/Applications/EasyEDA Pro.app/Contents/MacOS/EasyEDA-Pro"),
    ]
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        candidates.append(Path(local_app) / "Programs" / "lceda-pro" / "lceda-pro.exe")
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles"), "E:/Program Files", "D:/Program Files",
                     "C:/Program Files", "E:/tools", "D:/tools"):
            if base:
                for name in ("lceda-pro", "LCEDA-Pro", "EasyEDA-Pro"):
                    candidates.append(Path(base) / name / (name + ".exe"))
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def build_invoke_code(script_name: str, args: dict[str, Any] | None = None) -> str:
    if Path(script_name).name != script_name or not script_name.endswith(".js"):
        raise ValueError("仅允许内置脚本")
    script_path = JS_DIR / script_name
    if not script_path.is_file():
        raise FileNotFoundError(f"LCEDA script not found: {script_path}")
    payload_json = json.dumps(args or {}, ensure_ascii=False, allow_nan=False)
    body = script_path.read_text(encoding="utf-8")
    return f"const __EW_ARGS__ = {payload_json};\n{body}"


def _unwrap_lceda(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("expected an object reply from LCEDA-Pro")
    if "ok" in value:
        if value["ok"] is not True:
            raise ValueError(f"LCEDA-Pro error: {value.get('error', 'invoke failed')}")
        inner = value.get("data", value.get("value"))
        if not isinstance(inner, dict):
            raise ValueError("expected structured object from LCEDA-Pro invoke script")
        return inner
    return value


class StdioLcedaBackend:
    """Connects to a live LCEDA Pro desktop instance via `lceda-pro --mcp stdio`."""

    native = True

    def __init__(self, executable: str | None = None, timeout_s: float = 45.0):
        self.executable = find_lceda_executable(executable)
        self.timeout_s = timeout_s

    async def list_sessions(self) -> list[dict[str, Any]]:
        if not self.executable:
            raise RuntimeError("LCEDA-Pro executable not found; install LCEDA Pro >= 4.1.128 or pass --server")
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(command=self.executable, args=["--mcp", "stdio"])
        async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
            await asyncio.wait_for(client.initialize(), 30.0)
            await asyncio.wait_for(client.call_tool("LCEDA-Pro.help", {}), 15.0)
            res = await asyncio.wait_for(
                client.call_tool("LCEDA-Pro.call", {"path": "session.list", "input": {}}),
                self.timeout_s,
            )
            if res.isError:
                raise RuntimeError(res.content[0].text[:400])
            raw = res.structuredContent if res.structuredContent is not None else json.loads(res.content[0].text)
            if isinstance(raw, dict) and "ok" in raw:
                if not raw["ok"]:
                    raise RuntimeError(f"LCEDA session.list failed: {raw.get('error')}")
                sessions = raw.get("data", raw.get("value", []))
            else:
                sessions = raw
            return list(sessions) if isinstance(sessions, list) else []

    async def run_script(
        self,
        script_name: str,
        args: dict[str, Any] | None = None,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        if not self.executable:
            raise RuntimeError("LCEDA-Pro executable not found; install LCEDA Pro >= 4.1.128 or pass --server")
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        if script_name == "export_fab.js" and (args or {}).get("exportFiles"):
            raise ValueError("该入口不执行制造文件导出，请使用官方 CLI")
        code = build_invoke_code(script_name, args)
        params = StdioServerParameters(command=self.executable, args=["--mcp", "stdio"])
        async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
            await asyncio.wait_for(client.initialize(), 30.0)
            await asyncio.wait_for(client.call_tool("LCEDA-Pro.help", {}), 15.0)
            sess_res = await asyncio.wait_for(
                client.call_tool("LCEDA-Pro.call", {"path": "session.list", "input": {}}),
                15.0,
            )
            if sess_res.isError:
                raise RuntimeError(sess_res.content[0].text[:400])
            sess_raw = (
                sess_res.structuredContent
                if sess_res.structuredContent is not None
                else json.loads(sess_res.content[0].text)
            )
            sessions = sess_raw.get("data", sess_raw.get("value", [])) if isinstance(sess_raw, dict) and "ok" in sess_raw else sess_raw
            active = [s["sessionId"] for s in (sessions or []) if isinstance(s, dict) and s.get("status") == "alive"]
            chosen = session_id or (active[0] if len(active) == 1 else None)
            if not chosen or chosen not in active:
                raise ValueError(f"Select an active LCEDA session from {active}")

            inv = await asyncio.wait_for(
                client.call_tool(
                    "LCEDA-Pro.call",
                    {"path": "invoke", "input": {"session": chosen, "code": code}},
                ),
                self.timeout_s,
            )
            if inv.isError:
                raise RuntimeError(inv.content[0].text[:400])
            payload = inv.structuredContent if inv.structuredContent is not None else json.loads(inv.content[0].text)
            return _unwrap_lceda(payload)


class InMemoryLcedaBackend:
    """Deterministic in-memory LCEDA document simulator for tests and offline dry-runs."""

    def __init__(
        self,
        *,
        project: str = "prj_demo",
        document: str = "doc_pcb_1",
        doc_type: str = "pcb",
        parts: list[dict[str, Any]] | None = None,
        pin_map: dict[str, str] | None = None,
    ):
        self.project = project
        self.document = document
        self.doc_type = doc_type
        self.parts = deepcopy(parts or [])
        self.pin_map = dict(pin_map or {})
        self.tracks: list[dict[str, Any]] = []
        self.vias: list[dict[str, Any]] = []
        self.pours_rebuilt = False
        self.annotations: list[dict[str, Any]] = []
        self.ratlines: list[dict[str, Any]] = []
        self.drc_errors: list[dict[str, Any]] = []

    async def run_script(
        self,
        script_name: str,
        args: dict[str, Any] | None = None,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        payload = args or {}
        if script_name == "snapshot_full.js":
            return {
                "project": self.project,
                "document": self.document,
                "title": "SimulatedBoard",
                "type": self.doc_type,
                "parts": deepcopy(self.parts),
                "pin_map": dict(self.pin_map),
                "summary": {
                    "track_count": len(self.tracks),
                    "via_count": len(self.vias),
                    "pour_count": 1 if self.pours_rebuilt else 0,
                    "ratline_count": len(self.ratlines),
                },
            }

        if script_name == "pcb_apply.js":
            if self.doc_type != "pcb":
                raise ValueError("Target document must be an open PCB in LCEDA Pro.")
            if payload.get("expectedProject") and payload["expectedProject"] != self.project:
                raise ValueError("Project mismatch")
            if payload.get("expectedDocument") and payload["expectedDocument"] != self.document:
                raise ValueError("Document mismatch")
            by_ref = {p["reference"]: p for p in self.parts}
            locked_set = set(payload.get("lockedRefs") or [])
            for mv in payload.get("moveParts") or []:
                ref = mv["reference"]
                if ref not in by_ref:
                    raise ValueError(f"Component {ref} not found on active PCB.")
                if by_ref[ref].get("locked") or ref in locked_set:
                    raise ValueError(
                        f"Refusing to move locked component {ref}. Unlock explicitly and re-verify mechanical clearances."
                    )
            moved = []
            for mv in payload.get("moveParts") or []:
                comp = by_ref[mv["reference"]]
                comp["x_mm"] = round(float(mv["x_mm"]), 4)
                comp["y_mm"] = round(float(mv["y_mm"]), 4)
                if "rotation" in mv and mv["rotation"] is not None:
                    comp["rotation"] = float(mv["rotation"])
                if "layer" in mv and mv["layer"] is not None:
                    comp["layer"] = int(mv["layer"])
                moved.append(mv["reference"])
            for tr in payload.get("addTracks") or []:
                self.tracks.append(dict(tr))
            for via in payload.get("addVias") or []:
                self.vias.append(dict(via))
            if payload.get("rebuildCopper"):
                self.pours_rebuilt = True
            readback = {
                p["reference"]: {
                    "x_mm": p["x_mm"],
                    "y_mm": p["y_mm"],
                    "layer": p.get("layer", 1),
                    "rotation": p.get("rotation", 0.0),
                    "locked": bool(p.get("locked", False)),
                }
                for p in self.parts
            }
            return {
                "project": self.project,
                "document": self.document,
                "applied": {
                    "moved": moved,
                    "tracks_added": len(payload.get("addTracks") or []),
                    "vias_added": len(payload.get("addVias") or []),
                    "pours_rebuilt": bool(payload.get("rebuildCopper")),
                },
                "readback_parts": readback,
            }

        if script_name == "schematic_apply.js":
            if self.doc_type != "page":
                raise ValueError("Target document must be an open schematic page in LCEDA Pro.")
            if payload.get("expectedProject") and payload["expectedProject"] != self.project:
                raise ValueError("Project mismatch")
            if payload.get("expectedDocument") and payload["expectedDocument"] != self.document:
                raise ValueError("Document mismatch")
            for note in payload.get("annotations") or []:
                self.annotations.append(dict(note))
            for pin_key, net_name in (payload.get("pinNetUpdates") or {}).items():
                self.pin_map[str(pin_key)] = str(net_name)
            return {
                "project": self.project,
                "document": self.document,
                "applied": {
                    "wires_added": len(payload.get("wires") or []),
                    "texts_added": len(payload.get("annotations") or []),
                    "net_flags_added": len(payload.get("netFlags") or []),
                },
                "component_count": len(self.parts),
                "pin_map": dict(self.pin_map),
            }

        if script_name == "export_fab.js":
            return {
                "project": self.project,
                "document": self.document,
                "type": self.doc_type,
                "native_erc_passed": not self.drc_errors,
                "drc": {"error_count": len(self.drc_errors), "errors": deepcopy(self.drc_errors)},
                "ratline_count": len(self.ratlines),
                "ratlines": deepcopy(self.ratlines),
                "export_requested": bool(payload.get("exportFiles")),
            }

        if script_name == "library_build.js":
            mode = payload.get("mode", "search")
            if mode == "search":
                return {"mode": "search", "query": payload.get("query", ""), "matches": []}
            return {
                "mode": "verify_pads",
                "footprint_name": payload.get("name", "CUSTOM_FP"),
                "pad_count": len(payload.get("pads") or []),
                "ready_for_commit": True,
            }

        raise ValueError(f"Unknown script {script_name}")
