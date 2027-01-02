"""Project-specific staffing and assignment for prototype boards. No external side effects."""

import json
import re
from collections import Counter

from .catalog import ACTIONS, ROLES, clean, digest, encode
from .company import catalog, event, rows, tasks
from .planning import suggest

# Project heuristics, not vendor limits. Inputs outrank a vague "simple" description.
ORDER = (
    "architect",
    "product",
    "components",
    "library",
    "power",
    "analog",
    "rf",
    "embedded",
    "mechanical",
    "schematic",
    "flex",
    "layout",
    "routing",
    "assembly",
    "simulation",
    "firmware",
    "sourcing",
    "manufacturing",
    "test",
    "review",
    "record",
    "cut",
)
SINGLE = {"architect", "review"}
LABELS = {
    ("layout", "routing"): "PCB 布局布线工程师",
    ("components", "library", "sourcing"): "元器件选型与封装工程师",
    ("components", "library"): "选型与封装工程师",
    ("components", "sourcing"): "选型与物料工程师",
    ("mechanical", "assembly"): "结构与装配工程师",
    ("embedded", "firmware"): "嵌入式与固件工程师",
    ("power", "analog"): "电源与模拟工程师",
}
SOURCE_ROLES = {
    "selection": ["components"],
    "pins": ["components"],
    "package": ["library"],
    "mlcc": ["power"],
    "step": ["simulation"],
    "filter": ["analog"],
    "mcu": ["embedded", "firmware"],
    "smt": ["sourcing"],
    "bus": ["routing"],
    "fab": ["manufacturing"],
    "assembly": ["assembly"],
    "mating": ["flex"],
    "page": ["schematic"],
    "pcb": ["layout"],
    "board": ["mechanical", "schematic", "layout"],
}
PROMPTS = {
    "components": "比较候选器件的工作边界、封装与资料来源，列出选型缺项",
    "library": "核对引脚、裸焊盘、封装与装配方向",
    "mechanical": "确认板框、连接器基准、开孔与高度禁区",
    "assembly": "核对装配基准、干涉和可达性",
    "schematic": "按功能页核对原理图、跨页网络及全器件清单",
    "layout": "规划锁定器件、正反面全器件落位和布线通道",
    "routing": "布线前研判 · 核对扇出、参考面、差分与等长约束",
    "sourcing": "核对试制物料、替代边界与可贴装性",
    "manufacturing": "核对目标板厂工艺、制板和贴装资料缺项",
    "rf": "复核天线净空、匹配参考与射频回流",
    "power": "核对电源树、时序、瞬态和去耦余量，逐颗评估新增保护芯片的必要性",
    "analog": "核对输入范围、噪声、带宽和回流路径",
    "simulation": "列出仿真工况、模型适用边界和实板复测项",
    "embedded": "确认接口复用、启动与调试连接",
    "firmware": "准备首板最小启动与外设自检方案",
    "flex": "核对排线方向、弯折和跨板接口",
}


