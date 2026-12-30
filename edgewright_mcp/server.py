#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=1.28,<2"]
# ///
"""EdgeWright MCP Server: LCEDA Pro read/write transactions, cross-domain budgets, and modular packs."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
for extra_path in (str(REPO_ROOT), str(SCRIPTS_DIR)):
    if extra_path not in sys.path:
        sys.path.insert(0, extra_path)

from mcp.server.fastmcp import FastMCP  # noqa: E402
from mcp.types import CallToolResult, TextContent  # noqa: E402

from design_review import parse as parse_design_bytes, render as render_budget_report, review as review_budget  # noqa: E402
from eda_inputs import literal as parse_rule_literal  # noqa: E402
from eda_mcp import normalize as normalize_eda_payload  # noqa: E402
from eda_sync import atomic_save as save_sync_state, summary as render_sync_summary, sync as run_eda_sync  # noqa: E402
from routing_review import capacity as corridor_capacity, summarize as summarize_routing_board  # noqa: E402
from edgewright.native_handoff import managed_workspace, native_write_guard, note_schematic_change  # noqa: E402
from edgewright_mcp import AVAILABLE_MODULES, UI_HTML  # noqa: E402
from edgewright_mcp.align3d import align_coordinate_pairs  # noqa: E402
from edgewright_mcp.blueprint import check_blueprint  # noqa: E402
from edgewright_mcp.config import atomic_write_json, load_config, update_config  # noqa: E402
from edgewright_mcp.lceda_bridge import find_lceda_executable  # noqa: E402
from edgewright_mcp.native import backend as make_backend, operate, exclusive  # noqa: E402
from edgewright_mcp.team_tools import register as register_team  # noqa: E402
from edgewright_mcp.ledger import read_ledger, verify_ledger  # noqa: E402
from edgewright_mcp.transaction import (  # noqa: E402
    apply_schematic_transaction,
    capture_snapshot,
    last_snapshot_path,
    undo_last_pcb_transaction,
)


STUDIO_URI = "ui://edgewright/studio.html"

INLINE_UI = {"ui": {"resourceUri": STUDIO_URI}}
PANE_UI = {
    "ui": {"resourceUri": STUDIO_URI},
    "com.google.antigravity/ui": {
        "entrypoints": [
            {"type": "aux_pane", "title": "EdgeWright Studio"},
            {"type": "global", "title": "EdgeWright Studio"},
        ]
    },
}

mcp = FastMCP("EdgeWright")
register_team(mcp)


def _reply(summary_text: str, structured: dict[str, Any], *, is_error: bool = False) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=summary_text)],
        structuredContent=structured,
        isError=is_error,
    )


def _require_module(workdir: str, module_name: str) -> None:
    cfg = load_config(workdir)
    if module_name not in cfg["enabled_modules"]:
        raise PermissionError(
            f"模块 '{module_name}' 尚未启用。请先调用 ew_modules(enable=['{module_name}']) 或在 EdgeWright Studio 面板中开启该模块。"
        )


def _studio_payload(workdir: str = ".", view: str = "overview", extra: dict[str, Any] | None = None) -> dict[str, Any]:
    root = Path(workdir).resolve()
    cfg = load_config(root)
    ledger_status = verify_ledger(root)
    recent_ledger = read_ledger(root)[-8:]
    snap_file = last_snapshot_path(root)
    last_snap = None
    if snap_file.exists():
        try:
            raw_snap = json.loads(snap_file.read_text(encoding="utf-8"))
            last_snap = {
                "project": raw_snap.get("project"),
                "document": raw_snap.get("document"),
                "title": raw_snap.get("title", ""),
                "type": raw_snap.get("type"),
                "snapshot_hash": raw_snap.get("snapshot_hash"),
                "component_count": len(raw_snap.get("parts") or []),
                "locked_in_editor": [p["reference"] for p in (raw_snap.get("parts") or []) if p.get("locked")],
                "summary": raw_snap.get("summary", {}),
            }
        except Exception:
            last_snap = None

    payload: dict[str, Any] = {
        "view": view,
        "workdir": str(root),
        "lceda_executable": find_lceda_executable(),
        "config": cfg,
        "available_modules": AVAILABLE_MODULES,
        "ledger": dict(ledger_status, recent=recent_ledger),
        "snapshot": last_snap,
    }
    if extra:
        payload.update(extra)
    return payload


@mcp.resource(
    STUDIO_URI,
    name="EdgeWright Studio",
    title="EdgeWright Studio",
    description="EdgeWright interactive design review, module switches, budget comparison, and PCB transaction approval panel.",
    mime_type="text/html;profile=mcp-app",
    meta={"ui": {"prefersBorder": False}},
)
def studio_html() -> str:
    if UI_HTML.is_file():
        return UI_HTML.read_text(encoding="utf-8")
    return "<!doctype html><html><body><p>EdgeWright Studio bundle missing.</p></body></html>"


# ---------------------------------------------------------------------------
# Core Tools (Always Available)
# ---------------------------------------------------------------------------


@mcp.tool(
    name="ew_studio",
    title="Open EdgeWright Studio",
    description="打开或刷新 EdgeWright 侧边栏面板，查看当前启用的功能模块、嘉立创连接状态、最近快照及操作台账。",
    meta=PANE_UI,
)
def ew_studio(workdir: str = ".") -> CallToolResult:
    data = _studio_payload(workdir, view="overview")
    enabled = ", ".join(data["config"]["enabled_modules"]) or "无（仅常驻核心）"
    lceda_state = data["lceda_executable"] or "未检测到本地可执行文件"
    text = (
        f"EdgeWright Studio 已就绪\n"
        f"- 工作目录: {data['workdir']}\n"
        f"- 已启用模块: {enabled}\n"
        f"- 只读复核锁: {data['config']['review_only']}\n"
        f"- 嘉立创程序: {lceda_state}\n"
        f"- 台账完整性: {'通过' if data['ledger']['valid'] else '异常'}（共 {data['ledger']['count']} 条记录）"
    )
    return _reply(text, data)


@mcp.tool(
    name="ew_modules",
    title="Configure EdgeWright Modules & Locks",
    description="按需启用或停用功能模块（embedded / power-analog / highspeed-hdi），设置只读复核锁 (review_only)、锁定器件位号与板层数。",
    meta=INLINE_UI,
)
def ew_modules(
    workdir: str = ".",
    enable: list[str] | None = None,
    disable: list[str] | None = None,
    review_only: bool | None = None,
    lock_refs: list[str] | None = None,
    unlock_refs: list[str] | None = None,
    pcb_layers: int | None = None,
    board_name: str | None = None,
) -> CallToolResult:
    cfg = update_config(
        workdir,
        enable=enable,
        disable=disable,
        review_only=review_only,
        lock_refs=lock_refs,
        unlock_refs=unlock_refs,
        pcb_layers=pcb_layers,
        board_name=board_name,
    )
    data = _studio_payload(workdir, view="overview")
    text = (
        f"已更新工程配置 (.edgewright/config.json):\n"
        f"- 启用模块: {cfg['enabled_modules']}\n"
        f"- review_only: {cfg['review_only']}\n"
        f"- 锁定位号: {cfg['locked_refs']}\n"
        f"- PCB 层数: {cfg['pcb_layers']}"
    )
    return _reply(text, data)


@mcp.tool(
    name="ew_blueprint_check",
    title="Check Circuit Blueprint",
    description="在写画布前对模块电路蓝图做静态电气检查：核对电源轨与引脚耐压上限、开漏/I2C 上拉、悬空输入、跨板连接器配针及睡眠常开漏电流。",
    meta=INLINE_UI,
)
def ew_blueprint_check(
    blueprint: dict[str, Any],
    workdir: str = ".",
    save_name: str | None = None,
) -> CallToolResult:
    report = check_blueprint(blueprint)
    if save_name:
        safe = Path(save_name).stem
        out_path = Path(workdir).resolve() / ".edgewright" / "blueprints" / f"{safe}.json"
        atomic_write_json(out_path, {"blueprint": blueprint, "report": report})
        report["saved_to"] = str(out_path)
    data = _studio_payload(workdir, view="blueprint", extra={"blueprint_report": report})
    lines = [
        f"蓝图检查 [{report['name']}]: {report['status'].upper()} "
        f"（{report['component_count']} 器件 / {report['net_count']} 网络 / 睡眠漏电 {report['sleep_leakage_ua']} µA）"
    ]
    for err in report["errors"]:
        lines.append(f"- [错误] {err}")
    for warn in report["warnings"]:
        lines.append(f"- [提示] {warn}")
    return _reply("\n".join(lines), data, is_error=not report["passed"])


@mcp.tool(
    name="ew_budget_review",
    title="Review Cross-Domain Budgets",
    description="执行供电续航、无线链路余量、模拟前端噪声/SNR 与结构开孔/弯折余量核算，并与已确认基准版本对比。",
    meta=INLINE_UI,
)
def ew_budget_review(
    design_path: str,
    baseline_path: str | None = None,
    workdir: str = ".",
) -> CallToolResult:
    root = Path(workdir).resolve()
    d_file = Path(design_path) if Path(design_path).is_absolute() else root / design_path
    design = parse_design_bytes(d_file.read_bytes())
    baseline = None
    if baseline_path:
        b_file = Path(baseline_path) if Path(baseline_path).is_absolute() else root / baseline_path
        baseline = parse_design_bytes(b_file.read_bytes())
    report = review_budget(design, baseline)
    text = render_budget_report(report)
    data = _studio_payload(workdir, view="budgets", extra={"budget_report": report})
    return _reply(text, data)


@mcp.tool(
    name="ew_lceda_snapshot",
    title="Capture LCEDA Pro Snapshot",
    description="通过 嘉立创 CLI（可切换为 --mcp stdio）只读采集当前打开的原理图页或 PCB 快照，生成基线指纹并缓存至 .edgewright/last_snapshot.json。",
    meta=INLINE_UI,
)
async def ew_lceda_snapshot(
    workdir: str = ".",
    session_id: str | None = None,
    executable: str | None = None,
) -> CallToolResult:
    backend = make_backend(executable)
    snap = await capture_snapshot(backend, workdir, session_id=session_id, persist=True)
    note_schematic_change(managed_workspace(workdir), snap)
    data = _studio_payload(workdir, view="overview")
    text = (
        f"已采集嘉立创快照 [{snap['type']}] {snap['project']}/{snap['document']}\n"
        f"- 基线哈希: {snap['snapshot_hash']}\n"
        f"- 器件数量: {len(snap['parts'])}\n"
        f"- 摘要: {json.dumps(snap.get('summary', {}), ensure_ascii=False)}"
    )
    return _reply(text, data)


@mcp.tool(
    name="ew_lceda_apply_pcb",
    title="Apply Guarded LCEDA PCB Transaction",
    description="在核对基线指纹与锁定件保护的前提下，向嘉立创 PCB 原子写入器件位移、线段、过孔或重建铺铜，回读校验后记入哈希台账。",
    meta=INLINE_UI,
)
async def ew_lceda_apply_pcb(
    patch: dict[str, Any],
    workdir: str = ".",
    expected_hash: str | None = None,
    session_id: str | None = None,
    executable: str | None = None,
) -> CallToolResult:
    backend = make_backend(executable)
    guard = native_write_guard(managed_workspace(workdir), "pcb", patch, expected_hash)
    result = await operate(backend, workdir, "pcb", session_id, patch=patch,
                           expected=expected_hash, before_write=guard)
    data = _studio_payload(workdir, view="transaction", extra={"transaction_result": result})
    text = (
        f"PCB 事务已提交 (台账 #{result['ledger_seq']})\n"
        f"- 基线哈希: {result['baseline_hash']} -> {result['result_hash']}\n"
        f"- 写入明细: {json.dumps(result['applied'], ensure_ascii=False)}"
    )
    return _reply(text, data)


@mcp.tool(
    name="ew_lceda_undo",
    title="Undo Last LCEDA PCB Transaction",
    description="核对当前画布基线后，回退最近一次可撤销的器件位移并校验坐标。",
    meta=INLINE_UI,
)
async def ew_lceda_undo(
    workdir: str = ".",
    session_id: str | None = None,
    executable: str | None = None,
) -> CallToolResult:
    backend = make_backend(executable)
    if not session_id:
        raise ValueError("必须指定会话")
    guard = native_write_guard(managed_workspace(workdir), "schematic", patch, expected_hash)
    with exclusive("session:" + str(session_id)), exclusive("project:" + str(Path(workdir).resolve())):
        result = await undo_last_pcb_transaction(backend, workdir, session_id=session_id)
    data = _studio_payload(workdir, view="transaction", extra={"transaction_result": result})
    text = f"已回退上一笔 PCB 事务 (台账 #{result['ledger_seq']})，当前哈希: {result['result_hash']}"
    return _reply(text, data)


@mcp.tool(
    name="ew_ledger_verify",
    title="Verify Operation Ledger",
    description="校验 .edgewright/ledger.jsonl 的 SHA-256 哈希链完整性并返回最近的操作记录。",
)
def ew_ledger_verify(workdir: str = ".") -> CallToolResult:
    status = verify_ledger(workdir)
    recent = read_ledger(workdir)[-10:]
    payload = dict(status, recent=recent)
    text = (
        f"台账校验: {'通过 (VALID)' if status['valid'] else '失败 (' + str(status.get('error')) + ')'}，"
        f"共 {status['count']} 条记录。"
    )
    return _reply(text, payload, is_error=not status["valid"])


@mcp.tool(
    name="ew_eda_sync",
    title="Sync LCEDA Snapshot to Cross-Domain Budgets",
    description="将采集的嘉立创工程快照绑定至跨域预算参数（支持 @rc、@gain、@offset、@field 规则），自动对比已保存基准并输出位移与回归项。",
    meta=INLINE_UI,
)
async def ew_eda_sync(
    workdir: str = ".",
    rules: dict[str, str] | None = None,
    seed_path: str | None = None,
    use_cached_snapshot: bool = False,
    snapshot_payload: dict[str, Any] | None = None,
    session_id: str | None = None,
    executable: str | None = None,
) -> CallToolResult:
    root = Path(workdir).resolve()
    state_file = root / ".edgewright" / "lceda.json"
    state = parse_design_bytes(state_file.read_bytes()) if state_file.exists() else {}
    seed = state.get("seed", {})
    if seed_path:
        s_file = Path(seed_path) if Path(seed_path).is_absolute() else root / seed_path
        seed = parse_design_bytes(s_file.read_bytes())
        review_budget(seed)

    merged_rules = dict(state.get("rules", {}))
    for field_name, expr in (rules or {}).items():
        merged_rules[field_name] = parse_rule_literal(expr)

    if snapshot_payload is not None:
        normalized = normalize_eda_payload("lceda", snapshot_payload)
    elif use_cached_snapshot and state.get("snapshot"):
        normalized = state["snapshot"]
    else:
        backend = make_backend(executable)
        raw_snap = await capture_snapshot(backend, root, session_id=session_id, persist=True)
        normalized = normalize_eda_payload("lceda", raw_snap)

    updated = run_eda_sync(normalized, state, seed, merged_rules)
    save_sync_state(state_file, updated)
    rep = updated["report"]
    text = render_sync_summary(rep)
    data = _studio_payload(workdir, view="budgets", extra={"budget_report": rep})
    return _reply(text, data, is_error=(rep.get("status") == "fail"))


@mcp.tool(
    name="ew_check_mating",
    title="Verify Cross-Board Connector Mating",
    description="按独立冻结的配对定义表 [主板针号, 副板/软板针号, 预期网络] 逐针核对两侧网表，排查公母座正反插镜像或漏针。",
)
def ew_check_mating(
    main_pins: dict[str, str],
    flex_pins: dict[str, str],
    mating: list[list[str]],
) -> CallToolResult:
    mating_script_dir = REPO_ROOT / "skills" / "schematic-capture" / "scripts"
    if str(mating_script_dir) not in sys.path:
        sys.path.insert(0, str(mating_script_dir))
    from check_mating import compare as compare_mating

    errors = compare_mating({"main": main_pins, "flex": flex_pins, "mating": mating})
    ok = len(errors) == 0
    result = {"matched": ok, "pair_count": len(mating), "errors": errors}
    text = f"Matched {len(mating)} contact pairs." if ok else "\n".join(errors)
    return _reply(text, result, is_error=not ok)


@mcp.tool(
    name="ew_align_step",
    title="Align STEP Coordinates Against Enclosure Anchors",
    description="使用至少 3 个未移动锚点器件将新版主板 STEP 坐标刚体对齐至外壳坐标系，计算连接器、按键与窗口的真实毫米偏移。",
)
def ew_align_step(
    pairs: dict[str, list[list[float]]],
    anchors: list[str] | None = None,
) -> CallToolResult:
    report = align_coordinate_pairs(pairs, anchors=anchors)
    lines = [
        f"三维锚点刚体配准 ({', '.join(report['anchors'])}): 最大锚点残差 {report['max_anchor_residual_mm']:.3f} mm"
    ]
    for ref, item in report["parts"].items():
        lines.append(
            f"- {ref:<8} [{item['role']}] 偏移 {item['residual_mm']:.3f} mm "
            f"(dx={item['dx_mm']:+.3f}, dy={item['dy_mm']:+.3f}, dz={item['dz_mm']:+.3f})"
        )
    return _reply("\n".join(lines), report)


@mcp.tool(
    name="ew_routing_review",
    title="Review PCB Net-Group Lengths, Via Spans & Corridor Capacity",
    description="只读汇总 pcb-motion/1 版图各网络组的分层折线长度、过孔层跨、铜区记录与均匀走廊截面可容纳线数。",
)
def ew_routing_review(
    board: dict[str, Any],
    groups: list[dict[str, Any]],
    corridor: list[float] | None = None,
) -> CallToolResult:
    report = summarize_routing_board(board, groups)
    if corridor:
        if len(corridor) != 4:
            raise ValueError("corridor expects [width_mm, edge_mm, trace_mm, gap_mm]")
        report["uniform_capacity"] = corridor_capacity(*corridor)
    text = f"版图网络组统计完成（{len(report['groups'])} 组，铜层 {len(report['layers'])} 层）。"
    return _reply(text, report)


@mcp.tool(
    name="ew_lceda_apply_schematic",
    title="Apply Guarded LCEDA Schematic Transaction",
    description="在核对基线哈希的前提下向当前嘉立创原理图页写入模块设计注解、连线与网络标识，并回读比对引脚连通集合等价性。",
    meta=INLINE_UI,
)
async def ew_lceda_apply_schematic(
    patch: dict[str, Any],
    expected_pin_map: dict[str, str] | None = None,
    workdir: str = ".",
    expected_hash: str | None = None,
    session_id: str | None = None,
    executable: str | None = None,
) -> CallToolResult:
    backend = make_backend(executable)
    if not session_id:
        raise ValueError("必须指定会话")
    with exclusive("session:" + str(session_id)), exclusive("project:" + str(Path(workdir).resolve())):
        result = await apply_schematic_transaction(
            backend, workdir, patch, expected_pin_map=expected_pin_map, expected_hash=expected_hash,
            session_id=session_id, before_write=guard,
        )
    data = _studio_payload(workdir, view="transaction", extra={"transaction_result": result})
    text = f"原理图事务已提交，连通性对比详见报告 (台账 #{result['ledger_seq']})。"
    return _reply(text, data)


@mcp.tool(
    name="ew_lceda_library",
    title="Search or Verify LCEDA Library Device & Pads",
    description="在嘉立创器件库中检索现成元件符号/封装，或校验自定义 IPC-7351 焊盘参数。",
)
async def ew_lceda_library(
    mode: str = "search",
    query: str = "",
    footprint_name: str = "",
    pads: list[dict[str, Any]] | None = None,
    session_id: str | None = None,
    executable: str | None = None,
) -> CallToolResult:
    backend = make_backend(executable)
    res = await backend.run_script(
        "library_build.js",
        {"mode": mode, "query": query, "name": footprint_name, "pads": pads or []},
        session_id=session_id,
    )
    text = (
        f"库检索 '{query}': 命中 {len(res.get('matches', []))} 条"
        if mode == "search"
        else f"封装焊盘核验 {res.get('footprint_name')}: {res.get('pad_count')} 焊盘通过"
    )
    return _reply(text, res)


@mcp.tool(
    name="ew_lceda_signoff",
    title="Run Native LCEDA ERC/DRC & Ratline Sign-Off",
    description="调用嘉立创 EDA 原生详细 DRC / ERC 与剩余飞线清零检查，将检查记录写入哈希台账。此入口不导出生产文件。",
    meta=INLINE_UI,
)
async def ew_lceda_signoff(
    workdir: str = ".",
    export_files: bool = False,
    session_id: str | None = None,
    executable: str | None = None,
) -> CallToolResult:
    backend = make_backend(executable)
    if export_files:
        raise ValueError("此入口不导出生产文件，请使用嘉立创 CLI")
    res = await operate(backend, workdir, "check", session_id)
    data = _studio_payload(workdir, view="overview", extra={"signoff_report": res})
    text = (
        f"嘉立创原生终审签收: {'通过 (PASS)' if res['passed'] else '未通过 (FAIL)'} "
        f"(台账 #{res['ledger_seq']}) — {json.dumps(res['summary'], ensure_ascii=False)}"
    )
    return _reply(text, data, is_error=not res["passed"])


# ---------------------------------------------------------------------------
# Module 1: embedded (MCU Pinmux, Firmware Pins, SMT Basic/Extended & CPL)
# ---------------------------------------------------------------------------


@mcp.tool(
    name="ew_pinmux_solve",
    title="[embedded] Solve Minimum-Crossing MCU Pinmux",
    description="根据外设在板上的几何方向与 MCU 可复用引脚表，求解最少飞线交叉的引脚分配方案（需启用 embedded 模块）。",
    meta=INLINE_UI,
)
def ew_pinmux_solve(
    mcu: str,
    signals: list[dict[str, Any]],
    workdir: str = ".",
) -> CallToolResult:
    _require_module(workdir, "embedded")
    from modules.embedded.pinmux import solve_pinmux

    result = solve_pinmux(mcu, signals)
    data = _studio_payload(workdir, view="pinmux", extra={"pinmux_report": result})
    text = (
        f"MCU 引脚分配求解 [{result['mcu']}]: "
        f"交叉数由 {result['baseline_crossings']} 降至 {result['optimized_crossings']} "
        f"（减少 {result['crossings_reduced']} 处）"
    )
    return _reply(text, data)


@mcp.tool(
    name="ew_firmware_export",
    title="[embedded] Export Firmware Pin Headers & Bring-up Self-Test",
    description="从已确认的引脚分配或电路蓝图导出 board_pins.h、Zephyr .dtsi 片段与回板基础通道自检代码（需启用 embedded 模块）。",
)
def ew_firmware_export(
    pin_assignments: list[dict[str, Any]],
    board_id: str = "edgewright_board",
    mcu: str = "STM32G4",
    out_dir: str | None = None,
    workdir: str = ".",
) -> CallToolResult:
    _require_module(workdir, "embedded")
    from modules.embedded.firmware_pins import generate_firmware_artifacts

    target_dir = None
    if out_dir:
        target_dir = Path(out_dir) if Path(out_dir).is_absolute() else Path(workdir).resolve() / out_dir
    artifacts = generate_firmware_artifacts(pin_assignments, board_id=board_id, mcu=mcu, out_dir=target_dir)
    text = f"已生成固件引脚定义与回板自检模板 ({board_id}, {len(pin_assignments)} 个信号)。"
    return _reply(text, artifacts)


@mcp.tool(
    name="ew_smt_bom_cpl_check",
    title="[embedded] Audit SMT BOM Tiers & CPL Rotations",
    description="核对 BOM 基础库/扩展库比例、提示可归并的阻容规格，并检查/修正 CPL 贴片坐标表中的极性器件与 IC 旋转角偏移（需启用 embedded 模块）。",
    meta=INLINE_UI,
)
def ew_smt_bom_cpl_check(
    bom_rows: list[dict[str, Any]],
    cpl_rows: list[dict[str, Any]] | None = None,
    workdir: str = ".",
) -> CallToolResult:
    _require_module(workdir, "embedded")
    from modules.embedded.smt_bom_cpl import audit_bom_and_cpl

    report = audit_bom_and_cpl(bom_rows, cpl_rows=cpl_rows)
    data = _studio_payload(workdir, view="smt", extra={"smt_report": report})
    text = (
        f"SMT 用料与坐标复核: 共 {report['unique_parts']} 种物料 "
        f"（基础库 {report['basic_count']} / 扩展库 {report['extended_count']} / 未标注 {report['unclassified_count']}），"
        f"预估扩展库换料费 ¥{report['estimated_feeder_fee_cny']}，CPL 角度修正建议 {len(report['cpl_adjustments'])} 项。"
    )
    return _reply(text, data)


# ---------------------------------------------------------------------------
# Module 2: power-analog (Dual-Pass Pinout/IPC-7351, Interval Budget, SPICE, 2L Layout)
# ---------------------------------------------------------------------------


@mcp.tool(
    name="ew_pinout_footprint_check",
    title="[power-analog] Verify Datasheet Pinout & Generate IPC-7351 Pads",
    description="对比手册文本通道与页面切片视觉通道提取的引脚表，并在一致后按 IPC-7351 生成标准贴片焊盘几何参数（需启用 power-analog 模块）。",
)
def ew_pinout_footprint_check(
    part_name: str,
    text_pins: list[dict[str, Any]],
    visual_pins: list[dict[str, Any]],
    package_spec: dict[str, Any] | None = None,
    workdir: str = ".",
) -> CallToolResult:
    _require_module(workdir, "power-analog")
    from modules.power_analog.ipc_footprint import generate_ipc7351_footprint
    from modules.power_analog.pinout_verify import cross_check_pinout

    pin_report = cross_check_pinout(part_name, text_pins, visual_pins)
    fp_report = None
    if package_spec and pin_report["matched"]:
        fp_report = generate_ipc7351_footprint(package_spec)
    result = {"pinout": pin_report, "footprint": fp_report}
    status = "一致通过" if pin_report["matched"] else f"存在 {len(pin_report['discrepancies'])} 处分歧"
    text = f"引脚双通道核对 [{part_name}]: {status}"
    if fp_report:
        text += f"；已生成封装 {fp_report['name']}（{len(fp_report['pads'])} 个焊盘）。"
    return _reply(text, result, is_error=not pin_report["matched"])


@mcp.tool(
    name="ew_interval_verify",
    title="[power-analog] Verify Worst-Case Tolerance Intervals",
    description="对分压网络、LDO 压差与热耗散、Buck 电感电流纹波及 MLCC 直流偏压折算进行区间最坏角核算；缺少上下界时诚实返回 unknown（需启用 power-analog 模块）。",
    meta=INLINE_UI,
)
def ew_interval_verify(
    kind: str,
    params: dict[str, Any],
    workdir: str = ".",
) -> CallToolResult:
    _require_module(workdir, "power-analog")
    from modules.power_analog.interval_budget import verify_interval_circuit

    report = verify_interval_circuit(kind, params)
    data = _studio_payload(workdir, view="simulation", extra={"interval_report": report})
    text = f"区间最坏角核算 [{kind}]: {report['verdict'].upper()} — {report['summary']}"
    return _reply(text, data, is_error=(report["verdict"] == "fail"))


@mcp.tool(
    name="ew_spice_simulate",
    title="[power-analog] Run Headless SPICE / Transient & AC Verification",
    description="构建标准测试台并调用本机 ngspice（未安装时采用精确解析回退并显式标注）执行滤波器 AC 频响、负载阶跃瞬态或上电浪涌仿真（需启用 power-analog 模块）。",
    meta=INLINE_UI,
)
def ew_spice_simulate(
    template: str,
    params: dict[str, Any],
    workdir: str = ".",
) -> CallToolResult:
    _require_module(workdir, "power-analog")
    from modules.power_analog.spice_check import run_spice_verification

    report = run_spice_verification(template, params, workdir=Path(workdir).resolve())
    data = _studio_payload(workdir, view="simulation", extra={"spice_report": report})
    text = (
        f"仿真复核 [{template}] (引擎: {report['engine']}): "
        f"{report['status'].upper()} — {report['summary']}"
    )
    return _reply(text, data, is_error=(report["status"] == "fail"))


@mcp.tool(
    name="ew_layout_2layer_plan",
    title="[power-analog] Synthesize Annotated Schematic & 2-Layer Cluster Placement",
    description="为 2 层电源/传感小板生成带模块设计注解的原理图分块排布，以及板边连接器定位 + 主芯片外围退耦成簇的 PCB 落位补丁（需启用 power-analog 模块）。",
    meta=INLINE_UI,
)
def ew_layout_2layer_plan(
    blueprint: dict[str, Any],
    board_width_mm: float,
    board_height_mm: float,
    workdir: str = ".",
) -> CallToolResult:
    _require_module(workdir, "power-analog")
    from modules.power_analog.layout_2layer import plan_two_layer_board

    plan = plan_two_layer_board(blueprint, board_width_mm=board_width_mm, board_height_mm=board_height_mm)
    data = _studio_payload(workdir, view="layout", extra={"layout_plan": plan})
    text = (
        f"2 层板排布规划 [{plan['board_width_mm']} × {plan['board_height_mm']} mm]: "
        f"共落位 {len(plan['pcb_patch']['move_parts'])} 个器件，碰撞 {len(plan['collisions'])} 处。"
    )
    return _reply(text, data, is_error=bool(plan["collisions"]))


# ---------------------------------------------------------------------------
# Module 3: highspeed-hdi (Corridor Lanes, Fanout & Group Routing, TraceSurgeon, Fab DFM)
# ---------------------------------------------------------------------------


@mcp.tool(
    name="ew_corridor_plan",
    title="[highspeed-hdi] Plan Bottleneck Corridors & Via Budgets",
    description="计算窄通道截面的均匀车道容量，依据两端引脚排列生成同层车道顺序表并检查每组过孔上限（需启用 highspeed-hdi 模块）。",
    meta=INLINE_UI,
)
def ew_corridor_plan(
    corridors: list[dict[str, Any]],
    net_groups: list[dict[str, Any]],
    workdir: str = ".",
) -> CallToolResult:
    _require_module(workdir, "highspeed-hdi")
    from modules.highspeed_hdi.corridor_plan import plan_corridors

    report = plan_corridors(corridors, net_groups)
    data = _studio_payload(workdir, view="corridor", extra={"corridor_report": report})
    text = (
        f"车道与过孔预算规划: 评估 {len(report['corridors'])} 处瓶颈截面，"
        f"超容通道 {len(report['over_capacity'])} 处，过孔超预算组 {len(report['via_over_budget'])} 个。"
    )
    return _reply(text, data, is_error=bool(report["over_capacity"] or report["via_over_budget"]))


@mcp.tool(
    name="ew_group_route_plan",
    title="[highspeed-hdi] Generate Fanout, Co-Layer 45° Lanes & Serpentine Tuning",
    description="按制造叠层（如 4 层 7628 / 3313）计算阻抗线宽，生成网格扇出过孔、成组等距 45° 车道线段及集中式蛇形等长补偿（需启用 highspeed-hdi 模块）。",
)
def ew_group_route_plan(
    spec: dict[str, Any],
    stackup: str = "lceda_4l_7628",
    workdir: str = ".",
) -> CallToolResult:
    _require_module(workdir, "highspeed-hdi")
    from modules.highspeed_hdi.group_route import generate_group_routing

    result = generate_group_routing(spec, stackup=stackup)
    text = (
        f"成组走线生成 [{stackup}]: 参考特征阻抗 {result['impedance']['z0_ohm']} Ω / "
        f"差分 {result['impedance']['zdiff_ohm']} Ω，生成走线段 {len(result['tracks'])} 条、扇出过孔 {len(result['vias'])} 个。"
    )
    return _reply(text, result)


@mcp.tool(
    name="ew_tracesurgeon_exchange",
    title="[highspeed-hdi] Exchange Local Reroute Window with TraceSurgeon",
    description="导出局部拥塞窗口与锁定车道供 TraceSurgeon 求解，或校验导入 TraceSurgeon 重布后的线段与网表连通性（需启用 highspeed-hdi 模块）。",
)
def ew_tracesurgeon_exchange(
    mode: str,
    payload: dict[str, Any],
    workdir: str = ".",
) -> CallToolResult:
    _require_module(workdir, "highspeed-hdi")
    from modules.highspeed_hdi.tracesurgeon_io import exchange_tracesurgeon

    result = exchange_tracesurgeon(mode, payload)
    text = f"TraceSurgeon 接口 [{mode}]: {result['summary']}"
    return _reply(text, result, is_error=not result.get("ok", True))


@mcp.tool(
    name="ew_fab_dfm_check",
    title="[highspeed-hdi] Pre-Check Multilayer Fabrication & Return-Plane Rules",
    description="按 2/4/6+ 层制造档位预检最小线宽线距、过孔钻径与焊环、盘中孔工艺条件、关键信号跨地缝回流及热焊盘过孔（需启用 highspeed-hdi 模块）。",
    meta=INLINE_UI,
)
def ew_fab_dfm_check(
    board_data: dict[str, Any],
    layers: int = 4,
    workdir: str = ".",
) -> CallToolResult:
    _require_module(workdir, "highspeed-hdi")
    from modules.highspeed_hdi.fab_dfm import check_fabrication_dfm

    report = check_fabrication_dfm(board_data, layers=layers)
    data = _studio_payload(workdir, view="dfm", extra={"dfm_report": report})
    text = (
        f"制造工艺与回流预检 ({layers} 层): {report['status'].upper()} — "
        f"阻断项 {len(report['blockers'])} 个，加价提示 {len(report['surcharges'])} 项，优化建议 {len(report['advisories'])} 项。"
    )
    return _reply(text, data, is_error=bool(report["blockers"]))


if __name__ == "__main__":
    mcp.run()
