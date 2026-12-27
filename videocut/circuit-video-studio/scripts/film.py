"""1080p composition, source-linked review and delivery."""

import json, math, os, sys, subprocess, hashlib, shutil, functools
from PIL import Image, ImageDraw, ImageFont, ImageOps
import numpy as np
import av
from capture import checksum

MINT = "#64f4ce"
WHITE = "#f4f8ff"
GRAY = "#aec4d7"
GOLD = "#ffc062"
INK = "#0b111c"


@functools.lru_cache(None)
def font(n, style="b"):
    path = {
        "b": os.getenv("FONT_B", "C:/Windows/Fonts/msyhbd.ttc"),
        "r": os.getenv("FONT_M", "C:/Windows/Fonts/msyh.ttc"),
        "n": os.getenv("FONT_NUM", "C:/Windows/Fonts/arialbd.ttf"),
        "m": os.getenv("FONT_MONO", "C:/Windows/Fonts/consolab.ttf"),
    }[style]
    return ImageFont.truetype(path, n)


def txt(d, x, y, s, n, col=WHITE, style="b", width=0, anchor="lm", minimum=27):
    if not s:
        return
    while width and d.textlength(s, font=font(n, style)) > width:
        n -= 2
        if n < minimum:
            raise ValueError("请缩短画面文字：" + s)
    d.text((round(x), round(y)), s, font=font(n, style), fill=col, anchor=anchor)


def ease(x):
    return 1 - (1 - min(1, max(0, x))) ** 3


def dims(c):
    return (1080, 1920) if c["format"] == "vertical" else (1920, 1080)


@functools.lru_cache(2)
def bg(w, h):
    y, x = np.ogrid[0:h, 0:w]
    light = np.exp(-((x - w * 0.8) ** 2 + (y - h * 0.4) ** 2) / 470000)
    back = Image.fromarray(
        (np.array([7, 13, 24]) + light[:, :, None] * np.array([10, 28, 36])).astype("uint8")
    )
    d = ImageDraw.Draw(back, "RGBA")
    for i in range(0, w, 52):
        d.line((i, 0, i, h), (103, 177, 214, 10))
    for j in range(0, h, 52):
        d.line((0, j, w, j), (103, 177, 214, 10))
    for n in range(4):
        k = n * 17
        pts = [
            (0, h - 115 - k),
            (32 + k, h - 115 - k),
            (95 + k, h - 178 - k),
            (185 + 2 * k, h - 178 - k),
        ]
        d.line(pts, (73, 225, 192, 44), 3)
        xx, yy = pts[-1]
        d.ellipse((xx - 5, yy - 5, xx + 5, yy + 5), outline=(73, 225, 192, 90), width=2)
    return back


@functools.lru_cache(48)
def sprite(path, size):
    with Image.open(path) as im:
        return im.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)


def pose(f, im, s, t, x, y, n):
    if "action" not in s:
        return
    act = s["action"]
    order = [0, 1, 2, 3, 2, 1] if act["pingpong"] else [0, 1, 2, 3]
    k = order[int(t * act["fps"]) % len(order)]
    p = (
        f.root
        / "01_sources/chibi/refined/output_svg/frames"
        / s["who"]
        / s["pose"]
        / f"frame_{k}.png"
    )
    sp = sprite(p, n)
    top = round(y + 26 * (1 - ease(t * 3)) + 4 * math.sin(t * 5))
    im.paste(sp, (x, top), sp)


def cropim(raw, s):
    x, y, w, h = s["crop"]
    return raw.crop(
        (
            round(raw.width * x),
            round(raw.height * y),
            round(raw.width * (x + w)),
            round(raw.height * (y + h)),
        )
    )


