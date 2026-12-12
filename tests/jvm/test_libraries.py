# SPDX-License-Identifier: GPL-3.0-only
"""Проверки архивных библиотек, ограничений и атрибуции javac."""
import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from archsonde.jvm.libraries import stage_libraries
from archsonde.jvm.java import java_graph


def jar_bytes(items):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, 'w') as z:
        for name, content in items:
            z.writestr(name, content)
    return raw.getvalue()


class LibraryTests(unittest.TestCase):
    def test_aar_nested_and_manifest_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / 'sdk.aar'
            path.write_bytes(jar_bytes([('classes.jar', jar_bytes([('a/A.class', b'\xca\xfe\xba\xbe'), ('META-INF/MANIFEST.MF', b'Class-Path: https://example.invalid/x.jar')])), ('libs/adv.jar', jar_bytes([('b/B.class', b'\xca\xfe\xba\xbe')])), ('AndroidManifest.xml', b'ignored')]))
            dirs, records = stage_libraries([path], root/'stage')
            self.assertEqual(len(dirs), 2)
            self.assertEqual(records[0]['class_count'], 2)
            self.assertEqual(len(records[0]['sha256']), 64)
            self.assertEqual(sorted(p.name for d in dirs for p in d.rglob('*') if p.is_file()), ['A.class', 'B.class'])

    def test_unsafe_and_multi_release(self):
        for name in ('../Escape.class', '/Escape.class', 'C:/Escape.class', 'a\\Escape.class', 'CON.class', 'META-INF/versions/17/a/A.class'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); path = root/'x.jar'
                path.write_bytes(jar_bytes([(name,b'\xca\xfe\xba\xbe')]))
                with self.assertRaises(ValueError): stage_libraries([path],root/'stage')

    def test_duplicate_across_archives(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); a=root/'a.jar'; b=root/'b.jar'
            a.write_bytes(jar_bytes([('demo/A.class',b'\xca\xfe\xba\xbe')]))
            b.write_bytes(jar_bytes([('demo/a.class',b'\xca\xfe\xba\xbe')]))
            with self.assertRaises(ValueError): stage_libraries([a,b],root/'stage')

    def test_budget_and_invalid_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); path=root/'x.jar'
            path.write_bytes(jar_bytes([('A.class',b'bad')]))
            with self.assertRaises(ValueError): stage_libraries([path],root/'stage')
            with patch('archsonde.jvm.libraries.MAX_ARCHIVE', 8), self.assertRaises(ValueError):
                stage_libraries([path],root/'other')
            path.write_bytes(jar_bytes([('A.class',b'\xca\xfe\xba\xbe')]))
            with patch('archsonde.jvm.libraries.MAX_BYTES', 3), self.assertRaises(ValueError):
                stage_libraries([path],root/'third')

    @unittest.skipUnless(shutil.which('java') and shutil.which('javac'), 'JDK required')
    def test_real_javac_jar_and_aar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); classes=root/'classes'; classes.mkdir(); app=root/'app'; app.mkdir()
            source=root/'SDK.java'; source.write_text('package demo; public class SDK { public static void play(int x) {} public static void play(long x) {} }',encoding='utf-8')
            subprocess.run(['javac','-proc:none','-d',str(classes),str(source)],check=True,timeout=30)
            raw=jar_bytes([('demo/SDK.class',(classes/'demo/SDK.class').read_bytes()),('META-INF/MANIFEST.MF',b'Manifest-Version: 1.0\nClass-Path: nonexistent.jar\n')])
            (app/'App.java').write_text('package demo; class App { void run() { SDK.play(1); } }',encoding='utf-8')
            jar=root/'sdk lib.jar'; jar.write_bytes(raw)
            aar=root/'sdk.aar'; aar.write_bytes(jar_bytes([('classes.jar',raw)]))
            for archive in (jar,aar):
                g=java_graph(app,libraries=[archive])
                self.assertTrue(g['compiler_clean'],g['diagnostics'])
                self.assertTrue(any(n['id']=='external:Ldemo/SDK;->play(I)V' for n in g['nodes']))
                self.assertEqual(g['libraries'][0]['class_count'],1)

    @unittest.skipUnless(shutil.which('java') and shutil.which('javac'), 'JDK required')
    def test_real_java_snapshot_classpath(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);classes=root/'classes';classes.mkdir();app=root/'app';app.mkdir()
            src=root/'SDK.java';src.write_text('package demo; public class SDK { public static void play(int x) {} }')
            subprocess.run(['javac','-proc:none','-d',str(classes),str(src)],check=True,timeout=30)
            (root/'sdk.jar').write_bytes(jar_bytes([('demo/SDK.class',(classes/'demo/SDK.class').read_bytes())]))
            (app/'App.java').write_text('package demo; class App { void run() { SDK.play(1); } }')
            manifest=root/'cp.json';manifest.write_text(json.dumps(dict(schema_version=1,module=':app',
                configuration='debugCompileClasspath',entries=[dict(kind='jar',path='sdk.jar')])))
            g=java_graph(app,manifest=manifest,manifest_root=root)
            self.assertTrue(g['compiler_clean'],g['diagnostics'])
            self.assertTrue(any(n['id']=='external:Ldemo/SDK;->play(I)V' for n in g['nodes']))
            self.assertEqual(g['classpath_snapshot']['configuration'],'debugCompileClasspath')

    @unittest.skipUnless(shutil.which('java') and shutil.which('javac'), 'JDK required')
    def test_real_java_symbol_attribution(self):
        import json
        from archsonde.gradle.classpath import classpath_graph
        from archsonde.jvm.attribution import attribute_classpath
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);classes=root/'classes';classes.mkdir();app=root/'app';app.mkdir()
            src=root/'SDK.java';src.write_text('package demo; public class SDK { public static void play(int x) {} }')
            subprocess.run(['javac','-proc:none','-d',str(classes),str(src)],check=True,timeout=30)
            (root/'sdk.jar').write_bytes(jar_bytes([('demo/SDK.class',(classes/'demo/SDK.class').read_bytes())]))
            (app/'App.java').write_text('package demo; class App { void run() { SDK.play(1); } }')
            manifest=root/'cp.json';manifest.write_text(json.dumps(dict(schema_version=1,module=':app',
                configuration='debugCompileClasspath',entries=[dict(kind='jar',path='sdk.jar')])))
            source=java_graph(app,manifest=manifest,manifest_root=root)
            result=attribute_classpath(classpath_graph(manifest,root),source,manifest,root)
            self.assertTrue(any(e['kind']=='candidate_symbol_artifact' and 'Ldemo/SDK;->play(I)V' in e['source'] for e in result['edges']))
            self.assertEqual(result['symbol_artifact_matches'],1)
