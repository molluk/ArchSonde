# SPDX-License-Identifier: GPL-3.0-only
import copy
import unittest

from archsonde.runtime.screen_source import query_runtime_source


def fixture():
    p = 'app/src/main/java/demo/Main.java'
    q = 'lib/src/main/kotlin/demo/Child.kt'
    graph = dict(schema_version=1, analysis='unified_source', nodes=[
        dict(id='app', kind='module_candidate', path='app'),
        dict(id='lib', kind='module_candidate', path='lib'),
        dict(id='file1', kind='file', path=p),
        dict(id='file2', kind='file', path=q),
        dict(id='main', kind='class', path=p, line=7, jvm_descriptor='Ldemo/Main;', jvm_identity_evidence='javac_exact'),
        dict(id='child', kind='class', path=q, line=3, kotlin_class_id='demo/Outer.Child', kotlin_class_shape='reference', kotlin_symbol_evidence='fir_qualified_name')],
        edges=[dict(source='app', target='file1', kind='contains'), dict(source='lib', target='file2', kind='contains')])
    raw = dict(schema_version=1, capture_id='test', package='demo.app', pid=1, captured_at_ms=0, instances=[
        dict(id='a', kind='activity', class_name='demo.Main', parent_id=None),
        dict(id='f1', kind='fragment', class_name='demo.Outer$Child', parent_id='a'),
        dict(id='f2', kind='fragment', class_name='demo.Outer$Child', parent_id='f1'),
        dict(id='missing', kind='fragment', class_name='other.Main', parent_id='a')])
    return graph, raw


class RuntimeSourceTests(unittest.TestCase):
    def test_exact_java_and_nested_fir(self):
        g, r = fixture(); old = copy.deepcopy((g, r))
        a = query_runtime_source(g, r, 'a'); f = query_runtime_source(g, r, 'f1'); f2 = query_runtime_source(g, r, 'f2')
        self.assertEqual(a['status'], 'unique_candidate')
        self.assertEqual((a['items'][0]['node'], a['items'][0]['module_id'], a['items'][0]['line']), ('main','app',7))
        self.assertEqual(f['items'][0]['node'], 'child')
        self.assertEqual(f['items'], f2['items'])
        self.assertNotEqual(f['instance']['id'], f2['instance']['id'])
        self.assertEqual(f['observation_sha256'], a['observation_sha256'])
        self.assertEqual(f['graph_sha256'], a['graph_sha256'])
        self.assertFalse(a['complete'])
        self.assertEqual((g,r), old)

    def test_ambiguous_and_pagination(self):
        g, r = fixture()
        g['nodes'].append(dict(g['nodes'][4], id='duplicate'))
        a = query_runtime_source(g,r,'a',limit=1); b = query_runtime_source(g,r,'a',limit=1,offset=1)
        self.assertEqual(a['status'], 'ambiguous_candidates')
        self.assertEqual(a['total'],2)
        self.assertEqual(a['next_offset'],1)
        self.assertEqual(b['items'][0]['node'],'main')
        self.assertIsNone(b['next_offset'])

    def test_no_simple_name_binary_or_unverified_identity(self):
        g,r=fixture()
        self.assertEqual(query_runtime_source(g,r,'missing')['status'],'unmatched')
        g['nodes'][4]['jvm_identity_evidence']='guess'
        self.assertEqual(query_runtime_source(g,r,'a')['status'],'unmatched')
        g['nodes'][4].update(jvm_identity_evidence='javac_exact',path='build/Main.class')
        self.assertEqual(query_runtime_source(g,r,'a')['status'],'unmatched')
        g['nodes'][4]['path']='../Main.java'
        self.assertEqual(query_runtime_source(g,r,'a')['status'],'unmatched')

    def test_workspace_visibility_and_project_namespace(self):
        g,r=fixture(); g['analysis']='workspace'; g['projects']=[{'id':'one'},{'id':'two'}]; g['view']={'projects':['one']}
        for n in g['nodes']: n['project_id']='one'
        g['nodes'].append(dict(g['nodes'][4],id='hidden',project_id='two'))
        self.assertEqual(query_runtime_source(g,r,'a')['total'],1)
        g['view']['projects'].append('two')
        self.assertEqual(query_runtime_source(g,r,'a')['total'],2)

    def test_unknown_module_and_invalid_requests(self):
        g,r=fixture(); g['edges'].append(dict(source='lib',target='file1',kind='contains'))
        row=query_runtime_source(g,r,'a')['items'][0]
        self.assertIsNone(row['module_id']); self.assertEqual(row['module_status'],'ambiguous')
        for args in ({'instance':'absent'},{'instance':'../x'},{'instance':'a','limit':True},{'instance':'a','limit':11},{'instance':'a','offset':-1}):
            with self.subTest(args=args), self.assertRaises(ValueError): query_runtime_source(g,r,**args)
        g['analysis']='binary'
        self.assertEqual(query_runtime_source(g,r,'a')['status'],'unsupported_graph')
