"""Per-workspace protection review. Always count schematic references, never PCB or BOM rows."""

import json
import math
import re

from .catalog import encode

QUESTIONS = [
    "针对哪个电源域或接口，解决什么明确的故障？",
    "现有芯片有无同等功能？写出器件、覆盖范围和缺口。",
    "逐项说明能否复用已有的 PG、EN、RESET、ADC 及理由。",
    "删除这颗芯片后，在哪个工况下会发生什么具体后果？",
    "含配套器件增加多少面积、功耗、成本和新的故障点？注明估算条件。",
    "依据是哪份数据手册的哪页或章节，或哪次实测的哪个记录和工况？",
]
SIGNALS = ("PG", "EN", "RESET", "ADC")
TEMPLATE = {
    "ref": "", "model": "", "type": "protection",
    "fault": "", "existing": "", "reuse": {k: "" for k in SIGNALS}, "removal": "",
    "impact": {"area_mm2": None, "power_mw": None, "cost_cny": None, "basis": "", "new_faults": ""},
    "evidence": {"kind": "datasheet", "source": "", "locator": ""},
}
META = "protection_baseline"


def concrete(value):
    if not isinstance(value, str):
        return False
    s = value.strip().strip("。.!！?？").strip().lower()
    return bool(s) and s not in {
        "-", "—", "无", "不详", "无资料", "未知", "待定", "待补", "待查", "待确认", "待核实",
        "待测", "待验证", "是", "否", "能", "不能", "有", "同上", "不适用", "略",
        "todo", "tbd", "unknown", "na", "n/a", "none", "null",
    }


def validate(value):
    """Only structured, complete records may become review evidence."""
    parts = value.get("parts") if isinstance(value, dict) else None
    if not isinstance(parts, list):
        raise ValueError("保护评审需要 parts 数组，逐位号填写")
    records = {}
    for p in parts:
        if not isinstance(p, dict) or not concrete(p.get("ref")) or not concrete(p.get("model")):
            raise ValueError("保护评审缺少位号 ref 或型号 model")
        ref = p["ref"].strip().upper()
        if ref in records or "?" in ref or not re.fullmatch(r"[\w.-]+", ref):
            raise ValueError(f"位号重复或无效 · {ref}")
        records[ref] = p
        if p.get("type") == "other":
            if not concrete(p.get("reason")):
                raise ValueError(f"{ref} 需说明非保护用途")
            continue
        if p.get("type") != "protection":
            raise ValueError(f"{ref} 需分类为 protection 或 other")
        missing = []
        for key, label in (("fault", "故障"), ("existing", "已有功能"), ("removal", "删除后果")):
            if not concrete(p.get(key)):
                missing.append(label)
        reuse = p.get("reuse")
        for signal in SIGNALS:
            if not isinstance(reuse, dict) or not concrete(reuse.get(signal)):
                missing.append(signal)
        impact = p.get("impact")
        for key in ("area_mm2", "power_mw", "cost_cny"):
            n = impact.get(key) if isinstance(impact, dict) else None
            if type(n) not in (int, float) or n < 0 or (isinstance(n, float) and not math.isfinite(n)):
                missing.append(key)
        for key, label in (("basis", "估算依据"), ("new_faults", "新故障点")):
            if not isinstance(impact, dict) or not concrete(impact.get(key)):
                missing.append(label)
        evidence = p.get("evidence")
        if (not isinstance(evidence, dict) or evidence.get("kind") not in ("datasheet", "test")
                or not concrete(evidence.get("source")) or not concrete(evidence.get("locator"))
                or (evidence["kind"] == "test" and not concrete(evidence.get("conditions")))):
            missing.append("手册出处与页节或实测记录与工况")
        if missing:
            raise ValueError(f"{ref} 保护六问缺项 · " + "、".join(missing))
    return records


def read(db, key):
    row = db.execute("SELECT body FROM inputs WHERE id=?", (key,)).fetchone()
    return json.loads(row[0]) if row else {}


