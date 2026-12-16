# SPDX-License-Identifier: GPL-3.0-only
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from archsonde.runtime.screen_image import bind_image
from tests.runtime.test_screen_image import capture, png


class RuntimeScreenshotCliTests(unittest.TestCase):
    def test_metadata_and_explicit_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = capture()
            snapshot, image, output = (root / name for name in ('snapshot.json', 'screen.png', 'meta.json'))
            snapshot.write_text(json.dumps(raw), encoding='utf-8')
            image.write_bytes(png())
            command = [sys.executable, '-m', 'archsonde', 'graph', 'runtime-screenshot', str(snapshot)]
            env = {**os.environ, 'ARCHSONDE_CONFIG_DIR':tmp}

            def call(*args):
                return subprocess.run(command+list(args), capture_output=True, text=True, timeout=30, env=env)

            expected = bind_image(raw, 'f2', image).metadata()
            result = call('f2', str(image))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), expected)
            self.assertNotIn('png', expected)
            self.assertNotIn(str(image), result.stdout)
            written = call('f2', str(image), '--output', str(output))
            self.assertEqual(written.returncode, 0, written.stderr)
            self.assertEqual(json.loads(output.read_text()), expected)
            self.assertNotEqual(call('f1', str(image), '--output', str(output)).returncode, 0)
            self.assertEqual(json.loads(output.read_text()), expected)
            self.assertNotEqual(call('missing', str(image)).returncode, 0)