def _features(text, data):
    matched = set(suggest(text)) if text else set()

    def has(pattern):
        return bool(re.search(pattern, text, re.IGNORECASE))

    only = has(
        r"只(?:做|要|看|需)?(?:元器件|器件)?选型|仅(?:做|需)?(?:元器件|器件)?选型|只比较|只选型|仅对比"
    )
    physical = has(
        r"PCB|主板|板子|电路板|采集器|记录器|传感器板|Gerber|做.*电路|硬件原型|打样|出板|投板|制板|设计.*板|开发板|采集板|算力卡|传感板|双层|[一二四六八十\d]\s*层|布局|布线|画板|做.*板"
    )
    parts = only or (
        not physical
        and (
            ("selection" in data and not text)
            or has(r"选型|替代料|选器件|选芯片|器件对比")
        )
        and not (set(data) & {"board", "pcb", "eda-index", "bus", "fab", "page"})
    )
    if parts:
        roles = {"architect", "components", "review"}
        if "pins" in data or "package" in data or has(r"封装|引脚"):
            roles.add("library")
        if "smt" in data or has(r"\bBOM\b|贴片|贴装"):
            roles.add("sourcing")
        return (
            "元器件选型",
            "轻量",
            ["本次只比较候选器件，保留手册依据与独立评审。"],
            roles,
            0,
        )
    docs = data.get("eda-index", {}).get("documents", [])
    page = "page" in data or any(
        d.get("type") == "page" for d in docs if isinstance(d, dict)
    )
    boards = [d for d in data.values() if d.get("type") == "pcb"]
    board = data.get("board", {})
    geometry = board.get("blueprint", {})
    count = max(
        [len(b.get("parts", [])) for b in boards]
        + [len(geometry.get("components", [])) if isinstance(geometry, dict) else 0]
    )
    count = max(
        [count]
        + [
            int(x)
            for x in re.findall(
                r"(\d{1,6})\s*(?:个|颗)?\s*(?:器件|元件|元器件|零件)", text
            )
        ]
    )
    layers = [int(x) for x in re.findall(r"(\d{1,2})\s*层", text)]
    for word, n in (
        ("双层", 2),
        ("两层", 2),
        ("二层", 2),
        ("四层", 4),
        ("六层", 6),
        ("八层", 8),
        ("十层", 10),
    ):
        if word in text:
            layers.append(n)
    for value in (
        board.get("layers"),
        data.get("fab", {}).get("layers"),
        data.get("bus", {}).get("layers"),
    ):
        if type(value) is int:
            layers.append(value)
    n = max(layers, default=0)
    features = []
    if n:
        features.append(
            f"声明 {n} 层"
            if len(set(layers)) < 2
            else f"层数信息冲突，按 {n} 层保守分工，需核对。"
        )
    if count:
        features.append(f"器件规模 {count} 个")
    for sig in data.get("bus", {}).get("net_groups", []) or []:
        if isinstance(sig, dict) and re.search(
            r"LPDDR|DDR|PCIe|MIPI|HDMI", str(sig.get("name", "")), re.IGNORECASE
        ):
            features.append("实际网络组含高速总线，需独立布线复核。")
            break
    if has(
        r"LPDDR|DDR[2-6]?|PCI[- ]?e|MIPI|HDMI|USB\s*3|千兆|SerDes|高速|BGA|HDI|盲埋孔|阻抗控制|等长|差分对|i\.?mx\s*8"
    ):
        features.append("高速、密集封装或关键互连，需要独立布线复核。")
    if has(r"刚柔|软硬结合|多板|跨板|双板|板对板"):
        features.append("存在跨板或刚柔结合约束。")
    heavy = (
        n >= 6 or count >= 150 or any("独立布线" in x or "跨板" in x for x in features)
    )
    level = (
        "复杂"
        if heavy
        else "常规"
        if n >= 4 or count >= 60 or "bus" in data
        else "轻量"
    )
    if not features:
        features.append("未提供层数或规模指标，按现有输入初排，可手动改组。")
    roles = matched | {"architect", "review", "test"}
    if text:
        roles.add("product")
    for src, owners in SOURCE_ROLES.items():
        if src in data:
            roles.update(owners)
    if page:
        roles.add("schematic")
    if boards:
        roles.add("layout")
    if "link" in data.get("design", {}).get("design", data.get("design", {})):
        roles.add("rf")
    if has(r"开孔|连接器|插座|J\d+\b|位移|移位"):
        roles.update(("mechanical", "assembly", "layout"))
    if has(r"FPC|排线|转接板|跨板|双板|对插|板对板") or "mating" in data:
        roles.update(("flex", "mechanical", "assembly"))
    if has(r"电源|供电|电池|充电|i\.?mx\s*8|算力卡"):
        roles.add("power")
    if has(r"不(?:用|需要|做).{0,3}(?:视频|录屏|剪辑)") or not has(r"视频|录屏|剪辑"):
        roles.difference_update(("record", "cut"))
    elif "cut" in roles:
        roles.add("record")
    whole = (
        physical
        or bool(set(data) & {"board", "pcb", "eda-index", "bus"})
        or bool(boards)
    )
    if whole:
        roles.update(
            (
                "components",
                "library",
                "schematic",
                "layout",
                "routing",
                "manufacturing",
                "sourcing",
                "mechanical",
            )
        )
        if heavy:
            roles.update(("power", "simulation"))
    elif "layout" in roles or "routing" in roles:
        roles.update(("layout", "routing"))
    if "firmware" in roles:
        roles.add("embedded")
    if "assembly" in roles:
        roles.add("mechanical")
    return ("研发打样" if whole else "专项复核"), level, features, roles, n


