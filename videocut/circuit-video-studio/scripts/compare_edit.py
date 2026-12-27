"""Frame-locked three-way comparison editor. All times are seconds, out points exclusive."""

import argparse, sys, os, json, csv, math, wave, subprocess, shutil, hashlib
from pathlib import Path
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

sys.dont_write_bytecode = True
import av

FPS = 30


def save(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), "utf8")


def frame(t):
    return int(math.floor(t * FPS + 0.5))


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def validate_map(points):
    check(
        len(points) >= 2
        and points[0][0] == 0
        and points[0][1] >= 0
        and all(math.isfinite(z) for p in points for z in p)
        and all(a < c and b < d for (a, b), (c, d) in zip(points, points[1:])),
        f"时间锚点必须从0起、两轴严格递增 {points}",
    )


def interp(t, points):
    return float(np.interp(t, *zip(*points)))


def clock(t, scene, lane):
    shared = interp(t, scene["clock"])
    end = lane["map"][-1][0]
    return shared, interp(min(shared, end), lane["map"]), shared >= end - 1e-8


def finish(scene, lane):
    return math.ceil(interp(lane["map"][-1][0], [(y, x) for x, y in scene["clock"]]) * FPS - 1e-7)


def timestamp(t):
    s = int(t)
    h, m = divmod(s // 60, 60)
    return (f"{h}:" if h else "") + f"{m:02}:{s % 60:02}"


def readable(t, scene):
    return f"{t:.2f} s" if scene.get("replay") else timestamp(t)


def clamp(t):
    return min(1.0, max(0.0, t))


def ease(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


class Reader:
    """Seek once, then select the last PTS at or before each request, also for VFR."""

    def __init__(self, p):
        self.c = av.open(str(p))
        self.st = self.c.streams.video[0]
        self.origin = self.st.start_time or 0
        self.st.thread_type = "AUTO"
        self.current = self.next = None
        self.last = -1

    def at(self, t):
        check(t >= self.last - 1e-6, "源时间倒退，请新开镜头")
        tb = float(self.st.time_base)
        if self.current is None:
            if t > 1:
                self.c.seek(self.origin + int(t / tb), stream=self.st, backward=True)
            self.it = self.c.decode(self.st)
            self.next = next(self.it)
        while self.next is not None and (self.next.pts - self.origin) * tb <= t + 1e-6:
            self.current = self.next
            self.next = next(self.it, None)
        check(self.current is not None, "首帧无法解码或开始时间早于首帧")
        pts = (self.current.pts - self.origin) * tb
        if self.next is None:
            width = (self.current.duration or 0) * tb or 1 / float(self.st.average_rate or FPS)
            check(t < pts + width + 1e-5, f"源片不足，最后可用 PTS {pts}，请求 {t}")
        self.last = t
        return self.current, pts

    def close(self):
        self.c.close()


def getpath(project, p):
    a = (project / p).resolve()
    check(a.is_relative_to(project.resolve()) and a.is_file(), "素材应位于本期项目内 " + str(a))
    return a


def validate(project, cfg):
    span = 0
    files = set()

    def source(p):
        files.add(getpath(project, p))

    for j, s in enumerate(cfg["scenes"]):
        s["at"] = span
        n = frame(s["duration"])
        check(n >= 12, "镜头过短")
        span += n
        typ = s["type"]
        check(typ in ("race", "table", "focus", "cover", "clip"), "未知镜头 " + typ)
        check(s.get("evidence"), "每镜需要依据")
        check(
            s.get("join", "cut") in ["cut", "match", "fade"] and (j or s.get("join") != "fade"),
            "入场方式无效",
        )
        if typ == "race":
            validate_map(s["clock"])
            check(isinstance(s.get("replay"), bool), "需声明 replay，真实耗时还要提供计时依据")
            check(s["replay"] or s.get("clock_source"), "缺少真实耗时日志来源")
            check(len(s["lanes"]) == 3 and s["clock"][0][1] == 0, "三路从同一起点开始")
            check(s["clock"][-1][0] <= n / FPS, "时钟超出镜头")
            for a in s["lanes"]:
                validate_map(a["map"])
                source(a["file"])
                check(
                    a["map"][-1][0] <= s["clock"][-1][1] and finish(s, a) < n,
                    "时钟未覆盖最晚完成点",
                )
                if a.get("actor"):
                    for pose in ["01_writing", a.get("pose", "05_relaxed")]:
                        for i in range(4):
                            source(f"01_material/actors/{a['actor']}/{pose}/frame_{i}.png")
        if typ == "clip":
            source(s["file"])
            validate_map(s["map"])
            check(s["map"][-1][0] >= (n - 1) / FPS, "缺少镜头尾帧时间映射")
        if typ in ("table", "cover"):
            check(len(s["items"]) == 3, "需要三列")
            for a in s["items"]:
                source(a["image"])
        if typ == "table":
            check(0 < len(s["rows"]) <= 4, "表格每屏 1–4 行")
            prev = -1
            for when, key, vals in s["rows"]:
                check(len(vals) == 3 and prev < when and when + 0.6 <= n / FPS, "表格值或时间错误")
                prev = when
            last = 0
            for start, end, col in s.get("spot", []):
                check(last <= start < end <= n / FPS and col in [0, 1, 2], "列高亮时间或序号不合法")
                last = end
            if s.get("same_scale"):
                scales = []
                for a in s["items"]:
                    with Image.open(project / a["image"]) as im:
                        scales.append(a["px_mm"] / max(im.size))
                check(
                    min(scales) > 0 and max(scales) / min(scales) < 1.001,
                    "三图显示比例不一致，请先补边校准",
                )
        if typ == "focus":
            source(s["image"])
            x, y, u, v = s["roi"]
            check(0 <= x < u <= 1 and 0 <= y < v <= 1, "特写坐标越界")
            check(
                0 < len(s["facts"]) <= 4 and all(0 <= z[0] <= n / FPS - 0.5 for z in s["facts"]),
                "特写最多四行，检查落点",
            )
        if s.get("join") == "match":
            check(
                typ == "table" and j > 0 and cfg["scenes"][j - 1]["type"] == "race",
                "匹配转场必须由三路接表格",
            )
            check(
                [a["name"] for a in cfg["scenes"][j - 1]["lanes"]]
                == [a["name"] for a in s["items"]],
                "对象换位",
            )
    prev = 0
    for a, b, line in cfg.get("captions", []):
        check(prev <= frame(a) < frame(b) <= span and line.strip(), "字幕重叠、越界或为空")
        prev = frame(b)
    if cfg.get("voice"):
        source(cfg["voice"])
    if cfg.get("music"):
        source(cfg["music"])
    check(span > 0, "时间线为空")
    return span, files


def mix(project, cfg, N, events):
    import score as sound

    sec = N / FPS
    sr = sound.SR
    cues = list(cfg.get("sfx", []))
    for f, name, tone in events:
        if name == "cut":
            cues.append(dict(at=f / FPS, sound="whoosh", lead=0.21, args=dict(d=0.36), gain=-14))
        elif name == "finish":
            for delay, hz in [(0, 659), (0.082, [988, 831, 880][tone])]:
                cues.append(
                    dict(
                        at=f / FPS + delay,
                        sound="bell",
                        args=dict(f=hz, d=0.24),
                        gain=-17,
                        reverb=0.13,
                    )
                )
        elif name == "row":
            cues.append(dict(at=f / FPS, sound="tick", gain=-14))
    if not cfg.get("music"):
        for s in cfg["scenes"]:
            if s["type"] == "race":
                for k in range(1, int(s["duration"])):
                    cues.append(dict(at=s["at"] / FPS + k, sound="tick", gain=-19))
            elif s["duration"] > 1:
                cues.append(
                    dict(
                        at=s["at"] / FPS,
                        sound="pad",
                        bus="music",
                        args=dict(
                            d=s["duration"] + 0.25,
                            a=0.35,
                            r=0.65,
                            freqs=[110, 164.81, 220, 329.63]
                            if s["type"] == "focus"
                            else [73.42, 110, 146.83, 220],
                        ),
                        gain=-13,
                    )
                )
        cues.append(dict(at=0.03, sound="boom", gain=-9))

    def load_audio(key):
        if not cfg.get(key):
            return None
        with wave.open(str(project / cfg[key]), "rb") as w:
            check(
                w.getsampwidth() == 2 and w.getframerate() == sr and w.getnchannels() in (1, 2),
                "需要48k PCM16 WAV",
            )
            return (
                np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(
                    -1, w.getnchannels()
                )
                / 32768
            )

    voice = load_audio("voice")
    music = load_audio("music")
    samples = N * (sr // FPS)
    if voice is not None:
        check(len(voice) <= samples and np.max(abs(voice)) > 0.001, "旁白超过成片或近乎静音")
        check(
            np.max(abs(voice[max(0, samples - 19200) :]), initial=0) < 0.01,
            "请为末字留出 0.4 秒淡出余量",
        )
    sheet = dict(duration=sec + 1 / sr, cues=cues, bed_gain=-9 if voice is not None else -5)
    save(project / "03_edit" / "cues.json", sheet)
    _, vo, bed = sound.render(sheet, None if voice is None else voice.mean(1))
    vo = vo[:samples]
    bed = bed[:samples]
    if music is not None:
        check(len(music) >= samples, "请先铺满配乐")
        depth = sound.lp(abs(vo[:, 0]), 6).clip(0, 0.18) / 0.18
        gain = np.ones(samples) * 0.28
        for s in cfg["scenes"]:
            if s["type"] == "race":
                gain[s["at"] * 1600 : (s["at"] + frame(s["duration"])) * 1600] = 0.06
        gain = sound.lp(gain, 5) * (1 - 0.65 * depth)
        gain[-19200:] *= np.linspace(1, 0, 19200)
        bed += music[:samples] * gain[:, None]
    master = vo + bed
    gain = min(1.0, 0.87 / max(1e-5, float(abs(master).max())))
    for key, x in [("mix", master), ("bed", bed), ("speech", vo)]:
        with wave.open(str(project / "03_edit" / (key + ".wav")), "wb") as w:
            w.setparams((2, 2, sr, 0, "NONE", "NONE"))
            w.writeframes((x * gain * 32767).clip(-32767, 32767).astype("<i2").tobytes())


W, H = 1920, 1080
white = "#f2f6ff"
muted = "#9eb1c5"
mint = "#66e7cc"
panel = "#101e30"
ink = "#07111e"


@lru_cache(140)
def font(size, bold=True):
    return ImageFont.truetype(
        os.getenv("COMPARE_BOLD" if bold else "COMPARE_REG", "msyhbd.ttc" if bold else "msyh.ttc"),
        size,
    )


def label(draw, point, txt, size, c=white, anchor="lm", width=1800, bold=True):
    txt = str(txt)
    while size > 19 and font(size, bold).getlength(txt) > width:
        size -= 1
    check(font(size, bold).getlength(txt) <= width, "文字太长 " + txt)
    draw.text(point, txt, font=font(size, bold), fill=c, anchor=anchor)


@lru_cache(32)
def pic(p):
    with Image.open(p) as im:
        return im.convert("RGBA" if "A" in im.getbands() else "RGB")


@lru_cache(64)
def scaled(p, w, h):
    return ImageOps.contain(pic(p), (w, h), Image.Resampling.LANCZOS)


def center(canvas, im, x, y):
    canvas.paste(
        im, (round(x - im.width / 2), round(y - im.height / 2)), im if im.mode == "RGBA" else None
    )


def backdrop():
    y, x = np.mgrid[:H, :W]
    v = np.exp(-((x - 1230) ** 2 + (y - 360) ** 2) / 480000)
    bg = Image.fromarray(np.stack([5 + v * 6, 10 + v * 14, 19 + v * 21], 2).astype("uint8"))
    d = ImageDraw.Draw(bg)
    for x in range(32, W, 48):
        for y in range(20, H, 48):
            d.point((x, y), "#375068")
    return bg


def rect(d, xy, c=panel, r=22, outline="#26384d"):
    d.rounded_rectangle(xy, r, c, outline, width=2)


def crop(im, box):
    x, y, u, v = box
    check(0 <= x < u <= 1 and 0 <= y < v <= 1, "裁切越界")
    return im.crop(
        (round(x * im.width), round(y * im.height), round(u * im.width), round(v * im.height))
    )


GRID = [(490, 303), (1430, 303), (490, 754)]


def paint(project, s, k, canvas, readers, log, cache):
    t = k / FPS
    d = ImageDraw.Draw(canvas)

    def text(x, y, *args, **kw):
        label(d, (x, y), *args, **kw)

    typ = s["type"]
    if typ == "clip":
        req = interp(t, s["map"])
        fr, pts = readers[0].at(req)
        im = crop(fr.to_image(), s.get("crop", [0, 0, 1, 1]))
        center(canvas, ImageOps.contain(im, (W, H)), 960, 540)
        log.writerow([s["at"] + k, "clip", 0, t, req, pts, 0])
        return
    text(68, 46, s["title"], 37, width=1180)
    text(1852, 46, s.get("note", ""), 26, muted, "rm", 610, False)
    if typ == "cover":
        for j, a in enumerate(s["items"][::-1]):
            phase = ease((t + 0.24 - 0.09 * j) / 0.65)
            im = pic(project / a["image"]).resize((818, 422), Image.Resampling.LANCZOS)
            if s.get("round_board"):
                mask = Image.new("L", im.size)
                ImageDraw.Draw(mask).ellipse((50, 25, 768, 397), fill=255)
                im.putalpha(mask)
            center(
                canvas,
                im,
                1400 + int((1 - phase) * 230),
                int(721 - j * 210 + 36 * (1 - phase) + 9 * math.sin(t * 2 + j)),
            )
            text(1836, 727 - j * 210, a["name"], 25, a["color"], "rm", 188)
        text(93, 280, s.get("tag", ""), 36, mint)
        for j, line in enumerate(s["lines"]):
            text(
                86,
                423 + 142 * j + int(24 * (1 - ease(t / 0.4))),
                line,
                116,
                [white, "#ff965e"][j % 2],
                width=875,
            )
        d.line((97, 713, 845, 713), "#37516d", 3)
        text(96, 793, s["detail"], 38, muted, width=875)
    if typ == "race":
        shared = interp(t, s["clock"])
        m = s["clock"]
        speed = next(((v - y) / (u - x) for (x, y), (u, v) in zip(m, m[1:]) if x <= t < u), 0)
        rect(d, (975, 539, 1885, 967))
        text(1010, 587, s["status"], 29, width=480)
        text(1843, 587, f"{speed:g}×" if speed else "回放结束", 30, mint, "rm", 300)
        for j, (a, (x, y)) in enumerate(zip(s["lanes"], GRID)):
            _, req, done = clock(t, s, a)
            if j not in cache or not cache[j][2]:
                fr, pts = readers[j].at(req)
                im = crop(fr.to_image(), a.get("crop", [0, 0, 1, 1]))
                cache[j] = (ImageOps.contain(im, (884, 414), Image.Resampling.BILINEAR), pts, done)
            im, pts, _ = cache[j]
            log.writerow([s["at"] + k, "race", j, shared, req, pts, int(done)])
            rect(d, (x - 455, y - 215, x + 455, y + 215), "#09121f")
            center(canvas, im, x, y)
            color = a["color"]
            end = a["map"][-1][0]
            fraction = min(1, shared / end)
            d.rounded_rectangle(
                (x - 429, y + 201, x - 428 + round(857 * fraction), y + 206), 3, color
            )
            rect(d, (x - 436, y - 192, x - 237, y - 133), ink, 13)
            text(x - 336, y - 164, a["name"], 29, color, "mm", 187)
            rect(d, (x + 231, y - 192, x + 435, y - 133), ink, 13)
            text(x + 331, y - 164, readable(min(shared, end), s), 30, white, "mm", 191)
            if done:
                alpha = ease((k - finish(s, a) + 1) / 6)
                box = (x - 448, y - 126, x + 448, y + 126)
                canvas.paste(
                    Image.blend(canvas.crop(box), Image.new("RGB", (896, 252), ink), 0.72 * alpha),
                    box,
                )
                text(x, y - 54, s.get("done", "完成"), 34, color, "mm", 720)
                text(x, y + 28, readable(end, s), 70 + round(10 * (1 - alpha)), white, "mm")
            cx = 1135 + 295 * j
            if a.get("actor"):
                pose = a.get("pose", "05_relaxed") if done else "01_writing"
                p = project / f"01_material/actors/{a['actor']}/{pose}/frame_{(k // 5) % 4}.png"
                center(canvas, scaled(p, 218, 218), cx, 744 + int(5 * math.sin(4 * t + j)))
            else:
                d.ellipse((cx - 77, 669, cx + 77, 823), outline="#25374b", width=9)
                d.arc((cx - 77, 669, cx + 77, 823), -90, -90 + 360 * fraction, color, 9)
                text(cx, 748, f"{fraction:.0%}", 31, color, "mm")
            text(cx, 875, a["name"], 29, color, "mm", 264)
            text(
                cx,
                922,
                s.get("done", "完成") if done else s.get("busy", "进行中"),
                25,
                white if done else muted,
                "mm",
                264,
            )
    if typ == "table":
        q = ease(t / 0.57) if s.get("join") == "match" else 1
        spot = next((p for p in s.get("spot", []) if p[0] <= t < p[1]), None)
        for j, a in enumerate(s["items"]):
            x = 545 + j * 486
            y = 310
            px, py = GRID[j]
            # Move bottom-left along the lower edge before lifting into column three.
            lift = ease((q - 0.60) / 0.40) if j == 2 else q
            slide = ease(q / 0.78)
            crossing = math.sin(q * math.pi)
            sz = round(414 + 14 * q - 168 * crossing)
            im = scaled(project / a["image"], sz, sz)
            if spot and spot[2] != j:
                im = Image.blend(
                    im,
                    Image.new(im.mode, im.size, ink),
                    0.63 * ease(min(t - spot[0], spot[1] - t) / 0.24),
                )
            if spot and spot[2] == j and q == 1:
                rect(d, (x - 225, 86, x + 225, 534), ink, 22, a["color"])
            center(canvas, im, px + (x - px) * slide, py + (y - py) * lift)
            if q == 1:
                text(x, 555, a["name"], 33, a["color"], "mm", 446)
        for j, (when, key, values) in enumerate(s["rows"]):
            if k < frame(when):
                continue
            y = 640 + 88 * j + round((1 - ease((t - when) / 0.24)) * 17)
            rect(d, (64, y - 38, 1856, y + 38), panel if j % 2 == 0 else "#0b1728", 12)
            text(88, y, key, 29, muted, width=270)
            for i, value in enumerate(values):
                text(545 + 486 * i, y, value, 34, s["items"][i]["color"], "mm", 420)
    if typ == "focus":
        im = pic(project / s["image"])
        x, y, u, v = s["roi"]
        q = ease((t - 0.32) / 1.15)
        z = 1 - q * (1 - min(1, max(u - x, v - y) * 1.54))
        a = max(0, min(1 - z, ((x + u) / 2 - z / 2)))
        b = max(0, min(1 - z, ((y + v) / 2 - z / 2)))
        center(
            canvas,
            ImageOps.contain(crop(im, [a, b, a + z, b + z]), (880, 880), Image.Resampling.LANCZOS),
            525,
            527,
        )
        text(1025, 232, s["kicker"], 33, mint, width=750)
        text(1018, 367, s["headline"], 83, width=824)
        for j, z in enumerate(s["facts"]):
            if k < frame(z[0]):
                continue
            y = 531 + 122 * j + round((1 - ease((t - z[0]) / 0.24)) * 12)
            d.line((1025, y - 54, 1820, y - 54), "#294154", 2)
            text(1025, y, z[1], 31, muted, width=385)
            text(1820, y, z[2], 40, mint, "rm", 400)


def marker(s):
    ms = round(s * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def verify(path, N, events, out):
    targets = sorted(
        set(
            [0, N - 1]
            + [max(0, min(N - 1, f + delta)) for f, _, _ in events for delta in (-1, 0, 10)]
        )
    )
    count = 0
    views = {}
    dark = []
    peaks = []
    with av.open(str(path)) as a:
        for i, f in enumerate(a.decode(video=0)):
            check(abs(f.time - i / FPS) < 0.0001, "视频时间戳不连续")
            count += 1
            if f.reformat(width=144, height=81, format="gray").to_ndarray().mean() < 4:
                dark.append(i)
            if i in targets:
                views[i] = f.reformat(width=480, height=270).to_image()
    check(count == N and not dark, f"丢帧或黑帧 {count}/{N} {dark[:10]}")
    with av.open(str(path)) as a:
        st = a.streams.audio[0]
        length = float(st.duration * st.time_base)
        for f in a.decode(audio=0):
            peaks.append(float(abs(f.to_ndarray()).max()))
    check(abs(length - N / FPS) < 1 / FPS and 0.001 < max(peaks) < 1, "声轨长度、静音或峰值异常")
    for j in range(0, len(targets), 18):
        group = targets[j : j + 18]
        sheet = Image.new("RGB", (1440, 300 * math.ceil(len(group) / 3)), ink)
        for ix, i in enumerate(group):
            x, y = ix % 3 * 480, ix // 3 * 300
            sheet.paste(views[i], (x, y))
            label(ImageDraw.Draw(sheet), (x + 8, y + 284), f"F{i}    {i / FPS:.3f} s", 19, mint)
        sheet.save(out / f"cuts_{j // 18:02}.jpg", quality=93)
    return dict(
        frames=count,
        video_s=N / FPS,
        audio_s=length,
        aac_peak=max(peaks),
        dark=dark,
        review_frames=targets,
    )


def build(project, plan="compare.json"):
    cfg = json.loads(getpath(project, "03_edit/" + plan).read_text("utf-8-sig"))
    N, files = validate(project, cfg)
    edit = project / "03_edit"
    out = project / "04_export"
    qc = project / "05_check"
    for p in [edit, out, qc]:
        p.mkdir(exist_ok=True)
    events = []
    for s in cfg["scenes"]:
        if s["at"]:
            events.append((s["at"], "cut", 0))
        if s["type"] == "race":
            for j, a in enumerate(s["lanes"]):
                events.append((s["at"] + finish(s, a), "finish", j))
        for when, *_ in s.get("rows", s.get("facts", [])):
            events.append((s["at"] + frame(when), "row", 0))
    events.sort()
    save(edit / "events.json", events)
    mix(project, cfg, N, events)
    subs = [(frame(a), frame(b), line) for a, b, line in cfg.get("captions", [])]
    (out / "captions.srt").write_text(
        "".join(
            f"{i + 1}\n{marker(a / FPS)} --> {marker(b / FPS)}\n{line}\n\n"
            for i, (a, b, line) in enumerate(subs)
        ),
        "utf-8-sig",
    )
    (out / "evidence.md").write_text(
        "\n\n".join(
            f"**{s['at'] / FPS:.2f} s　{s['title']}**　{s['evidence']}" for s in cfg["scenes"]
        ),
        "utf8",
    )
    temp = out / "compare.pending.mp4"
    ff = shutil.which("ffmpeg")
    if not ff:
        import imageio_ffmpeg

        ff = imageio_ffmpeg.get_ffmpeg_exe()
    previous = None
    bg = backdrop()
    cmd = [
        ff,
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "1920x1080",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-i",
        str(edit / "mix.wav"),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "15",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(temp),
    ]
    with (
        (edit / "conform.csv").open("w", encoding="utf-8-sig", newline="") as f,
        subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc,
    ):
        log = csv.writer(f)
        log.writerow(["frame", "type", "lane", "shared_s", "request_s", "pts_s", "done"])
        for s in cfg["scenes"]:
            readers = []
            cache = {}
            try:
                for a in s.get("lanes", [s] if s["type"] == "clip" else []):
                    readers.append(Reader(project / a["file"]))
                for k in range(frame(s["duration"])):
                    i = s["at"] + k
                    canvas = bg.copy()
                    paint(project, s, k, canvas, readers, log, cache)
                    if i == min(30, N - 1):
                        canvas.save(out / "cover.jpg", quality=97)
                    d = ImageDraw.Draw(canvas)
                    for a, b, line in subs:
                        if a <= i < b:
                            rect(d, (50, 984, 1870, 1063), "#030813", 19, "#172638")
                            label(d, (960, 1022), line, 38, white, "mm", 1740)
                            break
                    if previous is not None and s.get("join") == "fade" and k < 9:
                        canvas = Image.blend(previous, canvas, ease((k + 1) / 9))
                    proc.stdin.write(canvas.tobytes())
                previous = canvas
            finally:
                for rd in readers:
                    rd.close()
        proc.stdin.close()
        check(proc.wait() == 0, "FFmpeg 导出失败")
    report = verify(temp, N, events, qc)

    def digest(p):
        with p.open("rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()

    report.update(
        voice=bool(cfg.get("voice")),
        sha256=digest(temp),
        materials={str(f.relative_to(project.resolve())): digest(f) for f in sorted(files)},
    )
    save(qc / "quality.json", report)
    temp.replace(out / "compare.mp4")
    print(out / "compare.mp4", N, "frames", report["aac_peak"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("--plan", default="compare.json")
    a = parser.parse_args()
    build(a.project.resolve(), a.plan)
