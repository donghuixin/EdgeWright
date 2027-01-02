"""Project-scoped threads, evidence-linked decisions and reversible queue transfers."""

import time

from .catalog import clean, key
from .company import catalog, event, one, rows, tasks

SCHEMA = """
CREATE TABLE IF NOT EXISTS chat(id INTEGER PRIMARY KEY,at REAL,author TEXT,room TEXT,task INTEGER,kind TEXT,body TEXT);
CREATE TABLE IF NOT EXISTS knowledge(id INTEGER PRIMARY KEY,at REAL,author TEXT,kind TEXT,body TEXT,source TEXT,sha TEXT,task INTEGER,run TEXT);
CREATE TABLE IF NOT EXISTS holds(task INTEGER PRIMARY KEY,kind TEXT,reason TEXT,until REAL,question INTEGER);
CREATE TABLE IF NOT EXISTS asks(id INTEGER PRIMARY KEY,task INTEGER,target TEXT,answered INTEGER,child INTEGER);
CREATE TABLE IF NOT EXISTS votes(task INTEGER PRIMARY KEY,subject INTEGER,baseline TEXT,reviewer TEXT,vote TEXT);
CREATE TABLE IF NOT EXISTS alarms(id INTEGER PRIMARY KEY,due REAL,period INTEGER,body TEXT,agent TEXT,enabled INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS wake_events(id TEXT PRIMARY KEY,at REAL);
CREATE TABLE IF NOT EXISTS runner(id INTEGER PRIMARY KEY,at REAL,cursor INTEGER);
"""


def agent_space(company, agent):
    key(agent)
    folder = company.root / "people" / agent
    if (
        folder.is_symlink()
        or folder.resolve().parent != company.root.resolve() / "people"
    ):
        raise ValueError("工程师工作目录必须位于本项目内")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _post(db, body, author="owner", room="team", task=None, kind="message"):
    if room not in ("team", "owner"):
        one(db, "SELECT id FROM agents WHERE id=?", room)
    if task is not None:
        one(db, "SELECT id FROM tasks WHERE id=?", task)
    msg = db.execute(
        "INSERT INTO chat(at,author,room,task,kind,body) VALUES(?,?,?,?,?,?)",
        (time.time(), author, room, task, kind, clean(body, 12000)),
    ).lastrowid
    event(db, kind, f"消息 #{msg} · {room}", task, author)
    return msg


def _remember(db, author, body, kind="decision", source="", task=None):
    if kind not in ("decision", "lesson"):
        raise ValueError("请选择决策或经验")
    sha = (
        one(db, "SELECT sha256 FROM inputs WHERE id=?", source)["sha256"]
        if source
        else None
    )
    run = None
    if task is not None:
        t = tasks(db)[task]
        if t["state"] != "done" or not t.get("active", True):
            raise ValueError("只能引用有效的已交付工单")
        run = t["run"]
    mid = db.execute(
        "INSERT INTO knowledge(at,author,kind,body,source,sha,task,run) VALUES(?,?,?,?,?,?,?,?)",
        (time.time(), author, kind, clean(body, 6000), source, sha, task, run),
    ).lastrowid
    event(db, "memory", f"记录 #{mid}", task, author)
    return mid


MEMORY_SQL = """SELECT k.*,CASE WHEN (k.sha IS NOT NULL AND k.sha IS NOT i.sha256)
    OR (k.run IS NOT NULL AND (k.run IS NOT t.run OR t.state!='done' OR r.active=0)) THEN 1 ELSE 0 END stale
    FROM knowledge k LEFT JOIN inputs i ON i.id=k.source LEFT JOIN tasks t ON t.id=k.task
    LEFT JOIN rd_tasks r ON r.task=t.id"""


