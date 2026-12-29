#!/usr/bin/env python3
"""Side-by-side EdgeWright versions. Never migrate, replace or delete a workspace."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PureWindowsPath

VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
STATE = "edgewright-versions.json"


def validate_package(package):
    seen = set()
    total = 0
    for member in package.infolist():
        path = member.filename.rstrip("/")
        win = PureWindowsPath(path)
        total += member.file_size
        if (
            not path
            or "\\" in path
            or win.anchor
            or ":" in path
            or any(
                part in ("", ".", "..", ".git", ".edgewright")
                or part.rstrip(" .") != part
                or PureWindowsPath(part).is_reserved()
                for part in path.lower().split("/")
            )
            or path.casefold() in seen
            or stat.S_ISLNK(member.external_attr >> 16)
            or total > 512 * 1024**2
        ):
            raise ValueError(f"不安全、重复或过大的发布内容 {path!r}")
        seen.add(path.casefold())
    for required in (
        "edgewright/__main__.py",
        "edgewright/roles.json",
        "edgewright/studio/index.html",
        "videorecord/SKILL.md",
        "videocut/circuit-video-studio/SKILL.md",
        "edgewright/__init__.py",
    ):
        if required not in package.namelist():
            raise ValueError(f"发布包缺少 {required}")
    text = package.read("edgewright/__init__.py").decode("utf-8")
    match = re.search(rf'^__version__\s*=\s*"({VERSION})"\s*$', text, re.MULTILINE)
    if not match:
        raise ValueError("无法识别发布版本")
    # The last pre-manager release can serve as the initial rollback baseline.
    if match.group(1) != "0.3.0" and "scripts/upgrade.py" not in package.namelist():
        raise ValueError("发布包缺少 scripts/upgrade.py")
    return match.group(1)


def tree_digest(folder):
    if not folder.is_dir():
        raise ValueError("版本目录不存在")
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        rel = p.relative_to(folder)
        if (
            p.is_symlink()
            or getattr(p.lstat(), "st_file_attributes", 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError("版本目录含链接，请核对安装目录")
        if p.is_file():
            h.update(
                rel.as_posix().encode("utf-8")
                + b"\x00"
                + hashlib.sha256(p.read_bytes()).digest()
            )
    return h.hexdigest()


def location(home, version):
    if not isinstance(version, str) or not re.fullmatch(VERSION, version):
        raise ValueError("无有效版本")
    path = home / "releases" / version
    if path.resolve() != path:
        raise ValueError("版本目录不能指向链接")
    return path


def read_state(home):
    p = home / STATE
    return json.loads(p.read_text(encoding="utf8")) if p.is_file() else {}


def save_state(home, state):
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf8", dir=home, delete=False
    ) as f:
        json.dump(state, f, indent=2)
    os.replace(f.name, home / STATE)


def checked(home, entry):
    if not entry:
        raise ValueError("没有可切换的应用版本")
    path = location(home, entry["version"])
    if tree_digest(path) != entry["tree"]:
        raise ValueError("应用版本内容已变化，校验未通过")
    return path


def install(home, file, expected):
    home = home.resolve()
    blob = file.read_bytes()
    sha = hashlib.sha256(blob).hexdigest()
    if not isinstance(expected, str) or sha != expected.strip().lower():
        raise ValueError("发布包 SHA-256 不匹配")
    state = read_state(home)
    with zipfile.ZipFile(io.BytesIO(blob)) as package:
        version = validate_package(package)
        path = location(home, version)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=home) as tmp:
            stage = Path(tmp) / "app"
            stage.mkdir()
            for member in package.infolist():
                dest = Path(package.extract(member, stage))
                if member.external_attr >> 16 & 0o111 and not member.is_dir():
                    dest.chmod(0o755)
            entry = {"version": version, "sha256": sha, "tree": tree_digest(stage)}
            if path.exists():
                checked(home, entry)
            else:
                stage.rename(path)
    previous = state.get("current")
    if previous and previous["version"] == version:
        previous = state.get("previous")
    if entry != state.get("current"):
        save_state(home, {"current": entry, "previous": previous})
    return path


def rollback(home):
    home = home.resolve()
    state = read_state(home)
    path = checked(home, state.get("previous"))
    save_state(home, {"current": state["previous"], "previous": state["current"]})
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("install", "status", "rollback", "serve"):
        p = sub.add_parser(name)
        p.add_argument(
            "--home", type=Path, required=True, help="应用管理目录，与用户工程分开"
        )
        if name == "install":
            p.add_argument("file", type=Path)
            p.add_argument(
                "--sha256", required=True, help="来自可信发布页的 SHA-256 值"
            )
        if name == "serve":
            p.add_argument("--workspace", type=Path, required=True)
            p.add_argument("--open", action="store_true")
    a = parser.parse_args()
    home = a.home.expanduser().resolve()
    if a.action == "install":
        print(install(home, a.file, a.sha256))
    elif a.action == "rollback":
        print(rollback(home))
    else:
        state = read_state(home)
        path = checked(home, state.get("current"))
        if a.action == "status":
            print(
                json.dumps(
                    {"directory": str(path), **state}, indent=2, ensure_ascii=False
                )
            )
        else:
            project = a.workspace.expanduser().resolve()
            if home.is_relative_to(project) or project.is_relative_to(home):
                raise ValueError("请将项目与应用管理目录分开")
            cmd = [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                "-m",
                "edgewright",
                "serve",
                "-w",
                str(project),
            ]
            if a.open:
                cmd.append("--open")
            return subprocess.run(cmd, cwd=path, check=False).returncode
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        sys.exit(f"EdgeWright · {exc}")
