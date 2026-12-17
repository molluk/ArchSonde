# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.ui.runtime_canvas_layout import RuntimeCanvasLayout, MAX_CARDS, CARD_W, CARD_H


def row(key, parent=None, depth=0):
    return dict(id=key, parent_id=parent, depth=depth, class_name='example.Same', kind='activity' if parent is None else 'fragment')


class RuntimeCanvasLayoutTests(unittest.TestCase):
    def test_stable_positions_and_disclosure(self):
        layout = RuntimeCanvasLayout({'instances': [row('a'), row('b','a',1), row('c','a',1), row('d','b',2)]})
        cards, edges = layout.project(None, {'a'})
        self.assertEqual(set(edges), {('a','b'),('a','c')})
        before = dict((k,p) for k,p,_ in cards)
        cards, edges = layout.project(None, {'a','b'})
        self.assertEqual(dict((k,p) for k,p,_ in cards if k in before), before)
        self.assertIn(('b','d'), edges)
        self.assertGreaterEqual(layout.positions['c'][0]-layout.positions['b'][0], CARD_W)
        self.assertGreaterEqual(layout.positions['d'][1]-layout.positions['b'][1], CARD_H)

    def test_deep_selected_path(self):
        rows = [row('n0')] + [row(f'n{i}', f'n{i-1}', i) for i in range(1,129)]
        cards, edges = RuntimeCanvasLayout({'instances': rows}).project(None, set(), 'n128')
        self.assertEqual((len(cards),len(edges)),(129,128))
        self.assertEqual(cards[-1][0], 'n128')

    def test_wide_budget_and_selected_child(self):
        rows = [row('a')] + [row(f'n{i}', 'a', 1) for i in range(4095)]
        layout = RuntimeCanvasLayout({'instances': rows})
        cards, edges = layout.project(None, {'a'}, 'n4094')
        self.assertEqual(len(cards), MAX_CARDS)
        self.assertIn('n4094', {k for k,_,_ in cards})
        self.assertEqual(cards[0][2], 4096-MAX_CARDS)
        self.assertEqual(len(edges), MAX_CARDS-1)

    def test_branch_and_foreign_selection(self):
        layout = RuntimeCanvasLayout({'instances': [row('a'),row('b'),row('c','a',1),row('d','b',1)]})
        cards, edges = layout.project('a', {'a','b'}, 'd')
        self.assertEqual({k for k,_,_ in cards},{'a','c'})
        self.assertEqual(edges,(('a','c'),))
        with self.assertRaises(ValueError): layout.project('unknown',set())

    def test_empty_and_multiple_roots(self):
        self.assertEqual(RuntimeCanvasLayout({'instances': []}).project(None,set()),((),()))
        layout = RuntimeCanvasLayout({'instances': [row('a'),row('b')]})
        cards, edges = layout.project(None,set())
        self.assertEqual(len(cards),2)
        self.assertFalse(edges)
        self.assertGreaterEqual(layout.positions['b'][0]-layout.positions['a'][0], CARD_W)
