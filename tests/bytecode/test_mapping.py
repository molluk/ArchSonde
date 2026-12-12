# SPDX-License-Identifier: GPL-3.0-only
"""Сопоставление точных сигнатур и отказ от угадывания inline/версии сборки."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from archsonde.bytecode.mapping import annotate_mapping, parse_mapping
from archsonde.runtime.logs import inspect_logs


MAPPING = '''demo.Player -> a:
    void play(int) -> b
    void play(long) -> c
    demo.SDK[] targets -> d
    demo.SDK start(demo.SDK[]) -> e
demo.SDK -> x:
'''


def graph():
    nodes = [dict(id='project',kind='binary_artifact'),dict(id='a',kind='class',name='La;',descriptor='La;'),dict(id='b',kind='method',name='b',signature='(I)V'),dict(id='c',kind='method',name='c',signature='(J)V'),dict(id='d',kind='field',name='d',signature='[Lx;'),dict(id='e',kind='method',name='e',signature='([Lx;)Lx;'),dict(id='x',kind='class',name='Lx;',descriptor='Lx;')]
    edges = [dict(source='project',target='a',kind='contains'),*[dict(source='a',target=i,kind='contains') for i in 'bcde'],dict(source='project',target='x',kind='contains'),dict(source='c',target='b',kind='calls')]
    return dict(schema_version=1,analysis='jvm_binary',nodes=nodes,edges=edges,complete=False)


class MappingTests(unittest.TestCase):
    def annotate(self, mapping=MAPPING, g=None):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'mapping.txt';path.write_text(mapping,encoding='utf-8')
            return annotate_mapping(g if g is not None else graph(),path)

    def test_exact_aliases_and_original_identity(self):
        g=graph();r=self.annotate(g=g);n={n['id']:n for n in r['nodes']}
        self.assertEqual(r['edges'],g['edges'])
        self.assertEqual(n['a']['descriptor'],'La;')
        self.assertEqual(n['a']['original_descriptor'],'Ldemo/Player;')
        self.assertEqual((n['b']['original_name'],n['b']['original_signature']),('play','(I)V'))
        self.assertEqual(n['c']['original_signature'],'(J)V')
        self.assertEqual(n['d']['original_signature'],'[Ldemo/SDK;')
        self.assertEqual(n['e']['original_signature'],'([Ldemo/SDK;)Ldemo/SDK;')
        self.assertNotIn('original_name',g['nodes'][1])
        self.assertFalse(r['mapping']['build_verified'])
        self.assertEqual(r['mapping']['sha256'],hashlib.sha256(MAPPING.encode()).hexdigest())
        self.assertEqual(len(r['mapping']['graph_sha256']),64)

    def test_repeated_ranges_vs_inline(self):
        r=self.annotate('demo.Player -> a:\n    1:2:void play(int):20:21 -> b\n    4:5:void play(int):30:31 -> b\n    6:6:void demo.Other.inline(long):44:44 -> c\n    6:6:void play(long):50:50 -> c\n')
        n={n['id']:n for n in r['nodes']}
        self.assertEqual(n['b']['original_name'],'play')
        self.assertNotIn('source_line',n['b'])
        self.assertNotIn('original_name',n['c'])

    def test_unknown_metadata_blocks_members(self):
        r=self.annotate(MAPPING+'    # {"id":"com.android.tools.r8.residualsignature","signature":"()V"}\n')
        self.assertTrue(r['mapping']['unsupported_metadata'])
        self.assertEqual(r['mapping']['methods'],0)
        self.assertEqual(r['mapping']['classes'],2)

    def test_ambiguous_classes_and_names(self):
        g=graph();g['nodes'].append(dict(id='duplicate',kind='class',descriptor='La;'))
        self.assertEqual(self.annotate(g=g)['mapping']['methods'],0)
        self.assertEqual(self.annotate(MAPPING+'demo.Other -> a:\n')['mapping']['methods'],0)
        r=self.annotate('demo.Player -> a:\n    void one(int) -> b\n    void two(int) -> b\n')
        self.assertEqual(r['mapping']['methods'],0)

    def test_bad_input_and_budget(self):
        for text in ('bad','    void run() -> a','demo.Player -> a:\n broken'):
            with self.subTest(text=text),self.assertRaises(ValueError): parse_mapping(text.encode())
        with patch('archsonde.bytecode.mapping.MAX_BYTES',2),self.assertRaises(ValueError): self.annotate()
        with self.assertRaises(ValueError): self.annotate(g=self.annotate())

    def test_log_aliases_are_not_confirmed_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'log.txt';g=self.annotate()
            path.write_text('ERROR VLC\n at demo.Player.play(Player.java:12)\n at a.c(SourceFile:5)',encoding='utf-8')
            error=inspect_logs(g,path)['errors'][0]
            self.assertEqual(error['candidate_ids'],['b'])
            self.assertEqual(error['node_ids'],['c'])
            self.assertEqual(error['edge_indices'],[])
            self.assertEqual(error['frames'][0]['mapping_candidates'],['b','c'])
            path.write_text('ERROR VLC\n at a.b(SourceFile:12)\n at a.c(SourceFile:5)',encoding='utf-8')
            error=inspect_logs(g,path)['errors'][0]
            self.assertEqual(error['node_ids'],['b','c'])
            self.assertEqual(error['edge_indices'],[6])
