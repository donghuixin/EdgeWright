"""Native JLCEDA Pro CLI adapter. Opaque forwarding is confined to the user's own terminal."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from .lceda_bridge import StdioLcedaBackend, build_invoke_code, find_lceda_executable
from .transaction import (
    apply_pcb_transaction,
    apply_schematic_transaction,
    capture_snapshot,
    run_native_signoff,
    undo_last_pcb_transaction,
)


def executable_path(explicit=None):
    path = find_lceda_executable(explicit)
    if not path:
        raise FileNotFoundError("找不到嘉立创 EDA 专业版，请配置 EDGEWRIGHT_LCEDA_EXE 指向官方可执行文件")
    if Path(path).suffix.lower() in {".cmd", ".bat"}:
        raise ValueError("需要原生可执行文件")
    return path


def forward(argv):
    # Do not buffer, parse, recode or strip flags: --mcp stdio is a streaming transport.
    return subprocess.call([executable_path(), *argv], stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr)


def decode(raw, status=0):
    try:
        reply = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, UnicodeError) as exc:
        raise RuntimeError(f"EDA CLI 未返回合法 JSON，退出码 {status}") from exc
    if not isinstance(reply, dict) or reply.get("ok") is not True or status:
        detail = reply.get("error", reply) if isinstance(reply, dict) else reply
        raise RuntimeError("EDA CLI · " + json.dumps(detail, ensure_ascii=False)[:1400])
    if "value" not in reply and "data" not in reply:
        raise RuntimeError("EDA CLI 缺失 value/data 字段")
    return reply.get("value", reply.get("data"))


class CliLcedaBackend:
    """Same backend interface as Studio. No fallback to a different user session."""

    native = True

    def __init__(self, executable=None, timeout_s=90):
        self.executable = executable_path(executable)
        self.timeout_s = timeout_s

    def _request(self, args, source=None):
        try:
            p = subprocess.run(
                [self.executable, *args],
                input=source.encode() if source is not None else None,
                capture_output=True,
                timeout=self.timeout_s + 10,
                shell=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("EDA CLI 超时，编辑器可能仍在执行。请先回读现场，禁止自动重发") from exc
        return decode(p.stdout, p.returncode)

    async def request(self, *args, source=None):
        return await asyncio.to_thread(self._request, list(args), source)

    async def list_sessions(self):
        data = await self.request("session", "list")
        if not isinstance(data, list):
            raise RuntimeError("无法解析会话列表")
        return data

    async def active(self):
        return [s for s in await self.list_sessions() if s.get("status") == "alive"]

    async def probe(self):
        doctor = await self.request("doctor")
        return {
            "doctor": doctor,
            "sessions": [
                {k: s.get(k) for k in ("sessionId", "title", "mode", "headless", "origin")}
                for s in await self.active()
            ],
        }

    async def inspect(self, area, query=""):
        if area not in ("api", "format"):
            raise ValueError("请选择 API 或格式文档")
        if not isinstance(query, str) or len(query) > 150 or query.startswith("-"):
            raise ValueError("请输入搜索关键字")
        return await self.request("doc", area, *(["--search", query] if query else []))

    async def run_script(self, script_name, args=None, session_id=None):
        if not session_id or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", str(session_id)):
            raise ValueError("必须指定目标会话 ID")
        if script_name == "schematic_apply.js" and (args or {}).get("pinNetUpdates"):
            raise ValueError("原生连通性须通过导线与网络标识建立，不能用 pin_net_updates 模拟")
        if script_name == "export_fab.js" and (args or {}).get("exportFiles"):
            raise ValueError("本入口只运行 ERC/DRC。如需制造文件，请用原生 CLI 显式选择格式与导出位置")
        if script_name not in (
            "snapshot_full.js",
            "pcb_apply.js",
            "schematic_apply.js",
            "export_fab.js",
            "library_build.js",
            "documents.js",
            "select.js",
            "save.js",
            "preview.js",
        ):
            raise ValueError("仅允许注册的工程脚本")
        source = build_invoke_code(script_name, args)
        result = await self.request(
            "invoke",
            "--session",
            str(session_id),
            "--timeout",
            str(int(1000 * self.timeout_s)),
            "--code-file",
            "-",
            source=source,
        )
        if not isinstance(result, dict) or result.get("ok") is False:
            raise RuntimeError("工程脚本未返回有效结果 · " + str(result)[:300])
        return result


def backend(executable=None):
    mode = os.environ.get("EDGEWRIGHT_LCEDA_TRANSPORT", "cli").lower()
    if mode == "stdio":
        return StdioLcedaBackend(executable)
    if mode != "cli":
        raise ValueError("EDGEWRIGHT_LCEDA_TRANSPORT 仅支持 cli 和 stdio")
    return CliLcedaBackend(executable)


@contextmanager
def exclusive(name):
    """OS-released advisory lock shared between local workspaces and processes."""
    folder = Path(tempfile.gettempdir()) / "edgewright-locks"
    folder.mkdir(exist_ok=True)
    path = folder / hashlib.sha256(str(name).encode()).hexdigest()
    with path.open("a+b") as file:
        try:
            if os.name == "nt":
                import msvcrt

                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("该会话或项目正由其他操作占用，请稍后刷新") from exc
        yield


async def operate(cli, workdir, action, session, *, expected="", patch=None, document="", project="",
                  before_write=None):
    from .config import load_config

    if not session:
        raise ValueError("请显式选择 EDA 会话")
    with exclusive("session:" + str(session)), exclusive("project:" + str(Path(workdir).resolve())):
        if action == "documents":
            return await cli.run_script("documents.js", session_id=session)
        if action == "select":
            if not project or not document:
                raise ValueError("需要工程和文档 ID")
            return await cli.run_script("select.js", {"project": project, "document": document}, session)
        if action == "snapshot":
            return await capture_snapshot(cli, workdir, session_id=session)
        if action == "check":
            return await run_native_signoff(cli, workdir, session_id=session)
        if not expected:
            raise ValueError("需要提供已核对的快照指纹")
        if action in ("pcb", "schematic"):
            if not isinstance(patch, dict) or not any(patch.values()):
                raise ValueError("补丁为空")
            function = apply_pcb_transaction if action == "pcb" else apply_schematic_transaction
            return await function(
                cli, workdir, patch, expected_hash=expected, session_id=session, before_write=before_write
            )
        if action not in ("save", "undo"):
            raise ValueError("未知的 EDA 操作")
        if load_config(workdir)["review_only"]:
            raise PermissionError("工作区为只读")
        snap = await capture_snapshot(cli, workdir, session_id=session, persist=False)
        if snap["snapshot_hash"] != expected:
            raise ValueError("快照已变化，请先重新读取")
        if action == "undo":
            return await undo_last_pcb_transaction(cli, workdir, session_id=session)
        return await cli.run_script(
            "save.js", {"project": snap["project"], "document": snap["document"]}, session
        )