def inventory(db):
    """Prefer the indexed native pages over older board blueprints and archived orphans."""
    index = read(db, "eda-index")
    pages = {}
    complete = True
    if index:
        scope = "native"
        complete = not index.get("errors") and not index.get("schematic_changed")
        documents = index.get("documents")
        for doc in documents if isinstance(documents, list) else []:
            if not isinstance(doc, dict) or doc.get("type") != "page":
                continue
            key = doc.get("key")
            page = read(db, key) if isinstance(key, str) else {}
            if (not isinstance(page.get("parts"), list) or page.get("snapshot_hash") != doc.get("hash")
                    or page.get("document") != doc.get("uuid") or page.get("project") != index.get("project")):
                complete = False
                continue
            pages[key] = page["parts"]
    else:
        scope = "board"
        blueprint = read(db, "board").get("blueprint")
        if isinstance(blueprint, dict) and isinstance(blueprint.get("components"), list):
            pages["board"] = blueprint["components"]
    refs, declared, sources = {}, set(), {}
    for key, parts in pages.items():
        for p in parts:
            if not isinstance(p, dict):
                complete = False
                continue
            ref = str(p.get("reference") or p.get("ref") or "").strip().upper()
            if not ref or "?" in ref:
                complete = False
                continue
            model = str(p.get("mpn") or p.get("part") or p.get("value") or p.get("lcsc") or "").strip()
            identity = [model, bool(p.get("dnp"))]
            if ref in refs and refs[ref] != identity:
                complete = False
            refs[ref] = identity
            sources.setdefault(ref, []).append(key)
            fields = p.get("fields")
            if p.get("protection") is True or (isinstance(fields, dict)
                    and str(fields.get("EW.Protection", "")).strip().lower() in ("true", "yes", "1", "是")):
                declared.add(ref)
    return scope, refs, declared, sources, bool(complete and refs)


def settings(db):
    row = db.execute("SELECT value FROM meta WHERE id=?", (META,)).fetchone()
    return json.loads(row[0]) if row else {}


def baseline(db, *, target=None):
    """Freeze the first complete import. A budget update never rebases earlier decisions."""
    cfg = settings(db)
    scope = "native" if read(db, "eda-index") else "board"
    if scope not in cfg:
        scope, refs, _, _, complete = inventory(db)
        if not complete:
            if target is not None:
                raise ValueError("当前缺少完整原理图，请先补齐图页与位号")
            return
        index = read(db, "eda-index")
        cfg[scope] = dict(refs=refs, revision=index.get("source_revision") or index.get("title") or scope)
    elif target is None:
        return
    if target is not None:
        if len(target) != 2 or any(type(n) is not int for n in target) or not 0 < target[0] <= target[1]:
            raise ValueError("位号优化目标需要两个递增的正整数")
        cfg["target"] = list(target)
    db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (META, encode(cfg)))


def report(db):
    cfg = settings(db)
    scope, refs, declared, sources, complete = inventory(db)
    base = cfg.get(scope, {})
    prior = base.get("refs", {})
    records = validate(read(db, "protection") or {"parts": []})
    candidates = {}
    for ref, (model, dnp) in refs.items():
        # No guessing a chip's function from its manufacturer or product family.
        old = prior.get(ref)
        changed = bool(base) and (not old or old[0] != model or (old[1] and not dnp))
        if ref not in declared and ref not in records and not (changed and re.match(r"^(?:U|IC)\d", ref)):
            continue
        entry = records.get(ref)
        need = ""
        if not concrete(model):
            need = "缺少型号"
        elif not entry or entry["model"].strip() != model:
            need = "待填写保护六问" if ref in declared else "待分类或补齐六问"
        elif ref in declared and entry["type"] != "protection":
            need = "已声明为保护芯片，须填六问"
        candidates[ref] = dict(model=model, need=need, sources=sources[ref], declared=ref in declared,
                               kind=entry["type"] if entry and not need else "")
    pending = {ref: part["need"] for ref, part in candidates.items() if part["need"]}
    return dict(scope=scope, complete=complete, count=len(refs) if complete else None,
                excluded=sum(item[1] for item in refs.values()) if complete else None,
                baseline=len(prior) if base else None, revision=base.get("revision"),
                target=cfg.get("target"), advisory=True, questions=QUESTIONS, candidates=candidates,
                pending=pending, unmatched=sorted(set(records) - refs.keys()), template=TEMPLATE)


def hold(summary, source=None):
    missing = [ref for ref in summary["pending"]
               if source is None or source in summary["candidates"][ref]["sources"]]
    if not missing:
        return ""
    return "保护六问未完成 · " + "、".join(missing[:6]) + f"（共 {len(missing)} 颗）"


def brief(summary):
    return {
        "questions": QUESTIONS,
        "rule": "新增保护芯片每颗一份。核对配套件和故障工况，不得用数量目标代替安全判断。"
                "用 protection 提案提交完整 parts 清单，非保护 IC 需写 type=other 与 reason。"
                "实测证据用 kind=test 并填写 conditions。缺资料列出缺项，不得编造。",
        "part_template": TEMPLATE,
        "pending": {ref: summary["candidates"][ref]["model"] for ref in summary["pending"]},
        "schematic_refs": summary["count"], "advisory_target": summary["target"],
    }
