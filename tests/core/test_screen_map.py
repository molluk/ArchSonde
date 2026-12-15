# SPDX-License-Identifier: GPL-3.0-only
from copy import deepcopy
import unittest

from archsonde.core.screen_map import screen_projection


def fixture():
    kinds = {'project': 'project', 'module': 'module_candidate', 'file': 'file',
             'activity': 'android_component', 'class': 'class', 'method': 'method',
             'tx': 'android_fragment_transaction', 'op': 'android_fragment_operation',
             'layout': 'android_layout', 'slot': 'android_fragment_slot', 'other': 'class',
             'nav': 'android_navigation_graph', 'dest': 'android_navigation_destination'}
    nodes = [dict(id=k, kind=v, name=k) for k, v in kinds.items()]
    nodes[3]['android_component_type'] = 'activity'
    edges = [dict(source=a, target=b, kind=k, evidence='inferred') for a,b,k in [
        ('project','module','contains'), ('module','file','contains'),
        ('file','activity','contains'), ('file','class','contains'),
        ('class','method','contains'), ('method','tx','contains'), ('method','op','contains'),
        ('file','other','contains'), ('activity','class','candidate_screen_class'),
        ('class','tx','candidate_screen_use_owner'), ('tx','op','screen_transaction_step'),
        ('op','slot','candidate_screen_container'), ('layout','slot','contains'),
        ('slot','layout','candidate_layout_include'), ('slot','nav','candidate_nav_host'),
        ('nav','dest','candidate_nav_start'), ('method','other','calls')]]
    return dict(schema_version=1, analysis='unified_source', nodes=nodes, edges=edges)


class ScreenMapTests(unittest.TestCase):
    def test_projection_preserves_original_evidence(self):
        g = fixture()
        before = deepcopy(g)
        out = screen_projection(g)
        self.assertEqual(g, before)
        self.assertEqual(out['view']['focus'], 'activity')
        self.assertFalse(out['complete'])
        self.assertNotIn('other', {n['id'] for n in out['nodes']})
        self.assertTrue(all(e in g['edges'] for e in out['edges']))
        self.assertTrue(any(e['kind'] == 'candidate_layout_include' for e in out['edges']))
        self.assertTrue(any(e['kind'] == 'screen_transaction_step' for e in out['edges']))

    def test_deep_xml_no_recursion(self):
        g = fixture()
        previous = 'slot'
        for i in range(40):
            key = 'deep' + str(i)
            g['nodes'].append(dict(id=key, kind='android_layout_element'))
            g['edges'].append(dict(source=previous, target=key, kind='contains'))
            previous = key
        self.assertIn('deep39', {n['id'] for n in screen_projection(g)['nodes']})

    def test_empty(self):
        self.assertEqual(screen_projection(dict(schema_version=1, nodes=[], edges=[]))['screen_map_count'], 0)

    def test_invalid(self):
        g = fixture()
        g['edges'].append(dict(source='missing', target='slot', kind='contains'))
        with self.assertRaises(ValueError):
            screen_projection(g)
        g = fixture()
        g['nodes'].append(g['nodes'][0])
        with self.assertRaises(ValueError):
            screen_projection(g)

    def test_workspace_metadata(self):
        g = fixture()
        g['projects'] = [dict(id='app', name='App')]
        g['view'] = dict(projects=['app'])
        out = screen_projection(g)
        self.assertEqual(out['projects'], g['projects'])
        self.assertEqual(out['view']['projects'], ['app'])

    def test_unlinked_activity_prefers_xml(self):
        g = fixture()
        g['edges'] = [e for e in g['edges'] if e['kind'] != 'candidate_screen_class']
        self.assertEqual(screen_projection(g)['view']['focus'], 'layout')
