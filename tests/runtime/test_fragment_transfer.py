# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archsonde.runtime.fragment_transfer import MAGIC, HEADER, MAX_TRANSFER, decode_transfer, inspect_transfer, load_transfer
from archsonde.runtime.screen_image import SDK_IMAGE
from archsonde.runtime.screen_image_bundle import load_bundle, metadata
from tests.runtime.test_screen_image import capture, png


def envelope(raw=None, instance='f2', image=None):
    raw = json.dumps(capture() if raw is None else raw).encode('utf-8')
    key = instance.encode('ascii')
    image = png() if image is None else image
    body = MAGIC + HEADER.pack(len(raw), len(key), len(image)) + raw + key + image
    return body + hashlib.sha256(body).digest()


class FragmentTransferTests(unittest.TestCase):
    def test_identity_and_bundle_roundtrip(self):
        raw, store = decode_transfer(envelope())
        self.assertEqual(raw, capture())
        self.assertIsNone(store.get('f1'))
        image = store.get('f2')
        self.assertEqual(image.evidence, SDK_IMAGE)
        self.assertFalse(image.metadata()['verified'])
        with tempfile.TemporaryDirectory() as tmp:
            transfer, bundle = Path(tmp)/'data.asf', Path(tmp)/'bundle.json'
            transfer.write_bytes(envelope())
            self.assertEqual(inspect_transfer(transfer, 'observation'), raw)
            self.assertEqual(inspect_transfer(transfer, bundle_output=bundle), metadata(store))
            self.assertEqual(metadata(load_bundle(raw, bundle)), metadata(store))
            with self.assertRaises(FileExistsError):
                inspect_transfer(transfer, bundle_output=bundle)
            self.assertEqual(metadata(load_bundle(raw, bundle)), metadata(store))

    def test_corrupt_or_mismatched(self):
        good = envelope()
        for data in (good[:-1], good+b'x', b'bad'+good, good[:-32]+b'\0'*32,
                     envelope(instance='a'), envelope(instance='missing'), envelope(image=b'bad PNG'),
                     envelope(raw={'schema_version':1})):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                decode_transfer(data)

    def test_bounds_and_regular_file(self):
        with patch('archsonde.runtime.fragment_transfer.MAX_TRANSFER', 50):
            with self.assertRaises(ValueError):
                decode_transfer(envelope())
        with patch('archsonde.runtime.fragment_transfer.MAX_SDK_PIXELS', 1):
            with self.assertRaises(ValueError):
                decode_transfer(envelope())
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                load_transfer(Path(tmp))
