# SPDX-License-Identifier: GPL-3.0-only
"""Проверки точного сопоставления JVM и отсутствия ложных связей."""
import unittest
from archsonde.core.workspace_links import link_calls, link_language_calls


def fixture():
    nodes = [dict(id=p+':@project', kind='workspace_project', project_id=p) for p in ('app','sdk','adv')]
    nodes += [dict(id='app:run', kind='method', project_id='app'),
              dict(id='app:ref', kind='method_reference', project_id='app', original_id='external:Ldemo/SDK;->play(I)V'),
              dict(id='sdk:class', kind='class', project_id='sdk', jvm_descriptor='Ldemo/SDK;'),
              dict(id='sdk:int', kind='method', project_id='sdk', jvm_name='play', jvm_signature='(I)V'),
              dict(id='sdk:long', kind='method', project_id='sdk', jvm_name='play', jvm_signature='(J)V'),
              dict(id='adv:class', kind='class', project_id='adv', descriptor='Ldemo/SDK;'),
              dict(id='adv:int', kind='method', project_id='adv', name='play', signature='(I)V')]
    edges = [dict(source='app:@project', target='sdk:@project', kind='project_depends_on'),
             dict(source='sdk:@project', target='adv:@project', kind='project_depends_on'),
             dict(source='sdk:class', target='sdk:int', kind='contains'),
             dict(source='sdk:class', target='sdk:long', kind='contains'),
             dict(source='adv:class', target='adv:int', kind='contains'),
             dict(source='app:run', target='app:ref', kind='calls', evidence='resolved', resolution='resolved_external', line=42)]
    return dict(nodes=nodes, edges=edges, limitations=[])


