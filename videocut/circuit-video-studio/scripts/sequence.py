"""Register finished modules, compile an editorial Markdown script, render a chaptered master."""

from pathlib import Path
import os, sys, argparse, shutil, json, re, subprocess, hashlib, wave, itertools

sys.dont_write_bytecode = True
from studio import workspace

SKILL = Path(__file__).resolve().parents[1]


def read(p):
    return json.loads(p.read_text("utf-8-sig"))


TEMPLATES = {t["id"]: t for t in read(SKILL / "assets/templates.json")}


def write(p, data):
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(
        data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2), "utf8"
    )


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def frames(s):
    return int(float(s) * 30 + 0.5)


def safe(s):
    check(re.fullmatch(r"[\w-]+", s) and len(s) < 100, "项目和作品 ID 仅支持文字、数字、_ 和 -")
    return s


def package(project, tag, src):
    """Convert existing engine metadata into 30-fps, end-exclusive ranges. Never edit the upstream episode."""
    import av

    video = (
        src
        / "04_export"
        / dict(showcase="final.mp4", motion="motion.mp4", compare="compare.mp4")[tag]
    )
    meta = (
        src
        / "03_edit"
        / dict(showcase="rendered-wide.json", motion="motion.json", compare="compare.json")[tag]
    )
    cfg = read(meta)
    with av.open(str(video)) as v:
        st = v.streams.video[0]
        check(
            st.width * 9 == st.height * 16 and st.start_time in (0, None),
            "请选择从零开始的横版母片",
        )
        N = frames(st.duration * st.time_base)
        audio = bool(v.streams.audio)
    parts = []

    def add(key, start, end, title, proof, subs=(), embedded=True):
        check(
            start < end <= N and proof and (not parts or parts[-1]["end"] == start),
            "镜头时间或证据不完整 " + key,
        )
        parts.append(
            dict(
                id=tag + "." + key,
                start=start,
                end=end,
                title=title.replace("\n", " "),
                evidence=proof,
                captions=[
                    [max(0, a - start), min(end - start, b - start), t]
                    for a, b, t in subs
                    if b > start and a < end
                ],
                baked=embedded,
            )
        )

    if tag == "showcase":
        for j, s in enumerate(cfg["shots"]):
            a, b = s["first"], s["last"]
            add(
                "%02d" % (j + 1),
                a,
                b,
                s["title"] or "Card %02d" % (j + 1),
                s["evidence"],
                [(a, b, s["caption"])] if s["caption"] else [],
                s.get("layout") == "card",
            )
    if tag == "motion":
        ev = cfg["events"]
        dur = lambda x: frames(x["frame"] / cfg["fps"])
        groups = [list(g) for _, g in itertools.groupby(ev, key=lambda x: x["kind"])]
        for j, g in enumerate(groups):
            key = g[0]["kind"]
            end = dur(groups[j + 1][0]) if j + 1 < len(groups) else N
            lines = []
            for e in g:
                if not lines or lines[-1][1] != e["caption"]:
                    lines.append((dur(e), e["caption"]))
            proof = " / ".join(
                [
                    cfg["title"],
                    cfg.get("credit", ""),
                    f"拍位 {g[0]['beat']}–{g[-1]['beat']}，按几何重建",
                ]
            )
            add(
                key,
                dur(g[0]),
                end,
                lines[0][1],
                proof,
                [
                    (s, lines[i + 1][0] if i + 1 < len(lines) else end, t)
                    for i, (s, t) in enumerate(lines)
                ],
            )
    if tag == "compare":
        subs = [(frames(a), frames(b), t) for a, b, t in cfg.get("captions", [])]
        start = 0
        for j, s in enumerate(cfg["scenes"]):
            end = start + frames(s["duration"])
            key = s["type"]
            if any(x["id"] == tag + "." + key for x in parts):
                key += str(j + 1)
            add(
                key,
                start,
                end,
                s["title"] or "Card %02d" % (j + 1),
                s["evidence"],
                subs,
                bool(subs),
            )
            start = end
    check(parts and parts[0]["start"] == 0 and parts[-1]["end"] == N, "母片与剪辑表不等长")
    check(len({x["id"] for x in parts}) == len(parts), "重复的分段 ID，请给重复章节编号")
    bank = project / "01_material/modules"
    bank.mkdir(parents=True, exist_ok=True)
    file = bank / (tag + ".mp4")
    if not file.exists() or sha(file) != sha(video):
        shutil.copy2(video, file)
    return dict(
        file=file.relative_to(project).as_posix(),
        sha256=sha(file),
        source=src.name,
        metadata=meta.name,
        metadata_hash=sha(meta),
        frames=N,
        audio=audio,
        parts=parts,
    )


