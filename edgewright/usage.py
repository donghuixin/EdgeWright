"""Project-local admission limits and numeric-only accounting for explicit advisory turns."""

import re
from collections import defaultdict
from contextvars import ContextVar
from decimal import Decimal
from math import isfinite

from . import models
from .catalog import digest, key

_RECEIPT = ContextVar("ew_receipt", default=None)
_SCOPES = ("project", "profile", "agent")


class QuotaExceeded(ValueError):
    """A scope's admission policy will not allow another turn."""


def setup(db):
    # Keep the caller's BEGIN IMMEDIATE. No implicit commit or second connection.
    db.execute("""CREATE TABLE IF NOT EXISTS usage_ledger(
        run TEXT PRIMARY KEY REFERENCES runs(id), agent TEXT NOT NULL, profile TEXT NOT NULL,
        provider TEXT NOT NULL, model TEXT NOT NULL, input_rate REAL, output_rate REAL,
        input_tokens INTEGER, output_tokens INTEGER, total_tokens INTEGER,
        cost REAL, currency TEXT, cost_kind TEXT NOT NULL DEFAULT 'unknown')""")
    db.execute("""CREATE TABLE IF NOT EXISTS usage_limits(
        scope TEXT NOT NULL, target TEXT NOT NULL, max_calls INTEGER, max_tokens INTEGER,
        max_cost REAL, currency TEXT NOT NULL, PRIMARY KEY(scope,target))""")


def _count(n):
    return type(n) is int and 0 <= n <= 10**15


def _money(n):
    return type(n) in (float, int) and 0 <= n <= 10**15 and isfinite(n)


def _currency(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z]{3}", value):
        raise ValueError("请用三位币种代码，例如 USD 或 CNY")
    return value.upper()


def pricing(input_per_million, output_per_million, currency):
    if input_per_million is None and output_per_million is None:
        return {}
    if not _money(input_per_million) or not _money(output_per_million):
        raise ValueError("需同时填写每百万输入和输出 token 的非负单价")
    return {
        "input_per_million": input_per_million,
        "output_per_million": output_per_million,
        "currency": _currency(currency),
    }


def set_limit(
    company,
    scope="project",
    target="",
    max_calls=None,
    max_tokens=None,
    max_cost=None,
    currency="USD",
):
    if scope not in _SCOPES or (scope == "project" and target):
        raise ValueError("额度范围为 project、profile 或 agent，项目额度无需指定目标")
    target = "" if scope == "project" else key(target)
    if any(v is not None and not _count(v) for v in (max_calls, max_tokens)):
        raise ValueError("次数和 token 限额须为非负整数")
    if max_cost is not None and not _money(max_cost):
        raise ValueError("金额须为非负数")
    currency = _currency(currency)
    with company.db() as db:
        setup(db)
        if max_calls is None and max_tokens is None and max_cost is None:
            db.execute(
                "DELETE FROM usage_limits WHERE scope=? AND target=?", (scope, target)
            )
        else:
            if (
                scope == "agent"
                and not db.execute(
                    "SELECT 1 FROM agents WHERE id=?", (target,)
                ).fetchone()
            ):
                raise ValueError("工程师不存在")
            if scope == "profile":
                models.ensure(target)
            db.execute(
                "INSERT OR REPLACE INTO usage_limits VALUES (?,?,?,?,?,?)",
                (scope, target, max_calls, max_tokens, max_cost, currency),
            )
        # Only release admission waits. Other holds, including provider backoff, remain active.
        db.execute("DELETE FROM holds WHERE kind='quota'")
    return report(company)


def _entries(db, scope="project", target=""):
    # Neither request content, response text, endpoint nor credentials belong to this ledger.
    query = """SELECT u.*,r.task,r.attempt,r.started,r.ended
               FROM usage_ledger u JOIN runs r ON r.id=u.run"""
    field = {"agent": "u.agent", "profile": "u.profile"}.get(scope)
    if field:
        query += f" WHERE {field}=?"
    return [
        dict(r)
        for r in db.execute(
            query + " ORDER BY r.started DESC", (target,) if field else ()
        )
    ]


