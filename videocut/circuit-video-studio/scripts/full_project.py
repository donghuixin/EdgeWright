"""Match native schematic units with board placements and compile every PDF page."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import re


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def placement(board):
    parts = board["parts"]
    order = sum(board["place"], [])
    if not parts or sorted(order) != list(range(len(parts))):
        raise ValueError("Each board object must be placed exactly once")
    top, back, free = [], [], []
    refs = {}
    for i in order:
        item = parts[i]
        side = item["side"]
        if side not in ("F.Cu", "B.Cu"):
            raise ValueError(f"Unknown mounting side: {side}")
        if item.get("foot") == "free pad" or item.get("free_pad") is True:
            free.append(i)
            continue
        ref = item["ref"]
        if not ref or ref in refs:
            raise ValueError(f"Blank or duplicate board reference: {ref!r}")
        if not all(math.isfinite(item[k]) for k in ("x", "y", "rot")):
            raise ValueError(f"Invalid placement: {ref}")
        x, y, X, Y = board["bounds"]
        if not (x <= item["x"] <= X and y <= item["y"] <= Y):
            raise ValueError(f"Check off-board component origin: {ref}")
        refs[ref] = i
        (top if side == "F.Cu" else back).append(i)
    if not refs:
        raise ValueError("No component placements")
    return dict(top=top, back=back, free=free, refs=refs)


def native(page):
    objects, attrs, lines = {}, defaultdict(dict), []
    active = False
    count = 0
    for row in page.read_text("utf-8-sig").splitlines():
        if "||" not in row:
            continue
        k, v = map(json.loads, row.rstrip("|").split("||", 1))
        t = k["type"]
        if t == "DOCHEAD":
            active = v.get("docType") == "SCH_PAGE"
            count += int(active)
        if not active:
            continue
        if t == "COMPONENT":
            objects[k["id"]] = v
        if t == "ATTR":
            attrs[v["parentId"]][v["key"]] = v.get("value")
        if t == "LINE":
            lines.append([v["startX"], v["startY"], v["endX"], v["endY"]])
    if count != 1:
        raise ValueError("Expected one SCH_PAGE per esch2")
    units = [
        [attrs[k]["Designator"], str(v.get("partId", "")), v["x"], v["y"]]
        for k, v in objects.items()
        if attrs[k].get("Designator")
    ]
    return units, lines


def compile_book(project, pdf, folder, transform):
    import pymupdf
    import numpy as np
    from PIL import Image

    mat = project / "01_material"
    board_file = mat / "board.json"
    board = json.loads(board_file.read_text("utf-8-sig"))
    layout = placement(board)
    pages = sorted(
        folder.rglob("*.esch2"),
        key=lambda p: [
            (0, int(x)) if x.isdigit() else (1, x.lower()) for x in re.split(r"(\d+)", p.stem)
        ],
    )
    doc = pymupdf.open(pdf)
    if not pages or len(pages) != len(doc):
        raise ValueError("PDF and native sheet counts must match")
    out = mat / "sheets"
    out.mkdir(exist_ok=True)
    rows = []
    links = defaultdict(list)
    extra = defaultdict(list)
    dx, dy, scale = transform
    if not all(math.isfinite(x) for x in transform) or scale <= 0:
        raise ValueError("Check PDF registration in points")

    for page_no, (src, pg) in enumerate(zip(pages, doc), 1):
        units, lines = native(src)
        w, h = pg.rect.width, pg.rect.height

        def pt(x, y, w=w, h=h, page_no=page_no):
            u, v = dx + scale * x, dy - scale * y
            if not (0 <= u <= w and 0 <= v <= h):
                raise ValueError(f"Off-page geometry on page {page_no}, check transform")
            return [round(u, 3), round(v, 3)]

        wanted = Counter()
        points = []
        for ref, unit, x, y in units:
            if ref not in layout["refs"]:
                extra[ref].append(page_no)
                continue
            links[ref].append([page_no, unit])
            points.append([ref, *pt(x, y)])
            wanted[ref] += 1
        # Full text spans retain separation when PDF word extraction joins a package code to a ref.
        labels = Counter(
            span["text"].strip()
            for block in pg.get_text("dict", flags=0)["blocks"]
            for line in block.get("lines", [])
            for span in line["spans"]
        )
        for ref, n in wanted.items():
            matches = sum(
                c for t, c in labels.items() if re.fullmatch(re.escape(ref) + r"[A-Za-z]?", t)
            )
            if matches < n:
                raise ValueError(
                    f"Check PDF order or missing designator {ref}: page {page_no}, {matches}/{n}"
                )
        wires = [pt(a, b) + pt(c, d) for a, b, c, d in lines]
        wires.sort(key=lambda v: (int(min(v[1], v[3]) // 115), min(v[0], v[2]), v[1]))
        pix = pg.get_pixmap(matrix=pymupdf.Matrix(2400 / w, 2400 / w), alpha=False)
        rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
        # Dark print palette. Preserve all pixels, including embedded raster bus graphics.
        ink = (255 - rgb).astype(np.float32) / 255
        gray = ink.min(axis=2, keepdims=True)
        color = (ink - gray) @ np.array(
            [[0.16, 0.77, 0.98], [0.93, 0.38, 0.19], [0.38, 0.58, 0.16]], np.float32
        )
        pixels = np.clip([10, 22, 37] + gray * [197, 208, 194] + color * 182, 0, 255).astype(
            "uint8"
        )
        image = out / f"{page_no:03}.png"
        Image.fromarray(pixels).save(image)
        rows.append(
            dict(
                title=src.stem,
                width=w,
                height=h,
                source=digest(src),
                image=digest(image),
                units=points,
                wires=wires,
            )
        )
    missing = set(layout["refs"]) - links.keys()
    if missing:
        raise ValueError(f"No native schematic unit for: {sorted(missing)}")
    result = dict(
        schema="full-project/1",
        board=digest(board_file),
        pdf=digest(pdf),
        transform=transform,
        pages=rows,
        layout=layout,
        links=links,
        schematic_only=extra,
    )
    qc = project / "05_check"
    qc.mkdir(exist_ok=True)
    with (qc / "placements.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["reference", "mount", "x_mm", "y_mm", "rotation_deg", "page:unit"])
        for ref, i in sorted(layout["refs"].items()):
            p = board["parts"][i]
            writer.writerow(
                [
                    ref,
                    p["side"],
                    p["x"],
                    p["y"],
                    p["rot"],
                    " ".join(f"{a}:{b}" for a, b in links[ref]),
                ]
            )
    (mat / "full-project.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), "utf8")
    print(
        len(pages),
        "pages,",
        sum(len(p["wires"]) for p in rows),
        "lines,",
        sum(map(len, links.values())),
        "units,",
        len(links),
        "refs,",
        len(layout["top"]),
        "front,",
        len(layout["back"]),
        "back,",
        len(layout["free"]),
        "free pads",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--transform", type=float, nargs=3, metavar=("X0", "Y0", "SCALE"), required=True
    )
    compile_book(**vars(parser.parse_args()))
