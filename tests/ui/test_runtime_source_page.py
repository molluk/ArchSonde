# SPDX-License-Identifier: GPL-3.0-only
import unittest

from archsonde.ui.runtime_source_page import RuntimeSourcePage


class RuntimeSourcePageTests(unittest.TestCase):
    def setUp(self):
        self.graph = dict(analysis='java_source')
        self.raw = {'capture_id': 'test'}
        self.page = RuntimeSourcePage(('f2', 'runtime-source', self.graph, self.raw, 0),
                                     dict(instance={'id':'f2'}, items=[{'node':'a'}, {'node':'b'}], next_offset=2))

    def test_explicit_selection(self):
        for node in (None, '', 'outside', 1):
            self.assertIsNone(self.page.preview_request(self.graph, self.raw, node, None, 'screens'))
        self.assertEqual(self.page.preview_request(self.graph, self.raw, 'b', None, 'screens'),
                         (None, 'runtime-source-preview', self.graph, 'b', 'screens', self.raw))

    def test_live_root_only(self):
        for mode in ('snapshot', 'catalog', 'demo'):
            self.assertIsNone(self.page.preview_request(self.graph, self.raw, 'a', ('/selected', mode), 'screens')[0])
        self.assertEqual(self.page.preview_request(self.graph, self.raw, 'a', ('/selected', 'java'), 'screens')[0], '/selected')
        self.graph['projects'] = [{'id':'one'}]
        self.assertIsNone(self.page.preview_request(self.graph, self.raw, 'a', ('/selected', 'java'), 'screens')[0])

    def test_page_and_stale_context(self):
        self.assertEqual(self.page.page_request(self.graph, self.raw, 2), ('f2','runtime-source',self.graph,self.raw,2))
        for offset in (None, True, -1, 3):
            self.assertIsNone(self.page.page_request(self.graph,self.raw,offset))
        for graph, raw in ((dict(self.graph),self.raw),(self.graph,dict(self.raw)),(self.graph,None)):
            self.assertIsNone(self.page.page_request(graph,raw,2))
            self.assertIsNone(self.page.preview_request(graph,raw,'a',None,'screens'))

    def test_wrong_instance(self):
        with self.assertRaises(ValueError):
            RuntimeSourcePage(('f3','runtime-source',self.graph,self.raw,0),self.page.result)
