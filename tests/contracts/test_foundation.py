# SPDX-License-Identifier: GPL-3.0-only
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archsonde.integrations.adapters import clone_repo, mirror, parse_devices, validate_remote
from archsonde.cli import main
from archsonde.core.graph import scan, neighbors


class FoundationTests(unittest.TestCase):
    def test_inventory_and_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app").mkdir()
            (root / "app/build.gradle.kts").touch()
            (root / "app/Player.kt").touch()
            (root / "app/build").mkdir()
            (root / "app/build/Generated.java").touch()
            (root / ".env").touch()
            (root / "test.py").touch()
            graph = scan(root)
            ids = {n["id"] for n in graph["nodes"]}
            self.assertIn("module:app", ids)
            self.assertIn("file:app/Player.kt", ids)
            self.assertIn("file:test.py", ids)
            self.assertNotIn("file:app/build/Generated.java", ids)
            self.assertNotIn("file:.env", ids)
            self.assertEqual(graph, scan(root))
            self.assertEqual(neighbors(graph, "file:app/Player.kt")["incoming"][0]["source"], "module:app")
            self.assertEqual(graph["analysis"], "inventory")

    def test_symlink_is_ignored(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            target = Path(b) / "outside.kt"
            target.touch()
            try:
                (Path(a) / "linked.kt").symlink_to(target)
            except OSError:
                self.skipTest("symlink unavailable on host")
            self.assertEqual(len(scan(Path(a))["nodes"]), 1)

    def test_remote_validation(self):
        for url in ("https://github.com/o/r.git", "ssh://git@gitlab.example/o/r.git"):
            validate_remote(url)
        for url in ("file:///tmp/r", "ext::cmd", "https://token@git.example/r",
                    "ssh://u:pass@git.example/r", "https://git.example/r?q=x"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_remote(url)

    @patch("archsonde.integrations.adapters.subprocess.run")
    @patch("archsonde.integrations.adapters.tool", return_value="git")
    def test_clone_command(self, _, run):
        with tempfile.TemporaryDirectory() as tmp:
            clone_repo("https://git.example/o/r.git", Path(tmp) / "repo", "dev")
        args = run.call_args.args[0]
        self.assertIn("--no-recurse-submodules", args)
        self.assertIn("--branch=dev", args)
        self.assertEqual(run.call_args.kwargs["env"]["GIT_LFS_SKIP_SMUDGE"], "1")
        self.assertEqual(run.call_args.kwargs["env"]["GIT_ALLOW_PROTOCOL"], "https:ssh")
        self.assertTrue(any(a.startswith("core.hooksPath=") for a in args))

    def test_devices(self):
        self.assertEqual(parse_devices("List of devices attached\nabc device product:x\ndef unauthorized\n"),
                         [{"serial": "abc", "state": "device"},
                          {"serial": "def", "state": "unauthorized"}])

    @patch("archsonde.integrations.adapters.subprocess.run")
    @patch("archsonde.integrations.adapters.tool", return_value="scrcpy")
    @patch("archsonde.integrations.adapters.devices", return_value=[{"serial": "abc", "state": "device"}])
    def test_mirror_read_only(self, _, __, run):
        mirror("abc")
        self.assertIn("--no-control", run.call_args.args[0])
        mirror("abc", control=True)
        self.assertNotIn("--no-control", run.call_args.args[0])
        with self.assertRaises(ValueError):
            mirror("other")
        self.assertEqual(run.call_count, 2)

    def test_cli_json(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["scan", tmp]), 0)
            self.assertEqual(json.loads(out.getvalue())["schema_version"], 1)


if __name__ == "__main__":
    unittest.main()
