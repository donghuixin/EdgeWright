"""One named editor window or an existing still. No desktop or microphone fallback."""

import argparse
import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
import threading
import time
from PIL import Image, ImageStat


def validate(image):
    if image.width < 320 or image.height < 180:
        raise ValueError("Window too small")
    if ImageStat.Stat(image.convert("L").resize((160, 90))).stddev[0] < 4:
        raise ValueError("Blank or loading frame")


def find_window(title):
    if os.name != "nt":
        raise RuntimeError("Live capture requires Windows. Use --image for an existing still.")
    u = ctypes.windll.user32
    u.SetProcessDPIAware()
    matches = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def collect(hwnd, _):
        s = ctypes.create_unicode_buffer(2048)
        u.GetWindowTextW(hwnd, s, len(s))
        if u.IsWindowVisible(hwnd) and s.value == title:
            matches.append(hwnd)
        return True

    u.EnumWindows(collect, 0)
    if len(matches) != 1 or u.IsIconic(matches[0]):
        raise ValueError("Need exactly one visible, non-minimized window with the exact title")
    return matches[0]


def live(title, path, seconds, fps):
    from windows_capture import WindowsCapture
    import numpy as np

    hwnd = find_window(title)
    cap = WindowsCapture(window_hwnd=hwnd, cursor_capture=False)
    ready = threading.Event()
    closed = threading.Event()
    latest = []

    @cap.event
    def on_frame_arrived(frame, capture_control):
        if not closed.is_set():
            latest[:] = [frame.frame_buffer[:, :, :3].copy()]
            ready.set()

    @cap.event
    def on_closed():
        closed.set()
        ready.set()

    ctl = cap.start_free_threaded()
    writer = None
    try:
        if not ready.wait(8) or closed.is_set() or not latest:
            raise RuntimeError("Target did not deliver a frame")
        if seconds:
            import cv2
        total = max(1, round(seconds * fps))
        start = time.monotonic()
        change = 0
        last = None
        for i in range(total):
            time.sleep(max(0, start + i / fps - time.monotonic()))
            if closed.is_set() or find_window(title) != hwnd:
                raise RuntimeError("Window changed or closed")
            frame = latest[0]
            h, w = frame.shape[:2]
            if i == 0:
                dims = (w, h)
                first = Image.fromarray(frame[:, :, ::-1])
                validate(first)
                if not seconds:
                    first.save(path)
                    return dict(width=w, height=h)
                if w % 2 or h % 2:
                    raise ValueError("Use even window dimensions for MP4")
                writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, dims)
                if not writer.isOpened():
                    raise RuntimeError("OpenCV MP4 encoder unavailable")
            if (w, h) != dims:
                raise ValueError("Window resized during recording")
            probe = frame[::16, ::16].astype("float32")
            if last is not None and np.mean(np.abs(last - probe)) > 0.3:
                change += 1
            last = probe
            writer.write(frame)
        if not change:
            raise ValueError("No visible change. Use a screenshot or repeat the recording.")
        if time.monotonic() - start > seconds + max(0.3, 2 / fps):
            raise RuntimeError("Encoder fell behind. Lower fps or window size.")
        return dict(width=w, height=h, frames=total, fps=fps, changed=change)
    finally:
        if writer is not None:
            writer.release()
        ctl.stop()


def record(project, name, title=None, image=None, seconds=0, fps=30):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name):
        raise ValueError("Use an ASCII capture ID")
    if bool(title) == bool(image) or (image and seconds):
        raise ValueError("Choose one window or import one still")
    if not math.isfinite(seconds) or not 0 <= seconds <= 600 or fps not in (15, 24, 25, 30, 60):
        raise ValueError("Invalid duration or fps")
    folder = Path(project) / "02_capture"
    folder.mkdir(parents=True, exist_ok=True)
    receipt = folder / (name + ".json")
    dest = folder / (name + (".mp4" if seconds else ".png"))
    if any((folder / (name + ext)).exists() for ext in (".png", ".mp4", ".json")):
        raise FileExistsError("Choose a fresh capture ID")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp) / dest.name
        if image:
            with Image.open(image) as im:
                im = im.convert("RGB")
                validate(im)
                im.save(path)
                meta = dict(width=im.width, height=im.height)
        else:
            meta = live(title, path, seconds, fps)
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        for log in folder.glob("*.json"):
            try:
                old = json.loads(log.read_text("utf-8-sig"))
            except (ValueError, OSError):
                continue
            if isinstance(old, dict) and old.get("sha256") == digest:
                raise ValueError(f"Duplicate of {log.name}. Check the active document.")
        meta.update(
            schema="window-capture/1",
            file=dest.name,
            sha256=digest,
            source="import" if image else "window",
            kind="video" if seconds else "still",
        )
        # Exclusive creation avoids overwriting a competing take.
        with dest.open("xb") as dst, path.open("rb") as src:
            import shutil

            shutil.copyfileobj(src, dst)
        with receipt.open("x", encoding="utf8") as out:
            json.dump(meta, out, indent=2)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("name")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--title")
    mode.add_argument("--image", type=Path)
    parser.add_argument("--seconds", type=float, default=0)
    parser.add_argument("--fps", type=int, default=30)
    print(record(**vars(parser.parse_args())))
