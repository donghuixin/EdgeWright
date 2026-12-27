"""Sample the offline playback stage by frame number, independent of wall time."""

import base64


def frame(page, time):
    url = page.evaluate("(t) => window.frameAt(t)", time)
    return base64.b64decode(url.split(",", 1)[1], validate=True)


def pipe_frames(page, start, end, fps, proc):
    try:
        for i in range(round((end - start) * fps)):
            proc.stdin.write(frame(page, start + i / fps))
    finally:
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("FFmpeg failed while encoding PCB replay")
