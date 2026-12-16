# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.runtime.test_screen_image import capture, png


class RuntimeImagesBundleCliTests(unittest.TestCase):
    def test_pack_inspect(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            snapshot, image, bundle = (root / name for name in ('obs.json','screen.png','bundle.json'))
            snapshot.write_text(json.dumps(capture()), encoding='utf-8')
            image.write_bytes(png())

            def call(*args):
                return subprocess.run([sys.executable, '-m', 'archsonde', 'graph', *args],
                                      capture_output=True, text=True, timeout=30)

            args = ('runtime-images-pack', str(snapshot), '--attachment', 'f2='+str(image), '--output', str(bundle))
            packed = call(*args)
            self.assertEqual(packed.returncode, 0, packed.stderr)
            inspected = call('runtime-images-inspect', str(snapshot), str(bundle))
            self.assertEqual(inspected.returncode, 0, inspected.stderr)
            self.assertEqual(json.loads(packed.stdout), json.loads(inspected.stdout))
            self.assertNotIn('png_base64', inspected.stdout)
            self.assertNotEqual(call(*args).returncode, 0)
            snapshot.write_text(json.dumps(capture('other')), encoding='utf-8')
            self.assertNotEqual(call('runtime-images-inspect', str(snapshot), str(bundle)).returncode, 0)
