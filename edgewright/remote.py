"""Optional loopback relay. The local owner grants one work order, never a workspace session."""

import argparse
import getpass
import json
import os
import secrets
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .catalog import clean, digest, encode
from .collab import context
from .company import Company, event, fail, tasks

HOST = "127.0.0.1"
ASSETS = {
    "/": ("remote.html", "text/html"),
    "/remote.js": ("remote.js", "text/javascript"),
    "/remote.css": ("remote.css", "text/css"),
}


def _scope(db, task, kind):
    graph = tasks(db)
    item = graph[task]
    if not item.get("active", True):
        raise ValueError("不可使用旧版工单")
    agent = dict(
        db.execute("SELECT * FROM agents WHERE id=?", (item["agent"],)).fetchone()
    )
    if kind == "mobile":
        if item["state"] != "done" or item["decision"] or not item["run"]:
            raise ValueError("仅可审批已完成且待接收的交付")
        downstream = {task}
        for i, row in graph.items():
            if row.get("active", True) and downstream.intersection(row["deps"]):
                downstream.add(i)
        affected = sorted(downstream - {task})
        return item, digest([item, [graph[i] for i in affected]]), affected
    if (
        item["action"] != "consult"
        or item["state"] != "queued"
        or agent["profile"] != "host"
        or agent["paused"]
    ):
        raise ValueError("请选择由在岗成员负责的 host 研判待办")
    source = db.execute(
        "SELECT revision,sha256 FROM inputs WHERE id=?", (item["source"],)
    ).fetchone()
    if (item["source"] and not source) or any(
        graph[i]["state"] != "done" for i in item["deps"]
    ):
        raise ValueError("请先补齐输入并完成前置工单")
    return (
        item,
        digest(
            [
                item,
                agent,
                context(db, item),
                list(source) if source else None,
                [graph[i]["sha256"] for i in item["deps"]],
            ]
        ),
        [],
    )


@dataclass
class Grant:
    id: str
    kind: str
    task: int
    agent: str
    expected: str
    run: str | None
    expires: float
    affected: list[int]
    ticket: dict | None = field(default=None, repr=False)


class ScopedCompany(Company):
    """The scope and the actual write are checked inside the same BEGIN IMMEDIATE."""

    def __init__(self, company, grant):
        self.workspace, self.root = company.workspace, company.root
        self.grant = grant

    @contextmanager
    def db(self):
        g = self.grant
        with super().db() as db:
            if time.time() >= g.expires:
                raise PermissionError("授权已到期")
            if g.ticket:
                t = tasks(db)[g.task]
                if (
                    t["run"] != g.ticket["run"]
                    or t["state"] != "running"
                    or not t.get("active", True)
                ):
                    raise ValueError("执行已失效")
            else:
                t, fingerprint, _ = _scope(db, g.task, g.kind)
                if fingerprint != g.expected:
                    raise ValueError("授权时的工单或输入已变化")
            if t["agent"] != g.agent:
                raise ValueError("负责人已变化")
            yield db


