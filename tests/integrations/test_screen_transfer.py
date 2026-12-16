# SPDX-License-Identifier: GPL-3.0-only
"""Синтетический ADB-контракт и реальные локальные процессы без устройства."""
import json
import sys
import unittest
from unittest.mock import patch

from archsonde.integrations.screen_transfer import _read_bounded, pull_observation


def fixture():
    return dict(schema_version=1, capture_id='test', package='com.example', pid=1,
                captured_at_ms=0, instances=[dict(id='a', kind='activity',
                class_name='com.example.A', parent_id=None)])


class ScreenTransferTests(unittest.TestCase):
    def test_explicit_command_and_raw_schema(self):
        raw = fixture()
        with patch('archsonde.integrations.screen_transfer.tool', return_value='adb'), \
                patch('archsonde.integrations.screen_transfer._read_bounded',
                      return_value=json.dumps(raw).encode()) as read:
            self.assertEqual(pull_observation('emulator-5554', 'com.example',
                                             'archsonde-screen-test.json'), raw)
            read.assert_called_once_with(['adb', '-s', 'emulator-5554', 'exec-out', 'run-as',
                                          'com.example', 'cat', 'files/archsonde-screen-test.json'])

    def test_reject_before_process(self):
        for args in [('', 'com.example', 'archsonde-screen-x.json'),
                     ('-s', 'com.example', 'archsonde-screen-x.json'),
                     ('abc;id', 'com.example', 'archsonde-screen-x.json'),
                     ('abc', 'com.example;id', 'archsonde-screen-x.json'),
                     ('abc', 'com.example', '../x.json'),
                     ('abc', 'com.example', 'other.json'),
                     ('abc', 'com.example', 'archsonde-screen-x;id.json')]:
            with self.subTest(args=args), patch('archsonde.integrations.screen_transfer.tool') as tool:
                with self.assertRaises(ValueError):
                    pull_observation(*args)
                tool.assert_not_called()

    def test_package_mismatch_and_malformed(self):
        for data in (json.dumps(dict(fixture(), package='com.other')).encode(),
                     b'{', b'{"schema_version":1,"schema_version":1}', b'\xff'):
            with self.subTest(data=data), patch('archsonde.integrations.screen_transfer.tool',
                    return_value='adb'), patch('archsonde.integrations.screen_transfer._read_bounded',
                                              return_value=data):
                with self.assertRaises(ValueError):
                    pull_observation('abc', 'com.example', 'archsonde-screen-x.json')

    def test_bounded_success_and_nonzero(self):
        self.assertEqual(_read_bounded([sys.executable, '-c', 'print("abc", end="")'],
                                       limit=3), b'abc')
        with self.assertRaisesRegex(ValueError, 'transfer failed'):
            _read_bounded([sys.executable, '-c', 'print("abc"); raise SystemExit(1)'])

    def test_byte_budget(self):
        with self.assertRaisesRegex(ValueError, 'byte budget'):
            _read_bounded([sys.executable, '-c', 'import sys; sys.stdout.write("x"*1000000)'],
                          limit=32)

    def test_deadline_read_and_exit(self):
        for script in ('import time; time.sleep(5)',
                       'import os,time; os.close(1); time.sleep(5)'):
            with self.subTest(script=script), self.assertRaisesRegex(ValueError, 'timed out'):
                _read_bounded([sys.executable, '-c', script], timeout=0.1)