def card(f, im, s, raw, t, p, vertical):
    """Caption-free, aspect-preserving insert. Leave space for a character."""
    w, h = im.size
    cx = round(w * (0.59 if s.get("pose") and not vertical else 0.5))
    cy = round(
        h * (0.41 if s.get("pose") and vertical else 0.5) + 38 * (1 - ease(t / 0.35)) - 9 * p
    )
    scale = min(w * (0.83 if vertical else 0.65) / raw.width, h * 0.66 / raw.height)
    scale *= 0.94 + 0.045 * ease(t / 0.42) + 0.015 * p
    size = tuple(max(1, round(n * scale)) for n in raw.size)
    x, y = cx - size[0] // 2, cy - size[1] // 2
    d = ImageDraw.Draw(im)
    bounds = (x - 19, y - 20, x + size[0] + 19, y + size[1] + 20)
    d.rounded_rectangle(bounds, radius=19, fill="#172d40", outline="#477578", width=2)
    d.line((x, y - 19, x + round(size[0] * p), y - 19), MINT, 4)
    im.paste(raw.resize(size, Image.Resampling.LANCZOS), (x, y))
    if s.get("pose"):
        pose(
            f,
            im,
            s,
            t,
            round(w * 0.055),
            round(h * 0.77 if vertical else h * 0.56),
            round(min(w, h) * 0.31),
        )
    return im


