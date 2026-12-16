# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]


class RuntimeScreensCliTests(unittest.TestCase):
    def test_branch(self):
        completed = subprocess.run([sys.executable, '-m', 'archsonde', '--lang', 'en',
                                    'graph', 'runtime-screens',
                                    str(ROOT / 'tests/fixtures/runtime-screen-example.json'),
                                    '--root', 'f2', '--limit', '1'],
                                   cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result['total'], 2)
        self.assertEqual(result['items'][0]['id'], 'f2')
        self.assertEqual(result['next_offset'], 1)
        self.assertFalse(result['complete'])
