# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archsonde.integrations.screen_capture import capture_display, capture_bundle
from archsonde.runtime.screen_image import DISPLAY_IMAGE, MAX_BYTES
from archsonde.runtime.screen_image_bundle import load_bundle, metadata
from tests.runtime.test_screen_image import capture, png


class DisplayCaptureTests(unittest.TestCase):
    def test_exact_command_and_unverified_evidence(self):
        data = png(color=2)
        with patch('archsonde.integrations.screen_capture.tool', return_value='adb'), \
                patch('archsonde.integrations.screen_capture._read_bounded', return_value=data) as read:
            image = capture_display(capture(), 'a', 'emulator-5554')
        read.assert_called_once_with(['adb', '-s', 'emulator-5554', 'exec-out', 'screencap', '-p'],
                                     limit=MAX_BYTES, timeout=20)
        self.assertEqual(image.evidence, DISPLAY_IMAGE)
        self.assertEqual(image.image_sha256, hashlib.sha256(data).hexdigest())
        self.assertFalse(image.metadata()['verified'])
        self.assertNotIn('emulator-5554', str(image.metadata()))

    def test_refusal_before_device_access(self):
        for instance, serial in (('f1','abc'), ('missing','abc'), (None,'abc'), ('a','-s'), ('a','abc;id'), ('a','')):
            with self.subTest(instance=instance, serial=serial), \
                    patch('archsonde.integrations.screen_capture.tool') as tool:
                with self.assertRaises(ValueError):
                    capture_display(capture(), instance, serial)
                tool.assert_not_called()

    def test_failure_and_bad_png(self):
        with patch('archsonde.integrations.screen_capture.tool', return_value='adb'), \
                patch('archsonde.integrations.screen_capture._read_bounded', side_effect=ValueError('timed out')):
            with self.assertRaisesRegex(ValueError, 'capture failed'):
                capture_display(capture(), 'a', 'abc')
        with patch('archsonde.integrations.screen_capture.tool', return_value='adb'), \
                patch('archsonde.integrations.screen_capture._read_bounded', return_value=b'not png'):
            with self.assertRaises(ValueError):
                capture_display(capture(), 'a', 'abc')

    def test_bundle_roundtrip_no_overwrite_and_forged_evidence(self):
        raw = capture()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'capture.json'
            with patch('archsonde.integrations.screen_capture.tool', return_value='adb'), \
                    patch('archsonde.integrations.screen_capture._read_bounded', return_value=png()) as read:
                result = capture_bundle(raw, 'a', 'abc', path)
                self.assertEqual(metadata(load_bundle(raw, path)), result)
                with self.assertRaises(FileExistsError):
                    capture_bundle(raw, 'a', 'abc', path)
                read.assert_called_once()
            original = json.loads(path.read_text())
            for field, value in (('instance_id','f1'), ('evidence','verified_device'), ('evidence',[])):
                changed = json.loads(json.dumps(original))
                changed['attachments'][0][field] = value
                path.write_text(json.dumps(changed))
                with self.subTest(field=field,value=value), self.assertRaises(ValueError):
                    load_bundle(raw, path)
