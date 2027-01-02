"""Composable recipes over one organization model. Only demos read bundled fixtures."""

import json
import re

from .catalog import ROOT, ROLES, clean
from .company import event, rows


def example(name):
    return json.loads((ROOT / "example" / f"{name}.json").read_text("utf8"))


def samples():
    pa, bus, mcu = [example(f"module-{x}") for x in ("power-analog", "highspeed", "embedded")]
    return {
        "brief": {"wish": "42 × 28 mm 双层传感板，USB 5V 供电。其余子系统为独立回归样本，各检查须分开验收。"},
        "board": {k: pa[k] for k in ("blueprint", "board_width_mm", "board_height_mm")},
        "design": {"design": example("design-v2"), "baseline": example("design-v1")},
        "mating": example("mating"),
        "assembly": {"pairs": example("assembly-pairs"), "anchors": ["A", "B", "C"], "tolerance_mm": 0.2},
        "package": pa["package_spec"],
        "mlcc": pa["mlcc_bad_0402"],
        "pins": {**{k: pa[k] for k in ("datasheet_pin_text", "visual_pins")}, "part": "TMP117_EP"},
        "step": pa["load_step"],
        "filter": pa["rc_filter"],
        "bus": {k: bus[k] for k in ("corridors", "net_groups", "group_route", "stackup")},
        "fab": {"board": bus["dfm_board_faulty_4l"], "layers": 4},
        "mcu": {k: mcu[k] for k in ("mcu", "signals", "board_id")},
        "smt": {k: mcu[k] for k in ("bom_rows", "cpl_rows")},
    }


def demo(company, size):
    if size not in ("solo", "pair", "full"):
        raise ValueError("请选择 solo、pair 或 full")
    data = samples()
    with company.db() as db:
        if any(
            db.execute("SELECT 1 FROM " + table).fetchone() for table in ("tasks", "agents", "inputs", "meta")
        ):
            raise ValueError("示例须使用空工作区，原有项目保持不变")
        db.execute("INSERT INTO meta VALUES('demo',?)", (size,))
        for source in data if size == "full" else ["board"]:
            company._put(db, source, data[source])
        roles = ROLES if size == "full" else (["layout"] if size == "solo" else ["mechanical", "layout"])
        team = {role: company._new(db, role) for role in roles}

        def add(role, action, *after):
            return company._assign(db, team[role], action, after=after)

        if size == "solo":
            add("layout", "place")
        elif size == "pair":
            add("mechanical", "fit", add("layout", "place", add("mechanical", "envelope")))
        else:
            need = add("product", "requirements")
            box = add("mechanical", "envelope", need)
            sch = add("schematic", "blueprint", need)
            place = add("layout", "place", box, sch)
            fit = add("mechanical", "fit", place)
            budget = add("architect", "budget")
            link = add("rf", "link")
            pins = add("components", "pinout")
            package = add("library", "footprint")
            bias = add("power", "derating")
            ac = add("analog", "filter")
            step = add("simulation", "transient")
            alignment = add("assembly", "alignment")
            mating = add("flex", "mating")
            corridor = add("routing", "corridor")
            add("routing", "route", sch, place, fit, corridor)
            mux = add("embedded", "pinmux")
            fw = add("firmware", "firmware", mux)
            bom = add("sourcing", "bom")
            dfm = add("manufacturing", "dfm")
            check = [
                need,
                box,
                sch,
                place,
                fit,
                budget,
                link,
                pins,
                package,
                bias,
                ac,
                step,
                alignment,
                mating,
                corridor,
                mux,
                fw,
                bom,
                dfm,
            ]
            tests = add("test", "testplan", *check)
            add("review", "audit", *check, tests)
            add("cut", "timeline", add("record", "shotlist", sch, place, fit))
        event(db, "demo", f"{size} · 合成演示")
    return company.status()


