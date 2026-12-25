"""Fit new STEP coordinates to an enclosure and report residuals in mm."""

import argparse
import json
from pathlib import Path

import numpy as np


def kabsch(P, Q):
    cp, cq = P.mean(0), Q.mean(0)
    H = (P - cp).T @ (Q - cq)
    U, _, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    R = Vt.T @ np.diag([1, 1, d]) @ U.T
    return R, cq - R @ cp


def unique_pairs(items):
    pairs = {}
    for name, pair in items:
        if not name.strip() or name in pairs:
            raise ValueError(f"empty or duplicate reference: {name!r}")
        pairs[name] = pair
    return pairs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="JSON mapping refdes to [new xyz, enclosure xyz]")
    parser.add_argument("--anchors", nargs="+", help="fit only these stationary parts")
    args = parser.parse_args()
    try:
        pairs = json.loads(args.file.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_pairs)
        if not isinstance(pairs, dict) or not pairs:
            raise ValueError("expected coordinate pairs keyed by reference")
        coords = np.asarray(list(pairs.values()), dtype=object)
    except (ValueError, TypeError, OSError, OverflowError) as exc:
        parser.error(str(exc))
    if coords.shape != (len(pairs), 2, 3) or any(type(v) not in (int, float) for v in coords.flat):
        parser.error("each reference needs two numeric XYZ positions in mm")
    try:
        coords = coords.astype(float)
    except OverflowError as exc:
        parser.error(str(exc))
    if not np.isfinite(coords).all():
        parser.error("each reference needs two finite XYZ positions in mm")

    anchors = args.anchors or list(pairs)
    if len(anchors) < 3 or len(set(anchors)) != len(anchors):
        parser.error("select at least three distinct anchors")
    missing = set(anchors) - pairs.keys()
    if missing:
        parser.error(f"unknown anchors: {sorted(missing)}")
    selected = np.array([name in anchors for name in pairs])
    source, target = coords[:, 0], coords[:, 1]
    for points in (source[selected], target[selected]):
        if np.linalg.matrix_rank(points - points.mean(axis=0)) < 2:
            parser.error("anchor positions must be non-collinear in both frames")

    rotation, shift = kabsch(source[selected], target[selected])
    matrix = np.eye(4)
    matrix[:3, :3] = rotation
    matrix[:3, 3] = shift
    np.set_printoptions(precision=4, suppress=True)
    print("matrix (new -> enclosure):")
    print(matrix)
    offsets = source @ rotation.T + shift - target
    for name, delta in zip(pairs, offsets):
        print(f"{name:<8} residual {np.linalg.norm(delta):.3f} mm")
    if args.anchors:
        print("refdes   role     dx dy dz (mm, aligned new - enclosure)")
        for name, delta in zip(pairs, offsets):
            role = "anchor" if name in anchors else "check"
            print(f"{name:<8} {role:<8} " + " ".join(f"{v:+.3f}" for v in delta))


if __name__ == "__main__":
    main()
