# SPDX-License-Identifier: GPL-3.0-only
"""Интеграционный контракт: группы используют реальные обработчики без сети."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from archsonde.cli import main


class GroupedCliTests(unittest.TestCase):
    def test_graph_build_and_legacy_scan(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'Player.java').touch()
            with patch.dict(os.environ, {'ARCHSONDE_CONFIG_DIR': temp}):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(main(['scan', temp]), 0)
                expected = json.loads(output.getvalue())
                dest = root / 'граф.json'
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    self.assertEqual(main(['graph', 'build', temp, '--output', str(dest)]), 0)
                self.assertEqual(stdout.getvalue(), '')
                self.assertEqual(json.loads(dest.read_text(encoding='utf-8')), expected)

    @patch('archsonde.cli.dispatch.mirror')
    def test_typo_never_controls_device(self, mirror):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            main(['device', 'miror', '--serial', 'fixture', '--control'])
        self.assertEqual(exc.exception.code, 2)
        mirror.assert_not_called()

    @patch('archsonde.cli.dispatch.java_graph')
    @patch('archsonde.cli.dispatch.scan')
    def test_wrong_analyzer_option_never_executes(self, scan, java):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            main(['graph', 'build', '.', '--java-executable', '/fixture/java'])
        self.assertEqual(exc.exception.code, 2)
        scan.assert_not_called()
        java.assert_not_called()

    def test_classpath_import(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'classes').mkdir()
            manifest = root/'classpath.json'
            manifest.write_text(json.dumps(dict(schema_version=1,module=':app',configuration='debugCompileClasspath',
                entries=[dict(kind='class_dir',path='classes')])),encoding='utf-8')
            out = root/'graph.json'
            with patch.dict(os.environ, {'ARCHSONDE_CONFIG_DIR': temp}):
                self.assertEqual(main(['graph','classpath',temp,str(manifest),'--output',str(out)]),0)
            result=json.loads(out.read_text(encoding='utf-8'))
            self.assertEqual(result['classpath_entry_count'],1)
            self.assertEqual(result['analysis'],'classpath_manifest')
            self.assertNotIn(temp,json.dumps(result))

    @patch('archsonde.cli.dispatch.collect_classpath')
    def test_collect_classpath_dispatch_does_not_overwrite_snapshot(self, collect):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)/'snapshot.json'
            def fake(root, executable, module, config, destination, *, trust_build):
                self.assertTrue(trust_build)
                self.assertEqual((module,config),(':app','debugCompileClasspath'))
                destination.write_text('{"fixture":true}',encoding='utf-8')
                return {'saved':str(destination),'entry_count':0}
            collect.side_effect = fake
            with patch.dict(os.environ, {'ARCHSONDE_CONFIG_DIR': temp}), contextlib.redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(main(['graph','collect-classpath',temp,':app','debugCompileClasspath',
                    '--gradle-executable','/fixture/gradle','--output',str(output),'--trust-build']),0)
            self.assertEqual(json.loads(output.read_text()),{'fixture':True})
            self.assertEqual(json.loads(stdout.getvalue())['entry_count'],0)

    def test_classpath_reconciliation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'settings.gradle').write_text("include ':app'")
            (root/'app').mkdir()
            (root/'app/build.gradle').write_text("android { buildTypes { debug {} } }\ndependencies { implementation 'demo:lib:1' }")
            (root/'lib.jar').write_bytes(b'synthetic')
            manifest = root/'snapshot.json'
            manifest.write_text(json.dumps(dict(schema_version=2,module=':app',configuration='debugCompileClasspath',
                entries=[dict(kind='jar',path='lib.jar',component=dict(kind='module',group='demo',name='lib',version='2'))])))
            structure, output = root/'structure.json', root/'result.json'
            with patch.dict(os.environ, {'ARCHSONDE_CONFIG_DIR':temp}):
                self.assertEqual(main(['graph','gradle',temp,'--output',str(structure)]),0)
                self.assertEqual(main(['graph','classpath',temp,str(manifest),'--structure',str(structure),'--output',str(output)]),0)
            graph = json.loads(output.read_text())
            self.assertEqual(graph['classpath_match_count'],1)
            edge = next(e for e in graph['edges'] if e['kind']=='candidate_resolved_artifact')
            self.assertEqual(edge['resolution'],'different_version')

    @patch('archsonde.cli.dispatch.java_graph')
    @patch('archsonde.cli.dispatch.kotlin_graph')
    def test_source_classpath_dispatch(self, kotlin, java):
        for analyzer, handler in [('java',java),('kotlin',kotlin)]:
            handler.return_value = {'fixture':True}
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(['graph',analyzer,'src','--classpath-manifest','cp.json',
                    '--classpath-root','project','--allow-root','cache']),0)
            self.assertEqual(handler.call_args.kwargs,dict(manifest=Path('cp.json'),manifest_root=Path('project'),allowed_roots=[Path('cache')]))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(['graph','java','src','--classpath-manifest','cp.json','--class-dir','manual'])

    @patch('archsonde.cli.dispatch.java_graph')
    def test_source_variant_dispatch(self, java):
        java.return_value={'fixture':True}
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['graph','java','project','--source-module',':app','--source-variant','demoDebug']),0)
        self.assertEqual(java.call_args.kwargs,dict(source_module=':app',source_variant='demoDebug'))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(['graph','java','project','--source-module',':app'])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(['graph','build','project','--analyzer','gradle','--source-module',':app','--source-variant','demoDebug'])

    @patch('archsonde.cli.dispatch.collect_classpath')
    def test_collect_resolution_dispatch(self, collect):
        collect.return_value={'dependency_count':0}
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['graph','collect-resolution','project',':app','debugCompileClasspath',
                '--gradle-executable','gradle','--output','graph.json','--trust-build']),0)
        self.assertEqual(collect.call_args.kwargs,dict(trust_build=True,resolution_only=True))

    def test_classpath_resolution_link(self):
        from tests.gradle.test_resolution_links import fixture
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _, resolved = fixture(root)
            resolution = root/'resolution.json'
            resolution.write_text(json.dumps(resolved))
            result = root/'linked.json'
            self.assertEqual(main(['graph','classpath',temp,str(root/'cp.json'),'--resolution',str(resolution),'--output',str(result)]),0)
            graph=json.loads(result.read_text())
            self.assertEqual(graph['analysis'],'classpath_resolution')
            self.assertEqual(graph['resolution_artifact_matches'],2)

    @patch('archsonde.cli.dispatch.attribute_classpath')
    def test_symbol_attribution_dispatch(self, attribute):
        from tests.jvm.test_attribution import fixture
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            cp, source, _, manifest=fixture(root)
            src=root/'source.json';src.write_text(json.dumps(source))
            output=root/'out.json'
            attribute.return_value=cp
            self.assertEqual(main(['graph','classpath',tmp,str(manifest),'--source-graph',str(src),'--output',str(output)]),0)
            self.assertEqual(attribute.call_args.args[1],source)
            self.assertEqual(attribute.call_args.args[2],manifest)

    @patch('archsonde.cli.dispatch.kotlin_graph')
    def test_experimental_fir_dispatch(self, kotlin):
        kotlin.return_value={'fixture':True}
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['graph','kotlin','project','--experimental-fir']),0)
            self.assertEqual(kotlin.call_args.kwargs,dict(experimental_fir=True))
            self.assertEqual(main(['graph','build','project','--analyzer','kotlin','--experimental-fir']),0)
            self.assertEqual(kotlin.call_args.kwargs,dict(experimental_fir=True))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(['graph','build','project','--experimental-fir'])

    @patch('archsonde.cli.dispatch.native_graph')
    def test_jni_dispatch(self, native):
        from tests.bytecode.test_native import graph
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); src=root/'jvm.json'; src.write_text(json.dumps(graph()))
            native.return_value={'analysis':'jni_exports'}
            out=root/'jni.json'
            self.assertEqual(main(['graph','jni',str(src),'--native-library','a.so','--native-library','b.so','--output',str(out)]),0)
            self.assertEqual(native.call_args.args,(graph(),[Path('a.so'),Path('b.so')]))
            self.assertEqual(json.loads(out.read_text())['analysis'],'jni_exports')

    @patch('archsonde.cli.dispatch.android_jni_graph')
    def test_android_jni_dispatch(self, analyzer):
        analyzer.return_value={'fixture':True}
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['graph','android-jni','app.apk','--abi','arm64-v8a','--calls']),0)
        analyzer.assert_called_once_with(Path('app.apk'),'arm64-v8a',True)

    @patch('archsonde.cli.dispatch.kotlin_graph')
    def test_k2_preview_dispatch(self, kotlin):
        kotlin.return_value={'fixture':True}
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['graph','kotlin','project','--k2-preview']),0)
            self.assertEqual(kotlin.call_args.kwargs,dict(k2_preview=True))
            self.assertEqual(main(['graph','build','project','--analyzer','kotlin','--k2-preview']),0)
        for argv in (['graph','kotlin','project','--k2-preview','--experimental-fir'],
                     ['graph','build','project','--k2-preview']):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(argv)
        self.assertEqual(kotlin.call_count,2)
