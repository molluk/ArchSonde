# SPDX-License-Identifier: GPL-3.0-only
"""Приёмка только на явно выбранной локальной дистрибуции Kotlin 2.2.20."""
import os
from pathlib import Path
import tempfile
import unittest
from archsonde.jvm.kotlin import kotlin_graph


@unittest.skipUnless(os.getenv('ARCHSONDE_K2_HOME'), 'Explicit local Kotlin 2.2.20 required')
class K2PreviewAcceptanceTests(unittest.TestCase):
    def test_overloads_and_cross_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'A.kt').write_text('fun play(x: Int) {}\nfun play(x: Long) {}\n')
            (root/'B.kt').write_text('fun run() { play(1) }\n')
            graph=kotlin_graph(root,kotlin_home=os.environ['ARCHSONDE_K2_HOME'],k2_preview=True)
            self.assertEqual(graph['compiler_version'],'2.2.20')
            self.assertEqual(graph['compiler_frontend'],'k2_2_2_20_preview')
            self.assertTrue(graph['compiler_clean'],graph['diagnostics'])
            nodes={n['id']:n for n in graph['nodes']}
            call=next(e for e in graph['edges'] if e['kind']=='calls')
            self.assertEqual((nodes[call['target']]['path'],nodes[call['target']]['line']),('A.kt',1))
            overloads = [n for n in nodes.values() if n['kind'] == 'method' and n['name'] == 'play']
            self.assertEqual(len({n['id'] for n in overloads}), 2)
            self.assertEqual({n['kotlin_symbol_name'] for n in overloads}, {'play'})
            self.assertTrue(all(n['kotlin_symbol_evidence'] == 'fir_qualified_name' for n in overloads))
            self.assertFalse(any(n.get('jvm_identity_evidence') for n in overloads))
            self.assertFalse(list(root.rglob('*.class')))

    def test_partial_and_nested_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'A.kt').write_text('fun target() {}\nfun run() { target(); missing(); val f = { target() } }\n')
            graph=kotlin_graph(root,kotlin_home=os.environ['ARCHSONDE_K2_HOME'],k2_preview=True)
            self.assertFalse(graph['compiler_clean'])
            self.assertTrue(any(d.get('code')=='UNRESOLVED_REFERENCE' for d in graph['diagnostics']))
            self.assertEqual(sum(e['kind']=='candidate_call' for e in graph['edges']),1)
            self.assertEqual(sum(e['kind']=='unresolved_call' for e in graph['edges']),1)

    def test_java_source_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'demo').mkdir()
            (root/'demo/SDK.java').write_text(
                'package demo; public class SDK { public static void play() {} }',
                encoding='utf-8')
            (root/'App.kt').write_text('package demo\nfun run() { SDK.play() }\n', encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True)
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            nodes = {n['id']: n for n in graph['nodes']}
            calls = [e for e in graph['edges'] if e.get('resolution') == 'unindexed_target']
            self.assertTrue(any(nodes[e['target']]['name'] == 'demo.SDK.play' for e in calls))
            self.assertFalse(any(n.get('jvm_identity_evidence') for n in graph['nodes']))
            self.assertFalse(list(root.rglob('*.class')))

    def test_variant_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'settings.gradle').write_text("include ':app'", encoding='utf-8')
            (root/'app').mkdir()
            (root/'app/build.gradle').write_text('android { buildTypes { debug {}; release {} } }', encoding='utf-8')
            for rel, code in [
                ('app/src/main/kotlin/A.kt', 'fun run() { target() }'),
                ('app/src/debug/kotlin/B.kt', 'fun target() {}'),
                ('app/src/release/kotlin/B.kt', 'fun target() { missing() }'),
            ]:
                path = root/rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(code, encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True,
                                 source_module=':app', source_variant='debug')
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            self.assertEqual({n['path'] for n in graph['nodes'] if n['kind'] == 'file'},
                             {'app/src/main/kotlin/A.kt', 'app/src/debug/kotlin/B.kt'})
            nodes = {n['id']: n for n in graph['nodes']}
            call = next(e for e in graph['edges'] if e['kind'] == 'calls')
            self.assertEqual(nodes[call['target']]['path'], 'app/src/debug/kotlin/B.kt')
            self.assertFalse(list(root.rglob('*.class')))