def _grouping(roles, level, mode, manual):
    if manual is not None:
        if not isinstance(manual, list) or not all(
            isinstance(g, list) and g and all(isinstance(r, str) for r in g)
            for g in manual
        ):
            raise ValueError("分工须为非空岗位列表组成的数组")
        if Counter(r for g in manual for r in g) != Counter(sorted(roles)):
            raise ValueError("分工需覆盖本次全部职责且不可重复，请重新预览")
        if any(len(g) > 1 and SINGLE.intersection(g) for g in manual):
            raise ValueError("总架构师与独立评审各自独立，不能兼任执行岗")
        groups = [sorted(g, key=ORDER.index) for g in manual]
        return sorted(groups, key=lambda g: ORDER.index(g[0]))
    remaining = set(roles)
    groups = []
    for pool in LABELS:
        if pool == ("layout", "routing"):
            if mode == "split" or mode == "auto" and level == "复杂":
                continue
        elif level == "复杂" or (pool == ("power", "analog") and level != "轻量"):
            continue
        if set(pool) <= remaining:
            groups.append(list(pool))
            remaining.difference_update(pool)
    groups.extend([r] for r in remaining)
    return sorted(groups, key=lambda g: ORDER.index(g[0]))


def _team(db, groups, level, mode):
    roster = rows(db, "SELECT * FROM agents ORDER BY rowid")
    existing = catalog(db)
    workload = Counter(
        r["agent"] for r in tasks(db).values()
        if r.get("active", True) and r["state"] in ("queued", "running")
    )
    active = _current(db)
    incumbents = {g["agent"] for g in active.get("groups", [])}
    people = []
    for group in groups:
        solo = len(group) == 1
        code = (
            group[0]
            if solo
            else (
                "pcb-design"
                if group == ["layout", "routing"]
                else "rd-" + digest(group)[:12]
            )
        )
        if not solo and code in existing and existing[code].get("duties") != group:
            raise ValueError(f"组合岗代号 {code} 已被占用，请先调整分组")
        title = LABELS.get(tuple(group)) or " + ".join(ROLES[r]["title"] for r in group)
        if len(title) > 180:
            raise ValueError("兼任职责过多，请缩小分组")
        options = [a for a in roster if a["role"] == code and not a["paused"]]
        if options:
            agent = min(
                options, key=lambda a: (a["id"] not in incumbents, workload[a["id"]])
            )["id"]
        else:
            n = 1 + sum(a["role"] == code for a in roster)
            agent = code if n == 1 else f"{code}-{n}"
            while any(a["id"] == agent for a in roster):
                n += 1
                agent = f"{code}-{n}"
        if group == ["architect"]:
            why = "负责范围、分工、依赖和跨域取舍。"
        elif group == ["review"]:
            why = "独立检查交付，避免自审。"
        elif {"routing", "layout"} <= set(group):
            why = (
                "一人先布局后布线，保留两道检查。"
                if level != "复杂"
                else "人工合并复杂板任务，仍须逐组复核高速约束。"
            )
        elif "layout" in group or "routing" in group:
            why = "布局与布线分开交接，核对走线通道和参考面。"
        elif solo:
            why = ROLES[group[0]]["mission"]
        else:
            why = "共用同一工程师和模型，分工单留证。"
        people.append(
            {
                "roles": group,
                "title": title,
                "agent": agent,
                "code": code,
                "reason": why,
            }
        )
    return people


def _current(db):
    record = db.execute("SELECT value FROM meta WHERE id='rd_plan'").fetchone()
    return json.loads(record["value"]) if record else {}


def _combined(group):
    duties = group["roles"]
    spec = {
        "title": group["title"],
        "team": "研发兼任",
        "duties": duties,
        "aliases": [],
    }
    for field in ("skills", "tools"):
        spec[field] = list(
            dict.fromkeys(s for role in duties for s in ROLES[role][field])
        )
    for field in ("mission", "check"):
        spec[field] = " ".join(ROLES[role][field] for role in duties)
    return spec