def lookup(project, bank):
    ids = {}
    for k, m in bank.items():
        for x in m["parts"]:
            check(x["id"] not in ids, "重复片段 " + x["id"])
            ids[x["id"]] = dict(x, module=k, file=m["file"], audio=m["audio"])
    return ids


def steps(project, items):
    path = project / "01_material/lesson.md"
    if not path.exists():
        return {}
    out = {}
    for block in re.split(r"(?m)^## +", path.read_text("utf-8-sig"))[1:]:
        lines = [x.strip() for x in block.splitlines() if x.strip() and not x.startswith("<!--")]
        check(
            len(lines) >= 5 and lines[1].startswith("@") and lines[-1].startswith(">"),
            "步骤需标题、@来源、两至三行说明、>依据",
        )
        ref, at, secs = lines[1][1:].split()
        check(ref in items, "步骤缺画面 " + ref)
        source = items[ref]
        shot = frames(at)
        check(
            0 <= shot < source["end"] - source["start"] and 60 <= frames(secs) <= 600,
            "步骤时间超界 " + ref,
        )
        body = lines[2:-1]
        check(2 <= len(body) <= 3 and lines[-1][1:].strip(), "步骤需两至三行和证据")
        key = "lesson.%02d" % (len(out) + 1)
        out[key] = dict(
            id=key,
            module="lesson",
            source=ref,
            file=source["file"],
            at=shot + source["start"],
            seek=source["start"] + max(0, shot - 105),
            title=lines[0],
            body=body,
            evidence=lines[-1][1:].strip() + " · " + source["evidence"],
            start=0,
            end=frames(secs),
            captions=[],
            baked=True,
            audio=False,
        )
    return out


def compile_script(project, bank, mode, script=None):
    items = lookup(project, bank)
    items.update(steps(project, items) if mode in ("story", "lesson") else {})
    if mode == "story":
        text = script.read_text("utf-8-sig")
    else:
        seq = [x for x in items if items[x]["module"] == mode]
        check(seq, "本期没有 " + mode + " 的已登记素材")
        text = "# " + project.name + " · " + TEMPLATES[mode]["name"] + "\n"
        for x in seq:
            text += "## " + items[x]["title"] + "\n@" + x + "\n"
    title = project.name
    segments = []
    chapters = []
    pending = None
    pos = 0
    warnings = []
    for num, raw in enumerate(text.splitlines(), 1):
        ln = raw.strip()
        if not ln or ln.startswith((">", "<!--")):
            continue
        if ln.startswith("# "):
            title = ln[2:].strip()
            continue
        if ln.startswith("## "):
            check(not pending, "空章节 " + str(pending))
            pending = ln[3:].strip()
            continue
        check(ln.startswith("@"), f"第 {num} 行缺少镜头绑定。先用文案选镜，文案写在 @编号 | 之后。")
        spec, _, copy = ln[1:].partition("|")
        copy = copy.strip()
        keys = spec.strip().split()
        check(keys, "空镜头")
        if len(keys) == 1 and keys[0] in TEMPLATES:
            keys = [k for k in items if items[k]["module"] == keys[0]]
        check(keys and all(k in items for k in keys), f"缺少镜头或未登记模块，第 {num} 行 {spec}")
        check(not copy or len(keys) == 1, "定制字幕每行绑定一个镜头")
        for key in keys:
            if pending or not chapters:
                chapters.append([pos, pending or title])
                pending = None
            shot = items[key].copy()
            length = shot["end"] - shot["start"]
            if copy:
                check(not shot["baked"], "已有画面字幕，改源稿再合成或选无字幕版本 " + key)
                shot["captions"] = [[0, length, copy]]
            if shot["module"] == "lesson":
                shot["captions"] = [[0, length, "　".join(shot["body"])]]
            if not shot["baked"]:
                for a, b, line in shot["captions"]:
                    if len(line) * 30 / max(b - a, 1) > 8:
                        warnings.append([key, "检查阅读速度", line])
            if any(x["id"] == key for x in segments):
                warnings.append([key, "重复用镜，核实是否为有意回扣"])
            shot.update(first=pos, last=pos + length, chapter=chapters[-1][1])
            segments.append(shot)
            pos += length
    check(segments and not pending, "无镜头或末章为空")
    return dict(
        title=title,
        mode=mode,
        frames=pos,
        chapters=chapters,
        shots=segments,
        notes=warnings,
        script=text,
    )


