"""File-only production environment. No imports from the media directory."""

import json
import os
from pathlib import Path
import re
import subprocess

import av
import imageio_ffmpeg


class Project:
    av = av
    jobs = {}
    ff = os.environ.get("FFMPEG") or imageio_ffmpeg.get_ffmpeg_exe()

    def __init__(self, root, name):
        self.root = Path(root)
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
            raise ValueError("Use an ASCII episode ID")
        self.pr = self.root / "04_projects" / name
        self.mat = self.pr / "01_material"
        self.rec = self.mat / "docs/record"
        self.rush = self.pr / "02_capture"
        self.cut = self.pr / "03_edit"
        self.out = self.pr / "04_export"
        self.qc = self.pr / "05_check"

    def prepare(self):
        for directory in (self.mat, self.rush, self.cut, self.out, self.qc):
            directory.mkdir(exist_ok=True, parents=True)

    @staticmethod
    def read(path):
        return json.loads(path.read_text("utf-8-sig"))

    @staticmethod
    def save(path, data):
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), "utf8")

    @staticmethod
    def run(*args, **kwargs):
        subprocess.run(list(map(str, args)), check=True, **kwargs)

    @staticmethod
    def info(path):
        with av.open(str(path)) as media:
            return [
                dict(
                    type=s.type,
                    codec=s.codec_context.name,
                    frames=s.frames,
                    seconds=round(float(s.duration * s.time_base), 5),
                    size=[s.width, s.height] if s.type == "video" else s.rate,
                )
                for s in media.streams
            ]