# Domain routing is transparent and editable. Unknown constraints stay unknown.
RULES = {
    "architect": r"系统|整机|架构|设计|产品|续航|功耗|预算",
    "mechanical": r"板框|尺寸|结构|壳|mm|机械|装配|厚度|开孔|限高|转接板|对插|双板|板对板|fpc|排线",
    "components": r"选型|器件|替代料|芯片",
    "library": r"封装|焊盘|钢网|footprint",
    "power": r"电源|低功耗|续航|电池|ldo|buck|充电",
    "analog": r"模拟|传感|噪声|ppg|adc|afe",
    "rf": r"蓝牙|天线|射频|无线|ble|wi-?fi|lora",
    "schematic": r"原理图|电路|传感|开发板|主板|采集板|schematic",
    "layout": r"布局|pcb|layout|主板|开发板|采集板|摆件",
    "routing": r"布线|走线|差分|阻抗|高速|ddr|hdmi",
    "flex": r"柔性|软板|fpc|排线|转接板|对插|板对板",
    "simulation": r"仿真|spice|瞬态",
    "embedded": r"mcu|嵌入式|单片机|引脚|gpio|usb|type[- ]?c|fpga|spi|i2c|uart|数据(采集|传输|导出|读出)|上位机|读(出|取)数据",
    "firmware": r"固件|驱动|bsp|数据(传输|导出|读出)|上位机|读(出|取)数据",
    "assembly": r"对准|干涉|装配|fpc|排线|转接板|跨板|双板|对插|板对板",
    "sourcing": r"成本|采购|料单|bom|缺料",
    "manufacturing": r"制板|工艺|量产|dfm|贴片",
    "test": r"实测|验证|测试|验收",
    "review": r"评审|复核|审核",
    "record": r"录屏|视频|镜头",
    "cut": r"合成|视频|剪辑",
}
DEPENDS = {
    "library": ["components"],
    "schematic": ["architect", "components", "library", "power", "analog", "rf", "embedded", "flex"],
    "layout": ["schematic", "mechanical", "library", "rf", "flex"],
    "routing": ["schematic", "layout", "flex"],
    "assembly": ["mechanical", "layout", "flex"],
    "sourcing": ["components", "library"],
    "firmware": ["embedded", "schematic"],
    "manufacturing": ["routing", "layout", "sourcing", "assembly"],
    "simulation": ["power", "analog"],
    "record": ["schematic", "layout", "routing"],
    "cut": ["record"],
}


def suggest(wish):
    text = clean(wish, 8000)
    matched = [role for role, pattern in RULES.items() if re.search(pattern, text, re.I)]
    return ["product", *(matched or ["architect"])]


def wish(company, text, roles=None):
    suggested = suggest(text)
    selected = list(dict.fromkeys(roles if roles is not None else suggested))
    if not selected:
        raise ValueError("至少选择一个岗位")
    with company.db() as db:
        count = db.execute("SELECT COUNT(*) FROM events WHERE kind='wish'").fetchone()[0]
        source = f"wish-{count + 1}"
        while db.execute("SELECT 1 FROM inputs WHERE id=?", (source,)).fetchone():
            source += "-a"
        company._put(db, source, {"wish": text})
        roster = rows(db, "SELECT * FROM agents WHERE paused=0 ORDER BY rowid")
        team = {}
        for role in selected:
            existing = next((a["id"] for a in roster if a["role"] == role), None)
            team[role] = existing or company._new(db, role)
        assigned = {}
        order = [
            "product",
            "architect",
            "mechanical",
            "components",
            "library",
            "power",
            "analog",
            "rf",
            "flex",
            "embedded",
            "schematic",
            "layout",
            "routing",
            "simulation",
            "firmware",
            "assembly",
            "sourcing",
            "manufacturing",
            *[x for x in selected if x not in ROLES],
            "test",
            "review",
            "record",
            "cut",
        ]
        for role in order:
            if role not in team:
                continue
            deps = [assigned[x] for x in DEPENDS.get(role, []) if x in assigned]
            if role == "review":
                deps = list(assigned.values())
            elif role == "test":
                deps = [assigned[x] for x in ("architect", "product") if x in assigned]
            if "product" in assigned:
                deps.append(assigned["product"])
            action = "requirements" if role == "product" else "consult"
            title = ROLES.get(role, {}).get("title", role) + " · " + text[:65]
            if role == "test":
                title = "测试 · 按需求先列条件、判据和未测项 · " + text[:65]
            assigned[role] = company._assign(db, team[role], action, title, source, deps)
        event(db, "wish", text[:180])
    return {"input": source, "team": team, "tasks": assigned}
