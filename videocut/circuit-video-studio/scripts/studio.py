"""Circuit Video Studio. Run from any folder, with --root if the production library was moved."""

from pathlib import Path
import argparse, sys, os, math, re, json, subprocess

sys.dont_write_bytecode = True
SKILL = Path(__file__).resolve().parents[1]
from capture import record, checksum


def workspace(path):
    return Path(path or os.getenv("CIRCUIT_STUDIO_ROOT") or Path.cwd()).resolve()


def prep(f, template):
    if f.pr.name == "pilot":
        raise ValueError("请选择新的项目名，pilot 是原始样片工程")
    if (f.mat / "episode.json").exists():
        raise FileExistsError("该期已存在，请直接 build 或另取 ID")
    if not hasattr(f, "web") or not f.rec.exists():
        f.prepare()
    (f.mat / "media").mkdir(exist_ok=True)
    # Leave custom briefs empty so no example becomes a hidden fallback.
    cfg = (
        f.read(SKILL / "assets/thermal.json")
        if template == "thermal"
        else dict(
            title="", series="电路设计", label="", format="wide", bpm=120, role="claude", shots=[]
        )
    )
    f.save(f.mat / "episode.json", cfg)
    print(f.mat / "episode.json")


def thermal(f, cfg):
    tables = {}
    for key in ["verifier-thermal", "verifier3d-thermal"]:
        s = (f.rec / ("verifier3d.py" if "3d" in key else "verifier.py")).read_text("utf8")
        if not re.search(r"'part': 'U1', 'p_w': 0\.9}", s):
            raise ValueError("核对 U1 功耗后修改热设计示例")
        rows = []
        for line in (f.qc / (key + ".events.jsonl")).read_text("utf8").splitlines():
            ev = json.loads(line)
            if ev["busy"]:
                continue
            result = re.search(r"U1\s+([\d.]+) → ([\d.]+) °C", ev["panel"])
            if not result or "25.0 °C" not in ev["panel"] or "自然对流" not in ev["selected"]:
                raise ValueError("温度面板或环境条件已变化")
            row = dict(
                frame=ev["frame"],
                setting=ev["selected"][0],
                temp=float(result[2]),
                base=float(result[1]),
            )
            if not rows or (row["setting"], row["temp"]) != (rows[-1]["setting"], rows[-1]["temp"]):
                rows.append(row)
        if len(rows) != 4 or not all(
            t in r["setting"] for t, r in zip(["无", "20 K/W", "10 K/W", "4 K/W"], rows)
        ):
            raise ValueError(f"{key} 的散热器档位与示例不一致，检查 events.jsonl")
        tables[key] = rows
    t = [r["temp"] for r in rows]
    if any([r["temp"] for r in v] != t for v in tables.values()) or not all(
        x > y for x, y in zip(t, t[1:])
    ):
        raise ValueError("两次录制的数值或趋势不一致，暂停套用散热结论")
    f.save(f.qc / "observations.json", tables)
    for i, s in enumerate(cfg["shots"]):
        k = s["source"]
        a = s["state"]
        r = tables[k][a]
        start = r["frame"] + 3
        end = (
            tables[k][a + 1]["frame"] - 2
            if a < 3
            else f.info(f.rush / (k + ".mp4"))[0]["frames"] - 2
        )
        if i == 0:
            start = max(start, end - 55)
        s.update(
            at=start / 30,
            until=end / 30,
            crop=[0.185, 0.072, 0.578, 0.866],
            evidence=f"{k}.events.jsonl  F{r['frame']}  U1 {r['setting']}，结温 {t[a]:.1f} °C；环境 25 °C，自然对流，U1 0.90 W。",
        )
        s["metric"] = s["metric"].format(temp=f"{t[a]:.1f}", gap=f"{t[2] - t[3]:.1f}")
        s["chart_title"] = "U1 估算结温 (°C)"
        s["bars"] = t[: a + 1] if i else []
        s["chart_labels"] = ["无", "小", "中", "大"][: len(s["bars"])]
        s["caption"] = [
            "主控功耗固定在 0.90 W，散热片越大越好吗？",
            f"环境 25 °C，不装散热器时，估算结温为 {t[0]:.1f} °C。",
            f"加小散热器，估算结温降到 {t[1]:.1f} °C。",
            f"换成中档，再降 {t[1] - t[2]:.1f} °C。",
            f"大散热器的估算结温为 {t[3]:.1f} °C。",
            f"从中档到大档再降 {t[2] - t[3]:.1f} °C。若目标是 50 °C，中档的估算值已低于目标。",
        ][i]
        if i in (2, 3, 4):
            s["note"] += f"   ·   降 {t[a - 1] - t[a]:.1f} °C"
    return cfg


