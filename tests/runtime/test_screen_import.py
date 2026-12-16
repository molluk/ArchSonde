# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archsonde.runtime.screen_import import load_observation, inspect_observation


class ScreenImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'снимок.json'
        self.raw = dict(schema_version=1, capture_id='c1', package='com.example', pid=1,
                        captured_at_ms=0, instances=[
                            dict(id='a', kind='activity', class_name='A', parent_id=None),
                            dict(id='f', kind='fragment', class_name='F', parent_id='a')])

    def test_import_and_branch(self):
        self.path.write_text(json.dumps(self.raw), encoding='utf-8')
        self.assertEqual(load_observation(self.path), self.raw)
        result = inspect_observation(self.path, root='f', limit=1)
        self.assertEqual(result['items'][0]['id'], 'f')
        self.assertEqual(result['total'], 1)
        self.assertFalse(result['complete'])

    def test_duplicate_keys(self):
        self.path.write_text('{"schema_version":1,"schema_version":1}')
        with self.assertRaisesRegex(ValueError, 'Duplicate JSON key'):
            load_observation(self.path)

    def test_budget(self):
        self.path.write_bytes(b' ' * 33)
        with patch('archsonde.runtime.screen_import.MAX_BYTES', 32):
            with self.assertRaisesRegex(ValueError, 'byte budget'):
                load_observation(self.path)

    def test_invalid_input(self):
        for data in (b'\xff', b'{', b'[' * 2000, b'{}'):
            self.path.write_bytes(data)
            with self.assertRaises(ValueError):
                load_observation(self.path)

    def test_regular_file(self):
        with self.assertRaises(ValueError):
            load_observation(self.path.parent)