def _sum(entries):
    counts = {}
    for name in ("input_tokens", "output_tokens", "total_tokens"):
        known = [e[name] for e in entries if e[name] is not None]
        counts[name] = sum(known) if known or not entries else None
    costs = defaultdict(Decimal)
    for e in entries:
        if e["cost"] is not None:
            costs[e["currency"]] += Decimal(str(e["cost"]))
    return {
        "calls": len(entries),
        "active": sum(e["ended"] is None for e in entries),
        **counts,
        "unknown_tokens": sum(e["total_tokens"] is None for e in entries),
        "costs": {k: float(v) for k, v in costs.items()},
        "unknown_cost": sum(e["cost"] is None for e in entries),
        "estimated_cost": sum(e["cost_kind"] == "estimated" for e in entries),
    }


def report(company):
    with company.db() as db:
        setup(db)
        entries = _entries(db)
        limits = [
            dict(r)
            for r in db.execute("SELECT * FROM usage_limits ORDER BY scope,target")
        ]

    def groups(field):
        items = defaultdict(list)
        for e in entries:
            items[e[field]].append(e)
        return {k: _sum(v) for k, v in items.items()}

    return {
        "total": _sum(entries),
        "profiles": groups("profile"),
        "agents": groups("agent"),
        "entries": entries,
        "limits": limits,
    }


def check(db, agent, profile):
    """Called before creating a ticket, in the same serialized writer transaction as reserve."""
    if profile in ("local", "human"):
        return
    for rule in db.execute(
        """SELECT * FROM usage_limits WHERE scope='project'
             OR (scope='agent' AND target=?) OR (scope='profile' AND target=?)""",
        (agent, profile),
    ):
        totals = _sum(_entries(db, rule["scope"], rule["target"]))
        who = rule["target"] or "项目"
        if rule["max_calls"] is not None and totals["calls"] >= rule["max_calls"]:
            raise QuotaExceeded(f"{who} 已达到研判次数额度")
        if rule["max_tokens"] is None and rule["max_cost"] is None:
            continue
        if profile in ("codex", "host"):
            raise QuotaExceeded(f"{who} 启用了用量额度，当前宿主或 CLI 无法计量")
        if totals["active"]:
            raise QuotaExceeded(f"{who} 有未结算研判，稍后再试")
        if rule["max_tokens"] is not None:
            if totals["unknown_tokens"]:
                raise QuotaExceeded(f"{who} 有未知 token 用量，须先复核额度")
            if totals["total_tokens"] >= rule["max_tokens"]:
                raise QuotaExceeded(f"{who} 已达到 token 额度")
        if rule["max_cost"] is not None:
            unit = rule["currency"]
            cfg = models.resolve(profile)
            if cfg.get("currency") != unit or "input_per_million" not in cfg:
                raise QuotaExceeded(f"{who} 需提供 {unit} 对应单价后才可核算")
            if totals["unknown_cost"] or set(totals["costs"]) - {unit}:
                raise QuotaExceeded(f"{who} 有未知金额或币种不一致，须先复核额度")
            if totals["costs"].get(unit, 0) >= rule["max_cost"]:
                raise QuotaExceeded(f"{who} 已达到 {unit} 额度")


def reserve(db, packet, worker):
    if worker in ("local", "human"):
        return
    cfg = (
        {"provider": "host", "model": "MCP"}
        if worker == "host"
        else models.resolve(worker)
    )
    if packet.get("model") and digest(cfg) != packet["model"]["fingerprint"]:
        raise ValueError("模型配置已变更，请重新领取")
    db.execute(
        """INSERT INTO usage_ledger
        (run,agent,profile,provider,model,input_rate,output_rate,currency) VALUES(?,?,?,?,?,?,?,?)""",
        (
            packet["run"],
            packet["agent"]["id"],
            worker,
            cfg["provider"],
            cfg["model"],
            cfg.get("input_per_million"),
            cfg.get("output_per_million"),
            cfg.get("currency"),
        ),
    )


