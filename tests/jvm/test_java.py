# SPDX-License-Identifier: GPL-3.0-only
"""Семантические регрессии на синтетических Java-исходниках."""
import shutil
import tempfile
import unittest
from pathlib import Path
from archsonde.jvm.java import java_graph


@unittest.skipUnless(shutil.which('java'), 'JDK required')
class JavaGraphTests(unittest.TestCase):
    def analyze(self, source):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'Demo.java').write_text(source, encoding='utf-8')
            return java_graph(root)

    def test_overloads_and_calls(self):
        g = self.analyze('package demo; class Demo { void f(int x) {} void f(String x) {} void run() { f(1); f("s"); } }')
        self.assertTrue(g['compiler_clean'], g['diagnostics'])
        nodes = {n['id']: n for n in g['nodes']}
        calls = [e for e in g['edges'] if e['kind'] == 'calls' and nodes[e['source']]['name'] == 'run']
        self.assertEqual({nodes[e['target']]['jvm_signature'] for e in calls}, {'(I)V', '(Ljava/lang/String;)V'})
        self.assertTrue(all(e['line'] == 1 for e in calls))
        self.assertTrue(any(n.get('jvm_descriptor') == 'Ldemo/Demo;' for n in nodes.values()))

    def test_unresolved_and_downgrade(self):
        g = self.analyze('class Demo { void f() {} void run() { f(); missing(); } }')
        self.assertFalse(g['compiler_clean'])
        self.assertTrue(any(e['kind'] == 'unresolved_call' for e in g['edges']))
        self.assertTrue(any(e['kind'] == 'candidate_call' for e in g['edges']))
        self.assertFalse(any(e['kind'] == 'calls' for e in g['edges']))

    def test_no_fake_calls_or_project_execution(self):
        g = self.analyze('class Demo { static { throw new RuntimeException(); } void f() {} void run() { String s = "f()"; /* f(); */ Runnable r = () -> f(); } }')
        self.assertFalse(any(e['kind'] in {'calls', 'candidate_call', 'unresolved_call'} for e in g['edges']))

    def test_external_and_generic_signature(self):
        g = self.analyze('import java.util.List; class Demo<T> { T get(List<T> a) { return a.get(0); } }')
        self.assertTrue(g['compiler_clean'], g['diagnostics'])
        self.assertTrue(any(n.get('jvm_signature') == '(Ljava/util/List;)Ljava/lang/Object;' for n in g['nodes']))
        self.assertTrue(any(e.get('resolution') == 'resolved_external' for e in g['edges']))

    def test_variant_source_selection(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/'settings.gradle').write_text("include ':app', ':other'")
            for module in ('app','other'):
                (root/module).mkdir()
                (root/module/'build.gradle').write_text('android { buildTypes { debug {}; release {} } }')
            for rel,code in [('app/src/main/java/A.java','class A { void run() { new B().f(); } }'),('app/src/debug/java/B.java','class B { void f() {} }'),('app/src/release/java/B.java','class B { broken }'),('app/src/test/java/Test.java','broken'),('other/src/main/java/C.java','broken')]:
                path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(code)
            g=java_graph(root,source_module=':app',source_variant='debug')
            self.assertTrue(g['compiler_clean'],g['diagnostics'])
            self.assertEqual({n['path'] for n in g['nodes'] if n['kind']=='file'}, {'app/src/main/java/A.java','app/src/debug/java/B.java'})
            self.assertEqual(g['source_scope']['variant'],'debug')
