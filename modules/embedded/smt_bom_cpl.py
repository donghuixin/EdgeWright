"""SMT BOM Basic/Extended tier cost analysis, passive consolidation, and CPL rotation audit."""

from __future__ import annotations

import collections
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from eda_inputs import passive

# Representative common SMT Basic-tier standard E24 values in 0402/0603/0805
STANDARD_BASIC_OHMS = {
    0.0, 10.0, 22.0, 47.0, 100.0, 220.0, 330.0, 470.0,
    1e3, 2.2e3, 4.7e3, 5.1e3, 10e3, 22e3, 47e3, 100e3, 1e6,
}
STANDARD_BASIC_FARADS = {
    10e-12, 18e-12, 20e-12, 22e-12, 100e-12, 1e-9, 10e-9, 100e-9, 1e-6, 4.7e-6, 10e-6, 22e-6,
}


def _infer_tier(row: dict[str, Any]) -> str:
    explicit = str(row.get("library_tier") or row.get("tier") or "").strip().lower()
    if explicit in ("basic", "基础库"):
        return "basic"
    if explicit in ("extended", "扩展库"):
        return "extended"

    ref = str(row.get("reference", "")).strip()
    fp = str(row.get("footprint", "")).upper()
    val_str = str(row.get("value", "")).strip()
    parsed = passive(ref, val_str)
    if parsed is not None and any(code in fp for code in ("0402", "0603", "0805")):
        if ref.startswith("R") and any(abs(parsed - b) <= max(1e-9, 0.01 * b) for b in STANDARD_BASIC_OHMS):
            return "basic"
        if ref.startswith("C") and any(abs(parsed - b) / b <= 0.02 for b in STANDARD_BASIC_FARADS):
            return "basic"
    if row.get("lcsc"):
        return "extended"
    return "unclassified"


# Standard SMT tape-to-board rotation offset corrections for common polarized / multi-pin footprints
KNOWN_CPL_OFFSETS_DEG: dict[str, int] = {
    "SOT-23": 180,
    "SOT-23-5": 180,
    "SOT-23-6": 180,
    "SOT-89": 180,
    "SOIC-8": -90,
    "SOP-8": -90,
    "TSSOP-16": -90,
    "TSSOP-20": -90,
    "LQFP-48": -90,
    "LQFP-64": -90,
    "QFN-16": -90,
    "QFN-24": -90,
    "QFN-32": -90,
    "QFN-48": -90,
}


def _match_footprint_offset(footprint: str) -> int:
    fp_up = footprint.strip().upper()
    for prefix in sorted(KNOWN_CPL_OFFSETS_DEG, key=len, reverse=True):
        if prefix in fp_up:
            return KNOWN_CPL_OFFSETS_DEG[prefix]
    return 0


def _mount(row: dict[str, Any]) -> str:
    """Use explicit variant instructions only. A connector may still be machine placed."""
    flag = str(row.get("dnp", "")).strip().casefold()
    mode = str(row.get("assembly", "")).strip().casefold()
    if flag in {"1", "true", "yes", "dnp", "不贴", "不装"} or mode in {"dnp", "不贴", "不装"}:
        return "dnp"
    if flag not in {"", "0", "false", "no"}:
        return "unknown"
    if mode in {"manual", "hand_solder", "手焊", "手工焊接"}:
        return "manual"
    if mode in {"smt", "贴片", "machine"}:
        return "smt"
    return "unknown" if mode else "unspecified"


def _reconcile(bom, cpl):
    """Reconcile a single board variant, with one explicit reference per row in both tables."""
    blockers, pending = [], []

    def index(rows, label):
        seen, duplicates = {}, set()
        for i, row in enumerate(rows, 1):
            ref = str(row.get("reference") or "").strip().upper()
            if not ref or "?" in ref or any(c in ref for c in ",;，、；") or len(ref.split()) > 1:
                blockers.append(f"{label} 第 {i} 行需一个明确位号")
                continue
            if ref in seen:
                duplicates.add(ref)
            seen[ref] = row
            if _mount(row) == "unknown":
                pending.append(f"{label} {ref} 的贴装标记待核")
        if duplicates:
            blockers.append(f"{label} 重复位号 " + "、".join(sorted(duplicates)))
        return seen, sorted(duplicates)

    parts, duplicate_bom = index(bom, "BOM")
    places, duplicate_cpl = index(cpl or [], "CPL")
    dnp = {r for r, item in parts.items() if _mount(item) == "dnp"}
    manual = {r for r, item in parts.items() if _mount(item) == "manual"}
    expected = parts.keys() - dnp - manual
    placed = {r for r, item in places.items() if _mount(item) not in ("dnp", "manual")}
    conflicts = (placed & (dnp | manual)) | (expected & (places.keys() - placed))
    matched = sorted(expected & placed)
    cpl_only = sorted(placed - parts.keys())
    bom_only = sorted(expected - places.keys()) if cpl is not None else []
    missing = [r for r in bom_only if _mount(parts[r]) == "smt"]
    uncertain = [r for r in bom_only if _mount(parts[r]) != "smt"]
    if cpl is None:
        pending.append("未提供 CPL，不能判断贴装覆盖")
    if not bom:
        pending.append("BOM 为空，请确认版本和导出范围")
    if cpl_only:
        blockers.append("CPL 贴装位号不在 BOM 中 " + "、".join(cpl_only))
    if missing:
        blockers.append("BOM 明确要求贴片但 CPL 缺失 " + "、".join(missing))
    if conflicts:
        blockers.append("贴装与不贴或手焊指示冲突 " + "、".join(sorted(conflicts)))
    if uncertain:
        pending.append("仅 BOM 含有，需确认手焊或漏导坐标 " + "、".join(uncertain))
    mismatch = []
    for r in matched:
        a, b = (str(rows[r].get("footprint") or "").strip().upper() for rows in (parts, places))
        if not a or not b:
            pending.append(f"{r} 缺封装信息")
        elif a != b:
            mismatch.append(r)
    if mismatch:
        pending.append("封装名不同，核实别名和焊盘 " + "、".join(mismatch))
    return {
        "status": "block" if blockers else "review",
        "matched": matched, "bom_only": bom_only, "cpl_only": cpl_only,
        "dnp": sorted(dnp), "manual": sorted(manual), "conflicts": sorted(conflicts),
        "duplicate_bom": duplicate_bom, "duplicate_cpl": duplicate_cpl,
        "footprint_mismatch": mismatch, "blockers": blockers, "pending": pending,
    }


