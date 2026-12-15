# SPDX-License-Identifier: GPL-3.0-only
import copy
import unittest
from archsonde.core.android_screen_attributed import attach_attributed_screens


def fixture():
    p='app/src/main/java/demo/Main.java'
    s=dict(path=p,source_analysis='java_source')
    common=dict(s,line=7,offset=42,android_screen_symbol_evidence='javac_exact_screen_call')
    nodes=[dict(id='mod',kind='module_candidate',path='app',android_namespace='demo'),
           dict(id='file',kind='file',path=p,semantic_analysis='java_source'),
           dict(id='owner',kind='class',**s),dict(id='method',kind='method',**s),
           dict(id='fragment',kind='class',jvm_descriptor='Ldemo/Child;',jvm_identity_evidence='javac_exact',**s),
           dict(id='call',kind='android_fragment_operation',android_screen_resource_kind='id',android_screen_resource_name='host',
                android_screen_resource_owner='Ldemo/R;',android_screen_fragment_descriptor='Ldemo/Child;',android_screen_fragment_evidence='direct_new',**common),
           dict(id='static',kind='android_fragment_operation',android_screen_fragment_descriptor='Ldemo/Child;',android_screen_fragment_evidence='static_type',**common),
           dict(id='layout',kind='android_semantic_layout_use',android_screen_resource_kind='layout',android_screen_resource_name='main',android_screen_resource_owner='Lother/R;',**common)]
    for i,ss,mod in [('host','main','mod'),('land','main','mod'),('debug','debug','mod'),('other','main','other')]:
        nodes.append(dict(id=i,kind='android_fragment_slot',module_id=mod,source_set=ss,android_view_id='host'))
    nodes.append(dict(id='main',kind='android_layout',module_id='mod',source_set='main',android_layout_resource='main'))
    edges=[dict(source=a,target=b,kind='contains') for a,b in [('mod','file'),('owner','method'),('method','call'),('method','static'),('method','layout')]]
    return dict(analysis='unified_source',nodes=nodes,edges=edges,components=[dict(analysis='java_source',compiler_clean=True)])


class AttributedTests(unittest.TestCase):
    def test_links_and_variants(self):
        g=fixture();original=copy.deepcopy(g);r=attach_attributed_screens(g)
        es=[e for e in r['edges'] if e.get('analyzer')=='android_attributed_screens']
        self.assertEqual({e['target'] for e in es if e['kind']=='candidate_screen_container'},{'host','land'})
        self.assertEqual({e['target'] for e in es if e['kind']=='candidate_screen_fragment_class'},{'fragment'})
        n={n['id']:n for n in r['nodes']}
        self.assertEqual(n['static']['android_screen_class_status'],'static_type_only')
        self.assertEqual(n['layout']['android_screen_resource_status'],'namespace_unverified')
        self.assertEqual(g,original)
        self.assertEqual(attach_attributed_screens(r),r)

    def test_namespace_and_compiler_guard(self):
        g=fixture();g['nodes'][7]['android_screen_resource_owner']='Ldemo/R;'
        r=attach_attributed_screens(g)
        self.assertTrue(any(e['kind']=='candidate_screen_layout_resource' and e['target']=='main' for e in r['edges']))
        g['components'][0]['compiler_clean']=False
        self.assertFalse(any(e.get('analyzer')=='android_attributed_screens' for e in attach_attributed_screens(g)['edges']))

    def test_ambiguity_and_budget(self):
        g=fixture();g['nodes'].append(dict(g['nodes'][4],id='dup'))
        r=attach_attributed_screens(g)
        self.assertFalse(any(e['kind']=='candidate_screen_fragment_class' for e in r['edges']))
        from unittest.mock import patch
        with patch('archsonde.core.android_screen_attributed.MAX_TARGETS',1):
            r=attach_attributed_screens(g)
        self.assertFalse(any(e['kind']=='candidate_screen_container' for e in r['edges']))

    def test_fir_evidence_and_candidates(self):
        g=fixture()
        for n in g['nodes']:
            if n.get('path')=='app/src/main/java/demo/Main.java':
                n['path']='app/src/main/kotlin/demo/Main.kt'
            if n.get('source_analysis')=='java_source':n['source_analysis']='kotlin_source'
            if n.get('semantic_analysis')=='java_source':n['semantic_analysis']='kotlin_source'
            if n.get('android_screen_symbol_evidence')=='javac_exact_screen_call':n['android_screen_symbol_evidence']='fir_android_api_shape'
        fragment=g['nodes'][4];fragment.pop('jvm_descriptor');fragment.pop('jvm_identity_evidence')
        fragment.update(kotlin_class_id='demo/Child',kotlin_class_shape='reference',kotlin_symbol_evidence='fir_qualified_name')
        g['components'][0]['analysis']='kotlin_source'
        r=attach_attributed_screens(g)
        self.assertTrue(any(e['kind']=='candidate_screen_fragment_class' and e['target']=='fragment' for e in r['edges']))
        self.assertEqual({e['target'] for e in r['edges'] if e['kind']=='candidate_screen_container'},{'host','land'})
        g['nodes'][5]['android_screen_symbol_evidence']='javac_exact_screen_call'
        r=attach_attributed_screens(g)
        self.assertFalse(any(e['kind']=='candidate_screen_fragment_class' for e in r['edges']))


    def test_local_fir_transaction_owner(self):
        g = fixture()
        for n in g['nodes']:
            if n.get('source_analysis') == 'java_source':
                n['source_analysis'] = 'kotlin_source'
            if n.get('semantic_analysis') == 'java_source':
                n['semantic_analysis'] = 'kotlin_source'
        g['components'][0]['analysis'] = 'kotlin_source'
        g['nodes'].append(dict(id='tx', kind='android_fragment_transaction',
                               path=g['nodes'][2]['path'], source_analysis='kotlin_source',
                               line=7, offset=42, android_screen_symbol_evidence='fir_local_transaction_chain'))
        g['edges'].append(dict(source='method', target='tx', kind='contains'))
        r = attach_attributed_screens(g)
        self.assertTrue(any(e['source']=='owner' and e['target']=='tx'
                            and e['kind']=='candidate_screen_use_owner' for e in r['edges']))
        g['components'][0]['compiler_clean'] = False
        self.assertFalse(any(e['target']=='tx' and e['kind']=='candidate_screen_use_owner'
                             for e in attach_attributed_screens(g)['edges']))
