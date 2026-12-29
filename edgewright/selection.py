"""Evidence-aware prototype part comparison. No network, prices or vendor preferences built in."""

from datetime import date
from decimal import Decimal
from math import isfinite


def _text(v):
    return v.strip() if isinstance(v, str) else ""


def _number(v):
    return type(v) in (float, int) and abs(v) <= 1e100 and isfinite(v)


def _row(v):
    return v if isinstance(v, dict) else {}


def _date(v):
    try:
        return date.fromisoformat(_text(v))
    except ValueError:
        return None


def _requirements(d):
    if not all(_text(d.get(k)) for k in ("reference", "process")):
        raise ValueError("选型需要位号 reference 和可用焊接工艺 process")
    packages = d.get("packages")
    if (
        not isinstance(packages, list)
        or not packages
        or not all(_text(p) for p in packages)
    ):
        raise ValueError("请提供可接受的具体封装 packages")
    axes = _row(d.get("operating_conditions"))
    criteria = d.get("criteria", [])
    if not axes or not isinstance(criteria, list):
        raise ValueError("请提供数值工况 operating_conditions 和可选的 criteria 列表")
    specs = []
    for field, axis in axes.items():
        axis = _row(axis)
        if (
            not all(_number(axis.get(k)) for k in ("min", "max"))
            or axis["min"] > axis["max"]
        ):
            raise ValueError(f"{field} 需要有序的工况范围")
        for end, op, name in (("min", "<=", "下限"), ("max", ">=", "上限")):
            specs.append(
                {
                    **axis,
                    "field": field,
                    "label": (_text(axis.get("label")) or field) + name,
                    "op": op,
                    "limit": axis[end],
                    "key": end,
                    "basis": "recommended",
                }
            )
    used = set(axes)
    for rule in criteria:
        field = _text(_row(rule).get("field"))
        if (
            not field
            or field in used
            or rule.get("op") not in ("<=", ">=")
            or not _number(rule.get("limit"))
        ):
            raise ValueError("criteria 需唯一字段、数字门限和 <= 或 >= 运算符")
        if not _text(rule.get("when")):
            raise ValueError(f"请声明 {field} 对应的测试条件 when")
        used.add(field)
        specs.append(
            {
                **rule,
                "field": field,
                "label": _text(rule.get("label")) or field,
                "key": "value",
                "basis": "max" if rule["op"] == "<=" else "min",
            }
        )
    for spec in specs:
        reserve = spec.get("reserve", 0)
        if not _text(spec.get("unit")) or not _number(reserve) or reserve < 0:
            raise ValueError(f"{spec['field']} 需要单位及非负裕量")
    return specs


def _check(spec, part):
    axis = spec["key"] != "value"
    raw = _row(_row(part.get("ratings" if axis else "specs")).get(spec["field"]))
    value = raw.get(spec["key"])
    source, basis = _text(raw.get("source")), _text(raw.get("basis"))
    reserve = spec.get("reserve", 0)
    check = {k: spec[k] for k in ("field", "label", "unit", "op", "limit")}
    check.update(
        value=value if _number(value) else None,
        source=source,
        basis=basis,
        reserve=reserve,
        unit_given=_text(raw.get("unit")),
        margin=None,
        status="unknown",
    )
    if not axis:
        check.update(when=spec["when"], when_given=_text(raw.get("when")))
    if not _number(value) or not source:
        check["reason"] = "缺数值或手册定位"
    elif basis != spec["basis"]:
        check["reason"] = f"需 {spec['basis']} 依据，典型值或绝对极限不能替代"
    elif check["unit_given"] != spec["unit"]:
        check["reason"] = "单位不一致，请统一量纲"
    elif not axis and check["when_given"] != check["when"]:
        check["reason"] = "测试工况缺失或不匹配"
    elif (
        axis
        and all(_number(raw.get(k)) for k in ("min", "max"))
        and raw["min"] > raw["max"]
    ):
        check["reason"] = "手册范围上下限颠倒"
    else:
        # Compare decimal input at the boundary without binary floating-point roundoff.
        margin = Decimal(str(value)) - Decimal(str(spec["limit"]))
        if spec["op"] == "<=":
            margin = -margin
        ok = margin >= Decimal(str(reserve))
        check.update(
            margin=float(margin),
            status="match" if ok else "fail",
            reason=f"余量 {float(margin):g} {spec['unit']}，要求至少 {reserve:g} {spec['unit']}",
        )
    return check


