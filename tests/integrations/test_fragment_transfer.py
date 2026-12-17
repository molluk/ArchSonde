# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archsonde.integrations.screen_transfer import pull_fragment, export_fragment
from archsonde.runtime.fragment_transfer import MAX_TRANSFER
from tests.runtime.test_fragment_transfer import envelope
from tests.runtime.test_screen_image import capture


class FragmentAdbTests(unittest.TestCase):
    def test_exact_transfer_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'new.asf'
            with patch('archsonde.integrations.screen_transfer.tool', return_value='adb'), \
                    patch('archsonde.integrations.screen_transfer._read_bounded', return_value=envelope()) as read:
                result = export_fragment('emulator-5554','com.example','archsonde-fragment-test.asf',path)
                self.assertEqual(result['attachments'][0]['instance_id'],'f2')
                self.assertEqual(path.read_bytes(),envelope())
                with self.assertRaises(FileExistsError):
                    export_fragment('emulator-5554','com.example','archsonde-fragment-test.asf',path)
                read.assert_called_once_with(['adb','-s','emulator-5554','exec-out','run-as','com.example',
                                              'cat','files/archsonde-fragment-test.asf'],
                                             limit=MAX_TRANSFER, timeout=20)

    def test_refusal_and_failed_export(self):
        for args in (('-s','com.example','archsonde-fragment-x.asf'),
                     ('abc','com.example;id','archsonde-fragment-x.asf'),
                     ('abc','com.example','../x.asf'),
                     ('abc','com.example','archsonde-screen-x.json')):
            with patch('archsonde.integrations.screen_transfer.tool') as tool:
                with self.assertRaises(ValueError):
                    pull_fragment(*args)
                tool.assert_not_called()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'new.asf'
            raw = dict(capture(), package='com.other')
            for data in (envelope(raw), b'corrupt'):
                with patch('archsonde.integrations.screen_transfer.tool', return_value='adb'), \
                        patch('archsonde.integrations.screen_transfer._read_bounded', return_value=data):
                    with self.assertRaises(ValueError):
                        export_fragment('abc','com.example','archsonde-fragment-test.asf',path)
                    self.assertFalse(path.exists())