def draft(path, items):
    """Candidate matching only. Preserve every paragraph and never silently guess an unmatched claim."""

    def grams(s):
        s = re.sub(r"[^\w.]", "", s.lower())
        return {s[i : i + 2] for i in range(len(s) - 1)}

    result = []
    used = set()
    for ln in path.read_text("utf-8-sig").splitlines():
        if not ln.strip() or ln.startswith(("#", ">", "@")):
            result.append(ln)
            continue
        ranking = []
        for k, s in items.items():
            basis = (
                s["title"]
                + " "
                + s["evidence"]
                + " "
                + " ".join(x[2] for x in s["captions"])
                + " ".join(s.get("body", []))
            )
            overlap = grams(ln) & grams(basis)
            ranking.append((len(overlap) * (1 if k not in used else 0.45), k))
        score, k = max(ranking, default=(0, ""))
        result.append("> " + ln)
        if score < 2:
            result.append("@待补画面")
        else:
            used.add(k)
            result.append("@" + k + (" | " + ln if not items[k]["baked"] else ""))
    return "\n".join(result) + "\n"


def export_plan(project, plan, job):
    from compare_edit import marker

    job.mkdir(parents=True, exist_ok=True)
    write(job / "timeline.json", plan)
    sub = []
    evidence = ["# " + plan["title"]]
    chap = []
    for x in plan["shots"]:
        for a, b, line in x["captions"]:
            if a >= b:
                continue
            sub.append(
                f"{len(sub) + 1}\n{marker((x['first'] + a) / 30)} --> {marker((x['first'] + b) / 30)}\n{line}\n"
            )
        evidence.append(
            f"**{x['first'] / 30:.2f}–{x['last'] / 30:.2f} 秒　{x['id']}　{x['title']}**\n\n{x['evidence']}"
        )
    for f, title in plan["chapters"]:
        chap.append(f"{marker(f / 30)}  {title}")
    write(job / "captions.srt", "\n".join(sub))
    write(job / "chapters.txt", "\n".join(chap))
    write(job / "evidence.md", "\n\n".join(evidence))
    write(job / "script.md", plan["script"])
    print(plan["title"], len(plan["shots"]), "shots", plan["frames"] / 30, "s", job, flush=True)


