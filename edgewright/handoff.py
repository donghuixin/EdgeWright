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


def unpack(answer):
    """A model cannot replace a design input. A proposal stays evidence until owner adoption."""
    text = clean(answer, 200000)
    m = re.fullmatch(r"\s*[\x60]{3}(?:json)?\s*(.*?)\s*[\x60]{3}\s*", text, re.S)
    try:
        obj = json.loads(m[1] if m else text)
    except (TypeError, ValueError):
        return {"advice": text}
    if isinstance(obj, dict) and "vote" in obj:
        if obj["vote"] not in ("approve", "revise"):
            raise ValueError("会签意见为 approve 或 revise")
        return {"vote": obj["vote"], "advice": clean(obj["advice"], 12000)}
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
        '需要追问时可返回 {"ask":"缺少的具体数据","to":"owner","checkpoint":"完成进展"}，to 可指定已知同事 ID。'
        '联合评审请返回 {"vote":"approve 或 revise","advice":"审查意见及依据"}，仅是单人意见。'
        "采用自然语言交付。若有充分依据给出完整、可机器读取的工程输入，可以只返回一个 JSON 对象，"
        '例如 {"advice":"依据、假设与复核项","proposal":{"source":"board","value":{...}}}。'
        "允许的 source 为 " + ", ".join(SOURCES) + "。缺少证据时只给出文字与缺项。"
        "不得生成或提交可执行脚本。提案必须经用户另行审查才能成为设计输入。"
    )