class Relay:
    def __init__(self, company, minutes=15):
        if type(minutes) is not int or not 1 <= minutes <= 60:
            raise ValueError("授权时间为 1 至 60 分钟")
        self.company = company
        self.minutes = minutes
        self.grants = {}
        self.lock = threading.Lock()

    def issue(self, kind, task):
        if kind not in ("node", "mobile") or type(task) is not int or task <= 0:
            raise ValueError("需要授权种类和正整数工单编号")
        with self.lock, self.company.db() as db:
            item, fingerprint, affected = _scope(db, task, kind)
            grant = Grant(
                secrets.token_hex(5),
                kind,
                task,
                item["agent"],
                fingerprint,
                item["run"],
                time.time() + 60 * self.minutes,
                affected,
            )
            token = secrets.token_urlsafe(24)
            event(
                db,
                "remote",
                f"授权 {kind} · {grant.id} · {self.minutes} 分钟",
                task,
                grant.agent,
            )
            self.grants[digest(token)] = grant
            return grant, token

    def revoke(self, identifier):
        with self.lock:
            key = next((k for k, v in self.grants.items() if v.id == identifier), None)
            if not key:
                raise ValueError("未找到有效授权")
            g = self.grants.pop(key)
            with self.company.db() as db:
                if g.ticket:
                    task = tasks(db)[g.task]
                    if task["run"] == g.ticket["run"] and task["state"] == "running":
                        fail(
                            db,
                            task["run"],
                            g.task,
                            "节点授权已撤销，请在本机确认是否重试",
                        )
                event(db, "remote", f"撤销 {g.kind} · {g.id}", g.task, g.agent)

    def dispatch(self, token, p):
        with self.lock:
            key = digest(token)
            g = self.grants.get(key)
            if not g or g.expires <= time.time():
                self.grants.pop(key, None)
                raise PermissionError("无效授权")
            company = ScopedCompany(self.company, g)
            op = p["action"]
            if g.kind == "mobile":
                if op == "review":
                    view = company.show(g.task)
                    task = view["task"]
                    return {
                        "project": company.workspace.name,
                        "task": g.task,
                        "agent": g.agent,
                        "run": g.run,
                        "title": task["title"],
                        "verdict": task["verdict"],
                        "sha256": task["sha256"],
                        "result": view["evidence"]["result"],
                        "affected": g.affected,
                        "expires": g.expires,
                    }
                if op not in ("accept", "return"):
                    raise PermissionError("无此权限")
                if (
                    p.get("expected") != g.run
                    or p.get("task") != g.task
                    or p.get("agent") != g.agent
                ):
                    raise ValueError("授权不匹配")
                note = clean(p.get("reason", ""), 1900) if op == "return" else ""
                result = company.decide(
                    g.task, op, f"移动审批 {g.id} {note}".strip(), expected=g.run
                )
                del self.grants[key]
                return result
            if op not in ("claim", "heartbeat", "complete"):
                raise PermissionError("无此权限")
            lease = min(300, int(g.expires - time.time()))
            if lease < 1:
                raise PermissionError("授权已到期")
            if op == "claim":
                if g.ticket is None:
                    g.ticket = company.claim(task=g.task, lease=lease)
                    if not g.ticket:
                        raise ValueError("本工单暂不可领取")
                else:
                    with company.db() as db:
                        company._auth(db, g.ticket["run"], g.ticket["token"])
                return {k: g.ticket[k] for k in ("packet", "run", "until")}
            if not g.ticket or p.get("run") != g.ticket["run"]:
                raise PermissionError("领取不匹配")
            run, secret = g.ticket["run"], g.ticket["token"]
            if op == "heartbeat":
                g.ticket["until"] = company.heartbeat(run, secret, lease)
                return {"until": g.ticket["until"]}
            result = company.complete(run, secret, clean(p["answer"], 200000))
            del self.grants[key]
            return result


class RemoteHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def _reply(self, status, body, mime="application/json"):
        if not isinstance(body, bytes):
            body = encode(body).encode()
        self.send_response(status)
        for name, value in (
            ("Content-Type", mime + "; charset=utf-8"),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
            ("Referrer-Policy", "no-referrer"),
            ("X-Frame-Options", "DENY"),
            ("X-Content-Type-Options", "nosniff"),
            (
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'",
            ),
        ):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _origin_ok(self):
        addr = f"{HOST}:{self.server.server_port}"
        return (
            self.headers.get("Host") == addr
            and self.headers.get("Origin", "http://" + addr) == "http://" + addr
        )

    def do_GET(self):
        if not self._origin_ok() or self.path not in ASSETS:
            return self._reply(404, {})
        name, mime = ASSETS[self.path]
        self._reply(200, (Path(__file__).with_name("studio") / name).read_bytes(), mime)

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024 * 1024:
                return self._reply(413, {})
            body = self.rfile.read(size)
            auth = self.headers.get("Authorization", "")
            if (
                not self._origin_ok()
                or self.path != "/relay"
                or self.headers.get_content_type() != "application/json"
                or not auth.startswith("Bearer ")
                or len(auth) > 128
            ):
                raise PermissionError
            p = json.loads(body)
            if not isinstance(p, dict):
                raise TypeError
            data = self.server.relay.dispatch(auth[7:], p)
            self._reply(200, {"data": data})
        except PermissionError:
            self._reply(403, {"error": "配对凭据无效、已撤销、已到期或不具备此权限。"})
        except (KeyError, TypeError, ValueError, OSError, RuntimeError, sqlite3.Error):
            self._reply(
                409, {"error": "工单或输入已变化、存在阻断或请求无效，请在主机复核。"}
            )


def make_relay(company, port=0, minutes=15):
    relay = Relay(company, minutes)
    server = ThreadingHTTPServer((HOST, port), RemoteHandler)
    server.relay = relay
    return server


