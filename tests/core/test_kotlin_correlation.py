# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.kotlin_correlation import correlate_k2


def source():
    return dict(analysis='kotlin_source', compiler_clean=True, compiler_version='2.2.20',
                compiler_frontend='k2_2_2_20_preview', diagnostics=[], nodes=[dict(
                    id='s', kind='method', name='play', path='Player.kt',
                    kotlin_type_evidence='fir_debug_rendering',
                    jvm_owner_candidate='Ldemo/Player;', jvm_owner_candidate_evidence='fir_declared_owner_projection',
                    jvm_name_candidate='play-ZtHG-uU', jvm_name_candidate_evidence='fir_member_value_mangling',
                    jvm_signature_candidate='(I)I', jvm_signature_candidate_evidence='fir_value_class_projection')])


def binary(mode='jvm_binary'):
    method=dict(id='m', kind='method', name='play-ZtHG-uU', signature='(I)I', access=1)
    owner=dict(id='c', kind='class', descriptor='Ldemo/Player;')
    return dict(analysis=mode, nodes=[owner,method]), {('jvm_class','Ldemo/Player;'):[owner],
        ('jvm_method','Ldemo/Player;','play-ZtHG-uU','(I)I'):[method]}


class CorrelationTests(unittest.TestCase):
    def test_jvm_and_dex_both_directions(self):
        for mode in ('jvm_binary','android_binary'):
            for side in ('left','right'):
                b, groups=binary(mode)
                r=correlate_k2(source(),b,groups,source_side=side)
                self.assertEqual(r['counts']['candidate_match'],1)
                self.assertEqual(r['rows'][0][side][0]['id'],'s')
                self.assertFalse(r['build_verified'])

    def test_partial_and_unknown_adapter(self):
        b, groups=binary()
        for extra in (dict(compiler_clean=False),dict(diagnostics=[{}]),dict(compiler_version='2.2.21')):
            self.assertIsNone(correlate_k2(dict(source(),**extra),b,groups,source_side='left'))

    def test_invalid_evidence_and_incomplete_tuple(self):
        b, groups=binary()
        for field,value in (('jvm_name_candidate_evidence','guessed'),('jvm_owner_candidate',None),
                            ('jvm_signature_candidate','(Q)V'),('jvm_identity_evidence','exact')):
            s=source(); s['nodes'][0][field]=value
            self.assertEqual(correlate_k2(s,b,groups,source_side='left')['rows'],[])

    def test_duplicate_source_or_binary_owner(self):
        b, groups=binary(); s=source()
        s['nodes'].append(dict(s['nodes'][0],id='other'))
        self.assertEqual(correlate_k2(s,b,groups,source_side='left')['counts']['ambiguous'],1)
        groups[('jvm_class','Ldemo/Player;')].append(dict(b['nodes'][0],id='other'))
        self.assertEqual(correlate_k2(source(),b,groups,source_side='left')['counts']['ambiguous'],1)

    def test_synthetic_bridge_unknown_access_and_absence(self):
        for flags in (0x1001,0x41,None):
            b, groups=binary(); b['nodes'][1]['access']=flags
            self.assertEqual(correlate_k2(source(),b,groups,source_side='left')['counts']['candidate_unmatched'],1)
        b, groups=binary(); del groups[('jvm_method','Ldemo/Player;','play-ZtHG-uU','(I)I')]
        self.assertEqual(correlate_k2(source(),b,groups,source_side='left')['counts']['candidate_unmatched'],1)

    def test_compare_keeps_candidate_counts_separate(self):
        from archsonde.core.compare import compare
        s=dict(source(),schema_version=1,edges=[])
        for mode in ('jvm_binary','android_binary'):
            b,_=binary(mode)
            b.update(schema_version=1,edges=[dict(source='c',target='m',kind='contains')])
            for left,right,side in ((s,b,'left'),(b,s,'right')):
                report=compare(left,right)
                self.assertEqual(report['counts']['matched'],0)
                candidates=report['kotlin_binary_candidates']
                self.assertEqual(candidates['counts']['candidate_match'],1)
                self.assertEqual(candidates['source_side'],side)
            b['nodes'][1].update(name='a',original_name='play-ZtHG-uU')
            self.assertEqual(compare(s,b)['kotlin_binary_candidates']['counts']['candidate_unmatched'],1)

    def test_html_candidate_section_escapes_data(self):
        from archsonde.core.compare import compare
        from archsonde.ui.report import render_comparison_html
        s=dict(source(),schema_version=1,edges=[])
        s['nodes'][0]['path']='<script>Player.kt</script>'
        b,_=binary(); b.update(schema_version=1,edges=[dict(source='c',target='m',kind='contains')])
        html=render_comparison_html(compare(s,b),str,'en')
        self.assertIn('report_kotlin_candidates',html)
        self.assertIn('status_candidate_match',html)
        self.assertIn('report_candidate_coverage',html)
        self.assertIn('report_candidate_provenance',html)
        self.assertIn(compare(s,b)['kotlin_binary_candidates']['provenance']['source_graph_sha256'],html)
        self.assertIn('&lt;script&gt;Player.kt&lt;/script&gt;',html)
        self.assertNotIn('<script>',html)
        self.assertNotIn('report_kotlin_candidates',render_comparison_html(compare(b,b),str,'en'))

    def test_coverage_counts_methods_not_identity_groups(self):
        s=source(); b, groups=binary()
        s['nodes'].append(dict(s['nodes'][0],id='duplicate'))
        s['nodes'].append(dict(s['nodes'][0],id='missing',jvm_name_candidate=None))
        s['nodes'].append(dict(id='file',kind='file',path='Player.kt'))
        b['diagnostics']=[dict(kind='class_skipped'),dict(kind='debug_metadata_skipped')]
        r=correlate_k2(s,b,groups,source_side='left')
        self.assertEqual(r['counts']['ambiguous'],1)
        self.assertEqual(r['coverage'],dict(source_methods=3,projected_methods=2,matched_methods=0,
            ambiguous_methods=2,unmatched_methods=0,unprojected_methods=1,
            unprojected_reasons={'missing_name':1},binary_declaration_skip_diagnostics=1,
            binary_declaration_coverage='known_skips'))

    def test_provenance_hashes_bind_inputs_not_build(self):
        s=source(); b, groups=binary('android_binary')
        s['nodes'].append(dict(id='f',kind='file',path='Player.kt',sha256='a'*64))
        b['nodes'].append(dict(id='dex',kind='dex',path='classes.dex',sha256='b'*64))
        b['artifact_sha256']='c'*64
        def result():
            return correlate_k2(s,b,groups,source_side='left')['provenance']
        first=result()
        self.assertFalse(first['source_build_verified'])
        self.assertEqual(first['binary_artifact_sha256'],'c'*64)
        self.assertEqual(first['kotlin_files']['hashed_count'],1)
        self.assertEqual(first['dex_entries']['count'],1)
        self.assertEqual(first,result())
        s['nodes'][1]['sha256']='d'*64
        self.assertNotEqual(first['source_graph_sha256'],result()['source_graph_sha256'])
        self.assertNotEqual(first['kotlin_files']['sha256'],result()['kotlin_files']['sha256'])
        self.assertEqual(first['binary_graph_sha256'],result()['binary_graph_sha256'])
        b['nodes'][-1]['sha256']='e'*64
        self.assertNotEqual(first['dex_entries']['sha256'],result()['dex_entries']['sha256'])
        self.assertNotEqual(first['binary_graph_sha256'],result()['binary_graph_sha256'])

    def test_incomplete_hashes_and_duplicate_paths(self):
        s=source(); b, groups=binary()
        s['nodes'] += [dict(id='f1',kind='file',path='Player.kt',sha256='a'*64),
                       dict(id='f2',kind='file',path='Player.kt',sha256='b'*64)]
        b['artifact_sha256']='invalid'
        p=correlate_k2(s,b,groups,source_side='left')['provenance']
        self.assertIsNone(p['kotlin_files']['sha256'])
        self.assertIsNone(p['binary_artifact_sha256'])
        s['nodes'][-1].update(path='Other.kt',sha256=None)
        p=correlate_k2(s,b,groups,source_side='left')['provenance']
        self.assertEqual(p['kotlin_files']['hashed_count'],1)
        self.assertIsNone(p['kotlin_files']['sha256'])
