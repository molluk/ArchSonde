# SPDX-License-Identifier: GPL-3.0-only
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from archsonde.bytecode.artifact_snapshot import archive_snapshot


class ArtifactSnapshotTests(unittest.TestCase):
    def test_zip_and_hash_use_same_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'app.apk'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('classes.dex', b'original')
            expected = hashlib.sha256(path.read_bytes()).hexdigest()
            with archive_snapshot(path) as (snapshot, digest):
                self.assertEqual(digest, expected)
                with zipfile.ZipFile(path, 'w') as archive:
                    archive.writestr('classes.dex', b'replacement')
                with zipfile.ZipFile(snapshot) as archive:
                    self.assertEqual(archive.read('classes.dex'), b'original')
            self.assertTrue(snapshot.closed)
            self.assertNotEqual(expected, hashlib.sha256(path.read_bytes()).hexdigest())

    def test_exact_limit_and_oversize(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'app.aab'
            path.write_bytes(b'1234')
            with patch('archsonde.bytecode.artifact_snapshot.MAX_PACKAGE', 4):
                with archive_snapshot(path) as (snapshot, digest):
                    self.assertEqual(snapshot.read(), b'1234')
                    self.assertEqual(digest, hashlib.sha256(b'1234').hexdigest())
                path.write_bytes(b'12345')
                with self.assertRaises(ValueError):
                    with archive_snapshot(path):
                        self.fail('oversized snapshot exposed')

    def test_cleanup_on_parser_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'app.apk'
            path.write_bytes(b'not a zip')
            with self.assertRaises(zipfile.BadZipFile):
                with archive_snapshot(path) as (snapshot, _):
                    with zipfile.ZipFile(snapshot):
                        pass
            self.assertTrue(snapshot.closed)
