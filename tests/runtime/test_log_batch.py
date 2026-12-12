# SPDX-License-Identifier: GPL-3.0-only
"""Проверки независимых источников, лимитов и привязки к снимку."""
import unittest
from unittest.mock import patch
from archsonde.runtime.log_batch import inspect_batch, select_report, graph_fingerprint


def fixture():
    return {'schema_version': 1, 'nodes': [{'id':'a'}, {'id':'b'}], 'edges':[{'source':'a','target':'b'}, {'source':'b','target':'a'}]}


def report(category='player', count=1):
    return dict(errors=[dict(id=f'error:{i+1}', category=category) for i in range(count)], total_lines=count, truncated=False)


class BatchTests(unittest.TestCase):
    @patch('archsonde.runtime.log_batch.inspect_logs')
    def test_sources(self, inspect):
        inspect.side_effect=[report(),report('network')]
        r=inspect_batch(fixture(), ['a.log','b.log'])
        self.assertEqual([e['id'] for e in r['errors']], ['log:1/error:1','log:2/error:1'])
        self.assertEqual(r['total_lines'],2)
        self.assertNotIn('a.log',str(r))
        self.assertEqual(inspect.call_count,2)

    @patch('archsonde.runtime.log_batch.inspect_logs')
    def test_legacy_single(self, inspect):
        inspect.return_value=report()
        self.assertEqual(inspect_batch(fixture(), ['a'])['errors'][0]['id'],'error:1')

    @patch('archsonde.runtime.log_batch.inspect_logs')
    def test_limit(self, inspect):
        inspect.side_effect=[report(count=500),report()]
        r=inspect_batch(fixture(), ['a','b'])
        self.assertEqual(len(r['errors']),500)
        self.assertTrue(r['truncated'])
        self.assertEqual(r['total_lines'],501)

    @patch('archsonde.runtime.log_batch.inspect_logs')
    def test_selection_and_mismatch(self, inspect):
        inspect.side_effect=[report(),report('network')]
        g=fixture()
        r=inspect_batch(g,['a','b'])
        self.assertEqual(len(select_report(g,r,categories=['network'])['errors']),1)
        self.assertEqual(select_report(g,r,['log:1/error:1'])['errors'][0]['category'],'player')
        with self.assertRaises(ValueError): select_report(g,r,['missing'])
        g['edges'].reverse()
        with self.assertRaises(ValueError): select_report(g,r)

    def test_file_count(self):
        for paths in ([], ['x']*9):
            with self.assertRaises(ValueError): inspect_batch(fixture(),paths)

    def test_hash_key_order(self):
        g=fixture()
        self.assertEqual(graph_fingerprint(g),graph_fingerprint(dict(reversed(list(g.items())))))
