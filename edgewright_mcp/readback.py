"""Validate complete native requests before a mutation, verify a second snapshot after it."""

import math


def number(x):
    if type(x) not in (float, int) or not math.isfinite(x) or abs(x) > 1e7:
        raise ValueError("坐标或尺寸须为有限数值")
    return x


def wire_lines(wire):
    pts = wire["points"]
    if not isinstance(pts, list) or not pts:
        raise ValueError("缺少导线折点")
    if not isinstance(pts[0], list):
        return [pts]
    if all(isinstance(p, list) and len(p) == 2 for p in pts):
        return [[v for p in pts for v in p]]
    return pts


def validate(patch, kind):
    groups = (
        {"move_parts", "add_tracks", "add_vias", "rebuild_copper"}
        if kind == "pcb"
        else {"annotations", "wires", "net_flags"}
    )
    if not isinstance(patch, dict) or set(patch) - groups or not any(patch.values()):
        raise ValueError("补丁为空或包含未支持的字段")
    if type(patch.get("rebuild_copper", False)) is not bool:
        raise ValueError("rebuild_copper 必须为布尔值")
    for k in groups - {"rebuild_copper"}:
        if not isinstance(patch.get(k, []), list):
            raise ValueError(f"{k} 必须是数组")
        for item in patch.get(k, []):
            if not isinstance(item, dict):
                raise ValueError("每个操作必须为对象")
            if "net" in item and not isinstance(item["net"], str):
                raise ValueError("网络名须为字符串")
            if k in ("move_parts", "add_vias"):
                number(item["x_mm"])
                number(item["y_mm"])
            if k == "move_parts":
                if not isinstance(item.get("reference"), str) or not item["reference"].strip():
                    raise ValueError("需要器件位号")
                number(item.get("rotation", 0))
                if item.get("layer", 1) not in (1, 2):
                    raise ValueError("器件只能在顶层或底层")
            if k == "add_vias" and not (
                0 < number(item.get("hole_mm", 0.3)) < number(item.get("diameter_mm", 0.6))
            ):
                raise ValueError("过孔焊盘直径必须大于正孔径")
            if k == "add_tracks":
                xy = [number(item[s + "_mm"]) for s in ("x1", "y1", "x2", "y2")]
                if xy[:2] == xy[2:] or number(item.get("width_mm", 0.2)) <= 0:
                    raise ValueError("走线须有正长度和正线宽")
                if type(item.get("layer", 1)) is not int or item.get("layer", 1) <= 0:
                    raise ValueError("走线层号不合法")
            if k in ("annotations", "net_flags"):
                number(item["x"])
                number(item["y"])
                text = item.get("text" if k == "annotations" else "net")
                if not isinstance(text, str) or not text.strip():
                    raise ValueError("注释或网络名不可为空")
            if k == "net_flags":
                if item.get("kind", "NetPort") not in (
                    "NetPort",
                    "Power",
                    "Ground",
                    "AnalogGround",
                    "ProtectGround",
                ):
                    raise ValueError("不支持的网络标识")
                if item.get("direction", "BI") not in ("BI", "IN", "OUT"):
                    raise ValueError("不支持的网络端口方向")
                number(item.get("rotation", 0))
            if k == "wires":
                for line in wire_lines(item):
                    if not isinstance(line, list) or len(line) < 4 or len(line) % 2:
                        raise ValueError("每根导线至少需要两个完整坐标")
                    for coord in line:
                        number(coord)
    refs = [x["reference"] for x in patch.get("move_parts", [])]
    if len(refs) != len(set(refs)):
        raise ValueError("位号重复")


def differences(before, after, patch):
    problems = []
    if any(before[k] != after[k] for k in ("project", "document", "type")):
        return ["目标工程或文档发生切换"]
    geo = after.get("geometry", {})

    def added(kind):
        ids = {p["id"] for p in before["geometry"][kind]}
        return [p for p in geo[kind] if p["id"] not in ids]

    def matched(request, actual, fields):
        return all(abs(request[k] - actual[k]) <= 0.003 for k in fields)

    if before["type"] == "pcb":
        for kind, defaults, fields in (
            ("tracks", {"layer": 1, "width_mm": 0.2}, ("x1_mm", "y1_mm", "x2_mm", "y2_mm", "width_mm")),
            ("vias", {"hole_mm": 0.3, "diameter_mm": 0.6}, ("x_mm", "y_mm", "hole_mm", "diameter_mm")),
        ):
            candidates = added(kind)
            for item in patch.get("add_" + kind, []):
                target = dict(defaults, **item)
                for p in candidates:
                    if target.get("net", "") != p.get("net", "") or target.get("layer") != p.get("layer"):
                        continue
                    if matched(target, p, fields):
                        candidates.remove(p)
                        break
                else:
                    problems.append(f"{kind} 位置、尺寸或网络回读不匹配")
        for mv in patch.get("move_parts", []):
            found = [p for p in after["parts"] if p["reference"] == mv["reference"]]
            if len(found) != 1 or not matched(mv, found[0], ("x_mm", "y_mm")):
                problems.append(f"{mv['reference']} 位移回读不匹配")
            elif ("layer" in mv and mv["layer"] != found[0]["layer"]) or (
                "rotation" in mv and abs(math.remainder(mv["rotation"] - found[0]["rotation"], 360)) > 0.01
            ):
                problems.append(f"{mv['reference']} 旋转或层回读不匹配")
    else:
        for group, kind, field in (("annotations", "texts", "text"), ("net_flags", "flags", "net")):
            candidates = added(kind)
            for note in patch.get(group, []):
                for p in candidates:
                    if note[field] == p[field] and matched(note, p, ("x", "y")):
                        candidates.remove(p)
                        break
                else:
                    problems.append(f"{kind} 内容或位置回读不匹配")
        for wire in patch.get("wires", []):
            # Native EDA splits at junctions and may reverse segments or merge wire IDs.
            for line in wire_lines(wire):
                for x, y in zip(line[::2], line[1::2]):
                    if not any(
                        (not wire.get("net") or p.get("net") == wire["net"])
                        and (x, y) in zip(p["line"][::2], p["line"][1::2])
                        for p in geo["wires"]
                    ):
                        problems.append("导线折点或网络回读不匹配")
    return problems