def context(db, t):
    a = t["agent"]
    # Keep replies for this input revision even after the room has moved on.
    since = db.execute(
        "SELECT coalesce(max(at),0) FROM events WHERE kind='requeued' AND task=?", (t["id"],)
    ).fetchone()[0]
    history = rows(
        db,
        """SELECT id,author,room,task,kind,substr(body,1,1200) body FROM chat
         WHERE (room=? OR task=? OR (room='team' AND kind='message'))
         AND (task IS NOT ? OR at>?) ORDER BY id DESC LIMIT 10""",
        (a, t["id"], t["id"], since),
    )
    replies = rows(
        db,
        """SELECT q.id, q.body question, r.author, r.body answer FROM asks a
           JOIN chat q ON q.id=a.id JOIN chat r ON r.id=a.answered
           WHERE a.task=? AND q.at>? ORDER BY q.id DESC LIMIT 5""",
        (t["id"], since),
    )
    memory = rows(
        db,
        "SELECT id,substr(body,1,900) body,source,task FROM ("
        + MEMORY_SQL
        + ") WHERE stale=0 AND (author=? OR source=? AND source!='' OR task=? OR (author='owner' AND coalesce(source,'')='' AND task IS NULL)) ORDER BY id DESC LIMIT 5",
        (a, t["source"], t["id"]),
    )
    checkpoint = db.execute(
        "SELECT body FROM chat WHERE task=? AND kind='checkpoint' AND at>? ORDER BY id DESC LIMIT 1",
        (t["id"], since),
    ).fetchone()
    vote = db.execute("SELECT subject FROM votes WHERE task=?", (t["id"],)).fetchone()
    return {
        "room": a,
        "history": history[::-1],
        "replies": replies[::-1],
        "decisions": memory,
        "checkpoint": checkpoint["body"] if checkpoint else "",
        "review_of": vote["subject"] if vote else None,
    }


def pause(db, t, reason, kind="human", until=None, question=None):
    if t["state"] == "running":
        db.execute(
            "UPDATE runs SET ended=?,error=? WHERE id=? AND ended IS NULL",
            (time.time(), reason, t["run"]),
        )
    db.execute(
        "UPDATE tasks SET state='queued',run=NULL,summary=NULL WHERE id=?", (t["id"],)
    )
    db.execute(
        "INSERT OR REPLACE INTO holds VALUES(?,?,?,?,?)",
        (t["id"], kind, reason, until, question),
    )
    event(db, "waiting", reason, t["id"], t["agent"])


def _handover(db, data):
    """Bind a new discussion to the exact evidence the owner selected."""
    source, parent = data.get("source") or "", data.get("parent")
    if source:
        row = one(db, "SELECT sha256 FROM inputs WHERE id=?", source)
        if data.get("input_sha", row["sha256"]) != row["sha256"]:
            raise ValueError("工程输入已变化，请刷新后选择当前版本")
    if parent is None:
        return source, []
    previous = tasks(db).get(parent) if type(parent) is int else None
    if (not previous or not previous.get("active", True) or previous["state"] != "done"
            or not data.get("expected") or data["expected"] != previous["run"]):
        raise ValueError("前序工单已变化，请刷新后选择当前交付")
    return source, [parent]


def ask(db, t, body, target="owner", checkpoint=""):
    if target == t["agent"]:
        raise ValueError("请指定另一位工程师或负责人")
    if (
        db.execute(
            "SELECT 1 FROM asks WHERE child=? AND answered IS NULL", (t["id"],)
        ).fetchone()
        and target != "owner"
    ):
        raise ValueError("协商回复需要更多信息时，请直接转给负责人")
    if db.execute("SELECT 1 FROM holds WHERE task=?", (t["id"],)).fetchone():
        raise ValueError("工单已有等待项，请先处理")
    if checkpoint:
        _post(db, checkpoint, t["agent"], t["agent"], t["id"], "checkpoint")
    q = _post(db, body, t["agent"], target, t["id"], "question")
    child = None
    if target != "owner":
        one(db, "SELECT id FROM agents WHERE id=? AND paused=0", target)
        from .company import Company

        child = Company._assign(
            db,
            target,
            "consult",
            f"答复 #{t['id']} · {body[:650]}",
            source=t["source"],
            after=t["deps"],
        )
        _post(db, body, t["agent"], target, child, "request")
    db.execute("INSERT INTO asks VALUES(?,?,?,NULL,?)", (q, t["id"], target, child))
    pause(db, t, f"已提问 #{q} · 等待 {target} 回复", "question", question=q)
    return {"question": q, "child": child}


