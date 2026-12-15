# SPDX-License-Identifier: GPL-3.0-only
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.core.test_source_location import fixture


class SourceNavigationCliTests(unittest.TestCase):
    def test_metadata_and_explicit_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = b'class Main\n'
            (root/'app').mkdir()
            (root/'app/Main.kt').write_bytes(data)
            graph = root/'graph.json'
            graph.write_text(json.dumps(fixture(data)), encoding='utf-8')
            cwd = Path(__file__).resolve().parents[2]

            def invoke(*args):
                result = subprocess.run([sys.executable, '-m', 'archsonde', '--lang', 'en',
                                         'graph', 'source-location', str(graph), 'm', *args],
                                        cwd=cwd, capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr.decode('utf-8', 'replace'))
                return json.loads(result.stdout)

            metadata = invoke()
            self.assertEqual(metadata['status'], 'hash_available')
            self.assertNotIn('text', metadata)
            if hasattr(os, 'O_NOFOLLOW') and os.open in os.supports_dir_fd:
                preview = invoke('--project-root', str(root))
                self.assertEqual(preview['preview_status'], 'hash_match')
                self.assertIn('class Main', preview['text'])
                (root/'app/Main.kt').write_text('changed')
                self.assertNotIn('text', invoke('--project-root', str(root)))
