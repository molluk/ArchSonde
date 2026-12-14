# SPDX-License-Identifier: GPL-3.0-only
import copy
import unittest
from archsonde.core.android_screen_links import attach_screen_links
from archsonde.gradle.android_screen_uses import layout_uses
from archsonde.gradle.analyzer import tokens


def fixture():
    p='app/src/main/java/demo/Main.java'
    q='app/src/main/kotlin/demo/Child.kt'
    nodes=[
        dict(id='module',kind='module_candidate',path='app'),
        dict(id='f',kind='file',path=p,semantic_analysis='java_source'),
        dict(id='k',kind='file',path=q,semantic_analysis='kotlin_source'),
        dict(id='a',kind='android_component',android_component_type='activity',android_component_class='demo.Main',module_id='module',source_set='main'),
        dict(id='slot',kind='android_fragment_slot',android_fragment_class='demo.Child',module_id='module',source_set='main'),
        dict(id='c',kind='class',path=p,source_analysis='java_source',jvm_descriptor='Ldemo/Main;',jvm_identity_evidence='javac_exact'),
        dict(id='child',kind='class',path=q,source_analysis='kotlin_source',kotlin_class_id='demo/Child',kotlin_class_shape='reference',kotlin_symbol_evidence='fir_qualified_name'),
        dict(id='m',kind='method',path=p,source_analysis='java_source'),
        dict(id='ref',kind='method_reference',source_analysis='java_source',jvm_descriptor='Landroid/app/Activity;',jvm_name='setContentView',jvm_signature='(I)V',jvm_identity_evidence='javac_exact'),
        dict(id='use',kind='android_layout_use',path=p,line=8,android_screen_api='setContentView',module_id='module',source_set='main')]
    edges=[dict(source=a,target=b,kind='contains') for a,b in [('module','f'),('module','k'),('c','m')]]
    edges.append(dict(source='m',target='ref',kind='calls',path=p,line=8,evidence='resolved'))
    return dict(analysis='unified_source',nodes=nodes,edges=edges,
                components=[dict(analysis=a,compiler_clean=True) for a in ('java_source','kotlin_source')])


class ScreenLinkTests(unittest.TestCase):
    def test_unique_class_and_api_candidates(self):
        g=fixture();old=copy.deepcopy(g);r=attach_screen_links(g)
        links=[e for e in r['edges'] if e.get('analyzer')=='android_screen_links']
        self.assertEqual({(e['source'],e['target']) for e in links},{('a','c'),('slot','child'),('c','use')})
        self.assertTrue(all(e['evidence']=='inferred' for e in links))
        self.assertEqual(g,old)
        self.assertEqual(attach_screen_links(r),r)

    def test_ambiguity_and_unclean(self):
        g=fixture();g['nodes'].append(dict(g['nodes'][5],id='duplicate'))
        g['edges'].append(dict(g['edges'][-1]))
        r=attach_screen_links(g);n={n['id']:n for n in r['nodes']}
        self.assertEqual(n['a']['android_screen_class_status'],'ambiguous_class')
        self.assertEqual(n['use']['android_screen_owner_status'],'ambiguous_call')
        g=fixture();g['components'][0]['compiler_clean']=False
        r=attach_screen_links(g);n={n['id']:n for n in r['nodes']}
        self.assertEqual(n['a']['android_screen_class_status'],'unmatched_class')
        self.assertEqual(n['use']['android_screen_owner_status'],'unmatched_call')

    def test_wrong_signature_and_module(self):
        g=fixture();g['nodes'][8]['jvm_signature']='(Landroid/view/View;)V'
        g['nodes'][3]['module_id']='other'
        r=attach_screen_links(g);n={n['id']:n for n in r['nodes']}
        self.assertEqual(n['a']['android_screen_class_status'],'unmatched_class')
        self.assertEqual(n['use']['android_screen_owner_status'],'unmatched_call')

    def test_lexical_limits(self):
        text='// setContentView(R.layout.comment)\nsetContentView(R.layout.main);\n inflater.inflate(R.layout.child, parent, false);\nsetContentView(R.layout.main + 1);\nsetContentView(android.R.layout.main);\nsetContentView(\nR.layout.main);\n"setContentView(R.layout.fake)"'
        self.assertEqual(list(layout_uses(tokens(text,source=True))),[('setContentView','main',2),('inflate','child',3)])