def reply(db, q, body, author="owner"):
    row = one(db, "SELECT * FROM asks WHERE id=? AND answered IS NULL", q)
    t = tasks(db)[row["task"]]
    if not t.get("active", True):
        raise ValueError("旧版工单不可继续答复")
    mid = _post(db, body, author, t["agent"], t["id"], "reply")
    db.execute("UPDATE asks SET answered=? WHERE id=?", (mid, q))
    db.execute("DELETE FROM holds WHERE question=?", (q,))
    if row["child"] and author == "owner":
        child = tasks(db)[row["child"]]
        if child["state"] == "running":
            raise ValueError("答复工单仍在执行，先接管该工单")
        if child["state"] in ("queued", "failed"):
            db.execute(
                "UPDATE tasks SET state='superseded',summary='负责人已作答' WHERE id=?",
                (row["child"],),
            )
            db.execute("DELETE FROM holds WHERE task=?", (row["child"],))
    return {"message": mid, "resumed": row["task"]}


def delivered(db, packet, result):
    t = packet["task"]
    if t["action"] != "consult":
        return
    agent = packet["agent"]["id"]
    body = result["data"]["advice"][:12000]
    shared = db.execute(
        "SELECT 1 FROM chat WHERE task=? AND kind='discussion'", (t["id"],)
    ).fetchone()
    if shared:
        _post(db, body, agent, "team", t["id"], "message")
    else:
        _post(db, body, agent, agent, t["id"], "answer")
    q = db.execute(
        "SELECT id FROM asks WHERE child=? AND answered IS NULL", (t["id"],)
    ).fetchone()
    if q:
        reply(db, q["id"], body, agent)
    vote = result["data"].get("vote", "pending")
    db.execute("UPDATE votes SET vote=? WHERE task=?", (vote, t["id"]))


def gate(db, task, run):
    if db.execute(
        "SELECT 1 FROM votes WHERE subject=? GROUP BY subject HAVING SUM(baseline=?)=0",
        (task, run),
    ).fetchone():
        raise ValueError("交付已变更，请为本版重新发起联合评审")
    missing = rows(
        db,
        """SELECT reviewer FROM votes v JOIN tasks t ON t.id=v.task
        WHERE subject=? AND baseline=? AND (t.state!='done' OR coalesce(v.vote,'')!='approve')""",
        (task, run),
    )
    if missing:
        raise ValueError(
            "联合评审未通过 · " + ", ".join(m["reviewer"] for m in missing)
        )


def _unresolved(db, t):
    if not t.get("active", True) or t["state"] not in ("queued", "failed", "running"):
        raise ValueError("请选择尚未完成的当前工单")
    return t


def _transfer(db, t, target):
    a = one(db, "SELECT * FROM agents WHERE id=? AND paused=0", target)
    spec = catalog(db)[a["role"]]
    if t["action"] != "consult" and t["action"] not in spec["tools"]:
        raise ValueError("接手人缺少该工具")
    if t.get("duty") and t["duty"] not in spec.get(
        "duties", [a["role"], spec.get("base")]
    ):
        raise ValueError("接手人不具备本单的项目职责")
    if t["action"] == "audit" and any(
        tasks(db)[i]["agent"] == target for i in t["deps"]
    ):
        raise ValueError("不得自审")
    if db.execute("SELECT 1 FROM votes WHERE task=?", (t["id"],)).fetchone():
        raise ValueError("会签身份已锁定")
    if t["state"] == "running" and t["action"] != "consult":
        raise ValueError("请等待本地计算完成")
    if db.execute(
        "SELECT 1 FROM holds WHERE task=? AND kind='question'", (t["id"],)
    ).fetchone():
        raise ValueError("请先完成待答问题")
    if t["state"] == "running":
        db.execute(
            "UPDATE runs SET ended=?,error='已改派' WHERE id=?", (time.time(), t["run"])
        )
    db.execute(
        "UPDATE tasks SET agent=?,state='queued',run=NULL,summary=NULL WHERE id=?",
        (target, t["id"]),
    )
    db.execute("DELETE FROM holds WHERE task=?", (t["id"],))
    return _post(db, f"{t['agent']} → {target}", "owner", target, t["id"], "transfer")


