"""Check optional local material and insert whole beats into the base cut."""

import hashlib
import json
import math
import re
from PIL import Image

LABEL = dict(
    intro="开场",
    place="摆件",
    fan="扇出",
    route="走线",
    via="过孔",
    stack="叠层",
    finish="成品",
    capture="实图",
    schematic="原理图",
    orbit="环绕",
    flow="回流",
    nets="分组",
)


def load(path):
    return json.loads(path.read_text("utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def material(project, board, spec):
    mat = project / "01_material"
    k = spec["kind"]
    name = spec.get("id", "")
    if k in ("capture", "schematic") and not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
        raise ValueError("Invalid material ID")
    if k == "capture":
        root = project / "02_capture"
        info = load(root / (name + ".json"))
        f = root / (name + ".png")
        if (
            info["schema"] != "window-capture/1"
            or info["file"] != f.name
            or info["kind"] != "still"
            or info["sha256"] != sha(f)
        ):
            raise ValueError("Stale capture")
        with Image.open(f) as im:
            if im.size != (info["width"], info["height"]):
                raise ValueError("Invalid capture size")
            im.verify()
        return dict(
            urls=["../../02_capture/" + f.name],
            digest=info["sha256"],
            label={"window": "窗口截图", "import": "导入截图"}[info["source"]],
        )
    if k == "schematic":
        data = load(mat / (name + ".json"))
        if data["schema"] != "sheet-lines/1" or not data["paths"]:
            raise ValueError("Empty drawing")
        return dict(drawing=data, label="原理图线段回放")
    if k == "orbit":
        folder = mat / "orbit"
        cam = load(folder / "camera.json")
        refs = cam["orbit"]
        if (
            cam["source"] != board["sha256"]
            or len(set(refs)) != len(refs)
            or len(refs) < 2
            or not all(0 <= cam["landing_error_mm"][r] <= 0.001 for r in refs)
        ):
            raise ValueError("Check placement and orbit sources")
        frames = [folder / f"{i + 1:04}.png" for i in range(len(cam["frames"]))]
        if (
            len(frames) < 3
            or not all(f.is_file() for f in frames)
            or sha(frames[0]) == sha(frames[-1])
        ):
            raise ValueError("Incomplete orbit")
        return dict(urls=["../orbit/" + f.name for f in frames], label="Blender  /  示意模型")
    if k == "nets":
        nets = spec["nets"]
        if not isinstance(nets, list) or not nets or set(nets) - {t[1] for t in board["tracks"]}:
            raise ValueError("Select nets with actual track geometry")
        return dict(nets=nets, label="网络几何回放")
    if k == "flow":
        folder = mat / "solver"
        rep = load(folder / "report.json")
        if (
            rep["geometry_sha256"] != sha(mat / "board.json")
            or rep["inputs"] != load(mat / "solver.json")
            or any(
                sha(folder / f) != rep["outputs"][f]
                for f in ("current.png", "potential.png", "paths.json")
            )
        ):
            raise ValueError("Recompute flow after board, settings or result changes")
        if not math.isfinite(rep["grid_change_pct"]) or rep["lines"] < 1:
            raise ValueError("Review grid or terminals")
        return dict(
            urls=["../solver/current.png"],
            lines=load(folder / "paths.json"),
            label=f"{rep['layer']}  /  {rep['net']}  /  单层直流示例",
        )
    raise ValueError(f"Unknown insert {k}")


def compile_cuts(project, board, base):
    plan = project / "01_material/studio.json"
    specs = load(plan) if plan.exists() else []
    anchors = {e["kind"] for e in base}
    if any(s["before"] not in anchors or type(s["beats"]) != int or s["beats"] < 1 for s in specs):
        raise ValueError("Unknown cut point or invalid beat count")
    events, shots, chapters = [], [], []
    for e in base:
        k = e["kind"]
        if k in anchors:
            anchors.remove(k)
            for s in specs:
                if s["before"] != k:
                    continue
                shot = dict(kind=s["kind"], beats=s["beats"], **material(project, board, s))
                chapters.append([LABEL[shot["kind"]], len(events)])
                for j in range(s["beats"]):
                    events.append(
                        dict(
                            beat=len(events),
                            kind=shot["kind"],
                            caption=s.get("caption", ""),
                            sourceBeat=e["beat"],
                            insert=len(shots),
                            offset=j,
                        )
                    )
                shots.append(shot)
            chapters.append([LABEL[k], len(events)])
        events.append(dict(e, beat=len(events), sourceBeat=e["beat"], insert=-1, offset=0))
    return events, shots, chapters
