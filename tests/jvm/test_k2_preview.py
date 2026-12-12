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
