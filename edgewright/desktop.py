"""Print a local stdio MCP entry for an existing desktop client. Never change its files."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from importlib import metadata
from pathlib import Path
from queue import Empty, Queue
from threading import Thread

SERVER = Path(__file__).resolve().parents[1] / "edgewright_mcp" / "server.py"
CLIENTS = ("codex", "antigravity", "claude", "vscode", "vscode-local")
EXPECTED = {
    "ew_company",
    "ew_company_claim",
    "ew_company_complete",
    "ew_lceda_cli",
    "ew_studio",
}


def _has_sdk() -> bool:
    try:
        major, minor, *_ = metadata.version("mcp").split(".")
        return int(major) == 1 and int(minor) >= 28
    except (metadata.PackageNotFoundError, ValueError):
        return False


def launch_spec(python: str | None = None, uv: bool = False) -> dict:
    """Use absolute paths but keep Python virtual-environment symlinks intact."""
    if python and uv:
        raise ValueError("--python 与 --uv 只能选一个")
    if not SERVER.is_file():
        raise FileNotFoundError(f"找不到 EdgeWright MCP 入口 {SERVER}")
    use_uv = uv or (not python and not _has_sdk())
    name = "uv" if use_uv else (python or sys.executable)
    executable = shutil.which(os.path.expanduser(name))
    if not executable:
        if use_uv:
            raise FileNotFoundError(
                "未找到 uv，请用 --python 指定已安装 mcp>=1.28,<2 的 Python 3.11+"
            )
        raise FileNotFoundError(f"找不到指定解释器 {name}")
    if os.name == "nt" and Path(executable).suffix.lower() in {".cmd", ".bat"}:
        raise ValueError("请直接指定 Python 或 uv 的可执行文件")
    args = ["run", "--no-project", "--script"] if use_uv else ["-B", "-X", "utf8"]
    return {"command": os.path.abspath(executable), "args": [*args, str(SERVER)]}


def render(client: str, spec: dict) -> str:
    """Allowlist only the launch fields, never include ambient model keys or credentials."""
    entry = {"command": spec["command"], "args": list(spec["args"])}
    if client == "codex":
        entry.update(startup_timeout_sec=90, tool_timeout_sec=180)
        lines = [f"{k} = {json.dumps(v, ensure_ascii=False)}" for k, v in entry.items()]
        return "\n".join(["[mcp_servers.edgewright]", *lines])
    if client not in CLIENTS:
        raise ValueError("未知桌面客户端")
    if client in ("vscode", "vscode-local"):
        entry["type"] = "stdio"
    group = "servers" if client == "vscode-local" else "mcpServers"
    return json.dumps({group: {"edgewright": entry}}, indent=2, ensure_ascii=False)


def check(spec: dict, timeout: float = 90) -> int:
    """Check the generated command over stdio, without loading a desktop profile or opening a project."""
    replies = Queue()
    deadline = time.monotonic() + timeout
    with subprocess.Popen(
        [spec["command"], *spec["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as child:

        def read():
            for line in child.stdout:
                replies.put(line)
            replies.put(None)

        reader = Thread(target=read, daemon=True)
        reader.start()

        def send(method, params, request_id=None):
            packet = {"jsonrpc": "2.0", "method": method, "params": params}
            if request_id is not None:
                packet["id"] = request_id
            child.stdin.write(json.dumps(packet).encode() + b"\n")
            child.stdin.flush()
            if request_id is None:
                return None
            while True:
                try:
                    line = replies.get(timeout=max(0, deadline - time.monotonic()))
                except Empty as exc:
                    raise RuntimeError(
                        "本地 MCP 初始化超时，请检查解释器及依赖环境"
                    ) from exc
                if line is None:
                    raise RuntimeError(
                        "MCP 提前退出，请确认目标 Python 已安装 mcp>=1.28,<2"
                    )
                reply = json.loads(line)
                if not isinstance(reply, dict) or reply.get("jsonrpc") != "2.0":
                    raise RuntimeError("服务进程没有输出合法的 MCP 消息")
                if reply.get("id") == request_id:
                    if "error" in reply or not isinstance(reply.get("result"), dict):
                        raise RuntimeError(f"MCP 请求失败 {method}")
                    return reply["result"]

        try:
            init = send(
                "initialize",
                {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "edgewright-setup", "version": "1.0"},
                },
                1,
            )
            if "tools" not in init.get("capabilities", {}):
                raise RuntimeError("目标进程未提供 MCP 工具")
            send("notifications/initialized", {})
            tools = send("tools/list", {}, 2).get("tools", [])
            names = {
                item["name"]
                for item in tools
                if isinstance(item, dict) and "name" in item
            }
            missing = EXPECTED - names
            if missing:
                raise RuntimeError(f"缺少工具 {', '.join(sorted(missing))}")
            return len(names)
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            reader.join(timeout=1)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m edgewright.desktop",
        description="仅打印本机 MCP 接入配置，不改写客户端。",
    )
    parser.add_argument("client", choices=CLIENTS)
    engine = parser.add_mutually_exclusive_group()
    engine.add_argument(
        "--python", metavar="PATH", help="已安装 mcp>=1.28,<2 的 Python 3.11+"
    )
    engine.add_argument(
        "--uv", action="store_true", help="使用 uv 启动，首次连接可能下载依赖"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="启动本地服务并验证工具发现，uv 首次运行可能下载依赖",
    )
    args = parser.parse_args(argv)
    try:
        spec = launch_spec(args.python, args.uv)
        if args.check:
            count = check(spec)
            print(
                f"本地 MCP 握手成功，发现 {count} 个工具。尚未修改客户端。",
                file=sys.stderr,
            )
        print(render(args.client, spec))
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"EdgeWright · {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf8")
    raise SystemExit(main())
