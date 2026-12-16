# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archsonde.runtime.screen_image_bundle import load_bundle, metadata, pack_bundle, save_bundle
from tests.runtime.test_screen_image import capture, png


class ScreenImageBundleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.image = root / 'screen.png'
        self.image.write_bytes(png())
        self.bundle = root / 'bundle.json'
        self.raw = capture()
        self.meta = pack_bundle(self.raw, ['f2='+str(self.image), 'f1='+str(self.image)], self.bundle)

    def test_roundtrip(self):
        store = load_bundle(self.raw, self.bundle)
        self.assertEqual(metadata(store), self.meta)
        self.assertEqual([i.instance_id for i in store.images()], ['f1','f2'])
        self.assertEqual(store.get('f1').png, store.get('f2').png)
        self.assertNotIn('png_base64', str(self.meta))
        with self.assertRaises(FileExistsError): save_bundle(store, self.bundle)
        self.assertEqual(metadata(load_bundle(self.raw, self.bundle)), self.meta)

    def test_wrong_observation(self):
        with self.assertRaises(ValueError): load_bundle(capture('other'), self.bundle)

    def test_invalid_entries(self):
        for field, value in [('width', True), ('display_sha256','0'*64), ('verified',True),
                             ('instance_id','unknown'), ('png_base64','!'), ('path','/tmp/private')]:
            data = json.loads(self.bundle.read_text())
            data['attachments'][0][field] = value
            invalid = self.bundle.with_name('invalid.json')
            invalid.write_text(json.dumps(data))
            with self.subTest(field=field), self.assertRaises(ValueError): load_bundle(self.raw, invalid)
        data = json.loads(self.bundle.read_text())
        data['attachments'].append(data['attachments'][0])
        invalid.write_text(json.dumps(data))
        with self.assertRaises(ValueError): load_bundle(self.raw, invalid)

    def test_limits_and_duplicate_json(self):
        with patch('archsonde.runtime.screen_image_bundle.MAX_BUNDLE', 10):
            with self.assertRaises(ValueError): load_bundle(self.raw, self.bundle)
        self.bundle.write_text('{"schema_version":1,"schema_version":1}')
        with self.assertRaises(ValueError): load_bundle(self.raw, self.bundle)

    def test_duplicate_cli_entry_no_output(self):
        output = self.bundle.with_name('new.json')
        with self.assertRaises(ValueError): pack_bundle(self.raw, ['f2='+str(self.image)]*2, output)
        self.assertFalse(output.exists())
