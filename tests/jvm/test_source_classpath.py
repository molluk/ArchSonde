# SPDX-License-Identifier: GPL-3.0-only
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from archsonde.jvm.classpath import prepare_classpath


def archive(items):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, 'w') as z:
        for name, data in items:
            z.writestr(name, data)
    return raw.getvalue()


class SourceClasspathTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.work = self.root/'stage'
        self.manifest = self.root/'cp.json'
        self.classes = self.root/'classes'
        self.classes.mkdir()
        (self.root/'one.jar').write_bytes(archive([('demo/A.class', b'\xca\xfe\xba\xbe'), ('META-INF/MANIFEST.MF', b'Class-Path: elsewhere.jar')]))
        (self.root/'two.aar').write_bytes(archive([('classes.jar',archive([('demo/B.class',b'\xca\xfe\xba\xbe')])),('libs/extra.jar',archive([('demo/C.class',b'\xca\xfe\xba\xbe')]))]))
        self.entries = [dict(kind='jar',path='one.jar'),dict(kind='class_dir',path='classes'),dict(kind='aar',path='two.aar')]

    def write(self, config='debugCompileClasspath', entries=None):
        self.manifest.write_text(json.dumps(dict(schema_version=2,module=':app',configuration=config,entries=self.entries if entries is None else entries)))

    def prepare(self, **kwargs):
        return prepare_classpath(self.root,self.work,manifest=self.manifest,**kwargs)

    def test_order_and_archive_groups(self):
        self.write()
        paths, count, records, meta = self.prepare()
        self.assertEqual(paths,[self.work/'1',self.classes,self.work/'2',self.work/'3'])
        self.assertEqual(count,1)
        self.assertEqual([r['class_count'] for r in records],[1,2])
        self.assertEqual(meta['entry_count'],3)
        self.assertFalse(meta['source_scope_verified'])
        self.assertNotIn(str(self.root),json.dumps(meta))
        self.assertFalse(any(p.name=='MANIFEST.MF' for p in self.work.rglob('*')))

    def test_manual_and_empty(self):
        paths,count,records,meta=prepare_classpath(self.root,self.work,[self.classes])
        self.assertEqual((paths,count,records,meta),([self.classes],1,[],None))
        self.write(entries=[])
        self.assertEqual(self.prepare()[0],[])

    def test_wrong_scope_or_mixed_options(self):
        self.write('debugRuntimeClasspath')
        with self.assertRaises(ValueError): self.prepare()
        self.write()
        with self.assertRaises(ValueError): self.prepare(class_dirs=[self.classes])
        with self.assertRaises(ValueError): self.prepare(libraries=[self.root/'one.jar'])
        with self.assertRaises(ValueError): prepare_classpath(self.root,self.work,manifest_root=self.root)
        self.assertFalse(self.work.exists())

    def test_archive_budget_shared(self):
        self.write()
        with patch('archsonde.jvm.libraries.MAX_JARS',2), self.assertRaises(ValueError): self.prepare()

    def test_changed_archive_rejected(self):
        self.write()
        with patch('archsonde.jvm.classpath.stage_libraries',return_value=([],[dict(sha256='wrong')],[])), self.assertRaises(ValueError): self.prepare()

    def test_separate_project_root(self):
        self.write(entries=[dict(kind='class_dir',path='classes')])
        source=self.root/'app';source.mkdir()
        paths,_,_,_=prepare_classpath(source,self.work,manifest=self.manifest,manifest_root=self.root)
        self.assertEqual(paths,[self.classes])