def _supply(policy, offer):
    if policy is None:
        return "unknown", "未要求库存和报价核验"
    if not isinstance(policy, dict):
        raise TypeError("sourcing 须为对象")
    as_of = _date(policy.get("as_of"))
    qty, age = policy.get("quantity"), policy.get("max_age_days")
    if not as_of or type(qty) is not int or qty < 1 or type(age) is not int or age < 0:
        raise ValueError(
            "sourcing 需要有效日期 as_of、正整数 quantity 与非负整数 max_age_days"
        )
    cap = policy.get("max_unit_cny")
    if cap is not None and (not _number(cap) or cap < 0):
        raise ValueError("单价上限须为非负人民币金额")
    quoted = _date(offer.get("date"))
    if (
        not quoted
        or not _text(offer.get("source"))
        or not 0 <= (as_of - quoted).days <= age
    ):
        return "unknown", "需有来源且在核验窗口内的供应记录"
    stock, moq = offer.get("stock"), offer.get("moq")
    if type(stock) is not int or stock < 0 or type(moq) is not int or moq < 1:
        return "unknown", "缺有效库存或最小起订量"
    if stock < qty or moq > qty:
        return "insufficient", "库存或起订量不满足本次打样数量"
    if cap is not None:
        price = offer.get("unit_cny")
        if not _number(price) or price < 0:
            return "unknown", "缺本批量对应的人民币单价"
        if price > cap:
            return "insufficient", "报价超出单价上限"
    return "available", "输入的供货快照满足打样条件，采购前需再确认"


def _candidate(d, rules, part):
    checks = [_check(s, part) for s in rules]
    # A limit outside the part's operating envelope cannot be extrapolated from its data sheet.
    if any(
        rule["key"] != "value" and (check["margin"] is None or check["margin"] < 0)
        for rule, check in zip(rules, checks, strict=True)
    ):
        for rule, check in zip(rules, checks, strict=True):
            if rule["key"] == "value" and check["status"] != "unknown":
                check.update(
                    status="unknown",
                    margin=None,
                    reason="要求工况超出或未证实覆盖手册范围，不能外推",
                )
    states = {x["status"] for x in checks}
    electrical = (
        "fail" if "fail" in states else "unknown" if "unknown" in states else "match"
    )
    rejected = [
        f"{x['label']} · {x['reason']}" for x in checks if x["status"] == "fail"
    ]
    pending = [
        f"{x['label']} · {x['reason']}" for x in checks if x["status"] == "unknown"
    ]
    row = {
        k: _text(part.get(k)) for k in ("manufacturer", "mpn", "package", "datasheet")
    }
    if not row["manufacturer"] or not row["datasheet"]:
        pending.append("缺厂商或完整数据手册来源")
    if not row["package"]:
        pending.append("缺订货封装")
    elif row["package"] not in d["packages"]:
        rejected.append("封装不符合项目约束")
    assembly, lifecycle, offer = (
        _row(part.get(k)) for k in ("assembly", "lifecycle", "offer")
    )
    if not _text(assembly.get("source")) or not _text(assembly.get("process")):
        pending.append("缺焊接工艺或焊接依据")
    elif assembly["process"] != d["process"]:
        pending.append("现有焊接证据不覆盖指定工艺")
    state = _text(lifecycle.get("state")).upper()
    if not _text(lifecycle.get("source")):
        pending.append("缺厂商生命周期依据")
    elif state in {
        "OBSOLETE",
        "EOL",
        "NRND",
        "LTB",
        "LAST TIME BUY",
        "NOT RECOMMENDED FOR NEW DESIGNS",
    }:
        rejected.append(f"生命周期 {state} 不符合新设计策略")
    elif state != "ACTIVE":
        pending.append("需确认器件是否处于在产状态")
    supply, supply_note = _supply(d.get("sourcing"), offer)
    if d.get("sourcing") is not None and supply != "available":
        pending.append(supply_note)
    verdict = "excluded" if rejected else "pending" if pending else "shortlist"
    reasons = rejected + pending or [
        "给定工况、封装、工艺和生命周期初筛匹配，送工程复核"
    ]
    if supply_note not in reasons:
        reasons.append(supply_note)
    row.update(
        verdict=verdict,
        electrical=electrical,
        supply=supply,
        reasons=reasons,
        checks=checks,
        assembly=assembly,
        lifecycle=lifecycle,
        offer=offer,
    )
    return row


def select_parts(data):
    """Evaluate one design position. Unknown facts remain open and substitutions stay manual."""
    d = _row(data)
    rules = _requirements(d)
    parts = d.get("candidates")
    if not isinstance(parts, list) or not parts:
        raise ValueError("请提供至少一个带厂商订货号的候选料")
    seen = set()
    rows = []
    for part in parts:
        mpn = _text(_row(part).get("mpn")).casefold()
        if not mpn or mpn in seen:
            raise ValueError("候选料 mpn 必填且不能重复")
        seen.add(mpn)
        rows.append(_candidate(d, rules, part))
    shortlist = [row["mpn"] for row in rows if row["verdict"] == "shortlist"]
    missing = sum(row["verdict"] == "pending" for row in rows)
    return {
        "reference": d["reference"],
        "status": "review" if shortlist else "block",
        "process": d["process"],
        "packages": d["packages"],
        "sourcing": d.get("sourcing"),
        "summary": f"{d['reference']} · {len(shortlist)} 项进入复核 · {missing} 项待补 · {len(rows) - len(shortlist) - missing} 项排除",
        "shortlist": shortlist,
        "candidates": rows,
        "scope": "仅按输入证据筛选，未在线核价。仍需核对引脚、焊盘、工艺和样机实测，不自动批准替代或下单。",
    }