def paint(f, c, j, s, raw, i):
    w, h = dims(c)
    v = w < h
    im = bg(w, h).copy()
    d = ImageDraw.Draw(im, "RGBA")
    t = i / 30
    elapsed = (s["first"] + i) / 30
    p = i / (s["last"] - s["first"])
    reveal = ease(t / 0.38)
    lift = round(26 * (1 - reveal))
    accent = GOLD if j == 1 and c.get("template") == "thermal" else MINT
    # Keep captions, charts and the character physically outside the evidence viewport.
    left = 58 if v else 80
    x0, y0, bw, bh = (52, 335, 976, 838) if v else (766, 132, 1084, 870)
    # Apply masks in the oriented source frame, before any crop or motion.
    if s.get("masks"):
        raw = raw.copy()
        for x, y, rw, rh in s["masks"]:
            ImageDraw.Draw(raw).rectangle(
                (
                    int(x * raw.width),
                    int(y * raw.height),
                    math.ceil((x + rw) * raw.width) - 1,
                    math.ceil((y + rh) * raw.height) - 1,
                ),
                fill=INK,
            )
    raw = cropim(raw, s)
    if s.get("layout") == "card":
        return card(f, im, s, raw, t, p, v)
    d.rounded_rectangle((x0 - 2, y0 - 2, x0 + bw + 2, y0 + bh + 2), radius=32, fill="#2a4352")
    panel = Image.new("RGB", (bw, bh), "#080d14")
    if s.get("fill"):
        zoom = 1 + 0.035 * ease(p)
        rh, rw = int(bh * zoom), int(bw * zoom)
        panel = ImageOps.fit(raw, (rw, rh), method=Image.Resampling.BICUBIC).crop(
            ((rw - bw) // 2, (rh - bh) // 2, (rw - bw) // 2 + bw, (rh - bh) // 2 + bh)
        )
    else:
        factor = min((bw - 14) / raw.width, (bh - 14) / raw.height)
        img = raw.resize(
            (round(factor * raw.width), round(factor * raw.height)), Image.Resampling.BICUBIC
        )
        panel.paste(img, ((bw - img.width) // 2, (bh - img.height) // 2))
    mask = Image.new("L", panel.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, bw - 1, bh - 1), radius=30, fill=255)
    im.paste(panel, (x0, y0), mask)
    sweep = round(bw * min(1, t / 0.38))
    if t < 0.38:
        d.line((x0 + 30, y0, x0 + 30 + sweep * 0.93, y0), accent, 3)
    for k in range(3):
        dy = [16, 30, 21][k] + 7 * math.sin(elapsed * 8 + k)
        d.rounded_rectangle(
            (left + 14 * k, 76 - dy / 2, left + 14 * k + 7, 76 + dy / 2), radius=3, fill=MINT
        )
    txt(d, left + 58, 75, c["series"], 34, WHITE, width=400)
    txt(d, w - left, 76, c["label"], 32, MINT, width=380, anchor="rm")
    nt = len(c["shots"])
    a = left
    b = w - a
    for m, s2 in enumerate(c["shots"]):
        xx = a + (b - a) * s2["first"] / c["frames"]
        xe = a + (b - a) * s2["last"] / c["frames"] - 6
        d.line((xx, h - 36, xe, h - 36), "#2c4050", 5)
        if m <= j:
            d.line((xx, h - 36, xe if m < j else xx + (xe - xx) * p, h - 36), accent, 5)
    title = s["title"].splitlines()
    if len(title) > 2:
        raise ValueError("标题最多两行")
    metric = s.get("metric", "")
    bars = s.get("bars") or []
    if v:
        txt(d, left, 198 + lift, " ".join(title), 78, WHITE, width=970)
        txt(d, left, 282, f"{j + 1:02d} / {nt:02d}", 32, accent, "m")
        mx, my = left, 1306
        mw = 660 if s.get("pose") else 956
        txt(d, left, 1425, s["note"], 42, GRAY, "r", mw)
        if s.get("pose"):
            pose(f, im, s, t, 731, 1188, 293)
        cy = 1518
        avail = 930
    else:
        d.line((left, 172, left + 56, 172), accent, 5)
        txt(d, left + 75, 172, f"{j + 1:02d}   /   {nt:02d}", 32, accent, "m")
        for li, line in enumerate(title):
            txt(d, left, 283 + li * 109 + lift, line, 94 if j == 0 else 82, WHITE, width=644)
        mx = left
        my = 446 + 110 * (len(title) - 1)
        mw = 645
        txt(d, left, my + 105, s["note"], 39, GRAY, "r", 646)
        cy = 704 if len(title) > 1 else 652
        avail = 423 if any(k.get("bars") and k.get("pose") for k in c["shots"]) else 590
        if s.get("pose"):
            if bars:
                pose(f, im, s, t, 509, 684, 233)
            else:
                pose(f, im, s, t, 416, 689 if len(title) == 2 else 622, 308)
    if metric:
        numeric = all(ch in "0123456789 .°WC%VA+−-kHz" for ch in metric)
        txt(d, mx, my + lift, metric, 124 if numeric else 88, accent, "n" if numeric else "b", mw)
    if bars:
        chart = s.get("chart_title", "对比")
        txt(d, left, cy, chart, 28, GRAY, "r", avail)
        maxval = max(bars)
        for n, (tag, val) in enumerate(zip(s["chart_labels"], bars)):
            y = cy + 58 + n * (72 if v else (53 if cy == 704 else 62))
            col = GOLD if n == 0 else ("#55dcd4" if n == len(bars) - 1 else "#5295b9")
            lab = 72 if len(max(s["chart_labels"], key=len)) < 3 else 132
            txt(d, left, y, tag, 30, WHITE, "b", lab - 10)
            width = avail - lab - 110
            d.rounded_rectangle(
                (left + lab, y - 8, left + lab + width, y + 8), radius=8, fill="#213344"
            )
            actual = round(width * val / maxval * (ease(t / 0.55) if n == len(bars) - 1 else 1))
            if actual > 0:
                d.rounded_rectangle(
                    (left + lab, y - 8, left + lab + actual, y + 8), radius=8, fill=col
                )
            txt(d, left + avail, y, f"{val:.1f}", 32, col, "m", 100, "rm")
    elif v or (j == 0 and s.get("pose")):
        # Abstract trace decoration stays outside the measured-data frame.
        x, y = left, 1660 if v else 818
        for n in range(3):
            r = 31 + n * 18
            d.arc(
                (x + 94 - r, y - r, x + 94 + r, y + r),
                -80 + elapsed * 58 + n * 70,
                150 + elapsed * 58 + n * 70,
                (94, 241, 210, 110 + n * 40),
                3,
            )
        d.ellipse((x + 87, y - 7, x + 101, y + 7), fill=accent)
    return im


def source_frames(f, s):
    src = f.pr / s["path"]
    n = s["last"] - s["first"]
    if s["still"]:
        with Image.open(src) as image:
            im = ImageOps.exif_transpose(image).convert("RGB")
        for _ in range(n):
            yield im
        return
    mark = hashlib.sha256(json.dumps([s["sha256"], s["at"], s["until"], n]).encode()).hexdigest()[
        :18
    ]
    target = f.cut / (mark + ".mkv")
    if not target.exists():
        tmp = target.with_suffix(".partial.mkv")
        if hasattr(f, "web"):
            post = f.module(f.web / "post.py")
            post.FFMPEG = f.ff
            post.piece(str(src), s["at"], s["until"], s["rate"], str(tmp))
        else:
            f.run(
                f.ff,
                "-v",
                "error",
                "-y",
                "-ss",
                s["at"],
                "-t",
                s["until"] - s["at"],
                "-i",
                src,
                "-an",
                "-vf",
                f"setpts=(PTS-STARTPTS)/{s['rate']},fps=30",
                "-frames:v",
                n,
                "-c:v",
                "ffv1",
                tmp,
            )
        with av.open(str(tmp)) as c:
            if not any(True for _ in c.decode(video=0)):
                raise ValueError("空镜头")
        tmp.replace(target)
    with av.open(str(target)) as c:
        c.streams.video[0].thread_type = "AUTO"
        i = 0
        for fr in c.decode(video=0):
            if i >= n:
                break
            im = fr.to_image()
            i += 1
            yield im
        if i < n - max(3, math.ceil(1 / s["rate"])):
            raise ValueError(f"实际解码 {i} 帧，预期 {n}")
        for _ in range(n - i):
            yield im


def sheet(f, imgs, path, vertical):
    cols = min(len(imgs), 4 if vertical else (2 if len(imgs) == 4 else 3))
    w, h = (324, 576) if vertical else (640, 360)
    out = Image.new("RGB", (cols * w, math.ceil(len(imgs) / cols) * (h + 34)), INK)
    d = ImageDraw.Draw(out)
    for j, (label, im) in enumerate(imgs):
        x = j % cols * w
        y = j // cols * (h + 34)
        out.paste(im.resize((w, h)), (x, y))
        txt(d, x + 12, y + h + 16, label, 18, MINT, "m")
    out.save(path, quality=94)


def stamp(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def paperwork(f, c):
    lines = []
    notes = ["# " + c["title"], "", c["series"] + " · " + c["label"], ""]
    for j, s in enumerate(c["shots"], 1):
        a, b = s["first"] / 30, s["last"] / 30
        if s["caption"]:
            lines.append(f"{len(lines) + 1}\n{stamp(a)} --> {stamp(b)}\n{s['caption']}\n")
        link = ("../" if c["format"] == "wide" else "../../") + s["path"]
        notes.extend(
            [
                f"## {j:02}　{a:.2f}–{b:.2f} s　" + s["title"].replace("\n", " "),
                "",
                s["caption"],
                "",
                s["evidence"],
                "",
                f"取自 [{s['path']}](<{link}>)　{s['at']:.3f}–{s['until']:.3f} s　×{s['rate']:.3f}",
                "",
            ]
        )
    (f.out / "captions.srt").write_text("\n".join(lines), "utf8")
    (f.out / "evidence.md").write_text("\n".join(notes), "utf8")
    (f.out / "narration.txt").write_text("\n\n".join(s["caption"] for s in c["shots"]), "utf8")


def audio(f, c, master):
    length = c["frames"] / 30
    cues = []
    if not c.get("music"):
        for j, t in enumerate(np.arange(0, length, 4)):
            hz = [110, 82.407, 98, 73.416][j % 4]
            cues.append(
                dict(
                    at=float(t),
                    sound="pad",
                    gain=-19,
                    bus="music",
                    args=dict(d=4.9, a=0.33, r=1.1, freqs=[hz, hz * 1.5, hz * 2, hz * 3]),
                )
            )
        for k, t in enumerate(c["grid"]):
            if t > length - 0.25:
                break
            if k % 2 == 0:
                cues.append(
                    dict(at=t, sound="boom", gain=-20, args=dict(f0=93, f1=48, d=0.38), reverb=0.05)
                )
            cues.append(dict(at=t, sound="tick", gain=-24 if k % 2 else -29, reverb=0.02))
            if k % 8 in [1, 4, 6]:
                cues.append(
                    dict(
                        at=t,
                        sound="bell",
                        gain=-24,
                        args=dict(d=0.64, f=[440, 659.25, 880, 493.88][k % 4]),
                        pan=0.32 if k % 2 else -0.32,
                    )
                )
    for j, s in enumerate(c["shots"]):
        t = s["first"] / 30
        cues.append(dict(at=t, sound="boom", gain=-14, args=dict(d=0.72)))
        if j:
            cues.append(dict(at=t, sound="whoosh", lead=0.30, gain=-21, args=dict(d=0.55)))
        if j == len(c["shots"]) - 1:
            cues.append(dict(at=t + 0.1, sound="bell", gain=-15, args=dict(f=660, d=1.65)))
    f.save(f.cut / "score.json", dict(duration=length, cues=cues, bed_gain=-6))
    if hasattr(f, "web"):
        f.run(sys.executable, f.web / "sound.py", "mix", f.cut / "score.json", f.cut / "score")
    else:
        from score import write_mix

        write_mix(f.read(f.cut / "score.json"), f.cut / "score/mix.wav")
    args = ["-i", master, "-i", f.cut / "score/mix.wav"]
    fc = "[1:a]volume=1.0[bed];"
    if c.get("music"):
        args += ["-i", f.mat / c["music"]]
        fc += "[2:a]volume=0.52[m];[bed][m]amix=inputs=2:duration=first:normalize=0[b];"
    else:
        fc += "[bed]anull[b];"
    if c.get("voice"):
        idx = args.count("-i")
        args += ["-i", f.mat / c["voice"]]
        align = (
            "aresample=48000,aformat=channel_layouts=stereo,asetpts=N/SR/TB,asetnsamples=n=1024:p=1"
        )
        fc += f"[{idx}:a]{align},apad,atrim=duration={length + 0.25},asplit=2[side][vo];[b]{align}[bed2];[bed2][side]sidechaincompress=threshold=0.018:ratio=6:attack=15:release=300[duck];[vo][duck]amix=inputs=2:duration=first:normalize=0,atrim=duration={length}[mix];"
    else:
        fc += "[b]anull[mix];"
    fc += f"[mix]afade=t=out:st={length - 0.42}:d=0.42,alimiter=limit=0.88:level=0:latency=1[a]"
    f.run(
        f.ff,
        "-v",
        "error",
        "-y",
        *args,
        "-filter_complex",
        fc,
        "-map",
        "0:v",
        "-map",
        "[a]",
        "-t",
        length,
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        48000,
        "-movflags",
        "+faststart",
        f.out / "final.tmp.mp4",
    )


def check(f, c, file=None):
    file = file or f.out / "final.mp4"
    streams = f.info(file)
    if [s["type"] for s in streams] != ["video", "audio"] or streams[0]["size"] != list(dims(c)):
        raise ValueError(streams)
    if any(abs(s["seconds"] - c["frames"] / 30) > 0.065 for s in streams):
        raise ValueError("音画长度不一致")
    markers = {s["first"] + int((s["last"] - s["first"]) * 0.55) for s in c["shots"]}
    markers.update([0, c["frames"] - 1])
    edges = {n for s in c["shots"][1:] for n in (s["first"] - 2, s["first"], s["first"] + 2)}
    imgs = []
    cuts = []
    black = []
    freeze = []
    prev = None
    still = 0
    with av.open(str(file)) as cont:
        v = cont.streams.video[0]
        v.thread_type = "AUTO"
        for i, fr in enumerate(cont.decode(video=0)):
            if abs(fr.time - i / 30) > 0.002:
                raise ValueError("时间戳不连续")
            sm = fr.reformat(128, 72, format="gray").to_ndarray().astype(float)
            if sm.max() < 19:
                black.append(i)
            if prev is not None and abs(sm - prev).mean() < 0.09:
                still += 1
            else:
                still = 0
            if still == 60:
                freeze.append(i - 60)
            prev = sm
            if i in markers:
                imgs.append((f"F{i:04d}   {fr.time:.2f}s", fr.to_image()))
            if i in edges:
                thumb = fr.to_image()
                thumb.thumbnail((640, 640))
                cuts.append((f"F{i:04d}   {fr.time:.2f}s", thumb))
    if i + 1 != c["frames"] or black:
        raise ValueError(f"帧数 {i + 1}，黑帧 {black[:6]}")
    raw = subprocess.check_output(
        [
            f.ff,
            "-v",
            "error",
            "-xerror",
            "-i",
            str(file),
            "-map",
            "0:a",
            "-ar",
            "24000",
            "-ac",
            "2",
            "-f",
            "f32le",
            "-",
        ]
    )
    x = np.frombuffer(raw, np.float32)
    peak = float(abs(x).max())
    rms = float(np.sqrt(np.mean(x * x)))
    if rms < 0.0001 or peak >= 1:
        raise ValueError(f"音轨静音或过载 {rms}, {peak}")
    sheet(f, imgs, f.qc / "review.jpg", dims(c)[0] == 1080)
    if cuts:
        sheet(f, cuts, f.qc / "cuts.jpg", dims(c)[0] == 1080)
    report = dict(
        streams=streams,
        decoded_frames=i + 1,
        black=black,
        check_for_holds=freeze,
        peak_dbfs=round(20 * math.log10(peak), 2),
        rms_dbfs=round(20 * math.log10(rms), 2),
        sha256=checksum(file),
    )
    f.save(f.qc / "quality.json", report)
    print(report, flush=True)


def render(f, c, preview=False):
    w, h = dims(c)
    thumbs = []
    for j, s in enumerate(c["shots"]):
        if s["still"]:
            continue
        print("Preparing", s["path"], flush=True)
        stream = source_frames(f, s)
        next(stream)
        stream.close()
    master = f.out / "master.tmp.mp4"
    if not preview:
        enc = subprocess.Popen(
            [
                f.ff,
                "-y",
                "-v",
                "error",
                "-f",
                "rawvideo",
                "-video_size",
                f"{w}x{h}",
                "-pixel_format",
                "rgb24",
                "-framerate",
                "30",
                "-i",
                "-",
                "-c:v",
                "libx264",
                "-crf",
                "16",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(master),
            ],
            stdin=subprocess.PIPE,
        )
    try:
        for j, s in enumerate(c["shots"]):
            mid = int((s["last"] - s["first"]) * 0.55)
            for i, raw in enumerate(source_frames(f, s)):
                if preview and i != mid:
                    continue
                im = paint(f, c, j, s, raw, i)
                if i == mid:
                    thumbs.append((f"{j + 1:02d}    {s['first'] / 30:.2f}s", im))
                    if j == 0:
                        im.save(f.qc / "cover.jpg", quality=96)
                    if preview:
                        break
                if not preview:
                    enc.stdin.write(im.tobytes())
    finally:
        if not preview:
            enc.stdin.close()
            if enc.wait():
                raise RuntimeError("FFmpeg 编码失败")
    sheet(f, thumbs, f.qc / "preview.jpg", w == 1080)
    if preview:
        return
    audio(f, c, master)
    check(f, c, f.out / "final.tmp.mp4")
    for name in ["final", "master"]:
        (f.out / (name + ".tmp.mp4")).replace(f.out / (name + ".mp4"))
    shutil.copy2(f.qc / "cover.jpg", f.out / "cover.jpg")
    paperwork(f, c)
    f.save(f.cut / ("rendered-" + c["format"] + ".json"), c)
    print(f.out / "final.mp4")