def card(project, s, path):
    import compare_edit as ce
    from PIL import Image, ImageDraw, ImageOps

    bg = ce.backdrop()
    D = ImageDraw.Draw(bg)

    def label(x, y, txt, sz, c=ce.white, w=748, anchor="lm"):
        ce.label(D, (x, y), txt, sz, c, anchor, w)

    accent = "#71ebc6"
    label(86, 80, "VIDEO STUDIO      /      PCB", 25, accent)
    label(1830, 80, "制作教程      ·      STEP  " + s["id"].split(".")[-1], 28, ce.muted, 710, "rm")
    D.line((86, 128, 1834, 128), "#273e54", 2)
    label(80, 307, s["title"], 68, w=686)
    D.line((88, 407, 167, 407), accent, 7)
    for i, b in enumerate(s["body"]):
        label(87, 524 + i * 96, b, 39, ce.white if i == 0 else ce.muted, w=682)
    reader = ce.Reader(project / s["file"])
    try:
        image = reader.at(s["at"] / 30)[0].to_image()
    finally:
        reader.close()
    iw, ih = 1012, 569
    ce.rect(D, (787, 219, 1837, 825), ce.panel, 26)
    center = ImageOps.contain(image, (iw, ih), Image.Resampling.LANCZOS)
    ce.center(bg, center, 1312, 522)
    label(802, 883, "SOURCE    /    " + s["source"].upper(), 24, accent)
    label(1830, 883, "定格  /  F " + str(s["at"]).zfill(4), 24, ce.muted, 320, "rm")
    D.line((86, 980, 1834, 980), "#233951", 4)
    bg.save(path)


def compile_chunk(project, s, cache, ff):
    from PIL import Image, ImageDraw
    import compare_edit as ce

    length = s["last"] - s["first"]
    iscard = s["module"] == "lesson"
    key = hashlib.sha256(
        (
            s["hash"]
            + "render-v2-limited709"
            + json.dumps(
                {k: v for k, v in s.items() if k not in ("first", "last", "chapter")},
                sort_keys=True,
            )
        ).encode()
    ).hexdigest()[:22]
    file = cache / (key + ".mp4")
    if file.exists():
        return file
    temp = file.with_suffix(".work.mp4")
    inp = []
    fx = []
    if iscard:
        png = cache / (key + ".png")
        card(project, s, png)
        inp = ["-loop", "1", "-framerate", "30", "-i", str(png)]
        take = min(s["at"] - s["seek"] + 1, length - 12)
        inp += ["-ss", f"{(s['at'] + 1 - take) / 30:.9f}", "-i", str(project / s["file"])]
        fx = [
            f"drawbox=x=86:y=977:w=1748:h=8:t=fill:c=0x24394b[still];"
            f"[1:v]fps=30,trim=end_frame={take},setpts=PTS-STARTPTS,scale=1012:570:flags=lanczos,setsar=1[demo];"
            f"[still][demo]overlay=806:238:eof_action=repeat[step];"
            f"color=c=0x71ebc6:size=1748x8:rate=30[bar];[step][bar]overlay=x='-1662+1748*min(1,n/{length})':y=977:shortest=1"
        ]
    else:
        inp = ["-ss", f"{s['start'] / 30:.9f}", "-i", str(project / s["file"])]
        fx = ["fps=30", "scale=1920:1080:flags=lanczos", "setsar=1"]
        if not s["baked"] and s["captions"]:
            check(
                len(s["captions"]) == 1 and s["captions"][0][:2] == [0, length],
                "只有整镜单条新字幕可直接烧录",
            )
            png = cache / (key + ".png")
            strip = Image.new("RGB", (1920, 108), "#07111e")
            ce.label(
                ImageDraw.Draw(strip), (960, 52), s["captions"][0][2], 38, ce.white, "mm", 1796
            )
            strip.save(png)
            inp += ["-i", str(png)]
            fx += [
                "scale=1728:972",
                "pad=1920:1080:96:0:color=0x07111e[part];[part][1:v]overlay=0:972",
            ]
    # An untagged H.264 segment must not inherit full-range JPEG flags from a previous module.
    graph = (
        "[0:v]"
        + ",".join(fx)
        + ",scale=iw:ih:out_range=tv:out_color_matrix=bt709,format=yuv420p,setsar=1,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709[out]"
    )
    run = [
        ff,
        "-y",
        "-v",
        "error",
        *inp,
        "-filter_complex",
        graph,
        "-map",
        "[out]",
        "-frames:v",
        str(length),
        "-an",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "15",
        "-preset",
        "veryfast",
        "-bf",
        "0",
        "-video_track_timescale",
        "90000",
        "-r",
        "30",
        str(temp),
    ]
    subprocess.run(run, check=True)
    with ce.av.open(str(temp)) as a:
        check(a.streams.video[0].frames == length, "素材不足 " + s["id"])
    temp.replace(file)
    return file


