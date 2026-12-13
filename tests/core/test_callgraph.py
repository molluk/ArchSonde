# SPDX-License-Identifier: GPL-3.0-only
"""Регрессии обхода циклов, глубины и ограничений выдачи."""
import unittest
from archsonde.core.callgraph import hierarchy, cyclic_membership


def fixture():
    return dict(schema_version=1, complete=False, nodes=[dict(id=n) for n in 'abcd'], edges=[
        dict(source='a', target='b', kind='calls', evidence='resolved'),
        dict(source='b', target='c', kind='candidate_call', evidence='inferred'),
        dict(source='c', target='a', kind='calls', evidence='resolved'),
        dict(source='a', target='d', kind='contains')])


class HierarchyTests(unittest.TestCase):
    def test_cycle_and_evidence(self):
        r = hierarchy(fixture(), 'a', depth=10)
        self.assertEqual(len(r['nodes']), 3)
        self.assertEqual(len(r['edges']), 3)
        self.assertFalse(r['truncated'])
        self.assertIn('inferred', [e['evidence'] for e in r['edges']])
        self.assertFalse(r['source_complete'])

    def test_incoming_depth(self):
        r = hierarchy(fixture(), 'a', 'incoming', 1)
        self.assertEqual([n['id'] for n in r['nodes']], ['a', 'c'])
        self.assertEqual(len(r['edges']), 1)

    def test_limit(self):
        r = hierarchy(fixture(), 'a', depth=10, limit=2)
        self.assertTrue(r['truncated'])
        self.assertEqual(len(r['nodes']), 2)

    def test_invalid(self):
        for args in [('missing',), ('a', 'bad'), ('a', 'outgoing', 21)]:
            with self.assertRaises(ValueError):
                hierarchy(fixture(), *args)


    def test_cyclic_membership_iterative(self):
        nodes = [str(i) for i in range(20000)]
        edges = [dict(source=str(i), target=str(i+1)) for i in range(19999)]
        self.assertEqual(cyclic_membership(nodes, edges), {})
        edges.append(dict(source='19999',target='0'))
        result = cyclic_membership(nodes, edges)
        self.assertEqual(len(result),20000)
        self.assertEqual(len(set(result.values())),1)

    def test_cyclic_membership_distinct_groups(self):
        edges=[dict(source=a,target=b) for a,b in [('a','b'),('b','a'),('b','c'),('c','c'),('c','d')]]
        r=cyclic_membership('abcd',edges)
        self.assertEqual(r['a'],r['b'])
        self.assertNotEqual(r['b'],r['c'])
        self.assertNotIn('d',r)