def _tokens(v):
    return v if _count(v) else None


def parse(provider, result):
    """Normalize protocol counters and keep missing counters distinct from a reported zero."""
    u = (
        result.get("usageMetadata" if provider == "gemini" else "usage")
        if isinstance(result, dict)
        else None
    )
    if not isinstance(u, dict):
        return {}
    a, b = {
        "responses": ("input_tokens", "output_tokens"),
        "chat": ("prompt_tokens", "completion_tokens"),
        "anthropic": ("input_tokens", "output_tokens"),
        "gemini": ("promptTokenCount", "candidatesTokenCount"),
    }[provider]
    inp, out = _tokens(u.get(a)), _tokens(u.get(b))
    if provider == "anthropic":
        # Claude excludes cached reads/writes from input_tokens.
        for k in ("cache_creation_input_tokens", "cache_read_input_tokens"):
            extra = _tokens(u.get(k, 0))
            inp = inp + extra if extra is not None and inp is not None else None
    if provider == "gemini":
        tools = _tokens(u.get("toolUsePromptTokenCount", 0))
        inp = inp + tools if tools is not None and inp is not None else None
        thoughts = _tokens(u.get("thoughtsTokenCount", 0))
        out = out + thoughts if thoughts is not None and out is not None else None
    total = _tokens(
        u.get("totalTokenCount" if provider == "gemini" else "total_tokens")
    )
    if total is None and inp is not None and out is not None:
        total = inp + out
    if total is not None and total < (inp or 0) + (out or 0):
        return {}
    row = {"input_tokens": inp, "output_tokens": out, "total_tokens": total}
    # Some compatible gateways also return a charge. Never infer a currency from the endpoint.
    if (
        _money(u.get("cost"))
        and isinstance(u.get("currency"), str)
        and re.fullmatch(r"[A-Za-z]{3}", u["currency"])
    ):
        row.update(cost=u["cost"], currency=u["currency"].upper(), cost_kind="reported")
    return row


def observe(provider, result):
    receipt = _RECEIPT.get()
    if receipt is not None:
        receipt.update(parse(provider, result))


def invoke(company, packet, advise):
    """Retain usage even if extraction or the subsequent engineering handoff fails."""
    receipt = {}
    token = _RECEIPT.set(receipt)
    try:
        return advise(packet)
    finally:
        _RECEIPT.reset(token)
        if receipt:
            with company.db() as db:
                run = packet["run"]
                row = db.execute(
                    "SELECT * FROM usage_ledger WHERE run=?", (run,)
                ).fetchone()
                if row is None:
                    raise ValueError("研判尚未登记")
                inp, out, total = (
                    receipt[k]
                    for k in ("input_tokens", "output_tokens", "total_tokens")
                )
                if (
                    "cost" not in receipt
                    and inp is not None
                    and out is not None
                    and total == inp + out
                    and row["input_rate"] is not None
                ):
                    amount = (
                        Decimal(str(row["input_rate"])) * inp
                        + Decimal(str(row["output_rate"])) * out
                    ) / 1_000_000
                    receipt.update(
                        cost=float(amount),
                        currency=row["currency"],
                        cost_kind="estimated",
                    )
                db.execute(
                    """UPDATE usage_ledger SET input_tokens=?,output_tokens=?,total_tokens=?,
                         cost=?,currency=?,cost_kind=? WHERE run=?""",
                    (
                        inp,
                        out,
                        total,
                        receipt.get("cost"),
                        receipt.get("currency", row["currency"]),
                        receipt.get("cost_kind", "unknown"),
                        run,
                    ),
                )