class LinkTests(unittest.TestCase):
    def test_exact_overload_and_preserve(self):
        g = fixture()
        r = link_calls(g)
        self.assertEqual(r['cross_project_links']['matched'], 1)
        e = r['edges'][-1]
        self.assertEqual((e['source'],e['target'],e['kind'],e['evidence'],e['line']),('app:run','sdk:int','candidate_call','inferred',42))
        self.assertEqual(e['external_reference'],'app:ref')
        self.assertEqual(g['edges'][-1]['target'],'app:ref')
        self.assertNotIn('link_status',g['edges'][-1])

    def test_no_transitive_guess(self):
        g=fixture(); g['nodes'][6]['jvm_signature']='(D)V'
        r=link_calls(g)
        self.assertEqual(r['cross_project_links']['unmatched'],1)
        self.assertEqual(len(r['edges']),len(g['edges']))

    def test_duplicate_owner_even_one_matching_method(self):
        g=fixture(); g['edges'].append(dict(source='app:@project',target='adv:@project',kind='project_depends_on'))
        g['nodes'][-1]['signature']='(D)V'
        r=link_calls(g)
        self.assertEqual(r['cross_project_links']['ambiguous'],1)
        self.assertEqual(len(r['edges']),len(g['edges']))

    def test_binary_target(self):
        g=fixture(); g['edges'][0]['target']='adv:@project'
        r=link_calls(g)
        self.assertEqual(r['edges'][-1]['target'],'adv:int')

    def test_unresolved_name_is_not_identity(self):
        g=fixture(); g['edges'][-1]['resolution']='unresolved'; g['edges'][-1]['kind']='unresolved_call'
        self.assertEqual(len(link_calls(g)['edges']),len(g['edges']))


    def test_mixed_language_exact_identity(self):
        g=self._mixed_fixture()
        result=link_language_calls(g)
        self.assertEqual(result['cross_language_links']['matched'],1)
        linked=result['edges'][-1]
        self.assertEqual((linked['source'],linked['target'],linked['kind'],linked['evidence']),('java:run','kt:method','candidate_call','inferred'))
        self.assertEqual(result['edges'][2]['link_status'],'matched')

    def test_mixed_language_ambiguous_identity(self):
        g=self._mixed_fixture()
        g['nodes'].extend([dict(id='kt2:file',kind='file'),dict(id='kt2:class',kind='class',source_analysis='kotlin_source',jvm_descriptor='Ldemo/Api;',jvm_identity_evidence='k1_conservative'),dict(id='kt2:method',kind='method',source_analysis='kotlin_source',jvm_name='play',jvm_signature='(I)V',jvm_identity_evidence='k1_conservative')])
        g['edges'].extend([dict(source='kt2:file',target='kt2:class',kind='contains'),dict(source='kt2:class',target='kt2:method',kind='contains')])
        result=link_language_calls(g)
        self.assertEqual(result['cross_language_links']['ambiguous'],1)
        self.assertEqual(len(result['edges']),len(g['edges']))

    @staticmethod
    def _mixed_fixture():
        return dict(nodes=[dict(id='project',kind='project'),
                           dict(id='java:file',kind='file',path='Caller.java'),
                           dict(id='java:class',kind='class',source_analysis='java_source',jvm_descriptor='Ldemo/Caller;',jvm_identity_evidence='javac_exact'),
                           dict(id='java:run',kind='method',source_analysis='java_source'),
                           dict(id='java:ref',kind='method_reference',source_analysis='java_source',jvm_descriptor='Ldemo/Api;',jvm_name='play',jvm_signature='(I)V',jvm_identity_evidence='javac_exact'),
                           dict(id='kt:file',kind='file',path='Api.kt'),
                           dict(id='kt:class',kind='class',source_analysis='kotlin_source',jvm_descriptor='Ldemo/Api;',jvm_identity_evidence='k1_conservative'),
                           dict(id='kt:method',kind='method',source_analysis='kotlin_source',jvm_name='play',jvm_signature='(I)V',jvm_identity_evidence='k1_conservative')],
                    edges=[dict(source='java:file',target='java:class',kind='contains'),
                           dict(source='java:class',target='java:run',kind='contains'),
                           dict(source='java:run',target='java:ref',kind='candidate_call',resolution='resolved_external',evidence='inferred'),
                           dict(source='kt:file',target='kt:class',kind='contains'),dict(source='kt:class',target='kt:method',kind='contains')],limitations=[])


    def test_explicit_gradle_source_set_nodes_take_precedence(self):
        g=self._mixed_fixture()
        g['nodes'][1]['path']='Caller.java'
        g['nodes'][5]['path']='Api.kt'
        g['nodes'].extend([dict(id='source:main',kind='gradle_source_set',source_set='main'),
                           dict(id='source:test',kind='gradle_source_set',source_set='test')])
        g['edges'].extend([dict(source='source:main',target='java:file',kind='contains'),
                           dict(source='source:test',target='kt:file',kind='contains')])
        result=link_language_calls(g)
        self.assertEqual(result['cross_language_links']['dependency_blocked'],1)
        self.assertFalse(any(e.get('analyzer')=='mixed_source_identity' for e in result['edges']))

    def test_source_set_direction_is_conservative(self):
        g=self._mixed_fixture()
        g['nodes'][1]['path']='app/src/main/java/Caller.java'
        g['nodes'][5]['path']='sdk/src/test/kotlin/Api.kt'
        result=link_language_calls(g)
        self.assertEqual(result['cross_language_links']['dependency_blocked'],1)
        self.assertFalse(any(e.get('analyzer')=='mixed_source_identity' for e in result['edges']))
        g['nodes'][1]['path']='app/src/test/java/Caller.java'
        g['nodes'][5]['path']='sdk/src/main/kotlin/Api.kt'
        result=link_language_calls(g)
        self.assertEqual(result['cross_language_links']['matched'],1)

    def test_mixed_language_respects_direct_gradle_module_dependency(self):
        g=self._mixed_fixture()
        g['nodes'].extend([dict(id='module:app',kind='module_candidate'),dict(id='module:sdk',kind='module_candidate'),dict(id='module:unused',kind='module_candidate'),
                           dict(id='gradle:app',kind='gradle_project_path'),dict(id='gradle:sdk',kind='gradle_project_path'),dict(id='gradle:unused',kind='gradle_project_path'),
                           dict(id='kt2:file',kind='file'),dict(id='kt2:class',kind='class',source_analysis='kotlin_source',jvm_descriptor='Ldemo/Api;',jvm_identity_evidence='k1_conservative'),dict(id='kt2:method',kind='method',source_analysis='kotlin_source',jvm_name='play',jvm_signature='(I)V',jvm_identity_evidence='k1_conservative')])
        g['edges'].extend([dict(source='module:app',target='java:file',kind='contains'),
                           dict(source='module:sdk',target='kt:file',kind='contains'),
                           dict(source='module:unused',target='kt2:file',kind='contains'),
                           dict(source='gradle:app',target='module:app',kind='maps_to_candidate'),
                           dict(source='gradle:sdk',target='module:sdk',kind='maps_to_candidate'),
                           dict(source='gradle:unused',target='module:unused',kind='maps_to_candidate'),
                           dict(source='gradle:app',target='gradle:sdk',kind='candidate_depends_on',configuration='implementation'),
                           dict(source='kt2:file',target='kt2:class',kind='contains'),dict(source='kt2:class',target='kt2:method',kind='contains')])
        result=link_language_calls(g)
        self.assertEqual(result['cross_language_links']['matched'],1)
        self.assertEqual(result['cross_language_links']['ambiguous'],0)
        self.assertEqual(result['edges'][-1]['target'],'kt:method')

    def test_cross_project_kotlin_external_reference(self):
        g=fixture()
        ref=next(n for n in g['nodes'] if n['id']=='app:ref')
        ref.update(source_analysis='kotlin_source',external_identity='Ldemo/SDK;->play(I)V')
        target=next(n for n in g['nodes'] if n['id']=='sdk:int')
        target.update(source_analysis='kotlin_source',jvm_identity_evidence='k1_conservative')
        klass=next(n for n in g['nodes'] if n['id']=='sdk:class')
        klass.update(source_analysis='kotlin_source',jvm_identity_evidence='k1_conservative')
        result=link_calls(g)
        self.assertEqual(result['cross_project_links']['matched'],1)
        self.assertEqual(result['edges'][-1]['target'],'sdk:int')
        self.assertEqual(result['edges'][-1]['resolution'],'cross_project_identity')

    def test_inferred_stays_inferred(self):
        g=fixture(); g['edges'][-1].update(kind='candidate_call', evidence='inferred',resolution='inferred_external')
        self.assertEqual(link_calls(g)['edges'][-1]['evidence'],'inferred')