def score(project, plan, job, ff):
    import numpy as np, score as sound

    n = plan["frames"] * 1600
    # Float32 on disk to keep long shows bounded.
    raw = job / "score.tmp"
    mix = np.memmap(raw, dtype="<f4", mode="w+", shape=(n, 2))
    mix[:] = 0
    shots = plan["shots"]
    for file in set(s["file"] for s in shots if s["audio"]):
        buf = job / "sound.tmp"
        subprocess.run(
            [
                ff,
                "-y",
                "-v",
                "error",
                "-i",
                str(project / file),
                "-vn",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-f",
                "f32le",
                str(buf),
            ],
            check=True,
        )
        data = np.memmap(buf, dtype="<f4", mode="r").reshape(-1, 2)
        for s in shots:
            if s["file"] != file or not s["audio"]:
                continue
            a, b = s["first"] * 1600, s["last"] * 1600
            y = data[s["start"] * 1600 : s["end"] * 1600]
            check(b - a - len(y) < 1600, "源音轨不足 " + file)
            mix[a : a + len(y)] = y
            del y
        del data
        buf.unlink()
    cues = []

    def add(pos, y, gain):
        a = max(0, pos)
        b = min(n, pos + len(y))
        if a < b:
            part = y[a - pos : b - pos]
            mix[a:b] += (part[:, None] if part.ndim == 1 else part) * gain

    for i, s in enumerate(shots):
        a, b = s["first"] * 1600, s["last"] * 1600
        if not s["audio"]:
            hz = [110.0, 82.407, 97.999, 73.416][int(s["first"] / 120) % 4]
            add(
                a,
                sound.pad([hz, hz * 1.5, hz * 2, hz * 3], d=(b - a) / 48000, a=0.23, r=0.36),
                0.14,
            )
            add(a + 7100, sound.tick(), 0.11)
        if i == 0:
            continue
        prev = shots[i - 1]
        if (
            prev["file"] == s["file"]
            and prev["end"] == s["start"]
            and prev["module"] == s["module"]
        ):
            continue
        fade = min(5000, a, n - a)
        mix[a - fade : a] *= np.linspace(1, 0, fade)[:, None]
        mix[a : a + fade] *= np.linspace(0, 1, fade)[:, None]
        add(a - 8100, sound.whoosh(d=0.28), 0.083)
        cues.append(s["first"])
    fade = min(n // 2, 13200)
    mix[:600] *= np.linspace(0, 1, 600)[:, None]
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
    gain = (
        min(1, 0.84 / max(float(np.max(abs(mix[i : i + 480000]))) for i in range(0, n, 480000)))
        if mix.any()
        else 1
    )
    with wave.open(str(job / "mix.wav"), "wb") as w:
        w.setparams((2, 2, 48000, 0, "NONE", "NONE"))
        for i in range(0, n, 480000):
            w.writeframes((mix[i : i + 480000] * gain * 32767).astype("<i2").tobytes())
    mix.flush()
    mix = None
    raw.unlink()
    write(job / "audio.json", dict(crossings=cues, samples=n, gain=gain))


def render(project, bank, plan, job, name):
    import compare_edit as ce, imageio_ffmpeg

    ff = imageio_ffmpeg.get_ffmpeg_exe()
    out = project / "04_export" / name
    qc = project / "05_check" / name
    cache = project / "03_edit/cache"
    for d in [out, qc, cache]:
        d.mkdir(parents=True, exist_ok=True)
    files = {m["file"]: m["sha256"] for m in bank.values()}
    for file in {s["file"] for s in plan["shots"]}:
        check(sha(project / file) == files[file], "素材已变更，请重新登记 " + file)
    paths = []
    for s in plan["shots"]:
        s["hash"] = files[s["file"]]
        paths.append(compile_chunk(project, s, cache, ff))
    write(
        job / "segments.txt",
        "".join(
            "file '../cache/" + p.name + "'\nduration %.9f\n" % ((s["last"] - s["first"]) / 30)
            for p, s in zip(paths, plan["shots"])
        ),
    )
    score(project, plan, job, ff)
    metadata = ";FFMETADATA1\n"
    for j, (a, title) in enumerate(plan["chapters"]):
        end = plan["chapters"][j + 1][0] if j + 1 < len(plan["chapters"]) else plan["frames"]
        t = re.sub(r"([\\;=#])", r"\\\1", title)
        metadata += f"[CHAPTER]\nTIMEBASE=1/30\nSTART={a}\nEND={end}\ntitle={t}\n"
    write(job / "chapters.ffmeta", metadata)
    temp = job / "pending.mp4"
    subprocess.run(
        [
            ff,
            "-v",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(job / "segments.txt"),
            "-i",
            str(job / "mix.wav"),
            "-f",
            "ffmetadata",
            "-i",
            str(job / "chapters.ffmeta"),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-map_metadata",
            "2",
            "-map_chapters",
            "2",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(temp),
        ],
        check=True,
    )
    report = ce.verify(
        temp, plan["frames"], [(s["first"], "cut", 0) for s in plan["shots"][1:]], qc
    )
    with ce.av.open(str(temp)) as mux:
        ch = mux.chapters()
        check(
            len(ch) == len(plan["chapters"])
            and all(
                abs(float(c["start"] * c["time_base"]) - a / 30) < 0.002
                and c["metadata"]["title"] == title
                for c, (a, title) in zip(ch, plan["chapters"])
            ),
            "章节索引错误",
        )
        starts = {s["first"] for s in plan["shots"]}
        mux.streams.video[0].thread_type = "AUTO"
        for i, f in enumerate(mux.decode(video=0)):
            if i in starts:
                check(f.color_range == 1 and f.colorspace == 1, "片段色域不一致 " + str(i))
    report.update(sha256=sha(temp), chapters=plan["chapters"], modules=files, notes=plan["notes"])
    write(qc / "quality.json", report)
    temp.replace(out / "film.mp4")
    for key in ["chapters.txt", "captions.srt", "evidence.md", "script.md"]:
        shutil.copy2(job / key, out / key)
    print("OK", out / "film.mp4", flush=True)


def desk(root, project, bank):
    import compare_edit as ce

    groups = []
    seq = []
    lookup_by_id = {}
    directory = project / "01_material/posters"
    directory.mkdir(parents=True, exist_ok=True)
    for k, t in TEMPLATES.items():
        file = project / "04_export" / k / "film.mp4"
        if k != "lesson" and k not in bank:
            continue
        parts = []
        if k == "lesson":
            timefile = project / "03_edit/lesson/timeline.json"
            if not timefile.exists() or not file.exists():
                continue
            shots = read(timefile)["shots"]
        else:
            shots = [dict(x, first=x["start"], last=x["end"]) for x in bank[k]["parts"]]
            if not file.is_file():
                file = project / bank[k]["file"]
        url = file.relative_to(project).as_posix()
        for s in shots:
            key = s["id"]
            item = dict(
                id=key,
                title=s["title"],
                start=s["first"],
                end=s["last"],
                path=url,
                editable=not s["baked"],
                line=s["captions"][0][2] if s["captions"] else "",
            )
            lookup_by_id[key] = item
            parts.append(item)
        reader = ce.Reader(file)
        poster = directory / (k + ".jpg")
        try:
            sec = min(
                (parts[-1]["end"] - 1) / 30,
                {"showcase": 1.7, "motion": 8, "lesson": 10.5, "compare": 7.5}[k],
            )
            reader.at(sec)[0].reformat(width=640, height=360).to_image().save(poster, quality=95)
        finally:
            reader.close()
        groups.append(dict(t, parts=parts, path=url, poster=poster.relative_to(project).as_posix()))
    check(groups, "无可用模块")
    film = project / "04_export/story/film.mp4"
    cfg = dict(groups=groups, id=project.name, name=project.name, sequence=[], movie=None)
    if film.exists():
        info = read(project / "03_edit/story/timeline.json")
        cfg.update(name=info["title"], movie=film.relative_to(project).as_posix())
        chapter = dict(info["chapters"])
        for s in info["shots"]:
            if s["id"] not in lookup_by_id:
                break
            seq.append(
                dict(
                    key=s["id"],
                    chapter=chapter.get(s["first"], ""),
                    copy=s["captions"][0][2] if not s["baked"] and s["captions"] else "",
                )
            )
        else:
            cfg["sequence"] = seq
    page = (
        (SKILL / "assets/desk.html")
        .read_text("utf8")
        .replace("__STUDIO_CONFIG__", json.dumps(cfg, ensure_ascii=False).replace("<", r"\u003c"))
    )
    write(project / "index.html", page)
    print(project / "index.html")


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("action", choices=["templates", "library", "draft", "cut", "desk"])
    a.add_argument("project", nargs="?")
    a.add_argument("--root")
    for tag in ("showcase", "motion", "compare"):
        a.add_argument("--" + tag, type=Path)
    a.add_argument("--template", choices=[*TEMPLATES, "story"], default="story")
    a.add_argument("--script", type=Path)
    a.add_argument("--name")
    a.add_argument("--build", action="store_true")
    args = a.parse_args()
    if args.action == "templates":
        for k, t in TEMPLATES.items():
            print(k, t["name"], t["reference"], "→", t["output"])
        print("story 文案长片 → 自由组合已登记的片段和步骤")
        return
    if not args.project:
        a.error("需要项目 ID")
    root = workspace(args.root)
    os.environ["CIRCUIT_STUDIO_ROOT"] = str(root)
    project = root / "04_projects" / safe(args.project)
    path = project / "01_material/library.json"
    bank = read(path) if path.exists() else {}
    if args.action == "library":
        for tag in ("showcase", "motion", "compare"):
            src = getattr(args, tag)
            if src:
                if not src.exists():
                    src = root / "04_projects" / src
                bank[tag] = package(project, tag, src)
        check(bank, "先提供至少一个成片项目目录")
        write(path, bank)
        items = lookup(project, bank)
        items.update(steps(project, items))
        guide = ["# 可用镜头", ""]
        for k, s in items.items():
            guide.append(f"- @{k}　{(s['end'] - s['start']) / 30:.2f} s　{s['title']}")
        write(path.parent / "镜头目录.md", "\n".join(guide))
        print("\n".join(guide))
        return
    check(bank, "先执行 library 登记项目")
    if args.action == "desk":
        desk(root, project, bank)
        return
    script = args.script or project / "01_material/story.md"
    if args.action == "draft":
        items = lookup(project, bank)
        items.update(steps(project, items))
        dst = project / "03_edit" / ((safe(args.name or "story")) + ".draft.md")
        write(dst, draft(script, items))
        print(dst)
        return
    name = safe(args.name or args.template)
    job = project / "03_edit" / name
    check(name != "cache", "保留目录")
    plan = compile_script(project, bank, args.template, script)
    export_plan(project, plan, job)
    if args.build:
        render(project, bank, plan, job, name)


if __name__ == "__main__":
    main()
