# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.runtime.test_fragment_transfer import envelope
from tests.runtime.test_screen_image import capture


class FragmentTransferCliTests(unittest.TestCase):
    def test_explicit_export_and_inspect(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            transfer, obs, bundle = (root / name for name in ('data.asf','obs.json','images.json'))
            transfer.write_bytes(envelope())
            cmd = [sys.executable,'-m','archsonde','graph','runtime-fragment',str(transfer)]

            def call(*args):
                return subprocess.run(cmd+list(args),capture_output=True,text=True,timeout=30)

            info = call()
            self.assertEqual(info.returncode,0,info.stderr)
            self.assertNotIn('png_base64',info.stdout)
            self.assertEqual(json.loads(info.stdout)['attachments'][0]['instance_id'],'f2')
            exported = call('--section','observation','--output',str(obs))
            self.assertEqual(exported.returncode,0,exported.stderr)
            self.assertEqual(json.loads(obs.read_text()),capture())
            exported = call('--bundle-output',str(bundle))
            self.assertEqual(exported.returncode,0,exported.stderr)
            inspected = subprocess.run([sys.executable,'-m','archsonde','graph','runtime-images-inspect',
                                        str(obs),str(bundle)],capture_output=True,text=True,timeout=30)
            self.assertEqual(inspected.returncode,0,inspected.stderr)
            self.assertEqual(json.loads(info.stdout),json.loads(inspected.stdout))
            self.assertNotEqual(call('--bundle-output',str(bundle)).returncode,0)
            self.assertNotEqual(call('--output',str(root/'extra.json'),'--bundle-output',str(root/'extra-bundle.json')).returncode,0)
            self.assertFalse((root/'extra.json').exists())
            self.assertFalse((root/'extra-bundle.json').exists())
            transfer.write_bytes(b'bad')
            self.assertNotEqual(call().returncode,0)
