# SPDX-License-Identifier: GPL-3.0-only
"""Интеграционный контракт: группы используют реальные обработчики без сети."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from archsonde.cli import main


class GroupedCliTests(unittest.TestCase):
    def test_graph_build_and_legacy_scan(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'Player.java').touch()
            with patch.dict(os.environ, {'ARCHSONDE_CONFIG_DIR': temp}):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(main(['scan', temp]), 0)
                expected = json.loads(output.getvalue())
                dest = root / 'граф.json'
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    self.assertEqual(main(['graph', 'build', temp, '--output', str(dest)]), 0)
                self.assertEqual(stdout.getvalue(), '')
                self.assertEqual(json.loads(dest.read_text(encoding='utf-8')), expected)

    @patch('archsonde.cli.dispatch.mirror')
    def test_typo_never_controls_device(self, mirror):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            main(['device', 'miror', '--serial', 'fixture', '--control'])
        self.assertEqual(exc.exception.code, 2)
        mirror.assert_not_called()

    @patch('archsonde.cli.dispatch.java_graph')
    @patch('archsonde.cli.dispatch.scan')
    def test_wrong_analyzer_option_never_executes(self, scan, java):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            main(['graph', 'build', '.', '--java-executable', '/fixture/java'])
        self.assertEqual(exc.exception.code, 2)
        scan.assert_not_called()
        java.assert_not_called()

    def test_classpath_import(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'classes').mkdir()
            manifest = root/'classpath.json'
            manifest.write_text(json.dumps(dict(schema_version=1,module=':app',configuration='debugCompileClasspath',
                entries=[dict(kind='class_dir',path='classes')])),encoding='utf-8')
            out = root/'graph.json'
            with patch.dict(os.environ, {'ARCHSONDE_CONFIG_DIR': temp}):
                self.assertEqual(main(['graph','classpath',temp,str(manifest),'--output',str(out)]),0)
            result=json.loads(out.read_text(encoding='utf-8'))
            self.assertEqual(result['classpath_entry_count'],1)
            self.assertEqual(result['analysis'],'classpath_manifest')
            self.assertNotIn(temp,json.dumps(result))
