"""Typed adapters to EdgeWright's checks. Outputs never assert physical sign-off."""

import importlib.util
import math
import re

from edgewright_mcp.align3d import align_coordinate_pairs
from edgewright_mcp.blueprint import check_blueprint
from modules.embedded.firmware_pins import generate_firmware_artifacts
from modules.embedded.pinmux import solve_pinmux
from modules.embedded.smt_bom_cpl import audit_bom_and_cpl
from modules.highspeed_hdi.corridor_plan import plan_corridors
from modules.highspeed_hdi.fab_dfm import check_fabrication_dfm
from modules.highspeed_hdi.group_route import generate_group_routing
from modules.power_analog.interval_budget import verify_interval_circuit
from modules.power_analog.ipc_footprint import generate_ipc7351_footprint
from modules.power_analog.layout_2layer import plan_two_layer_board
from modules.power_analog.pinout_verify import cross_check_pinout, parse_pin_table_text
from modules.power_analog.spice_check import run_spice_verification
from scripts.design_review import review

from .catalog import ROOT, clean


def output(data, summary, verdict="info"):
    return dict(data=data, summary=summary, verdict=verdict)


def checked(data, summary, ok):
    return output(data, summary, "pass" if ok else "block")


def upstream(packet, action):
    rows = [x for x in packet["upstream"] if x["action"] == action]
    if len(rows) != 1:
        raise ValueError(f"需且仅需一份 {action} 前置交付")
    return rows[0]["result"]["data"]


def bounds(d):
    w, h = float(d["board_width_mm"]), float(d["board_height_mm"])
    if not (0 < w <= 5000 and 0 < h <= 5000):
        raise ValueError("请核对以 mm 表示的板框尺寸")
    keepouts = []
    for box in d.get("keepouts_mm", []):
        x, y, a, b = map(float, box)
        if not (0 <= x < a <= w and 0 <= y < b <= h):
            raise ValueError("禁布矩形使用板内 [xmin,ymin,xmax,ymax]，单位 mm")
        keepouts.append([x, y, a, b])
    return dict(width_mm=w, height_mm=h, keepouts_mm=keepouts)


def inspect_fit(placement):
    env = placement["envelope"]
    boxes = []
    issues = []
    refs = set()
    for part in placement["placement_details"]:
        ref = part["reference"]
        if ref in refs:
            issues.append(f"{ref} 重复")
        refs.add(ref)
        angle = math.radians(part["rotation"])
        c, s = abs(math.cos(angle)), abs(math.sin(angle))
        w, h = part["width_mm"], part["height_mm"]
        dx, dy = (c * w + s * h) / 2, (s * w + c * h) / 2
        x, y = part["x_mm"], part["y_mm"]
        l, b, r, t = x - dx, y - dy, x + dx, y + dy
        if not (0 <= l < r <= env["width_mm"] and 0 <= b < t <= env["height_mm"]):
            issues.append(f"{ref} 越出板框")
        for a1, b1, a2, b2, label in boxes + [
            [*k, "禁布区"] for k in env["keepouts_mm"]
        ]:
            if min(r, a2) > max(l, a1) and min(t, b2) > max(b, b1):
                issues.append(f"{ref} 与 {label} 相交")
        boxes.append((l, b, r, t, ref))
    if not refs or sorted(refs) != sorted(x["ref"] for x in placement["components"]):
        issues.append("布局与原理图位号集合不一致")
    return {
        "count": len(refs),
        "issues": issues,
        "scope": "双层板正面 2D 包围盒，未核对真实封装、高度、外壳或 DRC",
    }


