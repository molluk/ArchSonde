# SPDX-License-Identifier: GPL-3.0-only
"""Проверки точного сопоставления JVM и отсутствия ложных связей."""
import unittest
from archsonde.workspace_links import link_calls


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

    def test_inferred_stays_inferred(self):
        g=fixture(); g['edges'][-1].update(kind='candidate_call', evidence='inferred',resolution='inferred_external')
        self.assertEqual(link_calls(g)['edges'][-1]['evidence'],'inferred')