def local(f, file):
    p = (f.mat / file).resolve()
    if not p.is_relative_to(f.mat.resolve()) or not p.is_file():
        raise ValueError(f"素材必须位于 {f.mat} 内，未找到 {file}")
    return p


def beats(f, cfg):
    duration = sum(s["duration"] for s in cfg["shots"])
    for bus in ("music", "voice"):
        if not cfg.get(bus):
            continue
        with f.av.open(str(local(f, cfg[bus]))) as ac:
            if not ac.streams.audio:
                raise ValueError(f"{bus} 缺少音轨")
            length = ac.duration / 1e6 if ac.duration else 0
            if bus == "voice" and length > duration + 0.08:
                raise ValueError("口播长于画面，请延长镜头，避免截断人声")
            if bus == "music" and length and length < duration - 0.1:
                raise ValueError("音乐不足全片，请先处理延续或淡出")
    if cfg.get("beats"):
        grid = f.read(local(f, cfg["beats"]))["beats"]
    elif cfg.get("music") and cfg.get("snap"):
        p = f.cut / "beats.json"
        if not hasattr(f, "skills"):
            raise ValueError("Supply a beats JSON for custom music + snap or disable snap")
        extra = ["--bpm", cfg["bpm"]] if cfg.get("bpm") else []
        f.run(
            sys.executable,
            f.skills / "circuit-video/scripts/beats.py",
            "detect",
            local(f, cfg["music"]),
            p,
            *extra,
        )
        grid = f.read(p)["beats"]
    else:
        dt = 60 / float(cfg.get("bpm", 120))
        if not 0.2 <= dt <= 2:
            raise ValueError("请核对 BPM")
        grid = [j * dt for j in range(int(duration / dt) + 2)]
    if (
        not grid
        or not all(math.isfinite(x) and x >= 0 for x in grid)
        or any(a >= b for a, b in zip(grid, grid[1:]))
    ):
        raise ValueError("拍点需为升序秒数")
    return grid