def _jobs(people, text, data, focus, level, layers):
    people_by_role = {role: g["agent"] for g in people for role in g["roles"]}
    jobs = []
    gaps = []
    by_role = {}

    def add(role, action, source="", after=(), title=None):
        deps = sorted({i for i in after if i is not None})
        if action != "charter":
            deps = sorted(set(deps + [0]))
        src = source or ACTIONS[action][1]
        wait = ""
        if src and src != "charter" and src not in data:
            wait = "待导入 " + src
        if action == "consult":
            wait = "由宿主或获授权的模型研判"
        index = len(jobs)
        jobs.append(
            {
                "role": role,
                "agent": people_by_role[role],
                "action": action,
                "source": src,
                "title": title or ACTIONS[action][0],
                "after": deps,
                "waiting": wait,
            }
        )
        by_role.setdefault(role, []).append(index)
        return index

    def local_inputs(*roles):
        return [i for r in roles for i in by_role.get(r, [])
                if jobs[i]["action"] not in ("consult", "select_parts")]

    def handoffs(*roles):
        # Engineering opinions remain evidence even when they need a model.
        return [i for r in roles for i in by_role.get(r, [])]

    def advisory(role, deps=()):
        return add(role, "consult", "charter", deps, title=PROMPTS[role])

    def cover(role, deps=()):
        if role in people_by_role and role not in by_role:
            advisory(role, deps)

    add("architect", "charter")
    if "product" in people_by_role:
        add("product", "requirements", "charter")
    if "test" in people_by_role and "product" in by_role and focus == "研发打样":
        add("test", "testplan", after=handoffs("product"), title="需求验证草案 · 待补判据与工况")
    if focus != "元器件选型" and "design" in data:
        add("architect", "budget")
        if "rf" in people_by_role and "link" in data["design"].get(
            "design", data["design"]
        ):
            add("rf", "link")
    if "components" in people_by_role:
        if (
            "selection" in data
            or focus == "元器件选型"
            or re.search("选型|替代料|挑选", text)
        ):
            add("components", "select_parts")
            if "selection" not in data:
                gaps.append(
                    "导入 selection，列出候选料号、工况、封装、门限和手册来源。"
                )
        if "pins" in data:
            add("components", "pinout", after=local_inputs("components"))
        cover("components", local_inputs("product"))
    if "library" in people_by_role:
        if "package" in data:
            add("library", "footprint", after=local_inputs("components"))
        cover("library", by_role.get("components", []))
    for src, role, action in (
        ("mlcc", "power", "derating"),
        ("filter", "analog", "filter"),
        ("step", "simulation", "transient"),
        ("mcu", "embedded", "pinmux"),
        ("mating", "flex", "mating"),
    ):
        if src in data and role in people_by_role:
            add(role, action)
    for role in ("power", "analog", "rf", "embedded", "flex"):
        cover(role, local_inputs("product", "components"))
    board = data.get("board", {})
    bounds = all(k in board for k in ("board_width_mm", "board_height_mm"))
    if bounds and "mechanical" in people_by_role:
        add("mechanical", "envelope")
    cover("mechanical", local_inputs("product"))
    docs = [
        d for d in data.get("eda-index", {}).get("documents", [])
        if isinstance(d, dict) and isinstance(d.get("key"), str)
        and d["key"] in data and d.get("type") in ("page", "pcb")
    ]
    schematic_checks = []
    if "schematic" in people_by_role:
        if "blueprint" in board:
            schematic_checks.append(
                add("schematic", "blueprint", after=local_inputs("components", "library"))
            )
        declared_pages = []
        for doc in docs:
            if doc["type"] == "page":
                declared_pages.append(
                    add("schematic", "page_review", doc["key"],
                        title="原理图复核 · " + str(doc.get("title", doc["key"]))[:150])
                )
        schematic_checks.extend(declared_pages)
        if "page" in data:
            check = add("schematic", "page_review")
            if not declared_pages:
                schematic_checks.append(check)
        cover(
            "schematic",
            handoffs("components", "library", "power", "rf", "analog", "embedded", "flex"),
        )
    placement = fit = None
    native_placements = []
    if "layout" in people_by_role:
        native_placements = [
            add("layout", "placement_review", doc["key"],
                title="布局复核 · " + str(doc.get("title", doc["key"]))[:150])
            for doc in docs if doc["type"] == "pcb"
        ]
        if "pcb" in data and not native_placements:
            add("layout", "pcb_review")
        if bounds and "blueprint" in board and layers in (0, 2) and level != "复杂":
            inputs = [
                i for i in local_inputs("mechanical", "schematic")
                if jobs[i]["action"] in ("envelope", "blueprint")
            ]
            placement = add("layout", "place", after=inputs)
            fit = add("mechanical", "fit", after=[placement])
        if "layout" not in by_role:
            deps = handoffs("schematic", "mechanical", "library", "flex", "rf")
            advisory("layout", deps)
        if layers > 2 or level == "复杂":
            gaps.append(
                "高密度或多层板需核实实际叠层、封装扇出、阻抗与时序。双层摆件算法不适用。"
            )
    if "routing" in people_by_role:
        bus = data.get("bus", {})
        physical = [placement, fit, *native_placements]
        corridor = add("routing", "corridor", after=physical) if "corridors" in bus else None
        if (
            "group_route" in bus and schematic_checks and placement is not None
            and len(native_placements) <= 1
        ):
            add("routing", "route", after=[*schematic_checks, *physical, corridor])
        else:
            advisory("routing", [*handoffs("layout", "schematic", "flex"), corridor])
            if "group_route" in bus:
                gaps.append("正式布线需要本板原理图复核及可核验的布局交付。")
    if "assembly" in people_by_role and "assembly" in data:
        add("assembly", "alignment")
    cover("assembly", handoffs("mechanical", "layout", "flex"))
    cover("simulation", handoffs("analog", "power"))
    if "firmware" in people_by_role and "mcu" in data:
        add("firmware", "firmware", after=by_role["embedded"])
    cover("firmware", handoffs("embedded", "schematic"))
    if "sourcing" in people_by_role and "smt" in data:
        add("sourcing", "bom", after=local_inputs("components", "library"))
    cover("sourcing", handoffs("components", "library"))
    if "manufacturing" in people_by_role:
        if "fab" in data:
            add(
                "manufacturing",
                "dfm",
                after=local_inputs("routing", "layout", "sourcing"),
            )
            gaps.append("制板预检使用独立 fab 输入，请比对实际布线版本及制造资料。")
        cover(
            "manufacturing", handoffs("layout", "routing", "sourcing", "assembly")
        )
    if focus == "研发打样":
        if not bounds and not any(d.get("type") == "pcb" for d in data.values()):
            gaps.append("补充实际板框、固定件、禁布区及连接器基准。")
        if "selection" not in data and not any("selection" in g for g in gaps):
            gaps.append("补齐关键器件料号与选型依据，可导入 selection。")
        gaps.append(
            "首板放行前核对全页 ERC、全板 DRC、飞线、物料及贴装文件与同版工程。"
        )
    if "test" in people_by_role:
        add("test", "testplan", after=range(len(jobs)), title="汇总验证矩阵 · 核对全部交付与待测项")
    add("review", "audit", after=range(len(jobs)))
    if "record" in people_by_role:
        i = add(
            "record",
            "shotlist",
            after=[
                i
                for r in ("schematic", "layout", "routing")
                for i in by_role.get(r, [])
            ],
        )
        if "cut" in people_by_role:
            add("cut", "timeline", after=[i])
    if set(people_by_role) != set(by_role):
        raise ValueError("分工中存在未派发的岗位，请检查输入")
    return jobs, gaps


