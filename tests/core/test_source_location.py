# SPDX-License-Identifier: GPL-3.0-only
import hashlib
from pathlib import Path
import tempfile
import unittest

from archsonde.core.source_location import source_location, read_source, relative_source, MAX_FILE


def fixture(data=None):
    file = dict(id='f', kind='file', path='app/Main.kt')
    if data is not None:
        file['sha256'] = hashlib.sha256(data).hexdigest()
    return dict(schema_version=1, analysis='kotlin_source', nodes=[file,
                dict(id='m', kind='method', path='app/Main.kt', line=25, evidence='resolved')], edges=[])


class SourceLocationTests(unittest.TestCase):
    def test_coordinates(self):
        g = fixture(b'x')
        result = source_location(g, 'm')
        self.assertEqual((result['file_id'], result['line'], result['status']), ('f', 25, 'hash_available'))
        self.assertNotIn('text', result)
        with self.assertRaises(ValueError):
            source_location(g, 'missing')

    def test_unsafe_paths(self):
        for path in ('../a.kt', '/a.kt', 'C:/a.kt', 'a\\b.kt', 'a//b.kt', '.git/x.kt', 'a/./b.kt', 'a.txt', 'x\n.kt'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                relative_source(path)
        self.assertEqual(relative_source('app/Экран 1.kt'), 'app/Экран 1.kt')

    def test_project_identity_and_ambiguity(self):
        g = fixture(b'x')
        g['nodes'][0]['project_id'] = g['nodes'][1]['project_id'] = 'a'
        g['nodes'].append(dict(g['nodes'][0], id='other', project_id='b'))
        self.assertEqual(source_location(g, 'm')['file_id'], 'f')
        g['nodes'].append(dict(g['nodes'][0], id='duplicate'))
        self.assertEqual(source_location(g, 'm')['status'], 'ambiguous')

    def test_preview_hash_and_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'app/Main.kt'
            p.parent.mkdir()
            data = '\n'.join('line '+str(i) for i in range(1, 61)).encode()
            p.write_bytes(data)
            g = fixture(data)
            r = read_source(g, 'm', tmp)
            self.assertEqual((r['preview_status'], r['start_line'], r['end_line'], r['selected_line']), ('hash_match', 5, 45, 25))
            self.assertIn('line 25', r['text'])
            p.write_bytes(b'changed')
            r = read_source(g, 'm', tmp)
            self.assertEqual(r['preview_status'], 'changed')
            self.assertNotIn('text', r)
            r = read_source(fixture(), 'm', tmp)
            self.assertEqual(r['preview_status'], 'unverified')
            self.assertIsNone(r['selected_line'])

    def test_refuse_symlinks_and_oversized(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'root'
            root.mkdir()
            other = Path(tmp)/'other'
            other.mkdir()
            (other/'Main.kt').write_text('private')
            (root/'app').symlink_to(other, target_is_directory=True)
            with self.assertRaises(OSError):
                read_source(fixture(), 'm', root)
            (root/'app').unlink()
            (root/'app').mkdir()
            p = root/'app/Main.kt'
            p.symlink_to(other/'Main.kt')
            with self.assertRaises(OSError):
                read_source(fixture(), 'm', root)
            p.unlink()
            p.write_bytes(b'x'*(MAX_FILE+1))
            with self.assertRaises(ValueError):
                read_source(fixture(), 'm', root)

    def test_no_implicit_snapshot_or_workspace_preview(self):
        g = fixture()
        g['projects'] = [{'id':'a'}]
        with self.assertRaises(ValueError):
            read_source(g, 'm', '/not-used')
        del g['projects']
        g['nodes'].pop(0)
        self.assertEqual(source_location(g, 'm')['status'], 'not_indexed')
        with self.assertRaises(ValueError):
            read_source(g, 'm', '/not-used')
