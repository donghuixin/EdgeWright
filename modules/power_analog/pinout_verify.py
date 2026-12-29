"""Dual-channel datasheet pinout cross-checker (PDF table text vs page-slice diagram reading)."""

from __future__ import annotations

import re
from typing import Any


def _canonical_pin_name(raw: str) -> str:
    text = raw.strip().upper().replace(" ", "")
    if not text:
        return ""
    # Normalize active-low markers (~RESET, /RESET, #RESET, nRESET -> RESET_N)
    if text[0] in ("~", "/", "#") and len(text) > 1:
        text = text[1:] + "_N"
    elif re.match(r"^N[A-Z0-9]{2,}$", raw.strip()) and raw.strip()[0] == "n":
        text = raw.strip()[1:].upper() + "_N"
    text = text.replace("_BAR", "_N").replace("-BAR", "_N")
    if text in ("EPAD", "EP", "THERMALPAD", "EXPOSED_PAD", "PAD", "TAB"):
        return "EP"
    if text in ("N.C.", "NC", "NO_CONNECT", "DNC"):
        return "NC"
    return text


def _index_channel(rows: list[dict[str, Any]], label: str) -> tuple[dict[str, dict[str, str]], list[str]]:
    indexed: dict[str, dict[str, str]] = {}
    issues: list[str] = []
    for item in rows:
        if not isinstance(item, dict):
            raise ValueError(f"{label}: each pin entry must be an object")
        num = str(item.get("number", "")).strip().upper()
        if num in ("EPAD", "THERMAL", "PAD", "TAB"):
            num = "EP"
        name = str(item.get("name", "")).strip()
        elec_type = str(item.get("type", "")).strip().lower()
        if not num:
            issues.append(f"{label}: 存在缺少引脚编号的条目 ({item})")
            continue
        if num in indexed:
            issues.append(f"{label}: 重复出现引脚编号 {num}")
            continue
        indexed[num] = {
            "raw_name": name,
            "canonical_name": _canonical_pin_name(name),
            "type": elec_type,
        }
    return indexed, issues


def parse_pin_table_text(raw_text: str) -> list[dict[str, str]]:
    """
    Parse tabular datasheet pinout lines (e.g. copied text or pdftotext output) into pin records.
    Recognizes lines such as:
      '1   SCL   I/O   I2C serial clock input'
      'EP  PAD   GND   Exposed thermal pad'
    """
    pins: list[dict[str, str]] = []
    dir_tokens = {
        "I": "in", "IN": "in", "INPUT": "in",
        "O": "out", "OUT": "out", "OUTPUT": "out",
        "I/O": "io", "IO": "io", "BI": "io",
        "PWR": "power", "POWER": "power", "SUPPLY": "power",
        "GND": "ground", "GROUND": "ground", "NC": "nc",
    }
    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line or line.lower().startswith(("pin", "no.", "number", "#")):
            continue
        tokens = re.split(r"[\t ]{1,}|\|", line)
        tokens = [t.strip() for t in tokens if t.strip()]
        if len(tokens) < 2:
            continue
        first = tokens[0].upper().rstrip(".")
        if not (first.isdigit() or first in ("EP", "EPAD", "PAD", "TAB") or re.fullmatch(r"[A-Z]{1,2}\d{1,2}", first)):
            continue
        name = tokens[1]
        pin_type = ""
        if len(tokens) >= 3 and tokens[2].upper() in dir_tokens:
            pin_type = dir_tokens[tokens[2].upper()]
        row = {"number": first, "name": name}
        if pin_type:
            row["type"] = pin_type
        pins.append(row)
    return pins


def cross_check_pinout(
    part_name: str,
    text_pins: list[dict[str, Any]],
    visual_pins: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Compare independently extracted pin tables from datasheet text vs package diagram view.
    Any mismatch forces manual review before creating a library symbol/footprint.
    """
    if not text_pins or not visual_pins:
        raise ValueError("Both text_pins and visual_pins must be non-empty for dual-channel verification")

    t_map, t_issues = _index_channel(text_pins, "text_channel")
    v_map, v_issues = _index_channel(visual_pins, "visual_channel")

    discrepancies: list[dict[str, Any]] = [
        {"pin": "channel", "kind": "duplicate_or_malformed", "detail": msg}
        for msg in (*t_issues, *v_issues)
    ]

    all_nums = sorted(t_map.keys() | v_map.keys(), key=lambda s: (0, int(s)) if s.isdigit() else (1, s))
    verified_pins: list[dict[str, Any]] = []

    for num in all_nums:
        t_pin = t_map.get(num)
        v_pin = v_map.get(num)
        if t_pin is None:
            discrepancies.append(
                {
                    "pin": num,
                    "kind": "missing_in_text",
                    "visual_name": v_pin["raw_name"] if v_pin else "",
                    "detail": f"引脚 {num} 在封装图中存在 ({v_pin['raw_name']})，但文本引脚表缺失",
                }
            )
            continue
        if v_pin is None:
            discrepancies.append(
                {
                    "pin": num,
                    "kind": "missing_in_visual",
                    "text_name": t_pin["raw_name"],
                    "detail": f"引脚 {num} 在文本引脚表中存在 ({t_pin['raw_name']})，但封装图未提取到（核查隐藏散热焊盘或漏标脚）",
                }
            )
            continue
        if t_pin["canonical_name"] != v_pin["canonical_name"]:
            discrepancies.append(
                {
                    "pin": num,
                    "kind": "name_mismatch",
                    "text_name": t_pin["raw_name"],
                    "visual_name": v_pin["raw_name"],
                    "detail": f"引脚 {num} 名称不一致: 文本表为 '{t_pin['raw_name']}'，封装图为 '{v_pin['raw_name']}'",
                }
            )
            continue
        if t_pin["type"] and v_pin["type"] and t_pin["type"] != v_pin["type"]:
            discrepancies.append(
                {
                    "pin": num,
                    "kind": "type_mismatch",
                    "text_type": t_pin["type"],
                    "visual_type": v_pin["type"],
                    "detail": f"引脚 {num} 电气方向不一致: 文本表 '{t_pin['type']}' vs 封装图 '{v_pin['type']}'",
                }
            )
            continue

        verified_pins.append(
            {
                "number": num,
                "name": t_pin["raw_name"],
                "canonical_name": t_pin["canonical_name"],
                "type": t_pin["type"] or v_pin["type"] or "unspecified",
            }
        )

    return {
        "part_name": part_name.strip(),
        "matched": len(discrepancies) == 0,
        "pin_count": len(verified_pins),
        "has_exposed_pad": "EP" in t_map and "EP" in v_map,
        "verified_pins": verified_pins,
        "discrepancies": discrepancies,
    }