def _job_key(job):
    return job["role"], job["action"], job["source"], job["title"] if job["action"] == "testplan" else ""


def _matching_jobs(db, current, proposed):
    """Compare work against the immutable charter, ignoring transient input readiness."""
    row = db.execute(
        "SELECT body FROM inputs WHERE id=?", ("rd-spec-" + current["plan"],)
    ).fetchone()
    if row:
        previous = json.loads(row["body"])["jobs"]

        def dependencies(jobs):
            # A change to any handoff is material, including the two test stages.
            return Counter(
                (_job_key(j), tuple(sorted(_job_key(jobs[i]) for i in j["after"])))
                for j in jobs
            )

        if dependencies(previous) == dependencies(proposed):
            return previous
    return None


def _preview(db, text="", mode="auto", groups=None):
    if mode not in ("auto", "merge", "split"):
        raise ValueError("布局布线策略必须为 auto、merge 或 split")
    if not isinstance(text, str):
        raise ValueError("需求应为文本")  # noqa: TRY004 - public validation contract
    sources = rows(
        db,
        "SELECT id,sha256,revision,body FROM inputs WHERE id NOT LIKE 'rd-spec-%' ORDER BY rowid",
    )
    data = {s["id"]: json.loads(s["body"]) for s in sources}
    current = _current(db)
    if current.get("stale") and text == current.get("text"):
        text = ""
    if not text.strip():
        text = data.get(current.get("brief_source") or "brief", {}).get(
            "wish", ""
        ) or current.get("text", "")
        if not text:
            text = next(
                (
                    s.get("wish")
                    for k, s in reversed(list(data.items()))
                    if k.startswith("wish-") and s.get("wish")
                ),
                "",
            )
    if text:
        text = clean(text, 8000)
    if not data and not text:
        raise ValueError("请填写研发需求或先导入工程输入")
    focus, level, reasons, roles, layers = _features(text, data)
    people = _team(db, _grouping(roles, level, mode, groups), level, mode)
    jobs, gaps = _jobs(people, text, data, focus, level, layers)
    if any("冲突" in why for why in reasons):
        gaps.insert(0, "请统一工程输入和需求中声明的层数。")
    body = {
        "text": text,
        "mode": mode,
        "complexity": level,
        "focus": focus,
        "reasons": reasons,
        "groups": people,
        "jobs": jobs,
        "gaps": gaps,
    }
    # A new assembly of the same duties is a new plan. Input revisions guard stale previews.
    body["brief_source"] = next(
        (
            k
            for k, v in data.items()
            if (k == "brief" or k.startswith("wish-"))
            and v.get("wish") == text
            and text
        ),
        None,
    )
    body["technical"] = [focus, level, sorted(roles), layers]
    body["plan"] = digest(body)[:20]
    # Filling a missing source changes the displayed gaps, not the issued orders.
    # Keep their actual dependency indices and refresh only the waiting labels.
    identity = ("text", "mode", "groups", "brief_source", "technical")
    if (
        current
        and not current.get("stale")
        and all(current.get(k) == body[k] for k in identity)
    ):
        issued = _matching_jobs(db, current, jobs)
        if issued is not None:
            waiting = {_job_key(j): j["waiting"] for j in jobs}
            body["jobs"] = [dict(j, waiting=waiting[_job_key(j)]) for j in issued]
            body["plan"] = current["plan"]
    body["fingerprint"] = digest(
        [body, [(s["id"], s["sha256"], s["revision"]) for s in sources]]
    )
    body["applied"] = current.get("plan") == body["plan"] and not current.get("stale")
    return body


