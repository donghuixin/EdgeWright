#!/usr/bin/env python3
"""Offline checks and ZIP distribution from a Git commit or explicitly staged preview."""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import subprocess
import sys
import zipfile
from pathlib import Path

if __package__:
    from .upgrade import validate_package
else:
    from upgrade import validate_package

ROOT = Path(__file__).resolve().parents[1]


def quality():
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    for args in (
        ["-m", "unittest", "discover", "-s", "tests", "-q"],
        ["scripts/verify_examples.py", "all"],
        ["scripts/verify_modules.py", "all"],
    ):
        print(" + python", " ".join(args), flush=True)
        subprocess.run(
            [sys.executable, "-B", "-X", "utf8", *args], cwd=ROOT, env=env, check=True
        )


def build(out, tag=None, *, staged=False, root=ROOT):
    if staged and tag is not None:
        raise ValueError("暂存区预演不能用于标签发布")

    def git(*args):
        # Explicit mapping preserves empty GIT_CONFIG_VALUE_* entries on Windows.
        return subprocess.check_output(["git", *args], cwd=root, env=dict(os.environ))

    rev = git("write-tree") if staged else git("rev-parse", "HEAD")
    revision = rev.decode("ascii").strip()
    data = git("archive", "--format=zip", revision)
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        version = validate_package(package)
        if tag is not None and tag != "v" + version:
            raise ValueError(f"版本不匹配，提交内为 v{version}，输入为 {tag!r}")
        if package.testzip() is not None:
            raise ValueError("生成的 ZIP 校验失败")
    suffix = "-preview" if staged else ""
    path = out / f"EdgeWright-v{version}{suffix}.zip"
    checksum = hashlib.sha256(data).hexdigest()
    out.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.with_suffix(".zip.sha256").write_text(
        f"{checksum}  {path.name}\n", encoding="ascii", newline="\n"
    )
    print(f"{revision}  {path}\nSHA-256  {checksum}")
    return path, checksum


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("check", help="运行离线测试和示例检查")
    p = sub.add_parser("build", help="默认只打包 HEAD，不含工作区改动")
    p.add_argument("--out", required=True, type=Path)
    source = p.add_mutually_exclusive_group()
    source.add_argument("--tag", help="要求版本与 vX.Y.Z 一致，不创建标签")
    source.add_argument(
        "--staged", action="store_true", help="以当前 Git 暂存区预演，不发布"
    )
    a = parser.parse_args()
    if a.action == "check":
        quality()
    else:
        build(a.out, a.tag, staged=a.staged)


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        ValueError,
        subprocess.CalledProcessError,
        zipfile.BadZipFile,
    ) as exc:
        sys.exit(f"EdgeWright · {exc}")
