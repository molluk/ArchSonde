# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.compare import compare
from archsonde.ui.report import render_html


def graph(mode, prefix, names=('play',), duplicate=False):
    binary = mode in {'android_binary', 'jvm_binary'}
    nodes, edges = [], []
    for i in range(2 if duplicate else 1):
        owner = prefix + str(i)
        nodes.append(dict(id=owner, kind='class', name='Player', **{('descriptor' if binary else 'jvm_descriptor'): 'Lexample/Player;'}))
        for j, name in enumerate(names):
            mid = owner + str(j) + 'method'
            fields = dict(signature='(I)V') if binary else dict(jvm_name=name, jvm_signature='(I)V')
            nodes.append(dict(id=mid, kind='method', name=name, **fields))
            edges.append(dict(source=owner, target=mid, kind='contains'))
    return dict(schema_version=1, analysis=mode, nodes=nodes, edges=edges)


class CompareTests(unittest.TestCase):
    def test_cross_mode(self):
        r = compare(graph('source', 'a'), graph('android_binary', 'b'))
        self.assertEqual(r['counts']['matched'], 2)
        self.assertIn('not equivalent', r['limitations'][0])

    def test_signature(self):
        right = graph('android_binary', 'b')
        right['nodes'][1]['signature'] = '(J)V'
        r = compare(graph('source', 'a'), right)
        self.assertEqual(r['counts'], dict(matched=1, ambiguous=0, left_only=1, right_only=1))

    def test_duplicate(self):
        r = compare(graph('source', 'a'), graph('android_binary', 'b', duplicate=True))
        self.assertEqual(r['counts']['ambiguous'], 2)

    def test_duplicate_owner(self):
        right = graph('android_binary', 'b', duplicate=True)
        right['nodes'].pop()
        right['edges'].pop()
        r = compare(graph('source', 'a'), right)
        self.assertEqual(r['counts']['ambiguous'], 2)

    def test_uncomparable(self):
        left = graph('source', 'a')
        del left['nodes'][0]['jvm_descriptor']
        r = compare(left, graph('android_binary', 'b'))
        self.assertEqual(len(r['uncomparable']['left']), 2)
        self.assertEqual(r['counts']['matched'], 0)

    def test_dangling(self):
        left = graph('source', 'a')
        left['edges'][0]['source'] = 'unknown'
        with self.assertRaises(ValueError):
            compare(left, graph('android_binary', 'b'))

    def test_html_escapes(self):
        right = graph('android_binary', 'b', ('<script>alert(1)</script>',))
        html = render_html(compare(graph('source', 'a'), right))
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)
        self.assertIn('Content-Security-Policy', html)

    def test_same_mode_structure(self):
        g = dict(schema_version=1, analysis='inventory', nodes=[dict(id='file:A.kt', kind='file', name='A.kt')], edges=[])
        self.assertEqual(compare(g, g)['counts']['matched'], 1)

    def test_jvm_binary_cross_mode(self):
        for mode in ('source', 'android_binary'):
            r = compare(graph(mode, 'a'), graph('jvm_binary', 'b'))
            self.assertEqual(r['counts']['matched'], 2)

    def test_jvm_binary_duplicate_owner(self):
        r = compare(graph('source', 'a'), graph('jvm_binary', 'b', duplicate=True))
        self.assertEqual(r['counts']['ambiguous'], 2)
