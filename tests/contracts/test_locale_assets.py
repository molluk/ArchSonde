# SPDX-License-Identifier: GPL-3.0-only
"""Контракт общих словарей: паритет ключей и ссылки из Android/CLI."""
from pathlib import Path
import re
import unittest
from archsonde.core.i18n import Catalog

ROOT = Path(__file__).resolve().parents[2]


class LocaleAssetTests(unittest.TestCase):
    def test_catalog_parity(self):
        c = Catalog(ROOT / "archsonde/locales")
        en = c.catalogs["en"]["strings"]
        ru = c.catalogs["ru"]["strings"]
        self.assertEqual(set(en), set(ru))
        self.assertTrue(all(v.strip() for v in en.values()))
        self.assertTrue(all(v.strip() for v in ru.values()))

    def test_mobile_references(self):
        c = Catalog(ROOT / "archsonde/locales")
        path = ROOT / "mobile/android/app/src/main/java/io/archsonde/mobile/MainActivity.kt"
        source = path.read_text(encoding="utf-8")
        keys = {"mobile." + k for k in re.findall(r'\btr\("([a-z_]+)"\)', source)}
        keys.update(re.findall(r'locales\.text\("([a-z_]+)"\)', source))
        self.assertTrue(keys)
        self.assertTrue(keys <= set(c.catalogs["en"]["strings"]))
        self.assertNotIn("R.string.", source)

    def test_cli_references(self):
        c = Catalog(ROOT / "archsonde/locales")
        source = (ROOT / "archsonde/cli/dispatch.py").read_text(encoding="utf-8")
        keys = set(re.findall(r'\btr\("([a-z_]+)"\)', source))
        from archsonde.cli.commands import COMMANDS, ALIASES, build_parser
        keys.update(re.findall(r'\btr\(["\']([a-z_]+)["\']\)', (ROOT / "archsonde/cli/commands.py").read_text(encoding="utf-8")))
        keys.update(key for _, _, _, key in COMMANDS)
        keys.update("cli_group_" + group for group in {c[1] for c in COMMANDS} | set(ALIASES))
        keys.update(("cli_did_you_mean", "cli_help_hint"))
        self.assertTrue(keys)
        self.assertTrue(keys <= set(c.catalogs["en"]["strings"]))

    def test_report_keys(self):
        c = Catalog(ROOT / "archsonde/locales")
        keys = {"report_" + k for k in ("title", "identity", "left", "right", "rows", "unknown", "limits", "analysis", "revision", "complete", "diagnostics_count")}
        keys.update("status_" + k for k in ("matched", "ambiguous", "left_only", "right_only"))
        self.assertTrue(keys <= set(c.catalogs["en"]["strings"]))

    def test_studio_keys(self):
        from archsonde.ui.studio import LABELS
        c = Catalog(ROOT / "archsonde/locales")
        self.assertTrue({"studio_" + key for key in LABELS} <= set(c.catalogs["en"]["strings"]))

    def test_desktop_keys(self):
        c = Catalog(ROOT / "archsonde/locales")
        source = (ROOT / "archsonde/ui/desktop.py").read_text(encoding="utf-8")
        keys = set(re.findall(r'\btr\(["\']([a-z_]+)["\']\)', source))
        self.assertTrue(keys <= set(c.catalogs["en"]["strings"]))

    def test_builtin_locale_no_misplaced_keys(self):
        import json
        for name in ('en','ru'):
            raw=json.loads((ROOT/'archsonde/locales'/f'{name}.json').read_text(encoding='utf-8'))
            self.assertEqual(set(raw),{'locale','name','strings'})
