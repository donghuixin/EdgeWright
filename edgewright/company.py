"""Project-scoped team, task DAG, leases and evidence. Only SQLite coordinates workers."""

import hashlib
import json
import secrets
import sqlite3
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from . import __version__, models
from .catalog import ACTIONS, ROLES, clean, digest, encode, find_role, key, skills_for

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (id TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS roles (id TEXT PRIMARY KEY, spec TEXT);
CREATE TABLE IF NOT EXISTS agents (id TEXT PRIMARY KEY, role TEXT, name TEXT UNIQUE,
    paused INTEGER DEFAULT 0, memory TEXT DEFAULT '', profile TEXT NOT NULL DEFAULT 'host');
CREATE TABLE IF NOT EXISTS inputs (id TEXT PRIMARY KEY, body TEXT, sha256 TEXT, revision INTEGER);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY, agent TEXT REFERENCES agents(id), action TEXT, title TEXT,
    source TEXT, deps TEXT, resource TEXT, state TEXT DEFAULT 'queued', attempt INTEGER DEFAULT 0,
    run TEXT, verdict TEXT, summary TEXT, sha256 TEXT, decision TEXT, feedback TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, task INTEGER REFERENCES tasks(id), attempt INTEGER, worker TEXT,
    secret TEXT, until REAL, packet_sha TEXT, result_sha TEXT, error TEXT, started REAL, ended REAL);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, at REAL, kind TEXT, note TEXT, task INTEGER, agent TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS busy_agent ON tasks(agent) WHERE state='running';
