# SPDX-License-Identifier: GPL-3.0-only
"""Проверяем UTF-8, отказ перезаписи и сохранение машинного stdout."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from archsonde.cli.output import emit_result
from archsonde.cli.commands import build_parser, parse_args


class CliOutputTests(unittest.TestCase):
    def test_json_file_and_stdout_equal(self):
        data = {'name': 'Проект'}
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / 'граф.json'
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                emit_result(data, target)
            self.assertEqual(out.getvalue(), '')
            with contextlib.redirect_stdout(out):
                emit_result(data)
            self.assertEqual(target.read_bytes(), out.getvalue().encode('ascii'))
            self.assertEqual(json.loads(target.read_bytes()), data)

    def test_html_utf8_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / 'report.html'
            emit_result('<h1>Граф</h1>', target, html=True)
            with self.assertRaises(FileExistsError):
                emit_result('other', target, html=True)
            self.assertEqual(target.read_bytes(), '<h1>Граф</h1>'.encode('utf-8'))

    def test_output_arg_on_group_and_legacy(self):
        for args in (['graph', 'studio'], ['studio']):
            parsed = parse_args(build_parser(str, 'test'), args + ['g.json', '--output', 'My report.html'])
            self.assertEqual(parsed.output, Path('My report.html'))
