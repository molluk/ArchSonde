# SPDX-License-Identifier: GPL-3.0-only
"""Проверка совместимости JVM-производителя и Python-импортёра."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from archsonde.runtime.screen_import import load_observation
from archsonde.runtime.screen_snapshot import query_snapshot

ROOT = Path(__file__).resolve().parents[2]
SDK = ROOT / 'sdk/android-screen'


class ScreenSdkTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'JDK required')
    def test_java_to_python(self):
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run([shutil.which('javac'), '-encoding', 'UTF-8', '--release', '8', '-d', directory,
                            str(SDK / 'src/main/java/io/archsonde/screen/ScreenObservation.java'),
                            str(SDK / 'checks/ScreenObservationTest.java')],
                           check=True, capture_output=True, timeout=60)
            result = subprocess.run([shutil.which('java'), '-cp', directory,
                                     'io.archsonde.screen.ScreenObservationTest'],
                                    check=True, capture_output=True, timeout=30)
            self.assertIn(b'10/10 ScreenObservation checks PASS', result.stderr)
            snapshot = Path(directory) / 'observation.json'
            snapshot.write_bytes(result.stdout)
            raw = load_observation(snapshot)
            self.assertEqual(len(raw['instances']), 26)
            branch = query_snapshot(raw, root='n2')
            self.assertEqual(branch['total'], 25)
            self.assertEqual(branch['items'][-1]['depth'], 25)
            self.assertFalse(branch['complete'])

    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'JDK required')
    def test_selected_fragment_identity_to_python(self):
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run([shutil.which('javac'), '-encoding', 'UTF-8', '--release', '8', '-d', directory,
                            str(SDK / 'src/main/java/io/archsonde/screen/ScreenObservation.java'),
                            str(SDK / 'checks/ScreenSelectionTest.java')],
                           check=True, capture_output=True, timeout=60)
            result = subprocess.run([shutil.which('java'), '-cp', directory,
                                     'io.archsonde.screen.ScreenSelectionTest'],
                                    check=True, capture_output=True, timeout=30)
            self.assertIn(b'8/8 ScreenSelection checks PASS', result.stderr)
            instance, data = result.stdout.splitlines()
            snapshot = Path(directory) / 'observation.json'
            snapshot.write_bytes(data)
            selected = query_snapshot(load_observation(snapshot), root=instance.decode('ascii'))
            self.assertEqual(selected['total'], 1)
            self.assertEqual(selected['items'][0]['parent_id'], 'n2')
            self.assertEqual(selected['items'][0]['depth'], 2)
            self.assertEqual(selected['items'][0]['kind'], 'fragment')

    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'JDK required')
    def test_fragment_transfer_java_to_python(self):
        from archsonde.runtime.fragment_transfer import decode_transfer
        from archsonde.runtime.screen_image import SDK_IMAGE
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run([shutil.which('javac'), '-encoding', 'UTF-8', '--release', '8', '-d', directory,
                            str(SDK / 'src/main/java/io/archsonde/screen/FragmentTransfer.java'),
                            str(SDK / 'checks/FragmentTransferTest.java')],
                           check=True, capture_output=True, timeout=60)
            result = subprocess.run([shutil.which('java'), '-Djava.awt.headless=true', '-cp', directory,
                                     'io.archsonde.screen.FragmentTransferTest'],
                                    check=True, capture_output=True, timeout=30)
            self.assertIn(b'2/2 FragmentTransfer input checks PASS', result.stderr)
            raw, store = decode_transfer(result.stdout)
            self.assertEqual(raw['capture_id'], 'test')
            image = store.get('f2')
            self.assertEqual((image.width, image.height, image.evidence), (2,1,SDK_IMAGE))
            self.assertIsNone(store.get('f1'))
