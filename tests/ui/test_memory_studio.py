# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archsonde.ui.memory_studio import MemoryReport, MAX_PAGE, analyze, session_url
from archsonde.core.i18n import Catalog


class MemoryStudioTests(unittest.TestCase):
    def test_large_report_and_stale_urls(self):
        r = MemoryReport()
        self.assertIsNone(r.get(''))
        data = b'x' * (15 * 1024 * 1024)
        first = r.replace(data)
        self.assertIs(r.get(first), data)
        self.assertIsNone(r.get(first + '?x=1'))
        self.assertIsNone(r.get('https://session/1/index.html'))
        second = r.replace(b'new')
        self.assertNotEqual(first, second)
        self.assertIsNone(r.get(first))
        self.assertEqual(r.get(second), b'new')
        with self.assertRaises(ValueError):
            r.replace(b'x' * (MAX_PAGE + 1))
        self.assertEqual(r.get(second), b'new')

    def test_export_only_on_request_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'report.html'
            r = MemoryReport()
            r.replace(b'<html>hello</html>')
            self.assertFalse(path.exists())
            r.export(path)
            self.assertEqual(path.read_bytes(), r.data)
            r.replace(b'new')
            with self.assertRaises(FileExistsError):
                r.export(path)
            self.assertEqual(path.read_bytes(), b'<html>hello</html>')

    def test_demo_and_project_in_memory(self):
        catalog = Catalog(Path(__file__).resolve().parents[2] / 'archsonde' / 'locales')
        tr = lambda key: catalog.text(key, 'ru')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'Main.kt').write_text('class Main', encoding='utf-8')
            before = list(root.iterdir())
            data, nodes, edges, complete = analyze(root, 'inventory', tr, 'ru')
            self.assertIn(b'ArchSonde', data)
            self.assertGreaterEqual(nodes, 2)
            self.assertEqual(before, list(root.iterdir()))
            demo, nodes, edges, complete = analyze('', 'demo', tr, 'ru')
            self.assertIn(b'ArchSonde', demo)
            self.assertGreater(nodes, 2)
            self.assertFalse(complete)

    def test_invalid_inputs(self):
        for revision in (0, -1, '1'):
            with self.assertRaises(ValueError):
                session_url(revision)
        with self.assertRaises(ValueError):
            analyze('.', 'unknown', str, 'en')
        with self.assertRaises(ValueError):
            analyze('.', 'kotlin', str, 'en')