def serve(company, port, minutes):
    if not sys.stdout.isatty() or not sys.stdin.isatty():
        raise ValueError("需在本机交互式终端配对，避免将凭据写入日志")
    with make_relay(company, port, minutes) as server:
        relay = server.relay
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        print(
            f"EdgeWright · http://{HOST}:{server.server_port}/ · 授权有效 {minutes} 分钟"
        )
        print("节点可查看本工单的技能、输入、上游交付、成员笔记、近期会话及相关决策。")
        print("手机审批可查看当次交付。确保可信终端和接收人，不要分享至群聊或日志。")
        print("node 工单号 | mobile 工单号 | revoke 授权ID | list | quit")
        try:
            while True:
                args = input("配对 > ").split()
                if args == ["quit"]:
                    break
                try:
                    if args == ["list"]:
                        with relay.lock:
                            for g in relay.grants.values():
                                print(
                                    g.id,
                                    g.kind,
                                    g.task,
                                    g.agent,
                                    max(0, int(g.expires - time.time())),
                                    "秒",
                                )
                    elif len(args) == 2 and args[0] == "revoke":
                        relay.revoke(args[1])
                        print("已撤销")
                    elif len(args) == 2 and args[0] in ("node", "mobile"):
                        g, token = relay.issue(args[0], int(args[1]))
                        print(
                            f"授权 {g.id} · {g.kind} · #{g.task} · {g.agent} · 配对凭据仅交给指定设备"
                        )
                        print(token)
                    else:
                        print("请输入 node、mobile、revoke、list 或 quit")
                except (KeyError, ValueError, sqlite3.Error):
                    print("无法配对。请核对命令、编号、负责人、工单状态与上游交付。")
        except (KeyboardInterrupt, EOFError):
            pass
        finally:
            server.shutdown()
            with relay.lock:
                relay.grants.clear()
            thread.join()


def exchange(port, token, payload):
    conn = HTTPConnection(HOST, port, timeout=30)
    try:
        conn.request(
            "POST",
            "/relay",
            encode(payload).encode(),
            {"Content-Type": "application/json", "Authorization": "Bearer " + token},
        )
        res = conn.getresponse()
        data = json.loads(res.read())
        if res.status != 200:
            raise ValueError(f"接入失败（HTTP {res.status}），请核对授权和工单状态")
        return data["data"]
    finally:
        conn.close()


def node(args, token):
    payload = {"action": args.cmd}
    if args.cmd == "claim":
        args.out.mkdir(parents=True, exist_ok=True)
    else:
        payload["run"] = args.run
        if args.cmd == "complete":
            payload["answer"] = clean(args.answer.read_text("utf-8-sig"), 200000)
    data = exchange(args.port, token, payload)
    if args.cmd == "claim":
        # The workspace on the node is owned by the node. Never use a remote filename.
        path = args.out / "packet.json"
        with os.fdopen(
            os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
            "w",
            encoding="utf8",
        ) as f:
            f.write(encode(data["packet"]) + "\n")
        return {"packet": str(path), "run": data["run"], "until": data["until"]}
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="单工单远程协作与移动审批，仅监听本机回环"
    )
    commands = parser.add_subparsers(dest="cmd", required=True)
    for cmd in ("serve", "claim", "heartbeat", "complete"):
        p = commands.add_parser(cmd)
        p.add_argument("--port", type=int, default=8771)
        if cmd == "serve":
            p.add_argument("-w", "--workspace", type=Path, required=True)
            p.add_argument("--minutes", type=int, default=15)
        elif cmd == "claim":
            p.add_argument("--out", type=Path, required=True)
        else:
            p.add_argument("--run", required=True)
            if cmd == "complete":
                p.add_argument("--answer", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if not 1 <= args.port <= 65535:
            raise ValueError("端口超出范围")
        if args.cmd == "serve":
            serve(Company(args.workspace), args.port, args.minutes)
        else:
            token = os.environ.get("EDGEWRIGHT_NODE_TOKEN")
            if not token and not sys.stdin.isatty():
                raise ValueError(
                    "请在终端输入授权，或给当前进程设置 EDGEWRIGHT_NODE_TOKEN"
                )
            print(encode(node(args, token or getpass.getpass("节点配对凭据 "))))
    except (ValueError, KeyError, RuntimeError, sqlite3.Error, OSError) as exc:
        print(f"EdgeWright · {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