def plan(f, cfg):
    if not cfg.get("shots") or not all(
        cfg.get(k, "").strip() for k in ["title", "series", "label"]
    ):
        raise ValueError("先填写标题、栏目、证据类型和镜头")
    if cfg["format"] not in ["wide", "vertical"]:
        raise ValueError("format: wide / vertical")
    if cfg.get("template") == "thermal":
        cfg = thermal(f, cfg)
    grid = beats(f, cfg)
    cfg["grid"] = grid
    for bus in ["music", "voice", "beats"]:
        if cfg.get(bus):
            cfg[bus + "_sha256"] = checksum(local(f, cfg[bus]))
    start = 0
    ideal = 0
    actions = {}
    if any(s.get("pose") for s in cfg["shots"]):
        actions = {
            (sheet["character"], a["id"]): a
            for sheet in f.read(f.root / "01_sources/chibi/refined/manifest.json")["sheets"]
            for a in sheet["actions"]
        }
    for j, s in enumerate(cfg["shots"]):
        if s.get("layout", "showcase") not in ("showcase", "card"):
            raise ValueError("layout: showcase / card")
        if s.get("layout") == "card":
            for key in ("title", "note", "caption"):
                s.setdefault(key, "")
        for field in (
            ["evidence"] if s.get("layout") == "card" else ["title", "note", "caption", "evidence"]
        ):
            if not s.get(field, "").strip():
                raise ValueError(f"第 {j + 1} 镜缺少 {field}")
        if bool(s.get("source")) == bool(s.get("file")):
            raise ValueError("每镜须选择 source 或 file 其中一个")
        if s.get("source") and s["source"] not in f.jobs:
            raise ValueError("未知录屏 ID")
        path = f.rush / (s["source"] + ".mp4") if s.get("source") else local(f, s["file"])
        if not path.is_file():
            raise FileNotFoundError(path)
        if not 0.6 <= s["duration"] <= 180:
            raise ValueError("请核对单镜持续时间")
        ideal += s["duration"]
        end = ideal
        if cfg.get("snap") and j + 1 < len(cfg["shots"]):
            t = min(grid, key=lambda b: abs(b - ideal))
            if abs(t - ideal) <= 0.25:
                end = t
        end = round(end * 30)
        if end - start < 15:
            raise ValueError("吸拍后镜头过短")
        sec = (end - start) / 30
        still = path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
        at = s.get("at", 0)
        stop = s.get("until", at + sec * s.get("speed", 1))
        if not still:
            with f.av.open(str(path)) as c:
                v = c.streams.video[0]
                seconds = float(v.duration * v.time_base) if v.duration else c.duration / 1e6
            if not 0 <= at < stop <= seconds + 0.01:
                raise ValueError(
                    f"第{j + 1}镜取段 {at:.3f}–{stop:.3f} 越界，原片 {seconds:.3f} 秒。"
                )
        crop = s.get("crop", [0, 0, 1, 1])
        x, y, w, h = crop
        if min(x, y) < 0 or min(w, h) <= 0 or max(x + w, y + h) > 1.00001:
            raise ValueError("裁区超出画布")
        for rect in s.get("masks", []):
            a, b, c, d = rect
            if not (0 <= a < a + c <= 1 and 0 <= b < b + d <= 1):
                raise ValueError("Invalid normalized mask")
        if s.get("pose"):
            who = s.get("role", cfg.get("role", "claude"))
            s["action"] = actions[who, s["pose"]]
            s["who"] = who
        if s.get("bars") and (
            len(s["bars"]) != len(s.get("chart_labels", []))
            or len(s["bars"]) > 4
            or min(s["bars"]) < 0
            or max(s["bars"]) <= 0
        ):
            raise ValueError("图表需要 1–4 组非负数值及对应标签")
        s.update(
            path=path.relative_to(f.pr).as_posix(),
            sha256=checksum(path),
            first=start,
            last=end,
            at=at,
            until=stop,
            still=still,
            crop=crop,
            rate=(stop - at) / sec,
        )
        start = end
    cfg["frames"] = start
    f.save(f.cut / "plan.json", cfg)
    return cfg


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action",
        choices=[
            "doctor",
            "init",
            "inspect",
            "record",
            "plan",
            "preview",
            "build",
            "check",
            "demo",
        ],
    )
    p.add_argument("project", nargs="?")
    p.add_argument("--root")
    p.add_argument("--template", choices=["thermal", "custom"], default="custom")
    p.add_argument("--format", choices=["wide", "vertical"])
    args = p.parse_args()
    if not args.project and args.action != "doctor":
        p.error("请提供项目 ID")
    root = workspace(args.root)
    os.environ.update(EPISODE=args.project or "pilot", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    legacy = os.getenv("CIRCUIT_STUDIO_LEGACY") == "1"
    if legacy:
        sys.path.insert(0, str(root / "03_workflow"))
        import flow as f
    else:
        from portable import Project

        f = Project(root, args.project or "doctor")
        if args.action in ("record", "demo") or args.template == "thermal":
            p.error("Recording requires the optional archive. Use init and file shots instead.")
    if args.action == "doctor":
        import av, film

        if legacy:
            for file in [f.web / "post.py", f.web / "sound.py", f.hist / "docs/record/vt.py"]:
                if not file.is_file():
                    raise FileNotFoundError(file)
        for style in "brnm":
            film.font(32, style)
        f.run(f.ff, "-version", stdout=subprocess.DEVNULL)
        print("OK", root, sys.executable, "AV", av.__version__, "legacy" if legacy else "file")
        return
    if args.action in ["init", "demo"]:
        prep(f, "thermal" if args.action == "demo" else args.template)
        if args.action == "init":
            return
    if not legacy and not f.mat.is_dir():
        p.error("Run init for this project first")
    if args.action == "inspect":
        from inspect_media import index

        index(f)
        return
    cfg = f.read(f.mat / "episode.json")
    variant = args.format or cfg["format"]
    cfg["format"] = variant

    def outputs():
        if variant == "vertical":
            f.out = f.out / "vertical"
            f.qc = f.qc / "vertical"
            for path in (f.out, f.qc):
                path.mkdir(exist_ok=True)

    import film

    if args.action == "check":
        outputs()
        film.check(f, f.read(f.cut / ("rendered-" + variant + ".json")))
        return
    if not legacy and (
        cfg.get("template") == "thermal" or any(s.get("source") for s in cfg["shots"])
    ):
        p.error("Recording requires the optional archive. Supply file instead of source.")
    if args.action in ["record", "demo", "build", "preview"]:
        record(f, [s["source"] for s in cfg["shots"] if s.get("source")])
        if args.action == "record":
            return
    cfg = plan(f, cfg)
    print("Timeline", len(cfg["shots"]), "shots", cfg["frames"] / 30, "s", flush=True)
    if args.action == "plan":
        return
    outputs()
    film.render(f, cfg, preview=args.action == "preview")


if __name__ == "__main__":
    if sys.argv[1:2] and sys.argv[1] in ("templates", "library", "draft", "cut", "desk"):
        from sequence import main as sequence_main

        sequence_main()
    else:
        main()
