"""Produce an offline board replay, a beat sheet and optional checked H.264 master."""

from pathlib import Path
import argparse, sys, os, json, shutil, csv, math, wave, subprocess, io, hashlib

sys.dont_write_bytecode = True
S = Path(__file__).resolve().parents[1]


def root_of(path):
    return Path(path or os.getenv("CIRCUIT_STUDIO_ROOT") or Path.cwd()).resolve()


def save(p, j):
    p.write_text(json.dumps(j, ensure_ascii=False, indent=2), "utf8")


def read(p):
    return json.loads(Path(p).read_text("utf-8-sig"))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def events(b):
    n = len(b["routing"])
    via = 12 + 2 * n
    out = []
    for j in range(via + 16):
        k = (
            "intro"
            if j < 4
            else "place"
            if j < 10
            else "fan"
            if j < 12
            else "route"
            if j < via
            else "via"
            if j < via + 2
            else "stack"
            if j < via + 8
            else "finish"
        )
        out.append(dict(beat=j, kind=k, caption=""))
    return via, out


def music(c, dst):
    import numpy as np, score as sound

    cues = []

    def hit(t, s, g, **args):
        cues.append(dict(at=t, sound=s, gain=g, bus="music", args=args))

    g = c["grid"]
    end = g[-1]
    for j, t in enumerate(g[:-1]):
        if j < 4:
            continue
        if j % 4 == 0:
            f = [110, 82.41, 98, 130.81][j // 4 % 4]
            hit(
                t,
                "pad",
                -17,
                d=g[min(j + 4, len(g) - 1)] - t + 0.6,
                a=0.1,
                r=0.74,
                freqs=[f, 1.5 * f, 2 * f, 3 * f],
            )
        if j % 8 != 7:
            hit(t, "boom", -8 if j % 2 == 0 else -13, d=0.54, f0=102, f1=41)
        if j % 2 == 1:
            hit(t, "shimmer", -27, d=0.13, lo=2000, hi=6600, density=160, rise=False)
        if j % 8 != 7:
            hit((t + g[j + 1]) / 2, "tick", -18)
        if j % 2 == 0:
            hit(t, "bell", -20, f=[440, 523, 659, 784, 880, 659, 587, 494][(j // 2) % 8], d=0.88)
    for _, j in c["chapters"][1:]:
        hit(max(0, g[j] - 0.43), "whoosh", -15, d=0.72)
    hit(0.04, "boom", -9, d=1.12)
    hit(0.5, "tick", -15)
    sheet = dict(duration=end, cues=cues)
    save(dst / "score.json", sheet)
    a = sound.render(sheet)[0]
    n = min(len(a), 22050)
    a[-n:] *= np.linspace(1, 0, n)[:, None]
    with wave.open(str(dst / "mix.wav"), "wb") as w:
        w.setparams((2, 2, sound.SR, 0, "NONE", "NONE"))
        w.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())


def run():
    p = argparse.ArgumentParser()
    p.add_argument("project", type=Path)
    p.add_argument("--root")
    p.add_argument("--title", default="PCB")
    p.add_argument("--credit", required=True)
    p.add_argument("--beats")
    p.add_argument("--music")
    p.add_argument("--bpm", type=float, default=129)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--role", default="claude")
    p.add_argument("--pose", default="01_writing")
    p.add_argument("--no-role", action="store_true")
    p.add_argument("--build", action="store_true")
    p.add_argument(
        "--full", action="store_true", help="Require the full schematic and all placements"
    )
    p.add_argument("--no-preview", action="store_true")
    a = p.parse_args()
    root = root_of(a.root)
    pr = a.project.resolve()
    mat = pr / "01_material"
    out = mat / "motion"
    cut = pr / "03_edit"
    qc = pr / "05_check"
    exp = pr / "04_export"
    model = mat / "model"
    for d in [out, cut, qc, exp]:
        d.mkdir(parents=True, exist_ok=True)
    if a.full and not (mat / "full-project.json").is_file():
        raise ValueError("Run full_project.py before a complete schematic and layout build")
    b = read(mat / "board.json")
    if b["schema"] != "pcb-motion/1" or not b["routing"]:
        raise ValueError("Export board.json with motion_board.py")
    if a.fps not in (24, 25, 30, 50, 60) or not 45 <= a.bpm <= 240:
        raise ValueError("Check fps / BPM")
    v, ev = events(b)
    n = len(ev)
    style = read(mat / "motion-style.json") if (mat / "motion-style.json").is_file() else {}
    # Concise factual labels derived from this board. Optional per-chapter overrides.
    n_parts = sum(p.get("foot") != "free pad" and not p.get("free_pad") for p in b["parts"])
    captions = dict(
        intro=f"{len(b['layers'])} 层铜   /   {len(b['tracks']):,} 段走线",
        place=f"{n_parts:,} 个器件   /   {b['summary']['pads']:,} 个焊盘",
        fan=f"{b['main']}   /   {len(b['fan'])} 段扇出" if b["fan"] else b["main"],
        via=f"{len(b['vias']):,} 个过孔",
        stack=f"{len(b['layers'])} 层铜   /   层距放大",
        finish=a.title,
    )
    captions.update(style.get("captions", {}))
    for e in ev:
        if e["kind"] == "route":
            layer = b["routing"][(e["beat"] - 12) // 2][0]
            name = b["layers"][layer]
            e["caption"] = style.get("layers", {}).get(
                name, f"{name}   /   {sum(t[0] == layer for t in b['tracks']):,} 段走线"
            )
        else:
            e["caption"] = captions[e["kind"]]
        e["caption"] = style.get("beats", {}).get(str(e["beat"]), e["caption"])
    from inserts import compile_cuts

    ev, shots, chapters = compile_cuts(pr, b, ev)
    n = len(ev)
    if a.music and not a.beats:
        raise ValueError("Supply --beats with verified downbeats")
    bt = read(a.beats) if a.beats else {}
    grid = bt.get("beats", [60 * j / a.bpm for j in range(n + 1)])[: n + 1]
    if (
        len(grid) != n + 1
        or grid[0] < 0
        or any(y <= x or not math.isfinite(y) for x, y in zip(grid, grid[1:]))
    ):
        raise ValueError(f"Need {n + 1} increasing beat timestamps, including end")
    accents = set(bt.get("accents", []) + bt.get("downbeats", []))
    heavy = [k for k, t in enumerate(grid) if t in accents or k % 2 == 0]
    for j, e in enumerate(ev):
        e.update(start=grid[j], frame=round(grid[j] * a.fps), strong=j in heavy)
    with (cut / "beats.csv").open("w", encoding="utf-8-sig", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=list(ev[0]))
        w.writeheader()
        w.writerows(ev)
    poses = []
    pfps = 6
    if not a.no_role:
        lib = root / "01_sources/chibi/refined"
        mf = lib / "manifest.json"
        if mf.exists():
            sheet = next(x for x in read(mf)["sheets"] if x["character"] == a.role)
            act = next(x for x in sheet["actions"] if x["id"] == a.pose)
            pfps = act["fps"]
            for j in range(4):
                pic = lib / f"output_svg/frames/{a.role}/{a.pose}/frame_{j}.png"
                shutil.copy2(pic, out / pic.name)
                poses.append(pic.name)
    count = 0
    if (model / "camera.json").exists():
        cam = read(model / "camera.json")
        count = len(cam["frames"])
        if cam["source"] != b["sha256"] or any(
            not (model / f"{i:04}.png").is_file() for i in range(1, count + 1)
        ):
            raise ValueError("Model and board versions or frames do not match")
        if count > 1 and sha(model / "0001.png") == sha(model / f"{count:04}.png"):
            raise ValueError("Model camera did not move")
    cfg = dict(
        title=a.title,
        credit=a.credit,
        modelLabel=style.get("modelLabel"),
        modelInset=max(0, min(0.07, float(style.get("modelInset", 0)))),
        events=ev,
        shots=shots,
        chapters=chapters,
        models=count,
        grid=grid,
        heavy=heavy,
        via=v,
        count=n,
        poses=poses,
        poseFps=pfps,
        audio="../../03_edit/mix.wav",
        fps=a.fps,
    )
    if a.music:
        import av, imageio_ffmpeg

        with av.open(a.music) as ic:
            if not ic.streams.audio or (ic.duration or 0) / 1e6 < grid[-1] - 0.02:
                raise ValueError("Audio too short")
        if Path(a.music).resolve() == cut / "mix.wav":
            raise ValueError("Keep original music outside generated mix.wav")
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-y",
                "-loglevel",
                "error",
                "-i",
                a.music,
                "-vn",
                "-t",
                str(grid[-1]),
                "-af",
                f"afade=t=out:st={grid[-1] - 0.4}:d=.4",
                "-ar",
                "48000",
                "-ac",
                "2",
                str(cut / "mix.wav"),
            ],
            check=True,
        )
    else:
        music(cfg, cut)
    save(cut / "motion.json", cfg)
    for f in ("index.html", "stage.js", "studio.js"):
        shutil.copyfile(S / "assets/motion" / f, out / f)
    (out / "data.js").write_text(
        "window.MOTION="
        + json.dumps(dict(board=b, config=cfg), ensure_ascii=False, separators=(",", ":"))
        + ";",
        "utf8",
    )
    save(
        qc / "motion-source.json",
        dict(
            board=b["source"],
            sha256=b["sha256"],
            summary=b["summary"],
            components=n_parts,
            scope="full" if any(s["kind"] == "book" for s in shots) else "board replay",
            warnings=b["warnings"],
            model_frames=count,
            credit=a.credit,
            drc="not evaluated",
            simulation="2D DC example" if any(s["kind"] == "flow" for s in shots) else "none",
            timing="edited replay",
        ),
    )
    if a.no_preview and not a.build:
        return
    import frames as record, imageio_ffmpeg, av, numpy as np
    from playwright.sync_api import sync_playwright
    from PIL import Image

    chrome = next(
        (
            u
            for u in [
                os.getenv("CHROME"),
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            ]
            if u and Path(u).is_file()
        ),
        None,
    )
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=chrome, args=["--disable-accelerated-2d-canvas"])
        pg = br.new_page(viewport=dict(width=1460, height=960))
        err = []
        pg.on("pageerror", lambda e: err.append(str(e)))
        # Chromium file: masks pixels when images are imported into a canvas.
        # Intercept an isolated local origin in-process. Do not start a server.
        from urllib.parse import urlparse, unquote

        def local(route):
            req = urlparse(route.request.url)
            path = (pr / unquote(req.path).lstrip("/")).resolve()
            if req.netloc == "motion.invalid" and path.is_relative_to(pr) and path.is_file():
                route.fulfill(path=path)
            else:
                route.abort()

        pg.route("**/*", local)
        pg.goto("https://motion.invalid/01_material/motion/index.html")
        pg.wait_for_function("window.READY===true", timeout=90000)
        sheet = Image.new("RGB", (1536, 1152))
        ids = [0, 5, 9, 11, 13, min(15, v - 1), v - 1, v + 1, v + 4, v + 6, v + 9, n - 2]
        if shots:
            ranges = [i for _, i in chapters] + [n]
            mids = [(a + b - 1) // 2 for a, b in zip(ranges, ranges[1:])]
            ids = [mids[round(k * (len(mids) - 1) / 11)] for k in range(12)]
            ids[0], ids[-1] = 0, n - 2
        for k, j in enumerate(ids):
            frame = Image.open(
                io.BytesIO(record.frame(pg, grid[j] + 0.6 * (grid[j + 1] - grid[j])))
            )
            if frame.convert("L").getextrema()[1] < 32:
                raise RuntimeError("Blank frame " + str(k))
            if k == 11:
                frame.save(exp / "motion-cover.jpg", quality=94)
            sheet.paste(frame.resize((512, 288)), (k % 3 * 512, k // 3 * 288))
        sheet.save(qc / "motion-preview.jpg", quality=94)
        if err:
            raise RuntimeError(err)
        if a.build:
            target = exp / "motion.mp4"
            temp = exp / "motion.partial.mp4"
            proc = subprocess.Popen(
                [
                    imageio_ffmpeg.get_ffmpeg_exe(),
                    "-y",
                    "-loglevel",
                    "error",
                    "-f",
                    "image2pipe",
                    "-framerate",
                    str(a.fps),
                    "-c:v",
                    "mjpeg",
                    "-i",
                    "-",
                    "-i",
                    str(cut / "mix.wav"),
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
                ],
                stdin=subprocess.PIPE,
            )
            record.pipe_frames(pg, 0, grid[-1], a.fps, proc)
            if err:
                raise RuntimeError(err)
            with av.open(str(temp)) as ic:
                actual = 0
                dark = []
                duration = ic.duration / 1e6
                for frame in ic.decode(video=0):
                    if frame.reformat(width=96, height=54, format="gray").to_ndarray().mean() < 5:
                        dark.append(actual)
                    actual += 1
            with av.open(str(temp)) as ic:
                snd = np.concatenate([f.to_ndarray() for f in ic.decode(audio=0)], axis=-1)
                peak = float(np.abs(snd).max())
            if actual != round(grid[-1] * a.fps) or dark or not 0.001 < peak < 1:
                raise RuntimeError([actual, dark, peak])
            temp.replace(target)
            save(
                qc / "motion-quality.json",
                dict(
                    duration=duration,
                    frames=actual,
                    fps=a.fps,
                    black=dark,
                    audio_peak_dbfs=round(20 * math.log10(peak), 2),
                    sha256=sha(target),
                    beat_rounding_frames=max(abs(e["frame"] - e["start"] * a.fps) for e in ev),
                ),
            )
        br.close()
    print(out / "index.html")


if __name__ == "__main__":
    run()