def audit_bom_and_cpl(
    bom_rows: list[dict[str, Any]],
    *,
    cpl_rows: list[dict[str, Any]] | None = None,
    extended_feeder_fee_cny: float = 20.0,
) -> dict[str, Any]:
    """
    Audit BOM lines for Basic vs Extended SMT feeder fees, identify passive consolidation candidates,
    and verify/adjust CPL placement rotations for polarized & IC footprints.
    """
    reconciliation = _reconcile(bom_rows, cpl_rows)
    populated = [r for r in bom_rows if _mount(r) != "dnp"]
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    by_value_passives: dict[tuple[str, float], set[str]] = collections.defaultdict(set)

    for row in populated:
        if _mount(row) == "manual":
            continue  # Counts as populated, but not as a feeder or an SMT line.
        ref = str(row.get("reference", "")).strip()
        val = str(row.get("value", "")).strip()
        fp = str(row.get("footprint", "")).strip()
        lcsc = str(row.get("lcsc", "")).strip()
        key = (val, fp, lcsc)
        grouped[key].append(row)

        num_val = passive(ref, val)
        if num_val is not None:
            kind_prefix = "R" if ref.startswith("R") else "C"
            by_value_passives[(kind_prefix, round(num_val, 14))].add(fp)

    basic_count = 0
    extended_count = 0
    unclassified_count = 0
    line_items: list[dict[str, Any]] = []

    for (val, fp, lcsc), items in sorted(grouped.items()):
        tier = _infer_tier(items[0])
        if tier == "basic":
            basic_count += 1
        elif tier == "extended":
            extended_count += 1
        else:
            unclassified_count += 1
        line_items.append(
            {
                "value": val,
                "footprint": fp,
                "lcsc": lcsc,
                "tier": tier,
                "qty": len(items),
                "references": sorted(str(x.get("reference", "")) for x in items),
            }
        )

    consolidation_hints: list[str] = []
    for (kind_prefix, num_val), footprints in sorted(by_value_passives.items()):
        if len(footprints) > 1:
            fps = ", ".join(sorted(footprints))
            consolidation_hints.append(
                f"同值{('电阻' if kind_prefix == 'R' else '电容')} ({num_val:g}) 同时使用了多种封装 [{fps}]，若无功率/耐压特殊要求建议统一封装以减少换料槽位。"
            )

    cpl_adjustments: list[dict[str, Any]] = []
    calibrated_cpl: list[dict[str, Any]] = []
    for cpl in cpl_rows or []:
        if _mount(cpl) in ("dnp", "manual"):
            continue
        ref = str(cpl.get("reference", "")).strip()
        fp = str(cpl.get("footprint", "")).strip()
        rot = float(cpl.get("rotation", 0.0))
        explicit_offset = cpl.get("rotation_offset_deg")
        already_calibrated = bool(cpl.get("calibrated", False))

        offset = int(explicit_offset) if explicit_offset is not None else _match_footprint_offset(fp)
        is_polarized = ref.startswith(("U", "D", "LED", "Q", "J", "CN", "USB")) or any(
            tag in fp.upper() for tag in ("SOD", "SMA", "SMB", "SMC", "CASE-", "TANT")
        )

        new_rot = (rot + offset) % 360.0 if (not already_calibrated and offset != 0) else (rot % 360.0)
        entry = dict(cpl, rotation=round(new_rot, 2), calibrated=True)
        calibrated_cpl.append(entry)

        if not already_calibrated and offset != 0:
            cpl_adjustments.append(
                {
                    "reference": ref,
                    "footprint": fp,
                    "original_rotation": rot,
                    "offset_applied_deg": offset,
                    "calibrated_rotation": round(new_rot, 2),
                    "reason": "按常见编带出料方向校准贴片 1 脚/极性零位（下单前仍需在 3D 贴片预览确认红点）",
                }
            )
        elif is_polarized and offset == 0 and explicit_offset is None:
            cpl_adjustments.append(
                {
                    "reference": ref,
                    "footprint": fp,
                    "original_rotation": rot,
                    "offset_applied_deg": 0,
                    "calibrated_rotation": round(new_rot, 2),
                    "reason": "极性/异形器件未匹配预置偏移表，须在贴片预览人工核对阴极/1脚方向",
                }
            )

    estimated_fee = round(extended_count * extended_feeder_fee_cny, 2)
    return {
        "reconciliation": reconciliation,
        "populated_components": len(populated),
        "unique_parts": len(line_items),
        "basic_count": basic_count,
        "extended_count": extended_count,
        "unclassified_count": unclassified_count,
        "estimated_feeder_fee_cny": estimated_fee,
        "consolidation_hints": consolidation_hints,
        "line_items": line_items,
        "cpl_adjustments": cpl_adjustments,
        "calibrated_cpl": calibrated_cpl,
    }
