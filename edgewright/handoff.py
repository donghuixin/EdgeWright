"""Optional structured deliverable carried alongside human-readable specialist advice."""

import json
import re

from .catalog import clean, encode

SOURCES = {
    "protection": "保护芯片逐位号分类、六问及证据",
    "selection": "元器件选型与手册依据",
    "board": "原理图蓝图、板框或禁布区",
    "design": "功耗、射频、模拟与结构预算",
    "mating": "连接器两端引脚与配合表",
    "assembly": "锚点、坐标和公差",
    "pins": "手册与图示引脚",
    "package": "封装尺寸",
    "mlcc": "电容降额",
    "step": "电源阶跃",
    "filter": "滤波器",
    "mcu": "引脚分配",
    "smt": "BOM 与 CPL",
    "fab": "制板规则",
    "bus": "通道与布线线组",
}


def structured(answer):
    text = clean(answer, 200000)
    m = re.fullmatch(r"\s*[\x60]{3}(?:json)?\s*(.*?)\s*[\x60]{3}\s*", text, re.S)
    try:
        return json.loads(m[1] if m else text)
    except (TypeError, ValueError):
        return None


def unpack(answer):
    """A model cannot replace a design input. A proposal stays evidence until owner adoption."""
    text = clean(answer, 200000)
    obj = structured(text)
    if isinstance(obj, dict) and "vote" in obj:
        if obj["vote"] not in ("approve", "revise"):
            raise ValueError("会签意见为 approve 或 revise")
        return {"vote": obj["vote"], "advice": clean(obj["advice"], 12000)}
    if isinstance(obj, dict) and "outcome" in obj:
        if obj["outcome"] not in ("review", "revise") or "proposal" in obj:
            raise ValueError("研判可提交 review 或 revise，工程提案请单独提交")
        data = {"outcome": obj["outcome"], "advice": clean(obj.get("advice"), 200000)}
        for key in ("evidence", "open_items", "next_step"):
            value = obj.get(key)
            if isinstance(value, str):
                value = value.strip()
            elif isinstance(value, list) and all(isinstance(item, str) for item in value):
                value = "\n".join(item.strip() for item in value if item.strip())
            if value is not None and value != "":
                data[key] = clean(value, 6000)
        return data
    if not isinstance(obj, dict) or not isinstance(obj.get("proposal"), dict):
        return {"advice": text}
    proposal = obj["proposal"]
    if proposal.get("source") not in SOURCES or not isinstance(
        proposal.get("value"), dict
    ):
        raise ValueError("提案需指定已知输入类型和完整 JSON 对象")
    if not proposal["value"] or len(encode(proposal)) > 180000:
        raise ValueError("提案内容为空或超出 180000 字符")
    if proposal["source"] == "protection":
        from .protection import validate

        validate(proposal["value"])
    return {
        "advice": clean(obj["advice"], 200000),
        "proposal": {"source": proposal["source"], "value": proposal["value"]},
    }


def guidance():
    return (
        '先做本岗位可独立完成的部分。缺少次要参数时写明假设、影响范围和待核项，继续提交可复查成果。'
        '可返回 {"outcome":"review","advice":"结论","evidence":"依据","open_items":"未核项","next_step":"下游核对方法"}。'
        '明确需要返工时用 revise，说明出错对象、证据、修订建议和复测条件。不要把待实测写成通过。'
        '先读 conversation.replies 和 checkpoint，已答复的问题不要重复提问。'
        '仅在无法继续本项判断时返回 {"ask":"缺少的具体数据","to":"owner","checkpoint":"完成进展"}。'
        '优先用 handoff.peers 中的同事 ID 发起资料问答。只有决策、授权或外部证据交 owner。'
        '资料库无命中时，列缺少的出处并继续核对已有输入，不能编造依据。'
        '联合评审请返回 {"vote":"approve 或 revise","advice":"审查意见及依据"}，仅是单人意见。'
        "采用自然语言交付。若有充分依据给出完整、可机器读取的工程输入，可以只返回一个 JSON 对象，"
        '例如 {"advice":"依据、假设与复核项","proposal":{"source":"board","value":{...}}}。'
        "允许的 source 为 " + ", ".join(SOURCES) + "。缺少证据时只给出文字与缺项。"
        "不得生成或提交可执行脚本。提案必须经用户另行审查才能成为设计输入。"
    )


def work_order(task, graph, agents, source, spec):
    """Only include metadata of the direct recipients, never their inputs or chats."""
    recipients = [
        {"task": t["id"], "agent": t["agent"], "action": t["action"]}
        for t in graph.values()
        if task["id"] in t["deps"] and t.get("active", True) and t["state"] != "superseded"
    ]
    return {
        "duty": task.get("duty", agents[task["agent"]]["role"]),
        "scope": "工程输入" if source else "前序交付" if task["deps"] else "仅按题面研判，未绑定工程输入或前序交付",
        "source": task["source"] or "",
        "revision": source["revision"] if source else None,
        "sha256": source["sha256"] if source else None,
        "verify": spec["check"],
        "recipients": recipients,
        "peers": {a: row["role"] for a, row in agents.items() if a != task["agent"] and not row["paused"]},
        "blocked_upstream": [i for i in task["deps"] if graph[i]["verdict"] == "block" or graph[i].get("needs_revision")],
    }


def paths(graph, agents, sources):
    """One-pass, board-local dispatch snapshot. Never initiates a model turn."""
    from collections import defaultdict

    ready = {"local": [], "host": [], "bound": []}
    downstream = defaultdict(list)
    gaps, historical, roots, grouped = [], [], {}, {}
    for i, t in graph.items():
        if t.get("historical"):
            historical.append(i)
        if not t.get("active", True) or t["state"] == "superseded":
            continue
        for parent in t["deps"]:
            downstream[parent].append(i)
        if t["action"] == "consult" and not t["source"] and not t["deps"] and not t.get("director"):
            gaps.append(i)
        if t["state"] == "failed":
            kind, reason = "failed", t.get("summary") or "运行失败"
        elif t["state"] != "queued":
            continue
        elif not t.get("waiting"):
            channel = "local" if t["action"] != "consult" else (
                "host" if agents[t["agent"]]["profile"] == "host" else "bound"
            )
            ready[channel].append(i)
            continue
        elif t.get("hold") or agents[t["agent"]]["paused"]:
            kind, reason = (t.get("hold") or {}).get("kind", "paused"), t["waiting"]
        elif t["source"] and t["source"] not in sources:
            kind, reason = "input", t["waiting"]
        else:
            parents = {root for p in t["deps"] for root in roots.get(p, ())}
            if parents:
                roots[i] = parents
                for root in sorted(parents):
                    grouped[root]["affected"].append(i)
                continue
            kind, reason = ("gate" if t.get("route_waiting") else "wait"), t["waiting"]
            if kind == "wait" and any(graph[p]["state"] in ("running", "queued")
                                      and graph[p].get("active", True) for p in t["deps"]):
                continue
        key = (kind, t["source"] if kind == "input" else i)
        roots[i] = {key}
        item = grouped.setdefault(key, {"kind": kind, "reason": reason, "tasks": [], "affected": []})
        item["tasks"].append(i)
    return {"ready": ready, "historical": historical, "unlinked": gaps,
            "downstream": dict(downstream),
            "waits": sorted(grouped.values(), key=lambda w: -len(w["affected"]))}
