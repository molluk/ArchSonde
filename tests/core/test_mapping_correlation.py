# SPDX-License-Identifier: GPL-3.0-only
import hashlib
from pathlib import Path
import tempfile
import unittest
from archsonde.bytecode.mapping import annotate_mapping, parse_mapping
from archsonde.core.compare import compare
from archsonde.ui.report import render_comparison_html
from tests.core.test_kotlin_correlation import source, binary


MAPPING = 'demo.Player -> a:\n    int play-ZtHG-uU(int) -> b\n    long play-ZtHG-uU(long) -> c\n'


def graphs():
    s = dict(source(), schema_version=1, edges=[])
    s['nodes'].append(dict(s['nodes'][0], id='long', jvm_signature_candidate='(J)J'))
    b, _ = binary('android_binary')
    b.update(schema_version=1, edges=[dict(source='c', target='m', kind='contains'),
                                      dict(source='c', target='long', kind='contains')])
    b['nodes'][0]['descriptor'] = 'La;'
    b['nodes'][1]['name'] = 'b'
    b['nodes'].append(dict(b['nodes'][1], id='long', name='c', signature='(J)J'))
    return s, b


def annotate(b, mapping=MAPPING):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/'mapping.txt'
        path.write_text(mapping, encoding='utf-8')
        return annotate_mapping(b, path)


class MappingCorrelationTests(unittest.TestCase):
    def test_mangled_overloads_both_directions(self):
        s, b = graphs()
        mapped = annotate(b)
        self.assertEqual(mapped['mapping']['methods'], 2)
        for left, right, side in ((s,mapped,'right'),(mapped,s,'left')):
            report = compare(left,right)
            c = report['kotlin_binary_candidates']
            self.assertEqual(report['counts']['matched'], 0)
            self.assertEqual(c['identity_mode'], 'mapping_aliases')
            self.assertEqual(c['counts']['candidate_match'], 2)
            self.assertEqual(c['mapping_sha256'], hashlib.sha256(MAPPING.encode()).hexdigest())
            self.assertFalse(c['build_verified'])
            self.assertEqual({tuple(row[side][0]['residual_identity']) for row in c['rows']},
                             {('jvm_method','La;','b','(I)I'),('jvm_method','La;','c','(J)J')})
            self.assertTrue(all(row['resolution']=='mapping_original_identity_match' for row in c['rows']))
        self.assertEqual(b['nodes'][1]['name'], 'b')
        self.assertNotIn('original_name', b['nodes'][1])

    def test_no_residual_fallback_or_unlabelled_aliases(self):
        s,b = graphs()
        b['nodes'][0]['descriptor'] = 'Ldemo/Player;'
        b['nodes'][1]['name'] = 'play-ZtHG-uU'
        mapped = annotate(b, 'other.Player -> demo.Player:\n    int other(int) -> play-ZtHG-uU\n')
        self.assertEqual(compare(s,b)['kotlin_binary_candidates']['counts']['candidate_match'],1)
        self.assertEqual(compare(s,mapped)['kotlin_binary_candidates']['counts']['candidate_match'],0)
        s,b = graphs(); mapped = annotate(b)
        mapped['nodes'][1].pop('mapping_evidence')
        self.assertEqual(compare(s,mapped)['kotlin_binary_candidates']['counts']['candidate_match'],1)

    def test_unsupported_and_inline_mapping(self):
        s,b = graphs()
        for text in (MAPPING+'# {"id":"com.android.tools.r8.residualsignature","signature":"()V"}\n',
                     'demo.Player -> a:\n    1:1:int other(int):3:3 -> b\n    1:1:int play-ZtHG-uU(int):4:4 -> b\n'):
            c = compare(s,annotate(b,text))['kotlin_binary_candidates']
            self.assertEqual(c['counts']['candidate_match'],0)

    def test_duplicate_declarations_and_synthetic(self):
        s,b = graphs()
        b['nodes'].append(dict(b['nodes'][1],id='duplicate'))
        b['edges'].append(dict(source='c',target='duplicate',kind='contains'))
        c=compare(s,annotate(b))['kotlin_binary_candidates']
        self.assertEqual(c['counts']['ambiguous'],1)
        self.assertEqual(c['counts']['candidate_match'],1)
        s,b=graphs(); b['nodes'][1]['access']=0x1001
        self.assertEqual(compare(s,annotate(b))['kotlin_binary_candidates']['counts']['candidate_match'],1)

    def test_mapped_parameter_and_return_types(self):
        s,b=graphs(); s['nodes']=s['nodes'][:1]
        s['nodes'][0].update(jvm_signature_candidate='([Ldemo/SDK;)Ldemo/SDK;')
        b['nodes'][1]['signature']='([Lx;)Lx;'
        mapping='demo.Player -> a:\n    demo.SDK play-ZtHG-uU(demo.SDK[]) -> b\ndemo.SDK -> x:\n'
        report=compare(s,annotate(b,mapping))
        row=report['kotlin_binary_candidates']['rows'][0]
        self.assertEqual(row['status'],'candidate_match')
        self.assertEqual(row['right'][0]['residual_identity'][-1],'([Lx;)Lx;')

    def test_invalid_metadata_and_preexisting_aliases(self):
        s,b=graphs(); mapped=annotate(b); mapped['mapping']['sha256']='invalid'
        with self.assertRaises(ValueError): compare(s,mapped)
        b['nodes'][1]['original_name']='fake'
        with self.assertRaises(ValueError): annotate(b)

    def test_html_mapping_mode(self):
        s,b=graphs(); r=compare(s,annotate(b))
        html=render_comparison_html(r,str,'en')
        self.assertIn('report_mapping_aliases',html)
        self.assertIn(r['kotlin_binary_candidates']['mapping_sha256'],html)
        self.assertIn('La; · b · (I)I',html)

    def test_actual_dex_reader_and_mapping(self):
        from archsonde.bytecode.binary import binary_graph
        from tests.bytecode.test_binary import fixture
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'classes.dex'
            path.write_bytes(fixture())
            b = binary_graph(path)
            self.assertFalse(b['diagnostics'])
            s = dict(source(), schema_version=1, edges=[])
            s['nodes'][0].update(jvm_name_candidate='play', jvm_signature_candidate='()V',
                                 jvm_name_candidate_evidence='fir_ordinary_public_name',
                                 jvm_signature_candidate_evidence='fir_builtin_projection')
            mapped = annotate(b, 'demo.Player -> example.Player:\n    void play() -> play\n')
            row = compare(s,mapped)['kotlin_binary_candidates']['rows'][0]
            self.assertEqual(row['status'],'candidate_match')
            self.assertEqual(row['right'][0]['residual_identity'],
                             ['jvm_method','Lexample/Player;','play','()V'])
            self.assertEqual(mapped['artifact_sha256'],hashlib.sha256(path.read_bytes()).hexdigest())