def affected(db, current, source, value):
    if source == current.get("brief_source"):
        return True
    if (
        not current.get("technical")
        or source not in {*SOURCE_ROLES, "eda-index", "design"}
        and not source.startswith("eda-")
    ):
        return False
    known = {
        r["id"]: json.loads(r["body"])
        for r in db.execute(
            # Page contents are large. Their keys alone identify the review orders.
            """SELECT id, CASE WHEN id LIKE 'eda-%' AND id!='eda-index'
                       AND body NOT LIKE '%"type":"pcb"%' THEN '{}' ELSE body END AS body
               FROM inputs WHERE id NOT LIKE 'rd-spec-%'"""
        )
    }
    known[source] = value
    focus, level, _, roles, layers = _features(current["text"], known)
    if [focus, level, sorted(roles), layers] != current["technical"]:
        return True
    jobs, _ = _jobs(current["groups"], current["text"], known, focus, level, layers)
    return _matching_jobs(db, current, jobs) is None


def _scope(db, previous):
    """Include delegated questions and joint review orders, which belong to this plan too."""
    members = set(previous)
    derived = rows(
        db,
        "SELECT task AS parent,child FROM asks WHERE child IS NOT NULL UNION ALL SELECT subject,task FROM votes ORDER BY child",
    )
    for item in derived:
        if item["parent"] in members:
            members.add(item["child"])
    return members


