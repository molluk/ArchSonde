# SPDX-License-Identifier: GPL-3.0-only
"""Проверка изоляции метаданных от локального набора и результата запроса."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import weakref

from archsonde.runtime.screen_image import ScreenImageSet, bind_image
from archsonde.runtime.screen_image_bundle import ScreenImageMetadata, metadata
from tests.runtime.test_screen_image import capture, png


class ScreenImageMetadataTests(unittest.TestCase):
    def test_frozen_without_image_reference(self):
        raw = capture()
        store = ScreenImageSet(raw)
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'private.png'
            path.write_bytes(png())
            image = bind_image(raw, 'f2', path)
        store.put(image)
        original = metadata(store)
        frozen = ScreenImageMetadata(raw, store)
        ref = weakref.ref(image)
        store.remove('f2')
        del image
        self.assertIsNone(ref())
        raw['instances'].clear()
        result = frozen.query('f2')
        self.assertEqual(result, original)
        result['attachments'][0]['width'] = -1
        self.assertEqual(frozen.query(), original)
        self.assertNotIn('png_base64', json.dumps(original))
        self.assertNotIn(str(path), json.dumps(original))

    def test_exact_filter_empty_and_unknown(self):
        raw = capture()
        store = ScreenImageSet(raw)
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'screen.png'
            path.write_bytes(png())
            store.put(bind_image(raw, 'f2', path))
        frozen = ScreenImageMetadata(raw, store)
        for instance in (None, 'a', 'f1', 'f2'):
            self.assertEqual(frozen.query(instance), metadata(store, instance))
        self.assertEqual(frozen.query('f1')['attachments'], [])
        for instance in ('missing', '../private', '', True, []):
            with self.subTest(instance=instance), self.assertRaises(ValueError):
                frozen.query(instance)
        with self.assertRaises(ValueError):
            ScreenImageMetadata(capture('other'), store)
        self.assertEqual(ScreenImageMetadata(raw, ScreenImageSet(raw)).query()['attachments'], [])
