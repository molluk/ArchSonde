# SPDX-License-Identifier: GPL-3.0-only
"""Сквозные проверки CLI с изолированными настройками, без сетевых запросов."""
import html
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LocaleCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.config = Path(self.temp.name)
        self.env = {**os.environ, "ARCHSONDE_CONFIG_DIR": str(self.config),
                    "PYTHONIOENCODING": "utf-8"}
        folder = self.config / "locales"
        folder.mkdir()
        (folder / "uk.json").write_text(json.dumps({
            "locale": "uk", "name": "Українська",
            "strings": {"report_title": "Порівняння"}
        }, ensure_ascii=False), encoding="utf-8")

    def cli(self, *args, success=True):
        result = subprocess.run([sys.executable, "-m", "archsonde", *args],
                                cwd=ROOT, env=self.env, capture_output=True,
                                text=True, encoding="utf-8", timeout=20)
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result.stdout

    def test_discovery_preferences_and_help(self):
        result = json.loads(self.cli("--lang", "uk", "--fallback-lang", "ru", "locales", "--save"))
        self.assertIn("uk", [p["locale"] for p in result["languages"]])
        saved = json.loads(self.cli("locales"))
        self.assertEqual((saved["language"], saved["fallback"]), ("uk", "ru"))
        self.assertIn("Инвентаризация проекта", self.cli("--help"))
        self.cli("--lang", "invalid", "locales", "--save", success=False)
        self.assertEqual(json.loads(self.cli("locales"))["language"], "uk")

    def test_compare_html_and_stable_json(self):
        graph = self.config / "graph.json"
        graph.write_text(json.dumps({"schema_version": 1, "analysis": "inventory",
                                      "nodes": [{"id": "file:Player.kt", "name": "Player.kt", "kind": "file"}],
                                      "edges": []}), encoding="utf-8")
        args = ("compare", str(graph), str(graph))
        en = json.loads(self.cli("--lang", "en", *args))
        uk = json.loads(self.cli("--lang", "uk", "--fallback-lang", "ru", *args))
        self.assertEqual(en, uk)
        report = html.unescape(self.cli("--lang", "uk", "--fallback-lang", "ru", *args, "--html"))
        self.assertIn('lang="uk"', report)
        self.assertIn("Порівняння", report)
        self.assertIn("Совпадает", report)
        self.assertIn("Player.kt", report)
