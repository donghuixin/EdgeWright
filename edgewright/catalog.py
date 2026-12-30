"""Versioned, repository-owned skills. Projects may specialize roles, never supply code."""

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROLES = json.loads(Path(__file__).with_name("roles.json").read_text("utf8"))
SKILLS = {"edgewright": ROOT / "SKILL.md"}
for pattern in (
    "skills/*/SKILL.md",
    "plugins/*/skills/*/SKILL.md",
    "videorecord/SKILL.md",
    "videocut/*/SKILL.md",
):
    SKILLS.update((p.parent.name, p) for p in ROOT.glob(pattern))

# title, default input key. Empty keys consume only predecessor evidence.
ACTIONS = {
    "charter": ("总架构师 · 研发分工与缺项", "charter"),
    "select_parts": ("元器件候选选型", "selection"),
    "requirements": ("提取需求与约束", "brief"),
    "budget": ("联合设计预算", "design"),
    "interfaces": ("接口与网络清单", "board"),
    "pinout": ("交叉核对引脚", "pins"),
    "derating": ("电容偏压降额", "mlcc"),
    "footprint": ("计算封装与钢网", "package"),
    "blueprint": ("检查原理图蓝图", "board"),
    "mating": ("连接器对插检查", "mating"),
    "transient": ("电源负载阶跃", "step"),
    "filter": ("前端滤波带宽", "filter"),
    "link": ("无线链路余量", "design"),
    "envelope": ("板框与禁布区", "board"),
    "fit": ("复核板框与摆件", ""),
    "alignment": ("装配基准对准", "assembly"),
    "place": ("双层板布局提案", "board"),
    "placement_review": ("复核嘉立创器件布局", "pcb"),
    "corridor": ("布线通道与过孔预算", "bus"),
    "route": ("线组布线提案", "bus"),
    "pinmux": ("引脚复用分配", "mcu"),
    "firmware": ("生成固件引脚文件", "mcu"),
    "bom": ("物料与贴片核对", "smt"),
    "dfm": ("制板规则检查", "fab"),
    "testplan": ("编制验证矩阵", ""),
    "audit": ("独立证据审查", ""),
    "shotlist": ("编排工程镜头", ""),
    "timeline": ("生成剪辑时间线", ""),
    "consult": ("专业研判", ""),
    "pcb_review": ("复核嘉立创 PCB 快照", "pcb"),
    "page_review": ("复核嘉立创原理图快照", "page"),
}


def encode(data):
    return json.dumps(
        data, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    )


def digest(data):
    return hashlib.sha256(encode(data).encode()).hexdigest()


def clean(value, limit=200):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > limit
        or "\0" in value
    ):
        raise ValueError(f"请输入 1 至 {limit} 个有效字符")
    return value.strip()


def key(value):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,55}", value or ""):
        raise ValueError("标识符须以小写字母开头，仅用小写字母、数字、短横线或下划线")
    if value in {
        "ceo",
        "owner",
        "boss",
        "gm",
        "con",
        "prn",
        "aux",
        "nul",
    } or re.fullmatch(r"(com|lpt)\d", value):
        raise ValueError("保留名称")
    return value


def find_role(roles, name):
    for code, spec in roles.items():
        if clean(name).casefold() in [
            s.casefold() for s in (code, spec["title"], *spec["aliases"])
        ]:
            return code
    raise ValueError(f"未知岗位 {name}")


def skills_for(spec):
    result = []
    for name in spec["skills"]:
        path = SKILLS[name]
        body = path.read_text("utf-8-sig")
        result.append(
            {
                "id": name,
                "source": path.relative_to(ROOT).as_posix(),
                "sha256": hashlib.sha256(body.encode()).hexdigest(),
                "text": body,
            }
        )
    return result
