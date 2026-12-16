# SPDX-License-Identifier: GPL-3.0-only
import hashlib
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

from archsonde.runtime.screen_image import (SIGNATURE, ScreenImageSet, bind_image, chunk, validate_png)


def png(width=2, height=1, color=6, pixels=None, ancillary=b''):
    stride = width * (3 if color == 2 else 4) + 1
    data = b'\0' * (stride * height) if pixels is None else pixels
    return (SIGNATURE + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, color, 0, 0, 0))
            + ancillary + chunk(b'IDAT', zlib.compress(data)) + chunk(b'IEND', b''))


def capture(capture_id='test'):
    return dict(schema_version=1, capture_id=capture_id, package='com.example', pid=1, captured_at_ms=0,
                instances=[dict(id='a', kind='activity', class_name='com.example.A', parent_id=None),
                           dict(id='f1', kind='fragment', class_name='com.example.F', parent_id='a'),
                           dict(id='f2', kind='fragment', class_name='com.example.F', parent_id='f1')])


class ScreenImageTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'screen.png'
        self.data = png(ancillary=chunk(b'tEXt', b'private\0secret'))
        self.path.write_bytes(self.data)
        self.raw = capture()

    def test_metadata_and_sanitization(self):
        image = bind_image(self.raw, 'f2', self.path)
        meta = image.metadata()
        self.assertEqual((meta['width'], meta['height'], meta['instance_id']), (2,1,'f2'))
        self.assertEqual(meta['image_sha256'], hashlib.sha256(self.data).hexdigest())
        self.assertEqual(meta['display_sha256'], hashlib.sha256(image.png).hexdigest())
        self.assertNotIn(b'secret', image.png)
        self.assertNotIn(str(self.path), str(meta))
        self.assertFalse(meta['verified'])
        self.assertEqual(validate_png(image.png), (2,1,image.png))
        self.assertEqual(self.path.read_bytes(), self.data)

    def test_repeated_instances_and_replacement(self):
        store = ScreenImageSet(self.raw)
        a, b = (bind_image(self.raw, key, self.path) for key in ('f1','f2'))
        store.put(a); store.put(b)
        self.path.write_bytes(png(color=2))
        replacement = bind_image(self.raw, 'f1', self.path)
        store.put(replacement)
        self.assertIs(store.get('f1'), replacement)
        self.assertIs(store.get('f2'), b)
        store.remove('f1')
        self.assertIsNone(store.get('f1'))
        self.assertIs(store.get('f2'), b)

    def test_stale_and_unknown_instance(self):
        store = ScreenImageSet(self.raw)
        with self.assertRaises(ValueError): store.put(bind_image(capture('other'), 'f2', self.path))
        with patch('archsonde.runtime.screen_image.read_png') as read:
            for key in ('missing', None, '../x'):
                with self.assertRaises(ValueError): bind_image(self.raw, key, self.path)
            read.assert_not_called()

    def test_corrupt_and_unsupported_png(self):
        for data in (b'GIF89a', self.data[:-1], self.data+b'x', png(pixels=b'\0'*10),
                     png(pixels=b'\x05'+b'\0'*8), png(pixels=b'\0'*100000),
                     png(ancillary=chunk(b'acTL', b'\0'*8)),
                     png(color=2, ancillary=chunk(b'tRNS', b'\0'*6)),
                     SIGNATURE+chunk(b'IHDR', struct.pack('>IIBBBBB', 4097,1,8,6,0,0,0)),
                     png()[:29]+bytes([png()[29]^1])+png()[30:]):
            with self.subTest(length=len(data)), self.assertRaises(ValueError): validate_png(data)

    def test_file_and_session_budgets(self):
        with self.assertRaises(ValueError): bind_image(self.raw, 'a', self.path.parent)
        with patch('archsonde.runtime.screen_image.MAX_BYTES', 20):
            with self.assertRaises(ValueError): bind_image(self.raw, 'a', self.path)
        store = ScreenImageSet(self.raw)
        a, b = (bind_image(self.raw, key, self.path) for key in ('f1','f2'))
        store.put(a)
        with patch('archsonde.runtime.screen_image.MAX_ATTACHMENTS', 1):
            store.put(a)
            with self.assertRaises(ValueError): store.put(b)
        with patch('archsonde.runtime.screen_image.MAX_TOTAL', 1):
            with self.assertRaises(ValueError): store.put(a)
        self.assertIs(store.get('f1'), a)
        self.assertIsNone(store.get('f2'))
