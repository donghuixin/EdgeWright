"""Exercise packaging and version changes without a tag, a network or a user workspace."""

import hashlib
import json
import os
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from scripts.release import build
from scripts.upgrade import (
    STATE,
    checked,
    install,
    read_state,
    rollback,
    validate_package,
)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.home = self.base / "版本 管理"
        self.work = self.base / "用户项目"
        self.work.mkdir()
        (self.work / "board.json").write_text(
            '{"version":"My board"}', encoding="utf-8"
        )

    def package(self, version, extra=None):
        path = self.base / f"{version}.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("edgewright/__init__.py", f'__version__ = "{version}"\n')
            for name in (
                "edgewright/__main__.py",
                "edgewright/roles.json",
                "edgewright/studio/index.html",
                "scripts/upgrade.py",
                "videorecord/SKILL.md",
                "videocut/circuit-video-studio/SKILL.md",
            ):
                z.writestr(name, "test")
            if extra is not None:
                z.writestr(extra, "test")
        return path, hashlib.sha256(path.read_bytes()).hexdigest()

    def test_side_by_side_upgrade_and_rollback(self):
        first = install(self.home, *self.package("1.0.0"))
        later = self.package("1.1.0")
        second = install(self.home, *later)
        self.assertEqual(checked(self.home, read_state(self.home)["current"]), second)
        self.assertEqual(install(self.home, *later), second)
        self.assertEqual(rollback(self.home), first)
        self.assertTrue(second.is_dir())
        self.assertEqual(
            json.loads((self.work / "board.json").read_text())["version"], "My board"
        )

    def test_corruption_does_not_change_active_pointer(self):
        first = install(self.home, *self.package("1.0.0"))
        install(self.home, *self.package("1.1.0"))
        before = (self.home / STATE).read_bytes()
        (first / "edgewright/__init__.py").write_text("changed")
        with self.assertRaisesRegex(ValueError, "校验未通过"):
            rollback(self.home)
        p, _ = self.package("1.2.0")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            install(self.home, p, "0" * 64)
        with self.assertRaisesRegex(ValueError, "校验未通过"):
            install(self.home, *self.package("1.1.0", "extra.py"))
        self.assertEqual((self.home / STATE).read_bytes(), before)

    def test_reject_unsafe_or_private_paths(self):
        for path in (
            "../leak",
            r"..\leak",
            "D:/leak",
            ".edgewright/company/team.sqlite",
            "edgewright/ROLES.json",
        ):
            with self.subTest(member=path), self.assertRaises(ValueError):
                install(self.home, *self.package("1.0.0", path))
        self.assertFalse(self.home.exists())

    def test_exact_tag_and_checksum(self):
        p, digest = self.package("3.2.1")
        out = self.base / "dist"
        with (
            patch(
                "scripts.release.subprocess.check_output",
                side_effect=[b"abc\n", p.read_bytes()],
            ),
            self.assertRaisesRegex(ValueError, "版本不匹配"),
        ):
            build(out, "v3.2.0")
        with patch(
            "scripts.release.subprocess.check_output",
            side_effect=[b"abc\n", p.read_bytes()],
        ):
            artifact, actual = build(out, "v3.2.1")
        self.assertEqual(actual, digest)
        self.assertEqual(
            artifact.with_suffix(".zip.sha256").read_text().split(),
            [digest, artifact.name],
        )
        with self.assertRaises(ValueError):
            build(out, "v3.2.1", staged=True)

    def test_real_git_staged_preview_omits_loose_files(self):
        src = self.base / "repo"
        src.mkdir()
        path, _ = self.package("1.2.0")
        with zipfile.ZipFile(path) as z:
            validate_package(z)
            z.extractall(src)
        # Isolate this toy repo even if called under git commit hooks.
        with patch.dict(os.environ):
            for k in ("GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_DIR", "GIT_COMMON_DIR"):
                os.environ.pop(k, None)
            for args in (["init", "-q"], ["add", "."]):
                subprocess.run(["git", *args], cwd=src, check=True, env=dict(os.environ))
            (src / "local-secret.txt").write_text("only local")
            result = build(self.base / "dist", staged=True, root=src)
        self.assertNotIn(
            "local-secret.txt", [p.name for p in install(self.home, *result).iterdir()]
        )