def overview(db, q="", room="", task=None):
    if not isinstance(q, str) or len(q) > 180:
        raise ValueError("检索词过长")
    msg = rows(
        db,
        """SELECT * FROM chat WHERE (?='' OR room=?) AND (? IS NULL OR task=?)
          AND instr(lower(body),lower(?))>0 ORDER BY id DESC LIMIT 120""",
        (room, room, task, task, q),
    )
    mem = rows(
        db,
        MEMORY_SQL
        + " WHERE instr(lower(k.body), lower(?))>0 ORDER BY k.id DESC LIMIT 100",
        (q,),
    )
    questions = rows(
        db,
        "SELECT a.*, c.body,c.author FROM asks a JOIN chat c ON c.id=a.id WHERE a.answered IS NULL",
    )
    ballots = rows(
        db,
        """SELECT v.*,t.state,(s.run IS NOT v.baseline OR coalesce(r.active,1)=0) stale FROM votes v
             JOIN tasks t ON t.id=v.task JOIN tasks s ON s.id=v.subject LEFT JOIN rd_tasks r ON r.task=s.id ORDER BY v.task DESC LIMIT 100""",
    )
    return dict(
        messages=msg[::-1],
        memory=mem,
        questions=questions,
        votes=ballots,
        alarms=rows(db, "SELECT * FROM alarms WHERE enabled=1 ORDER BY due"),
        runner=rows(db, "SELECT * FROM runner"),
        holds=rows(db, "SELECT * FROM holds"),
    )


def dispatch(company, action, data):
    if action == "human":
        task = data["task"]
        answer = clean(data["body"], 12000)
        ticket = company.claim("human", task)
        if not ticket:
            raise ValueError("只可提交已由人工接管且前置就绪的研判单")
        try:
            return company.complete(ticket["run"], ticket["token"], answer)
        except (ValueError, KeyError, TypeError):
            with company.db() as db:
                t = tasks(db)[task]
                if t["run"] == ticket["run"]:
                    pause(db, t, "手动答复无效，请修订")
            raise
    with company.db() as db:
        if action == "hub":
            return overview(db, **data)
        if action == "remember":
            return {"id": _remember(db, "owner", **data)}
        if action == "reply":
            return reply(db, data["question"], data["body"])
        if action == "post":
            room = data.get("room", "team")
            body = clean(data["body"], 12000)
            task = data.get("task")
            if data.get("send"):
                if room in ("team", "owner"):
                    raise ValueError("请先选择一名工程师")
                source, deps = _handover(db, data)
                task = company._assign(db, room, "consult", body[:500], source=source, after=deps)
            return {"id": _post(db, body, "owner", room, task), "task": task}
        if action == "alarm":
            every = data.get("period", 0)
            delay = data.get("delay", 60)
            if (
                type(every) is not int
                or type(delay) is not int
                or not 0 <= delay <= 31536000
                or (every != 0 and not 60 <= every <= 31536000)
            ):
                raise ValueError("延时用秒，循环间隔最短 60 秒，最长一年")
            agent = data.get("agent", "")
            if agent:
                one(db, "SELECT id FROM agents WHERE id=?", agent)
            i = db.execute(
                "INSERT INTO alarms(due,period,body,agent) VALUES(?,?,?,?)",
                (time.time() + delay, every, clean(data["body"], 800), agent),
            ).lastrowid
            event(db, "alarm", f"定时唤醒 #{i}")
            return {"id": i}
        if action == "cancel_alarm":
            row = db.execute(
                "UPDATE alarms SET enabled=0 WHERE id=? AND enabled=1", (data["id"],)
            )
            return {"cancelled": row.rowcount}
        if action == "signal":
            token = key(data["key"])
            row = db.execute(
                "INSERT OR IGNORE INTO wake_events VALUES(?,?)", (token, time.time())
            )
            if row.rowcount:
                _post(db, data.get("body", token), kind="signal")
            return {"new": bool(row.rowcount)}
        if action == "discuss":
            members = data.get("reviewers")
            if (
                not isinstance(members, list)
                or not all(isinstance(m, str) for m in members)
                or not 2 <= len(set(members)) == len(members) <= 8
            ):
                raise ValueError("请选择 2 至 8 名不同的工程师")
            body = clean(data["body"], 12000)
            source, deps = _handover(db, data)
            created = []
            for member in members:
                one(db, "SELECT id FROM agents WHERE id=? AND paused=0", member)
                task = company._assign(
                    db,
                    member,
                    "consult",
                    "群组讨论，请结合已有意见补充判断，答复将发到研发群组 · "
                    + body[:440],
                    source=source,
                    after=deps + created[-1:],
                )
                # Publish the topic once. Each following participant receives a task-linked copy.
                _post(
                    db, body, "owner", member if created else "team", task, "discussion"
                )
                created.append(task)
            return {"created": created}
        t = tasks(db)[data["task"]]
        if t.get("director"):
            raise ValueError("本单由总架构师独立调度，请前往自主调度页")
        tid = t["id"]
        if action == "panel":
            reviewers = data["reviewers"]
            if (
                t["state"] != "done"
                or not t.get("active", True)
                or t["decision"] == "accepted"
            ):
                raise ValueError("选择已交付且未接收的有效工单")
            if (
                not isinstance(reviewers, list)
                or not 2 <= len(set(reviewers)) == len(reviewers) <= 8
                or t["agent"] in reviewers
            ):
                raise ValueError("请选择 2 至 8 名不同的独立评审人，不可包括交付者")
            if db.execute(
                "SELECT 1 FROM votes WHERE subject=? AND baseline=?", (tid, t["run"])
            ).fetchone():
                raise ValueError("该版已提交联合评审")
            created = []
            for a in reviewers:
                one(db, "SELECT id FROM agents WHERE id=? AND paused=0", a)
                i = company._assign(
                    db,
                    a,
                    "consult",
                    f"联合评审 #{tid} · {t['title'][:250]}。给出 approve 或 revise 与理由。",
                    after=[tid],
                )
                db.execute(
                    "INSERT INTO votes VALUES(?,?,?,?,NULL)", (i, tid, t["run"], a)
                )
                created.append(i)
            return {"created": created}
        _unresolved(db, t)
        if action == "transfer":
            return {"id": _transfer(db, t, data["agent"])}
        if t["action"] != "consult":
            raise ValueError("此操作只用于专业研判")
        if action == "ask":
            if t["state"] == "running":
                raise ValueError("运行中请使用执行凭据提问或先接管")
            return ask(db, t, data["body"], data.get("target", "owner"))
        if action == "takeover":
            if db.execute(
                "SELECT 1 FROM holds WHERE task=? AND kind='question'", (tid,)
            ).fetchone():
                raise ValueError("请先回复待答问题")
            pause(db, t, "人工接管 · 旧的执行凭据已撤销")
            return {"task": tid}
        if action == "resume_task":
            res = db.execute(
                "DELETE FROM holds WHERE task=? AND kind!='question'", (tid,)
            )
            if not res.rowcount:
                raise ValueError("没有可恢复的等待项")
            event(db, "resume", "恢复领取", tid)
            return {"task": tid}
        raise ValueError("未知协作操作")


