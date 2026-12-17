# SPDX-License-Identifier: GPL-3.0-only
import copy
import unittest

from archsonde.ui.runtime_tree_view import RuntimeTreeView


def observation():
    rows = [dict(id='a', parent_id=None, class_name='example.A', depth=0),
            dict(id='f1', parent_id='a', class_name='example.F', depth=1),
            dict(id='f2', parent_id='a', class_name='example.F', depth=1)]
    parent = 'f1'
    for depth in range(2, 129):
        key = f'd{depth}'
        rows.append(dict(id=key, parent_id=parent, class_name='example.Nested', depth=depth))
        parent = key
    return {'instances': rows}


class RuntimeTreeViewTests(unittest.TestCase):
    def test_branch_and_absolute_depth(self):
        snapshot, view = observation(), RuntimeTreeView()
        rows, selected, expanded = view.rebuild(snapshot)
        self.assertEqual((len(rows), selected, expanded), (130, None, {'a'}))
        rows, selected, expanded = view.rebuild(snapshot, 'f1', selected='f1', expanded={'a'})
        self.assertEqual((len(rows), selected, rows[-1]['depth']), (128, 'f1', 128))
        self.assertNotIn('f2', {row['id'] for row in rows})
        self.assertEqual(expanded, {'f1'})

    def test_restore_selection_and_expand_ancestors(self):
        snapshot, view = observation(), RuntimeTreeView()
        view.rebuild(snapshot)
        view.rebuild(snapshot, 'f1', selected='f1', expanded={'a'})
        rows, selected, expanded = view.rebuild(snapshot, selected='d128', expanded={'f1'})
        self.assertEqual(selected, 'd128')
        self.assertEqual(len(expanded), 128)
        self.assertEqual(len(rows), 130)
        self.assertEqual(view.root, None)

    def test_preserve_hidden_expansion_and_reset_new_observation(self):
        snapshot, view = observation(), RuntimeTreeView()
        view.rebuild(snapshot)
        view.rebuild(snapshot, 'f2', selected='f2', expanded={'a', 'f1', 'd2'})
        _, selected, expanded = view.rebuild(snapshot, selected='f2', expanded=set())
        self.assertEqual(selected, 'f2')
        self.assertEqual(expanded, {'a', 'f1', 'd2'})
        _, selected, expanded = view.rebuild(copy.deepcopy(snapshot), selected='f2', expanded={'a', 'f1'})
        self.assertIsNone(selected)
        self.assertEqual(expanded, {'a'})

    def test_search_is_scoped_exact_instances_and_wraps(self):
        snapshot, view = observation(), RuntimeTreeView()
        view.rebuild(snapshot)
        self.assertEqual(view.next_match('EXAMPLE.F'), 'f1')
        self.assertEqual(view.next_match('example.f', 'f1'), 'f2')
        self.assertEqual(view.next_match('example.f', 'f2'), 'f1')
        view.rebuild(snapshot, 'f1', expanded={'a'})
        self.assertEqual(view.next_match('example.f', 'f1'), 'f1')
        self.assertIsNone(view.next_match('f2'))
        self.assertIsNone(view.next_match(' '))

    def test_unknown_branch_does_not_replace_state(self):
        snapshot, view = observation(), RuntimeTreeView()
        view.rebuild(snapshot)
        with self.assertRaises(ValueError):
            view.rebuild(snapshot, 'unknown')
        self.assertIs(view.snapshot, snapshot)
        self.assertEqual(len(view.rows), 130)
