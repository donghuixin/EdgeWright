"""Loopback-only single-user workbench. The browser cannot submit commands or file paths."""

import asyncio
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sqlite3
import threading
import webbrowser

from .catalog import clean, encode, key
from .company import Company
from .service import native, request, preview_path
from .workflow import documents
from edgewright_mcp.config import load_config
from edgewright_mcp.native import find_lceda_executable

STATIC = Path(__file__).with_name("studio")
ASSETS = {
    "/": ("index.html", "text/html"),
    "/studio.css": ("studio.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/flow.js": ("flow.js", "text/javascript"),
    "/board.js": ("board.js", "text/javascript"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}


class Bench:
    def __init__(self, company):
        self.enable_codex = False
        self.main = company
        self.projects = company.root / "projects"
        self.lock = threading.Lock()
        self.token = secrets.token_urlsafe(32)

    def available(self):
        return sorted(
            p.name
            for p in self.projects.glob("*")
            if p.is_dir() and not p.is_symlink() and (p / ".edgewright/company/team.sqlite").is_file()
        )

    def resolve(self, project, create=False):
        if not project and not create:
            return self.main
        path = self.projects / key(project)
        if path.resolve().parent != self.projects.resolve() or path.is_symlink():
            raise ValueError("项目路径无效")
        if create:
            path.mkdir(parents=True, exist_ok=False)
        elif project not in self.available():
            raise ValueError("找不到项目")
        return Company(path)

    def dispatch(self, action, params, project=""):
        if action == "create":
            with self.lock:
                return {"project": self.resolve(params["id"], True).workspace.name}
        c = self.resolve(project)
        if action == "status":
            status = c.status()
            docs = documents(c, status["inputs"])
            return dict(
                status,
                model_enabled=self.enable_codex,
                documents=docs,
                project=project,
                main=self.main.workspace.name,
                projects=self.available(),
                editor={
                    "installed": bool(find_lceda_executable()),
                    "review_only": load_config(c.workspace)["review_only"],
                },
            )
        if action == "model":
            if (
                not self.enable_codex
                or params.get("confirm") != "codex"
                or type(params.get("task")) is not int
            ):
                raise ValueError("本次服务未授权执行模型")
            return c.model_turn(params["task"])
        if action.startswith("eda."):
            operation = action[4:]
            if operation in ("pcb", "schematic", "save", "undo"):
                if not params.get("expected") or params.pop("confirm", None) != params["expected"]:
                    raise ValueError("请核对目标和快照后提交")
                # Dedicated CLI is used for writes. Never accept code, executable, path or endpoint.
            if operation not in (
                "probe",
                "docs",
                "documents",
                "select",
                "snapshot",
                "check",
                "pcb",
                "schematic",
                "save",
                "undo",
            ):
                raise ValueError("未注册的编辑器操作")
            return asyncio.run(native(c, operation, params))
        if action == "board":
            source = params["source"]
            if source in ("pcb", "page") or source.startswith("eda-"):
                if source == "eda-index":
                    raise ValueError("请指定图页或 PCB")
                snap = c.get(source)
                if snap.get("type") == "page":
                    cache = preview_path(c, snap)
                    if cache.is_file():
                        snap["preview"] = json.loads(cache.read_text(encoding="utf8"))
                return snap
            if source != "place":
                raise ValueError("未知视图")
            report = c.show(int(params["task"]))
            if report["task"]["action"] != "place" or not report["evidence"]:
                raise ValueError("布局需要重新计算")
            return report["evidence"]["result"]["data"]
        return request(c, action, params, owner=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, payload, mime="application/json"):
        body = payload if isinstance(payload, bytes) else encode(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
            "form-action 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:",
        )
        self.end_headers()
        self.wfile.write(body)

    def valid_host(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self.valid_host() or self.path not in ASSETS:
            return self.reply(404, {"error": "Not found"})
        name, mime = ASSETS[self.path]
        self.reply(200, (STATIC / name).read_bytes(), mime)

    def do_POST(self):
        origin = "http://127.0.0.1:" + str(self.server.server_port)
        auth = self.headers.get("Authorization", "")
        if (
            not self.valid_host()
            or self.path != "/api"
            or self.headers.get("Origin", origin) != origin
            or not hmac.compare_digest(auth.encode(), ("Bearer " + self.server.bench.token).encode())
            or self.headers.get_content_type() != "application/json"
        ):
            # Drain small rejected bodies before closing the socket on Windows.
            length = self.headers.get("Content-Length", "")
            if length.isdigit() and len(length) < 6:
                self.connection.settimeout(2)
                self.rfile.read(int(length))
            return self.reply(403, {"error": "请从终端打印的本次工作台链接进入"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16 * 1024 * 1024:
                raise ValueError("请求必须在 16 MB 以内")
            self.connection.settimeout(30)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or not isinstance(data.get("params", {}), dict):
                raise ValueError("请求格式错误")
            result = self.server.bench.dispatch(
                clean(data["action"]), data.get("params", {}), data.get("project", "")
            )
            self.reply(200, {"data": result})
        except ConnectionError:
            return
        except (
            ValueError,
            TypeError,
            RuntimeError,
            OSError,
            KeyError,
            sqlite3.Error,
            AttributeError,
            IndexError,
        ) as exc:
            self.reply(400, {"error": str(exc)[:1400]})


def make_server(company, port=0):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.bench = Bench(company)
    return server


def serve(company, port=0, launch=False, enable_codex=False):
    with make_server(company, port) as server:
        server.bench.enable_codex = enable_codex
        url = f"http://127.0.0.1:{server.server_port}/#{server.bench.token}"
        print(f"EdgeWright · {company.workspace}\n{url}", flush=True)
        if launch:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