def react(db, t, answer):
    # Only active workers may request help. A question is a yield, never a finished review.
    from .handoff import structured

    if not isinstance(answer, str):
        return None
    data = structured(answer)
    if isinstance(data, dict) and data.get("ask"):
        return ask(
            db,
            t,
            clean(data["ask"], 3000),
            data.get("to", "owner"),
            data.get("checkpoint", ""),
        )
    return None


def waiting_failure(db, run, exc):
    from .company import fail
    from .transport import TemporaryError

    r = one(db, "SELECT * FROM runs WHERE id=?", run)
    if r["ended"]:
        return
    t = tasks(db)[r["task"]]
    if isinstance(exc, TemporaryError) and t["attempt"] <= 3:
        delay = min(86400, max(int(exc.retry_after or 0), 15 * 2 ** (t["attempt"] - 1)))
        pause(
            db,
            t,
            f"临时错误 · {delay} 秒后可重试（需调用授权）",
            "backoff",
            time.time() + delay,
        )
    else:
        fail(db, run, t["id"], f"{type(exc).__name__} · {exc}"[:1000])


def checkpoint(company, run, token, body):
    with company.db() as db:
        r = company._auth(db, run, token)
        t = tasks(db)[r["task"]]
        if t["action"] != "consult":
            raise ValueError("仅接受研判进度")
        return {"id": _post(db, body, t["agent"], t["agent"], t["id"], "checkpoint")}


def manifest(company, agent):
    """Export a resumable personal workspace. The SQLite project remains authoritative."""
    from edgewright_mcp.config import atomic_write_json

    with company.db() as db:
        member = one(db, "SELECT * FROM agents WHERE id=?", agent)
        work = [t for t in tasks(db).values() if t["agent"] == agent]
        log = rows(
            db,
            "SELECT * FROM chat WHERE room=? OR author=? ORDER BY id",
            (agent, agent),
        )
        path = agent_space(company, agent)
        if (path / "session.json").is_symlink():
            raise ValueError("工作空间路径无效")
        atomic_write_json(
            path / "session.json", {"member": member, "tasks": work, "messages": log}
        )
        return {"workspace": str(path), "tasks": len(work), "messages": len(log)}