CREATE UNIQUE INDEX IF NOT EXISTS busy_resource ON tasks(resource) WHERE state='running' AND resource!='';
"""


def rows(db, sql, args=()):
    return [dict(r) for r in db.execute(sql, args)]


def one(db, sql, *args):
    record = db.execute(sql, args).fetchone()
    if not record:
        raise ValueError("找不到指定记录")
    return dict(record)


def event(db, kind, note, task=None, agent=None):
    db.execute(
        "INSERT INTO events(at,kind,note,task,agent) VALUES (?,?,?,?,?)",
        (time.time(), kind, note, task, agent),
    )


def catalog(db):
    return {
        **ROLES,
        **{r["id"]: json.loads(r["spec"]) for r in db.execute("SELECT * FROM roles")},
    }


def tasks(db):
    result = {}
    for r in db.execute("SELECT * FROM tasks ORDER BY id"):
        t = dict(r)
        t["deps"] = json.loads(t["deps"])
        result[t["id"]] = t
    return result


def blocked(t, graph, agents, sources):
    if t["state"] != "queued":
        return ""
    if agents[t["agent"]]["paused"]:
        return "负责人已暂停"
    if t["source"] and t["source"] not in sources:
        return f"待输入 {t['source']}"
    waiting = [str(i) for i in t["deps"] if graph[i]["state"] != "done"]
    if waiting:
        return "等待 #" + ", #".join(waiting)
    for r in graph.values():
        if r["state"] == "running":
            if r["agent"] == t["agent"]:
                return "负责人忙碌"
            if t["resource"] and t["resource"] == r["resource"]:
                return f"资源忙碌 {t['resource']}"
    return ""


def reap(db):
    for row in rows(
        db, "SELECT id,task FROM runs WHERE ended IS NULL AND until<=?", (time.time(),)
    ):
        fail(db, row["id"], row["task"], "领取已超时，请检查现场后重试")


def fail(db, run, task, reason):
    db.execute("UPDATE runs SET error=?,ended=? WHERE id=?", (reason, time.time(), run))
    db.execute(
        "UPDATE tasks SET state='failed',summary=? WHERE id=? AND run=?",
        (reason, task, run),
    )
    event(db, "failed", reason, task)


def invalidate(db, ids, reason):
    # Dependencies always point to lower IDs; one topological pass finds all descendants.
    for i, t in tasks(db).items():
        if i not in ids and ids.isdisjoint(t["deps"]):
            continue
        ids.add(i)
        if t["state"] == "running":
            raise ValueError(f"#{i} 仍在执行，请等待完成")
        db.execute(
            """UPDATE tasks SET state='queued',run=NULL,verdict=NULL,summary=NULL,
                   sha256=NULL,decision=NULL WHERE id=?""",
            (i,),
        )
        event(db, "requeued", reason, i, t["agent"])
    return sorted(ids)


def write_new(path, value):
    with path.open("x", encoding="utf8", newline="\n") as f:
        f.write(encode(value) + "\n")


def read_verified(path, expected):
    data = json.loads(path.read_text("utf8"))
    if digest(data) != expected:
        raise ValueError(f"证据摘要不符 {path.name}，请退回重算")
    return data


class Company:
    def __init__(self, workspace="."):
        self.workspace = Path(workspace).expanduser().resolve()
        self.root = self.workspace / ".edgewright" / "company"
        self.root.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript(SCHEMA)
        # BEGIN IMMEDIATE serializes the idempotent upgrade of pre-profile workspaces.
        with self.db() as db:
            if not any(
                row["name"] == "profile"
                for row in db.execute("PRAGMA table_info(agents)")
            ):
                db.execute(
                    "ALTER TABLE agents ADD COLUMN profile TEXT NOT NULL DEFAULT 'host'"
                )

    @contextmanager
    def db(self):
        db = sqlite3.connect(
            self.root / "team.sqlite", isolation_level=None, timeout=20
        )
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    def roles(self):
        with self.db() as db:
            return catalog(db)

    def specialize(self, code, like, title, mission):
        key(code)
        title = clean(title)
        if title.casefold() in ("ceo", "总经理", "老板", "owner", "首席执行官"):
            raise ValueError("公司负责人保留给用户")
        with self.db() as db:
            roles = catalog(db)
            for spec_id, spec in roles.items():
                labels = {
                    x.casefold() for x in [spec_id, spec["title"], *spec["aliases"]]
                }
                if {code, title.casefold()} & labels:
                    raise ValueError("岗位或别名已存在")
            parent = find_role(roles, like)
            spec = dict(
                roles[parent],
                title=title,
                aliases=[],
                mission=clean(mission, 2000),
                base=parent,
            )
            db.execute("INSERT INTO roles VALUES (?,?)", (code, encode(spec)))
            event(db, "specialize", f"{title} ← {parent}")
            return spec

    @staticmethod
    def _new(db, role, name=None, profile="host"):
        models.ensure(profile)
        roles = catalog(db)
        role = find_role(roles, role)
        spec = roles[role]
        n = (
            db.execute("SELECT COUNT(*) FROM agents WHERE role=?", (role,)).fetchone()[
                0
            ]
            + 1
        )
        agent = role if n == 1 else f"{role}-{n}"
        while db.execute("SELECT 1 FROM agents WHERE id=?", (agent,)).fetchone():
            n += 1
            agent = f"{role}-{n}"
        name = clean(name or (spec["title"] if n == 1 else f"{spec['title']} {n}"))
        if name.casefold() in ("ceo", "总经理", "老板", "owner", "首席执行官"):
            raise ValueError("公司负责人保留给用户")
        db.execute(
            "INSERT INTO agents(id,role,name,profile) VALUES (?,?,?,?)",
            (agent, role, name, profile),
        )
        event(db, "new", name, agent=agent)
        return agent

    def new(self, role, name=None, profile="host"):
        with self.db() as db:
            return self._new(db, role, name, profile)

    def member(self, agent, *, paused=None, note=None, profile=None):
        with self.db() as db:
            a = one(db, "SELECT * FROM agents WHERE id=?", agent)
            if profile is not None and profile != a["profile"]:
                models.ensure(profile)
                if db.execute(
                    "SELECT 1 FROM tasks WHERE agent=? AND state='running'", (agent,)
                ).fetchone():
                    raise ValueError("执行中的工程师不能更换模型，请等待交付或领取到期")
                db.execute("UPDATE agents SET profile=? WHERE id=?", (profile, agent))
                event(db, "profile", f"{a['profile']} → {profile}", agent=agent)
            if paused is not None:
                if type(paused) is not bool:
                    raise ValueError("paused 必须是布尔值")
                db.execute(
                    "UPDATE agents SET paused=? WHERE id=?", (int(paused), agent)
                )
                event(db, "pause" if paused else "resume", a["name"], agent=agent)
            if note is not None:
                memory = (a["memory"] + "\n" + clean(note, 2000)).strip()
                db.execute(
                    "UPDATE agents SET memory=? WHERE id=?", (memory[-12000:], agent)
                )
                event(db, "note", note, agent=agent)
            return one(db, "SELECT * FROM agents WHERE id=?", agent)

    @staticmethod
    def _put(db, source, value):
        key(source)
        if not isinstance(value, dict):
            raise ValueError("工程输入必须是 JSON 对象")
        sha = digest(value)
        old = db.execute("SELECT * FROM inputs WHERE id=?", (source,)).fetchone()
        if old and old["sha256"] == sha:
            return {"revision": old["revision"], "invalidated": []}
        version = old["revision"] + 1 if old else 1
        affected = invalidate(
            db,
            {t["id"] for t in tasks(db).values() if t["source"] == source},
            f"{source} v{version}",
        )
        db.execute(
            "INSERT OR REPLACE INTO inputs VALUES(?,?,?,?)",
            (source, encode(value), sha, version),
        )
        event(db, "input", f"{source} v{version} · {sha[:10]}")
        return {"revision": version, "invalidated": affected}

    def put(self, source, value):
        with self.db() as db:
            return self._put(db, source, value)

    def get(self, source):
        with self.db() as db:
            return json.loads(
                one(db, "SELECT body FROM inputs WHERE id=?", source)["body"]
            )

    @staticmethod
    def _assign(db, agent, action, title=None, source=None, after=(), resource=""):
        a = one(db, "SELECT * FROM agents WHERE id=?", agent)
        spec = catalog(db)[a["role"]]
        if action not in [*spec["tools"], "consult"]:
            raise ValueError(f"该岗位不能执行 {action}")
        default, default_source = ACTIONS[action]
        source = key(source) if source else default_source
        if resource:
            key(resource)
        if not isinstance(after, (list, tuple)) or not all(
            type(i) is int for i in after
        ):
            raise ValueError("前置任务须为工单编号列表")
        graph = tasks(db)
        if any(i not in graph for i in after):
            raise ValueError("不存在的前置工单")
        if action == "audit" and (
            not after or any(graph[i]["agent"] == agent for i in after)
        ):
            raise ValueError("独立评审需要其他人交付的前置工单")
        if not source and action != "consult" and not after:
            raise ValueError("需要指定前置工单")
        title = clean(title or default, 2000)
        i = db.execute(
            """INSERT INTO tasks(agent,action,title,source,deps,resource)
                       VALUES (?,?,?,?,?,?)""",
            (
                agent,
                action,
                title,
                source,
                encode(sorted(set(after))),
                resource or ("pcb" if action in ("place", "route") else ""),
            ),
        ).lastrowid
        event(db, "assign", title, i, agent)
        return i

    def assign(self, agent, action="consult", **kwargs):
        with self.db() as db:
            return self._assign(db, agent, action, **kwargs)

    def status(self):
        with self.db() as db:
            reap(db)
            graph = tasks(db)
            agents = {
                a["id"]: a for a in rows(db, "SELECT * FROM agents ORDER BY rowid")
            }
            sources = {
                s["id"]: s for s in rows(db, "SELECT id,sha256,revision FROM inputs")
            }
            for t in graph.values():
                t["waiting"] = blocked(t, graph, agents, sources)
            return dict(
                name=self.workspace.name,
                owner="用户",
                version=__version__,
                roles=catalog(db),
                actions=ACTIONS,
                agents=list(agents.values()),
                tasks=list(graph.values()),
                inputs=sources,
                meta=dict(db.execute("SELECT * FROM meta")),
                events=rows(db, "SELECT * FROM events ORDER BY id DESC LIMIT 120"),
            )

    def _evidence(self, db, t):
        r = one(db, "SELECT * FROM runs WHERE id=?", t["run"])
        folder = self.root / "runs" / t["run"]
        packet = read_verified(folder / "packet.json", r["packet_sha"])
        result = read_verified(folder / "result.json", r["result_sha"])
        if (
            t["sha256"] != r["result_sha"]
            or r["task"] != t["id"]
            or packet["task"]["id"] != t["id"]
        ):
            raise ValueError("工单与交付不一致")
        for rel, sha in result.get("files", {}).items():
            if hashlib.sha256((folder / rel).read_bytes()).hexdigest() != sha:
                raise ValueError(f"交付文件校验失败 {rel}")
        return dict(
            id=t["id"],
            agent=t["agent"],
            title=t["title"],
            action=t["action"],
            check=packet["role"]["check"],
            sha256=t["sha256"],
            run=t["run"],
            result=result,
        )

    def show(self, task, attempt=None):
        with self.db() as db:
            t = tasks(db)[task]
            history = rows(
                db,
                """SELECT id,attempt,worker,packet_sha,result_sha,error,started,ended
                                 FROM runs WHERE task=? ORDER BY attempt""",
                (task,),
            )
            if attempt is not None:
                r = one(
                    db, "SELECT * FROM runs WHERE task=? AND attempt=?", task, attempt
                )
                t = dict(
                    t,
                    run=r["id"],
                    sha256=r["result_sha"],
                    attempt=attempt,
                    decision=None,
                    state="done"
                    if r["result_sha"]
                    else "failed"
                    if r["ended"]
                    else "running",
                    summary=r["error"],
                    verdict=None,
                )
            evidence = self._evidence(db, t) if t["state"] == "done" else None
            if evidence:
                t.update({k: evidence["result"][k] for k in ("verdict", "summary")})
            return {"task": t, "history": history, "evidence": evidence}

    def decide(self, task, decision, reason="", expected=None):
        with self.db() as db:
            reap(db)
            graph = tasks(db)
            t = graph[task]
            if expected is not None and expected != t["run"]:
                raise ValueError("工单已变化，请刷新后核对")
            if decision in ("return", "retry"):
                if decision == "retry" and t["state"] != "failed":
                    raise ValueError("只有执行失败的任务可重试")
                note = clean(reason or "重试", 2000)
                db.execute("UPDATE tasks SET feedback=? WHERE id=?", (note, task))
                return {"invalidated": invalidate(db, {task}, note)}
            if decision != "accept":
                raise ValueError("无效的决策")
            seen, queue = set(), [task]
            while queue:
                i = queue.pop()
                if i in seen:
                    continue
                seen.add(i)
                dep = graph[i]
                if dep["state"] != "done" or dep["verdict"] == "block":
                    raise ValueError(f"#{i} 未完成或存在阻断，不能验收")
                self._evidence(db, dep)
                queue.extend(dep["deps"])
            db.execute("UPDATE tasks SET decision='accepted' WHERE id=?", (task,))
            event(
                db,
                "accepted",
                f"用户接收本次交付 {t['sha256'][:10]} {reason}",
                task,
                t["agent"],
            )
            return {"accepted": task, "sha256": t["sha256"]}

    def claim(self, worker="host", task=None, lease=900, *, exact=False):
        if worker not in ("host", "local", "bound"):
            models.ensure(worker)
        if type(lease) is not int or not 1 <= lease <= 86400:
            raise ValueError("执行方式或领取时长不合法")
        with self.db() as db:
            reap(db)
            graph = tasks(db)
            agents = {a["id"]: a for a in rows(db, "SELECT * FROM agents")}
            sources = {r["id"]: r for r in rows(db, "SELECT * FROM inputs")}
            for i, t in graph.items():
                if task is not None and task != i:
                    continue
                if t["state"] != "queued" or (t["action"] == "consult") != (
                    worker != "local"
                ):
                    continue
                if blocked(t, graph, agents, sources):
                    continue
                agent = agents[t["agent"]]
                chosen = worker
                binding = agent["profile"]
                if worker == "bound":
                    if binding == "host":
                        continue
                    chosen = binding
                elif worker != "local" and binding != worker:
                    if exact or worker != "codex" or binding != "host":
                        continue
                model_info = None
                if chosen not in ("host", "local"):
                    cfg = models.resolve(chosen)
                    model_info = {k: cfg[k] for k in ("id", "provider", "model")}
                    model_info["fingerprint"] = digest(cfg)
                spec = catalog(db)[agent["role"]]
                nonce, run = secrets.token_hex(24), uuid.uuid4().hex
                now = time.time()
                attempt = t["attempt"] + 1
                try:
                    src = sources.get(t["source"])
                    inputs = {src["id"]: json.loads(src["body"])} if src else {}
                    packet = dict(
                        version=__version__,
                        run=run,
                        agent=agent,
                        model=model_info,
                        role=spec,
                        task={
                            k: t[k]
                            for k in ("id", "action", "title", "feedback", "resource")
                        },
                        attempt=attempt,
                        inputs=inputs,
                        input_revision=src["revision"] if src else None,
                        skills=skills_for(spec),
                        upstream=[self._evidence(db, graph[p]) for p in t["deps"]],
                    )
                    folder = self.root / "runs" / run
                    folder.mkdir(parents=True)
                    write_new(folder / "packet.json", packet)
                except (OSError, ValueError, KeyError) as exc:
                    db.execute(
                        "UPDATE tasks SET state='failed',summary=? WHERE id=?",
                        (str(exc), i),
                    )
                    event(db, "failed", str(exc), i, t["agent"])
                    continue
                db.execute(
                    """INSERT INTO runs(id,task,attempt,worker,secret,until,packet_sha,started)
                           VALUES (?,?,?,?,?,?,?,?)""",
                    (
                        run,
                        i,
                        attempt,
                        chosen,
                        digest(nonce),
                        now + lease,
                        digest(packet),
                        now,
                    ),
                )
                db.execute(
                    "UPDATE tasks SET state='running',attempt=?,run=? WHERE id=?",
                    (attempt, run, i),
                )
                event(db, "running", f"{chosen} · 第 {attempt} 次", i, t["agent"])
                return dict(run=run, token=nonce, until=now + lease, packet=packet)
            return None

    @staticmethod
    def _auth(db, run, token):
        r = one(db, "SELECT * FROM runs WHERE id=?", run)
        if (
            r["ended"]
            or r["until"] <= time.time()
            or not secrets.compare_digest(digest(token), r["secret"])
        ):
            raise ValueError("领取凭据无效或已过期")
        return r

    def heartbeat(self, run, token, lease=900):
        if type(lease) is not int or not 1 <= lease <= 86400:
            raise ValueError("领取时长不合法")
        with self.db() as db:
            self._auth(db, run, token)
            until = time.time() + lease
            db.execute("UPDATE runs SET until=? WHERE id=?", (until, run))
            return until

    def complete(self, run, token, answer):
        from .handoff import unpack

        data = unpack(answer)
        return self._finish(
            run,
            token,
            dict(verdict="review", summary=data["advice"][:120], data=data),
            advisory=True,
        )

    def adopt(self, task, expected, previous):
        """Explicit, optimistic user decision. Never accept a task or write to EDA here."""
        with self.db() as db:
            graph = tasks(db)
            t = graph[task]
            if t["state"] != "done" or t["run"] != expected or t["action"] != "consult":
                raise ValueError("需要已完成的当前研判提案")
            seen, queue = set(), [task]
            while queue:
                i = queue.pop()
                if i in seen:
                    continue
                seen.add(i)
                if graph[i]["state"] != "done" or graph[i]["verdict"] == "block":
                    raise ValueError("提案上游有阻断，请先修订")
                self._evidence(db, graph[i])
                queue.extend(graph[i]["deps"])
            proposal = self._evidence(db, t)["result"]["data"].get("proposal")
            if not proposal:
                raise ValueError("本次交付没有结构化提案")
            key = proposal["source"]
            row = db.execute("SELECT sha256 FROM inputs WHERE id=?", (key,)).fetchone()
            if (row["sha256"] if row else "") != previous:
                raise ValueError("目标输入已变化，请重新预览提案")
            result = self._put(db, key, proposal["value"])
            event(
                db,
                "adopt",
                f"{key} v{result['revision']} ← {t['run']}",
                task,
                t["agent"],
            )
            return dict(result, source=key)

    def model_turn(self, task, profile=None):
        """Dispatch one user-selected advisory turn, never cascade model calls from the UI."""
        from .worker import advise

        if profile in ("host", "local", "bound"):
            raise ValueError("需要指定已绑定的模型")
        ticket = self.claim(profile or "codex", task, exact=profile is not None)
        if not ticket:
            raise ValueError("该研判工单尚未就绪或已被领取")
        try:
            return self.complete(
                ticket["run"], ticket["token"], advise(ticket["packet"])
            )
        except Exception as exc:
            with self.db() as db:
                current = one(db, "SELECT ended FROM runs WHERE id=?", ticket["run"])
                if not current["ended"]:
                    fail(db, ticket["run"], task, str(exc)[:900])
            raise

    def _finish(self, run, token, result, *, advisory=False):
        with self.db() as db:
            r = self._auth(db, run, token)
            if (r["worker"] != "local") != advisory:
                raise ValueError("不能替代工程工具提交结果")
            folder = self.root / "runs" / run
            packet = read_verified(folder / "packet.json", r["packet_sha"])
            graph = tasks(db)
            for p in packet["upstream"]:
                if p["sha256"] != self._evidence(db, graph[p["id"]])["sha256"]:
                    raise ValueError("上游已变化")
            result["files"] = {
                p.relative_to(folder).as_posix(): hashlib.sha256(
                    p.read_bytes()
                ).hexdigest()
                for p in folder.rglob("*")
                if p.is_file() and p.name != "packet.json"
            }
            sha = digest(result)
            write_new(folder / "result.json", result)
            db.execute(
                "UPDATE runs SET result_sha=?,ended=? WHERE id=?",
                (sha, time.time(), run),
            )
            db.execute(
                "UPDATE tasks SET state='done',verdict=?,summary=?,sha256=? WHERE id=? AND run=?",
                (result["verdict"], result["summary"], sha, r["task"], run),
            )
            event(db, "done", result["summary"], r["task"], packet["agent"]["id"])
            return {"task": r["task"], "verdict": result["verdict"], "sha256": sha}

    def run(self, jobs=4, model=None, max_turns=1):
        if type(jobs) is not int or not 1 <= jobs <= 32:
            raise ValueError("并行度为 1 到 32")
        if model in ("host", "local"):
            raise ValueError("请通过宿主领取或省略 --model")
        if model not in (None, "bound"):
            models.ensure(model)
        if type(max_turns) is not int or not 0 <= max_turns <= 1000:
            raise ValueError("单次模型调用上限为 0 至 1000")
        from threading import Lock

        model_gate = Lock()
        from .engineering import execute
        from .worker import advise

        def drain():
            nonlocal max_turns
            while True:
                item = self.claim("local")
                if not item and model:
                    with model_gate:
                        if max_turns > 0:
                            item = self.claim(model)
                            if item:
                                max_turns -= 1
                if not item:
                    return
                run, token, packet = item["run"], item["token"], item["packet"]
                try:
                    if packet["task"]["action"] == "consult":
                        self.complete(run, token, advise(packet))
                    else:
                        self._finish(
                            run, token, execute(packet, self.root / "runs" / run)
                        )
                except Exception as exc:
                    with self.db() as db:
                        r = one(db, "SELECT ended FROM runs WHERE id=?", run)
                        if not r["ended"]:
                            fail(
                                db,
                                run,
                                packet["task"]["id"],
                                f"{type(exc).__name__} · {exc}"[:1200],
                            )

        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = [pool.submit(drain) for _ in range(jobs)]
            for future in futures:
                future.result()
        return self.status()
