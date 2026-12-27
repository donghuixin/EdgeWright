"""Render a short example from the public EdgeWright documentation GIFs."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

import imageio_ffmpeg

BASE = Path(__file__).resolve().parent
TOOL = BASE / "circuit-video-studio/scripts/studio.py"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Output workspace. Uses 04_projects/edge-demo.")
    args = parser.parse_args()
    root = args.root.resolve()
    project = root / "04_projects/edge-demo"
    if project.exists():
        parser.error("edge-demo already exists. Choose another output workspace.")

    def studio(action):
        subprocess.run(
            [sys.executable, str(TOOL), action, "edge-demo", "--root", str(root)], check=True
        )

    source = BASE.parent / "docs/media"
    shots = [
        dict(
            name="03_schematic",
            title="原理图",
            note="先看信号从哪里来",
            caption="从传感器信号开始。",
        ),
        dict(name="04_mainboard_pcb", layout="card"),
        dict(
            name="07_assembly",
            title="整机装配",
            note="再看主板和外壳的位置",
            caption="最后查看整机装配顺序。",
        ),
    ]
    for shot in shots:
        if not (source / (shot["name"] + ".gif")).is_file():
            parser.error("Run this example from a complete EdgeWright checkout.")
    studio("init")
    mat = project / "01_material"
    for shot in shots:
        name = shot.pop("name")
        video = "media/" + name + ".mp4"
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-v",
                "error",
                "-n",
                "-i",
                str(source / (name + ".gif")),
                "-vf",
                "fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(mat / video),
            ],
            check=True,
        )
        shot.update(file=video, duration=3, evidence=f"EdgeWright docs/media/{name}.gif · 0–3 s")
    episode = dict(
        title="从原理图到整机",
        series="EdgeWright",
        label="设计示意",
        format="wide",
        bpm=120,
        shots=shots,
    )
    (mat / "episode.json").write_text(json.dumps(episode, ensure_ascii=False, indent=2), "utf8")
    studio("build")


if __name__ == "__main__":
    main()
