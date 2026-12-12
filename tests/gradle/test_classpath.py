# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archsonde.gradle.classpath import classpath_graph, load_classpath


class ClasspathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / 'project'
        self.root.mkdir()
        (self.root / 'classes').mkdir()
        (self.root / 'demo.jar').write_bytes(b'archive')
        self.manifest = self.base / 'classpath.json'

    def write(self, entries, **extra):
        self.manifest.write_text(json.dumps(dict(schema_version=1, module=':app', configuration='debugCompileClasspath', entries=entries, **extra)))

    def test_order_and_provenance(self):
        self.write([dict(path='demo.jar',kind='jar'),dict(path='classes',kind='class_dir')])
        graph = classpath_graph(self.manifest,self.root)
        nodes = [n for n in graph['nodes'] if n['kind']=='classpath_entry']
        self.assertEqual([n['name'] for n in nodes],['demo.jar','classes'])
        self.assertEqual(nodes[0]['sha256'],hashlib.sha256(b'archive').hexdigest())
        self.assertNotIn('sha256',nodes[1])
        self.assertEqual(graph['classpath_entry_count'],2)
        self.assertFalse(graph['complete'])
        self.assertNotIn(str(self.root),json.dumps(graph))
        self.assertEqual(graph,classpath_graph(self.manifest,self.root))
        self.assertTrue(all(e['evidence']=='declared' for e in graph['edges']))

    def test_allowed_extra_root_and_escape(self):
        cache = self.base/'cache'
        cache.mkdir()
        jar = cache/'lib.jar'
        jar.write_bytes(b'x')
        self.write([dict(path=str(jar),kind='jar')])
        with self.assertRaises(ValueError): load_classpath(self.manifest,self.root)
        self.assertEqual(load_classpath(self.manifest,self.root,[cache])[-1],[('jar',jar.resolve())])
        (self.root/'link.jar').symlink_to(jar)
        self.write([dict(path='link.jar',kind='jar')])
        with self.assertRaises(ValueError): load_classpath(self.manifest,self.root)

    def test_rejected_entries(self):
        for entries in ([dict(path='../demo.jar',kind='jar')], [dict(path='demo.jar',kind='aar')],
                        [dict(path='classes',kind='jar')], [dict(path='demo.jar',kind='jar')]*2,
                        [dict(path='demo.jar',kind='exe')], [dict(path='demo.jar',kind='jar',unknown=True)]):
            self.write(entries)
            with self.subTest(entries=entries), self.assertRaises(ValueError): load_classpath(self.manifest,self.root)

    def test_budget_and_schema(self):
        self.write([dict(path='demo.jar',kind='jar')])
        with patch('archsonde.gradle.classpath.MAX_ARCHIVE_BYTES', 3), self.assertRaises(ValueError):
            load_classpath(self.manifest,self.root)
        with patch('archsonde.gradle.classpath.MAX_ENTRIES', 0), self.assertRaises(ValueError):
            load_classpath(self.manifest,self.root)
        self.manifest.write_text('{"schema_version":1,"schema_version":1}')
        with self.assertRaises(ValueError): load_classpath(self.manifest,self.root)
        self.write([], extra=True)
        with self.assertRaises(ValueError): load_classpath(self.manifest,self.root)

    def test_empty_snapshot(self):
        self.write([])
        self.assertEqual(classpath_graph(self.manifest,self.root)['classpath_entry_count'],0)

    def test_component_manifest_v2(self):
        item = dict(path='demo.jar',kind='jar',component=dict(kind='module',group='example',name='demo',version='2.0'))
        data = dict(schema_version=2,module=':app',configuration='debugCompileClasspath',entries=[item])
        self.manifest.write_text(json.dumps(data))
        node = next(n for n in classpath_graph(self.manifest,self.root)['nodes'] if n['kind']=='classpath_entry')
        self.assertEqual((node['resolved_group'],node['resolved_name'],node['resolved_version']),('example','demo','2.0'))
        data['schema_version']=1
        self.manifest.write_text(json.dumps(data))
        with self.assertRaises(ValueError): load_classpath(self.manifest,self.root)
