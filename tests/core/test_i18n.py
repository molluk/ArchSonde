# SPDX-License-Identifier: GPL-3.0-only
"""Автоматическая проверка загрузки и приоритетов перевода."""
import json
from pathlib import Path
import tempfile
import unittest

from archsonde.core.i18n import Catalog, read_preferences, save_preferences


class LocaleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.builtin = self.root / 'builtin'
        self.external = self.root / 'external'
        self.builtin.mkdir()
        self.external.mkdir()
        self.write(self.builtin, 'en', {'hello': 'Hello', 'only.en': 'English', 'blank': 'Not blank'})
        self.write(self.builtin, 'ru', {'hello': 'Привет', 'blank': 'Не пусто'})

    def write(self, folder, code, strings):
        (folder / (code + '.json')).write_text(json.dumps({'locale': code, 'name': code, 'strings': strings}, ensure_ascii=False), encoding='utf-8')

    def catalog(self):
        return Catalog(self.builtin, self.external)

    def test_primary_fallback_english_key(self):
        self.write(self.external, 'uk', {'hello': 'Вітаю', 'blank': ' '})
        c = self.catalog()
        self.assertEqual(c.text('hello', 'uk', 'ru'), 'Вітаю')
        self.assertEqual(c.text('blank', 'uk', 'ru'), 'Не пусто')
        self.assertEqual(c.text('only.en', 'uk', 'ru'), 'English')
        self.assertEqual(c.text('unknown', 'uk', 'ru'), 'unknown')

    def test_selected_fallback_can_change(self):
        self.assertEqual(self.catalog().text('hello', 'uk', 'en'), 'Hello')
        self.assertEqual(self.catalog().text('hello', 'uk', 'ru'), 'Привет')

    def test_discovery_and_reload(self):
        self.assertEqual(len(self.catalog().languages()), 2)
        self.write(self.external, 'uk', {})
        self.assertEqual([x['locale'] for x in self.catalog().languages()], ['en', 'ru', 'uk'])

    def test_malformed_duplicate_and_reserved(self):
        (self.external / 'uk.json').write_text('{"locale":"uk","locale":"ru"}', encoding='utf-8')
        self.write(self.external, 'ru', {'hello': 'Override'})
        self.write(self.external, 'de', {'hello': 7})
        c = self.catalog()
        self.assertEqual(c.text('hello', 'ru'), 'Привет')
        self.assertEqual(len(c.diagnostics), 3)

    def test_size_limit(self):
        (self.external / 'uk.json').write_bytes(b' ' * (512 * 1024 + 1))
        self.assertEqual(self.catalog().diagnostics[0]['reason'], 'invalid_locale')

    def test_preferences(self):
        path = self.root / 'settings' / 'locale.json'
        self.assertEqual(read_preferences(path), {})
        save_preferences(path, 'uk', 'ru')
        self.assertEqual(read_preferences(path), {'language': 'uk', 'fallback': 'ru'})
        path.write_text('invalid', encoding='utf-8')
        self.assertEqual(read_preferences(path), {})
        with self.assertRaises(ValueError):
            save_preferences(path, '../uk', 'ru')

    def test_no_builtin_fails(self):
        (self.builtin / 'en.json').unlink()
        with self.assertRaises(ValueError):
            self.catalog()