def retire(db, last):
    original = set(last.get("tasks", []))
    previous = _scope(db, original)
    graph = tasks(db)
    if any(graph[i]["state"] == "running" for i in previous):
        raise ValueError("上一版分工仍有工单运行，完成后再改组")
    if any(
        set(t["deps"]) & previous
        for i, t in graph.items()
        if i not in previous and t["state"] != "superseded"
    ):
        raise ValueError("另有手动工单依赖当前分工，请保留该版，在独立项目中改组")
    for i in previous - original:
        db.execute(
            "INSERT OR IGNORE INTO rd_tasks(task,plan,duty,active) VALUES(?,?,?,0)",
            (i, last["plan"], one_role(db, graph[i]["agent"])),
        )
    db.executemany("DELETE FROM holds WHERE task=?", [(i,) for i in previous])
    db.executemany(
        "UPDATE asks SET answered=-1 WHERE answered IS NULL AND task=?",
        [(i,) for i in previous],
    )
    db.execute("UPDATE rd_tasks SET active=0 WHERE active=1")
    db.executemany(
        "UPDATE tasks SET state='superseded',summary='已被新版分工替换' WHERE id=? AND state IN ('queued','failed')",
        [(i,) for i in previous],
    )


def one_role(db, agent):
    return db.execute("SELECT role FROM agents WHERE id=?", (agent,)).fetchone()["role"]


def preview(company, text="", mode="auto", groups=None):
    with company.db() as db:
        return _preview(db, text, mode, groups)


def staff(company, fingerprint, text="", mode="auto", groups=None):
    """Atomic replan. Supersede old pending orders. Keep history, people and unrelated work."""
    with company.db() as db:
        p = _preview(db, text, mode, groups)
        if p["fingerprint"] != fingerprint:
            raise ValueError("分工或输入已变化，请重新预览")
        last = _current(db)
        owners = {role: g["agent"] for g in p["groups"] for role in g["roles"]}
        if p["applied"]:
            return {
                "agents": owners,
                "created": [],
                "reused": last["tasks"],
                "plan": p["plan"],
            }
        if last:
            retire(db, last)
        roster = catalog(db)
        for g in p["groups"]:
            if len(g["roles"]) > 1 and g["code"] not in roster:
                db.execute(
                    "INSERT INTO roles(id,spec) VALUES(?,?)",
                    (g["code"], encode(_combined(g))),
                )
            if not db.execute(
                "SELECT 1 FROM agents WHERE id=? AND paused=0", (g["agent"],)
            ).fetchone():
                name = g["title"]
                if db.execute("SELECT 1 FROM agents WHERE name=?", (name,)).fetchone():
                    name = f"{name} · {g['agent']}"
                if company._new(db, g["code"], name) != g["agent"]:
                    raise ValueError("成员已变化，请重新预览")
        src = "rd-spec-" + p["plan"]
        manifest = {
            k: p[k]
            for k in (
                "plan",
                "mode",
                "groups",
                "focus",
                "complexity",
                "reasons",
                "gaps",
                "jobs",
            )
        }
        manifest["wish"] = p["text"]
        if db.execute(
            "SELECT 1 FROM inputs WHERE id=? AND sha256!=?", (src, digest(manifest))
        ).fetchone():
            raise ValueError("分工快照存在冲突，请检查项目输入")
        company._put(db, src, manifest)
        assigned = []
        for job in p["jobs"]:
            ticket = company._assign(
                db,
                job["agent"],
                job["action"],
                title=job["title"],
                source=src if job["source"] == "charter" else job["source"],
                after=[assigned[i] for i in job["after"]],
            )
            db.execute(
                "INSERT INTO rd_tasks (task,plan,duty) VALUES (?,?,?)",
                (ticket, p["plan"], job["role"]),
            )
            assigned.append(ticket)
        current = {
            k: p[k]
            for k in (
                "plan",
                "text",
                "mode",
                "groups",
                "complexity",
                "focus",
                "brief_source",
                "technical",
            )
        }
        current["tasks"] = assigned
        db.execute(
            "INSERT OR REPLACE INTO meta VALUES('rd_plan',?)", (encode(current),)
        )
        event(
            db,
            "staff",
            f"{p['focus']} · {len(p['groups'])} 人 · {len(assigned)} 张工单",
            agent=owners["architect"],
        )
        return {"plan": p["plan"], "agents": owners, "created": assigned, "reused": []}
