"""Small deterministic stereo cue synthesizer for the standalone distribution."""

import wave
import numpy as np
from scipy.signal import butter, sosfilt

SR = 48000


def lp(x, hz):
    return sosfilt(butter(2, hz, fs=SR, output="sos"), x)


def _time(seconds):
    return np.arange(round(seconds * SR)) / SR


def pad(freqs, d, a, r):
    t = _time(d)
    envelope = np.minimum(1, np.minimum(t / a, (d - t) / r))
    return sum(np.sin(2 * np.pi * t * hz) for hz in freqs) * envelope / len(freqs)


def tick():
    t = _time(0.06)
    return np.sin(2 * np.pi * t * 1850) * np.exp(-100 * t)


def whoosh(d=0.4):
    t = _time(d)
    noise = np.random.default_rng(31).standard_normal(t.size)
    return lp(noise, 1600) * np.sin(np.pi * t / d) ** 2


def _note(name, args):
    if name == "pad":
        return pad(**args)
    if name == "tick":
        return tick()
    if name == "whoosh":
        return whoosh(**args)
    d = args.get("d", 0.5)
    t = _time(d)
    if name == "boom":
        low = args.get("f1", 39)
        phase = low * t + (args.get("f0", 128) - low) * (1 - np.exp(-24 * t)) / 24
        return np.sin(2 * np.pi * phase) * np.exp(-7 * t / d)
    if name == "bell":
        phase = 2 * np.pi * args["f"] * t
        return (0.7 * np.sin(phase) + 0.25 * np.sin(2.01 * phase)) * np.exp(-6 * t / d)
    if name == "shimmer":
        noise = np.random.default_rng(19).normal(size=len(t))
        return (lp(noise, args["hi"]) - lp(noise, args["lo"])) * np.exp(-6 * t / d)
    raise ValueError("Unknown cue: " + name)


def render(sheet, voice=None):
    count = round(sheet["duration"] * SR)
    bed = np.zeros((count, 2), np.float32)
    vo = np.zeros_like(bed)
    if voice is not None:
        vo[: len(voice)] = voice[:count, None]
    for cue in sheet["cues"]:
        start = round((cue["at"] - cue.get("lead", 0)) * SR)
        pan = cue.get("pan", 0)
        sound = _note(cue["sound"], cue.get("args", {}))
        gain = 10 ** ((cue.get("gain", 0) + sheet.get("bed_gain", 0)) / 20)
        for offset, factor in [(0, 1), (3312, cue.get("reverb", 0))]:
            pos = start + offset
            lo, hi = max(0, pos), min(count, pos + len(sound))
            if lo < hi and factor:
                part = sound[lo - pos : hi - pos] * gain * factor
                bed[lo:hi] += part[:, None] * np.sqrt([1 - pan, 1 + pan])
    return vo + bed, vo, bed


def write_mix(sheet, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dest), "wb") as out:
        out.setparams((2, 2, SR, 0, "NONE", "NONE"))
        out.writeframes((render(sheet)[0].clip(-1, 1) * 32767).astype("<i2").tobytes())