def execute(packet, workdir):
    action = packet["task"]["action"]
    d = next(iter(packet["inputs"].values()), {})
    prev = packet["upstream"]
    if action == "charter":
        if not d.get("groups") or not d.get("jobs"):
            raise ValueError("请先使用总架构师生成分工方案")
        return output(
            d,
            f"{d['focus']} · {len(d['groups'])} 人 · {len(d['jobs'])} 单 · {len(d['gaps'])} 项待补",
        )
    if action == "select_parts":
        from .selection import select_parts

        result = select_parts(d)
        return output(result, result["summary"], result["status"])
    if action in ("pcb_review", "page_review"):
        from collections import Counter

        from edgewright_mcp.transaction import snapshot_fingerprint

        if (
            d["snapshot_hash"] != snapshot_fingerprint(d)
            or action != d["type"] + "_review"
        ):
            raise ValueError("快照指纹或文档类型不匹配")
        refs = Counter(p["reference"] for p in d["parts"])
        summary = d["summary"]

        def ambiguous(ref):
            if not ref:
                return True
            if refs[ref] == 1:
                return False
            rows = [p for p in d["parts"] if p["reference"] == ref]
            units = {p.get("subpart") for p in rows}
            # A multi-unit PMIC has one shared unique ID and distinct symbol units.
            return (
                d["type"] != "page"
                or not all(units)
                or len(units) != len(rows)
                or not rows[0].get("uid")
                or len({p.get("uid") for p in rows}) != 1
            )

        duplicates = [r for r in refs if ambiguous(r)]
        result = dict(
            project=d["project"],
            document=d["document"],
            baseline=d["snapshot_hash"],
            summary=summary,
            duplicate_or_missing=duplicates,
            locked=[p["reference"] for p in d["parts"] if p.get("locked")],
        )
        verdict = (
            "block"
            if duplicates
            or summary.get("pin_read_errors")
            or summary.get("unmapped_pins")
            else "review"
        )
        if action == "pcb_review":
            lengths = Counter()
            for tr in d["geometry"]["tracks"]:
                if tr.get("net"):
                    lengths[tr["net"]] += math.hypot(
                        tr["x2_mm"] - tr["x1_mm"], tr["y2_mm"] - tr["y1_mm"]
                    )
            result["straight_mm_by_net"] = {k: round(v, 4) for k, v in lengths.items()}
            result["scope"] = "仅统计有网名的直线段，不计弧线和过孔，不含阻抗或时序签核"
            if summary.get("ratline_count"):
                verdict = "block"
            return output(
                result,
                f"{len(d['parts'])} 个器件 · {len(lengths)} 个直线网络 · {summary.get('ratline_count')} 根飞线",
                verdict,
            )
        result["wire_nets"] = dict(
            Counter(p.get("net") or "(无名)" for p in d["geometry"]["wires"])
        )
        result["pin_count"] = len(d["pin_map"])
        return output(
            result,
            f"{len(refs)} 个位号 · {summary['wire_count']} 组导线 · 待 ERC 复核",
            verdict,
        )
    if action == "requirements":
        text = clean(d["wish"], 8000)
        values = re.findall(
            r"(?:(?:>=|<=|≥|≤|>|<|≈|=)\s*)?[+\-−]?\d+(?:\.\d+)?(?:\s*[×x*]\s*\d+(?:\.\d+)?){0,2}\s*"
            r"(?:mm|cm|mAh|[munµμ]?[AVW]|[MkG]?Hz|dBm|dB|hours?\b|hrs?\b|h(?![a-z])|小时|个月|天|层|元|℃|°C|%)",
            text,
            re.I,
        )
        questions = [
            q
            for pattern, q in [
                (r"尺寸|mm|直径|毫米", "板框、限高及固定孔如何定义？"),
                (r"电池|供电|电源|USB", "输入电源范围和峰值负载是多少？"),
                (r"预算|元|成本", "目标批量和成本上限是多少？"),
                (r"验收|测试|验证", "可复测的验收条件是什么？"),
            ]
            if not re.search(pattern, text, re.I)
        ]
        if not questions and len(values) < 4:
            questions.append(
                "请核实未量化的条件与验收方法，已提到的关键词不代表指标齐全。"
            )
        return output(
            {"wish": text, "mentions": values, "questions": questions},
            f"{len(values)} 处量值 · {len(questions)} 个待确认项",
            "review" if questions else "info",
        )
    if action in {"budget", "link"}:
        data = review(d.get("design", d), d.get("baseline"))
        if action == "link":
            metric = data["checks"]["link.margin"]
            return checked(
                metric,
                f"链路余量 {metric['value']:.2f} dB · 目标 ≥ {metric['limit']} dB",
                metric["passed"],
            )
        n = len(data["failed"])
        verdict = (
            "block"
            if n
            else "review"
            if any(data.get(k) for k in ("warnings", "removed", "unassessed"))
            else "pass"
        )
        return output(data, f"{len(data['checks'])} 项预算 · {n} 项超限", verdict)
    if action == "mating":
        spec = importlib.util.spec_from_file_location(
            "check_mating", ROOT / "skills/schematic-capture/scripts/check_mating.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        errors = mod.compare(d)
        return checked(
            {"errors": errors},
            f"{len(d['mating'])} 对触点 · {len(errors)} 处错误",
            not errors,
        )
    if action in {"blueprint", "interfaces"}:
        data = check_blueprint(d["blueprint"])
        nets = {}
        for pin, net in data["pin_partition"].items():
            nets.setdefault(net, []).append(pin)
        data["connections"] = nets
        return checked(
            data,
            f"{data['component_count']} 个器件 · {data['net_count']} 个网络 · {data['status']}",
            data["passed"],
        )
    if action == "pinout":
        data = cross_check_pinout(
            d["part"], parse_pin_table_text(d["datasheet_pin_text"]), d["visual_pins"]
        )
        return checked(
            data, f"{d['part']} · {data['pin_count']} 脚交叉检查", data["matched"]
        )
    if action == "footprint":
        data = generate_ipc7351_footprint(d)
        return output(
            data,
            f"{len(data['pads'])} 焊盘 · {len(data['paste_windows'])} 锡膏窗 · 待核对",
            "review",
        )
    if action == "derating":
        data = verify_interval_circuit("mlcc_derating", d)
        return output(
            data,
            f"MLCC 直流偏压降额 · {data['verdict']}",
            {"pass": "pass", "fail": "block"}.get(data["verdict"], "review"),
        )
    if action in {"transient", "filter"}:
        data = run_spice_verification(
            "rc_lowpass_ac" if action == "filter" else "rail_load_step",
            d,
            workdir=workdir,
        )
        if data.get("status") == "pass" and not data.get("checks"):
            data["status"] = "review"
            data["note"] = "没有验收门限，仅完成计算"
        metric, unit = ("enbw_hz", "Hz") if action == "filter" else ("droop_mv", "mV")
        return output(
            data,
            f"{'噪声带宽' if action == 'filter' else '压降'} {data['metrics'][metric]:.2f} {unit} · {data['status']}",
            {"pass": "pass", "fail": "block"}.get(data["status"], "review"),
        )
    if action == "envelope":
        env = bounds(d)
        return output(
            env,
            f"{env['width_mm']:g} × {env['height_mm']:g} mm · {len(env['keepouts_mm'])} 个禁布区",
        )
    if action == "place":
        env = bounds(d)
        if any(p["action"] == "envelope" for p in prev) and env != upstream(
            packet, "envelope"
        ):
            raise ValueError("结构交付与当前板框不一致")
        bp = d["blueprint"]
        if not check_blueprint(bp)["passed"]:
            raise ValueError("原理图蓝图检查失败，请先修订输入")
        data = plan_two_layer_board(
            bp, board_width_mm=env["width_mm"], board_height_mm=env["height_mm"]
        )
        data.update(
            envelope=env,
            components=bp["components"],
            board=bp["name"],
            rails=bp["rails"],
        )
        data["fit"] = fit = inspect_fit(data)
        return checked(
            data,
            f"{fit['count']} 个器件 · {len(fit['issues'])} 处几何问题",
            not fit["issues"] and not data["collisions"],
        )
    if action == "fit":
        data = inspect_fit(upstream(packet, "place"))
        return checked(
            data,
            f"{data['count']} 个包围盒 · {len(data['issues'])} 处问题",
            not data["issues"],
        )
    if action == "alignment":
        data = align_coordinate_pairs(d["pairs"], anchors=d["anchors"])
        limit = float(d["tolerance_mm"])
        if limit <= 0:
            raise ValueError("装配公差必须为正数")
        data.update(
            tolerance_mm=limit,
            exceeded=[k for k, v in data["parts"].items() if v["residual_mm"] > limit],
        )
        return checked(
            data,
            f"公差 {limit:g} mm · {len(data['exceeded'])} 处超差",
            not data["exceeded"],
        )
    if action == "corridor":
        data = plan_corridors(d["corridors"], d["net_groups"])
        n = len(data["over_capacity"]) + len(data["via_over_budget"])
        return checked(data, f"{len(data['corridors'])} 条通道 · {n} 项超预算", not n)
    if action == "route":
        data = generate_group_routing(d["group_route"], stackup=d["stackup"])
        conflicts = len(data.get("clearance_violations", []))
        return output(
            data,
            f"{len(data['tracks'])} 条线段 · {conflicts} 处直线净距冲突 · 待 DRC",
            "block" if conflicts else "review",
        )
    if action in {"pinmux", "firmware"}:
        if action == "pinmux":
            data = solve_pinmux(d["mcu"], d["signals"])
            return output(
                data,
                f"交叉数 {data['baseline_crossings']} → {data['optimized_crossings']}",
                "review",
            )
        source = upstream(packet, "pinmux")
        if source != solve_pinmux(d["mcu"], d["signals"]):
            raise ValueError("固件与引脚分配输入不一致")
        data = generate_firmware_artifacts(
            source["assignments"], board_id=d["board_id"], mcu=d["mcu"], out_dir=workdir
        )
        data.pop("written_files", None)
        return output(data, f"{len(data['files'])} 个固件文件 · 待编译", "review")
    if action == "bom":
        data = audit_bom_and_cpl(d["bom_rows"], cpl_rows=d["cpl_rows"])
        return output(
            data,
            f"基础 {data['basic_count']} · 扩展 {data['extended_count']} · {len(data['reconciliation']['blockers'])} 处对账阻断",
            data["reconciliation"]["status"],
        )
    if action == "dfm":
        data = check_fabrication_dfm(d["board"], layers=d["layers"])
        return output(
            data,
            f"{d['layers']} 层板 · {len(data['blockers'])} 项制板阻断",
            "block"
            if data["blockers"]
            else "pass"
            if data["status"] == "pass"
            else "review",
        )
    if not prev:
        raise ValueError("请指定前置交付")
    if action in {"testplan", "audit"}:
        rows = [
            dict(
                task=p["id"],
                agent=p["agent"],
                item=p["title"],
                evidence=p["sha256"],
                result=p["result"]["summary"],
                status=p["result"]["verdict"],
                verify=p["check"],
            )
            for p in prev
        ]
        blocked = [x["task"] for x in rows if x["status"] == "block"]
        pending = [x["task"] for x in rows if x["status"] in ("review", "info")]
        data = {"rows": rows, "blocked": blocked, "unverified": pending}
        if action == "testplan":
            data["laboratory"] = "未执行实测"
            return output(data, f"{len(rows)} 项待验证 · {len(blocked)} 项优先复测")
        if any(p["agent"] == packet["agent"]["id"] for p in prev):
            raise ValueError("不可自审")
        return output(
            data,
            f"{len(rows)} 份交付 · {len(blocked)} 项阻断 · {len(pending)} 项待复核",
            "block" if blocked else "review" if pending else "pass",
        )
    if action == "shotlist":
        shots = [
            dict(
                source=p["sha256"],
                scene=p["title"],
                label=p["result"]["summary"],
                seconds=4,
            )
            for p in prev
        ]
        return output({"shots": shots}, f"{len(shots)} 个工程镜头 · 待录屏")
    if action == "timeline":
        frames = 0
        clips = []
        for shot in upstream(packet, "shotlist")["shots"]:
            start = frames
            frames += shot["seconds"] * 30
            clips.append(dict(shot, start=start, end_exclusive=frames))
        return output({"fps": 30, "clips": clips}, f"{frames} 帧剪辑计划 · 待录制合成")
    raise ValueError("未知工程能力")
