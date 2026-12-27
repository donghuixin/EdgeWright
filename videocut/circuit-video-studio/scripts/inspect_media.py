"""Inventory local sources before writing a shot list. No OCR or inference."""

import av
from PIL import Image, ImageDraw, ImageOps
from capture import checksum
from film import txt, MINT, INK


def index(f):
    files = []
    for folder in [f.mat / "media", f.rush]:
        if folder.exists():
            files.extend(
                sorted(
                    p
                    for p in folder.rglob("*")
                    if p.is_file()
                    and "previous" not in p.relative_to(folder).parts
                    and "stills" not in p.relative_to(folder).parts
                    and ".partial." not in p.name
                )
            )
    result = []
    dest = f.qc / "inventory"
    dest.mkdir(exist_ok=True)
    for i, p in enumerate(files, 1):
        path = p.relative_to(f.pr).as_posix()
        row = dict(file=path, bytes=p.stat().st_size, sha256=checksum(p))
        result.append(row)
        if p.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp"]:
            with Image.open(p) as img:
                im = ImageOps.exif_transpose(img).convert("RGB")
                row["size"] = list(im.size)
                samples = [(0, im)]
        elif p.suffix.lower() in [
            ".mp4",
            ".mov",
            ".mkv",
            ".webm",
            ".avi",
            ".m4v",
            ".mp3",
            ".wav",
            ".aac",
            ".m4a",
            ".flac",
        ]:
            with av.open(str(p)) as c:
                row["tracks"] = [s.type for s in c.streams]
                row["seconds"] = round(c.duration / 1e6, 4) if c.duration else None
                if not c.streams.video:
                    continue
                v = c.streams.video[0]
                row.update(size=[v.width, v.height], fps=float(v.average_rate or 0))
                step = max(0.02, (row["seconds"] or 12) / 12)
                start = float((v.start_time or 0) * v.time_base)
                samples = []
                v.thread_type = "AUTO"
                for k in range(12):
                    at = (k + 0.5) * step + start
                    try:
                        c.seek(round(at * 1e6), backward=True)
                    except av.error.FFmpegError:
                        pass
                    for frame in c.decode(video=0):
                        if frame.time is None or frame.time >= at - 0.0001:
                            samples.append(
                                (round((frame.time or start) - start, 3), frame.to_image())
                            )
                            break
        else:
            continue
        if not samples:
            continue
        cols = min(3, len(samples))
        page = Image.new("RGB", (cols * 480, ((len(samples) + cols - 1) // cols) * 300), INK)
        d = ImageDraw.Draw(page)
        for j, (t, img) in enumerate(samples):
            x = j % cols * 480
            y = j // cols * 300
            page.paste(ImageOps.pad(img, (478, 269), color=INK), (x, y))
            txt(d, x + 10, y + 282, f"{i:03d}   /   {t:.3f} s", 18, MINT, "m")
        row.update(sheet=f"{i:03d}.jpg", sample_s=[s[0] for s in samples])
        page.save(dest / row["sheet"], quality=92)
        print(i, path, row["sheet"])
    f.save(dest / "index.json", result)
    print(dest)
