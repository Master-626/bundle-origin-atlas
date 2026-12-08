"""Exercise the release source allowlist with real, isolated Git checkouts."""
from contextlib import redirect_stdout
import hashlib
import importlib.util
from io import StringIO
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zipfile


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_release.py"
SPEC = importlib.util.spec_from_file_location("atlas_build_release", SCRIPT)
build_release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_release)


@unittest.skipUnless(shutil.which("git"), "Release source packaging requires Git.")
class ReleaseBuildTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root = self.base / "source checkout"
        self.root.mkdir()
        self.out = self.base / "release output"
        self.git("init", "--quiet")
        self.files = {
            "pyproject.toml": '[project]\nname = "bundle-origin-atlas"\nversion = "0.1.0"\n',
            "README.md": "# Release fixture\n",
            "CHANGES.md": "# Changes\n\nKeep this maintenance manifest in the release.\n",
            "src/bundle_origin_atlas/__init__.py": '__version__ = "0.1.0"\n',
        }
        self.commit(self.files)

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.root), *args], check=True, capture_output=True,
        )

    def commit(self, files):
        for name, content in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
        self.git("add", "--all")
        self.git(
            "-c", "user.name=Release test", "-c", "user.email=release-test@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "Release fixture",
        )

    def build(self, runner):
        # Only the wheel builder is replaced. Git queries and ZIP/hash creation
        # execute normally, without downloading any build tools or dependencies.
        commands = SimpleNamespace(check_output=subprocess.check_output, run=runner)
        with patch.object(build_release, "ROOT", self.root), patch.object(
            build_release, "subprocess", commands,
        ), redirect_stdout(StringIO()):
            build_release.build(self.out)

    def test_changes_manifest_is_in_source_archive_and_build_input(self):
        def inspect_wheel_input(command, *, check, env):
            self.assertTrue(check)
            self.assertEqual(
                command[:-1],
                [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(self.out)],
            )
            source = Path(command[-1])
            for name, content in self.files.items():
                self.assertEqual((source / name).read_text(encoding="utf-8"), content)
            self.assertEqual(env["SOURCE_DATE_EPOCH"], "1735689600")
            self.assertEqual(env["PYTHONHASHSEED"], "0")

        runner = Mock(side_effect=inspect_wheel_input)
        self.build(runner)
        runner.assert_called_once()
        archive = self.out / "bundle-origin-atlas-0.1.0-source.zip"
        prefix = "bundle-origin-atlas-0.1.0/"
        with zipfile.ZipFile(archive) as source:
            self.assertEqual(set(source.namelist()), {prefix + name for name in self.files})
            for name, content in self.files.items():
                self.assertEqual(source.read(prefix + name), content.encode("utf-8"))
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        self.assertEqual(
            (self.out / "SHA256SUMS").read_text(encoding="ascii"),
            f"{digest}  {archive.name}\n",
        )

    def test_unapproved_top_level_file_still_blocks_release(self):
        self.commit({"private-notes.txt": "Do not ship this file.\n"})
        runner = Mock()
        with self.assertRaisesRegex(ValueError, "Unexpected tracked member private-notes.txt"):
            self.build(runner)
        runner.assert_not_called()
        self.assertFalse((self.out / "SHA256SUMS").exists())
