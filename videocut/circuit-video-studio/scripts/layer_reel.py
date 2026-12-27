"""Build three matched-scale rushes from pcb-motion/1. Duration represents drawn length only."""

import math, json, argparse
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
from compare_edit import av, save, FPS


def build(project, layers, focus, net, rate):
    mat = project / "01_material"
    b = json.loads((mat / "board.json").read_text("utf-8-sig"))
    if b["schema"] != "pcb-motion/1" or rate <= 0 or len(set(layers)) != 3 or focus not in layers:
        raise ValueError("需要 pcb-motion/1、三层、其中一个特写层和正的每秒绘制长度")
    out = project / "02_capture"
    out.mkdir(exist_ok=True)
    x0, y0, x1, y1 = b["bounds"]
    scale = 930 / max(x1 - x0, y1 - y0)

    def xy(x, y):
        return round(540 + (x - (x0 + x1) / 2) * scale), round(540 + (y - (y0 + y1) / 2) * scale)

    base = Image.new("RGB", (1080, 1080), "#09121f")
    d = ImageDraw.Draw(base)
    for k in range(0, 1080, 45):
        d.line((0, k, 1080, k), "#0e1d2e")
        d.line((k, 0, k, 1080), "#0e1d2e")
    for e in b["edges"]:
        if len(e) > 1:
            d.line([xy(*p) for p in e], "#8ca6bd", 4)
    for x, y, w, h, *_ in b["vias"]:
        u, v = xy(x, y)
        r = max(2, w * scale / 2)
        d.ellipse((u - r, v - r, u + r, v + r), outline="#476078", width=2)
    result = []
    for layer, color in zip(layers, ["#ff8262", "#66e7cc", "#79aeff"]):
        tracks = [t for t in b["tracks"] if t[0] == b["layers"].index(layer)]
        lines = [
            (a, z, max(1, round(t[2] * scale)), t[1], math.dist(a, z))
            for t in tracks
            for a, z in zip(t[3], t[3][1:])
            if a != z
        ]
        if not lines:
            raise ValueError(f"{layer} 没有可画的线段")
        length = sum(s[-1] for s in lines)

        def stroke(draw, a, z, w, c):
            p, q = xy(*a), xy(*z)
            draw.line((p, q), fill=c, width=w)
            r = w // 2
            for u, v in [p, q]:
                draw.ellipse((u - r, v - r, u + r, v + r), c)

        path = out / (str(len(result)) + ".mp4")
        with av.open(str(path), "w") as mux:
            st = mux.add_stream("libx264", rate=FPS)
            st.width = st.height = 1080
            st.pix_fmt = "yuv420p"
            st.options = {"crf": "14", "preset": "veryfast"}
            count = math.ceil(length / rate * FPS)
            for j in range(count + 1):
                im = base.copy()
                draw = ImageDraw.Draw(im)
                left = j * rate / FPS
                for a, z, w, n, h in lines:
                    if left <= 0:
                        break
                    q = min(1, left / h)
                    dest = [p + (v - p) * q for p, v in zip(a, z)]
                    stroke(draw, a, dest, w, color)
                    left -= h
                    if q < 1:
                        u, v = xy(*dest)
                        for r, c in [(20, color), (12, "white")]:
                            draw.ellipse((u - r, v - r, u + r, v + r), outline=c, width=5)
                        break
                for packet in st.encode(av.VideoFrame.from_image(im)):
                    mux.mux(packet)
            for packet in st.encode():
                mux.mux(packet)
        im.save(out / (layer + ".png"))
        stats = dict(
            layer=layer,
            color=color,
            file="02_capture/" + path.name,
            segments=len(tracks),
            length=length,
            net_count=len(set(t[1] for t in tracks if t[1])),
            end=count / FPS,
            scale=scale,
        )
        if layer == focus:
            selected = [s for s in lines if s[3] == net]
            if not selected:
                raise ValueError("特写网络不存在")
            coords = [xy(*p) for line in selected for p in line[:2]]
            original = Image.blend(base, im, 0.23)
            glow = Image.new("RGB", base.size)
            g = ImageDraw.Draw(glow)
            for a, z, w, n, h in selected:
                stroke(g, a, z, w + 11, color)
            import PIL.ImageChops

            original = PIL.ImageChops.add(
                original, glow.filter(ImageFilter.GaussianBlur(19)), scale=1
            )
            for a, z, w, n, h in selected:
                stroke(ImageDraw.Draw(original), a, z, w + 2, "#baffed")
            original.save(out / "proof.png")
            xs, ys = zip(*coords)
            stats.update(
                net=net,
                network_mm=sum(s[-1] for s in selected),
                network_records=sum(t[1] == net for t in tracks),
                roi=[min(xs) / 1080, min(ys) / 1080, max(xs) / 1080, max(ys) / 1080],
            )
        result.append(stats)
    save(out / "metrics.json", dict(mm_per_s=rate, source=b["sha256"], layers=result))
    print(result)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("project", type=Path)
    p.add_argument("--layers", nargs=3, required=True)
    p.add_argument("--focus", required=True)
    p.add_argument("--net", required=True)
    p.add_argument("--rate", type=float, default=8)
    a = p.parse_args()
    build(a.project, a.layers, a.focus, a.net, a.rate)
