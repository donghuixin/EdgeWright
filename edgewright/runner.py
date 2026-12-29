"""Durable project alarms. Poll SQLite events locally, never start an EDA or purchase process."""

import time

from .collab import _post
from .company import event, reap, rows


def tick(company, *, jobs=4, model=None, max_turns=0, force=False):
    now = time.time()
    with company.db() as db:
        reap(db)
        prior = db.execute("SELECT cursor FROM runner WHERE id=1").fetchone()
        cursor = prior["cursor"] if prior else -1
        # Local registered tools only write per-run artefacts. Never blindly replay external workers.
        for r in rows(
            db,
            """SELECT t.id FROM tasks t JOIN runs r ON t.run=r.id
                LEFT JOIN rd_tasks d ON d.task=t.id WHERE t.state='failed' AND t.attempt<3 AND r.worker='local'
                AND r.error LIKE '领取已超时%' AND coalesce(d.active,1)=1""",
        ):
            db.execute(
                "UPDATE tasks SET state='queued', run=NULL, summary=NULL WHERE id=?",
                (r["id"],),
            )
            event(db, "recover", "恢复已过期的本地计算", r["id"])
        for r in rows(
            db,
            "SELECT * FROM alarms WHERE enabled=1 AND due<=? ORDER BY due LIMIT 40",
            (now,),
        ):
            task = None
            if r["agent"]:
                task = company._assign(db, r["agent"], "consult", title=r["body"])
            _post(db, r["body"], room=r["agent"] or "team", task=task, kind="alarm")
            # Coalesce missed ticks after an outage, avoiding an overnight backlog.
            db.execute(
                "UPDATE alarms SET enabled=?,due=? WHERE id=?",
                (int(bool(r["period"])), now + r["period"], r["id"]),
            )
        woke = db.execute(
            "DELETE FROM holds WHERE until IS NOT NULL AND until<=?", (now,)
        ).rowcount
        latest = db.execute("SELECT coalesce(max(id),0) FROM events").fetchone()[0]
        ready = force or latest > cursor or woke
        db.execute("INSERT OR REPLACE INTO runner VALUES(1,?,?)", (now, cursor))
    if not ready:
        return {"awake": False, "turns": 0}
    stats = {}
    state = company.run(jobs, model, max_turns, stats=stats)
    # A concurrent event remains visible on the next tick. Never move the cursor backwards.
    with company.db() as db:
        db.execute(
            "UPDATE runner SET at=?,cursor=max(cursor,?) WHERE id=1",
            (time.time(), latest),
        )
    return {"awake": True, "turns": stats.get("turns", 0), "tasks": len(state["tasks"])}


def watch(company, *, poll=3, jobs=4, model=None, max_turns=0, once=False):
    if not 0.25 <= poll <= 3600:
        raise ValueError("轮询间隔须为 0.25 到 3600 秒")
    if model not in (None, "bound"):
        raise ValueError("后台只允许显式绑定的模型")
    if model and not max_turns:
        raise ValueError("后台调用模型需同时指定 --max-turns 次数上限")
    if once:
        return tick(company, jobs=jobs, model=model, max_turns=max_turns, force=True)
    remaining = max_turns
    print(
        f"监听 {company.workspace} · 每 {poll}s 检查事件 · 本次进程最多 {remaining if model else 0} 次模型调用 · Ctrl+C 停止",
        flush=True,
    )
    first = True
    try:
        while True:
            res = tick(
                company, jobs=jobs, model=model, max_turns=remaining, force=first
            )
            first = False
            remaining -= res["turns"]
            if res["awake"]:
                print(
                    f"当前 {res['tasks']} 张工单 · 本轮 {res['turns']} 次模型调用",
                    flush=True,
                )
            time.sleep(poll)
    except KeyboardInterrupt:
        return {"stopped": True, "turns": max_turns - remaining}
