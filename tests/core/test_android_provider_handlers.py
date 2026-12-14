# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.android_provider_handlers import attach_provider_handlers, SIGNATURES


def fixture():
    nodes = [dict(id='r',kind='android_provider_request',project_id='sender',android_api='query',android_provider_link_status='provider_candidate'),
             dict(id='p',kind='android_component',project_id='receiver',android_component_type='provider',android_component_class='demo.Provider'),
             dict(id='manifest',kind='android_manifest',project_id='receiver',source_set='main',module_id='app',path='app/src/main/AndroidManifest.xml'),
             dict(id='c',kind='class',project_id='receiver',path='app/src/main/java/demo/Provider.java',jvm_descriptor='Ldemo/Provider;')]
    edges = [dict(source='r',target='p',kind='interaction_android_content_provider',analyzer='workspace_android_provider'),
             dict(source='manifest',target='p',kind='contains')]
    for i,sig in enumerate(sorted(SIGNATURES['query'])):
        nodes.append(dict(id=f'q{i}',kind='method',name='query',project_id='receiver',path=nodes[3]['path'],jvm_signature=sig))
        edges.append(dict(source='c',target=f'q{i}',kind='contains'))
    nodes.append(dict(id='d',kind='method',name='delete',project_id='receiver',path=nodes[3]['path'],jvm_signature=sorted(SIGNATURES['delete'])[0]))
    edges.append(dict(source='c',target='d',kind='contains'))
    return dict(nodes=nodes,edges=edges)


class HandlerTests(unittest.TestCase):
    def test_operation_only(self):
        g=fixture();r=attach_provider_handlers(g)
        self.assertEqual(r['nodes'][0]['android_provider_handler_count'],3)
        self.assertEqual({e['target'] for e in r['edges'] if e['kind']=='interaction_android_provider_handler'},{'q0','q1','q2'})
        self.assertNotIn('android_provider_handler_count',g['nodes'][0])
    def test_delete(self):
        g=fixture();g['nodes'][0]['android_api']='delete';r=attach_provider_handlers(g)
        self.assertEqual(r['edges'][-1]['target'],'d')
        self.assertEqual(r['nodes'][0]['android_provider_handler_count'],1)
    def test_unsupported(self):
        g=fixture();g['nodes'][0]['android_api']='openInputStream'
        self.assertEqual(attach_provider_handlers(g)['nodes'][0]['android_provider_handler_status'],'unsupported_operation')
    def test_wrong_source_set(self):
        g=fixture();g['nodes'][3]['path']='app/src/debug/java/demo/Provider.java'
        self.assertEqual(attach_provider_handlers(g)['nodes'][0]['android_provider_handler_status'],'unmatched_class')
    def test_duplicate_class(self):
        g=fixture();g['nodes'].append(dict(g['nodes'][3],id='c2'))
        self.assertEqual(attach_provider_handlers(g)['nodes'][0]['android_provider_handler_status'],'ambiguous_class')
    def test_duplicate_signature(self):
        g=fixture();g['nodes'].append(dict(g['nodes'][4],id='qdup'));g['edges'].append(dict(source='c',target='qdup',kind='contains'))
        r=attach_provider_handlers(g);self.assertEqual(r['nodes'][0]['android_provider_handler_status'],'ambiguous_handler');self.assertEqual(len(r['edges']),len(g['edges']))
    def test_budget_atomic(self):
        g=fixture();r=attach_provider_handlers(g,max_edges=len(g['edges'])+2)
        self.assertEqual(r['nodes'][0]['android_provider_handler_status'],'budget_exceeded');self.assertEqual(len(r['edges']),len(g['edges']))
    def test_fir_projection(self):
        g=fixture();g['nodes'][3].pop('jvm_descriptor');g['nodes'][3].update(kotlin_class_shape='reference',kotlin_class_id='demo/Provider')
        g['nodes'][4]['jvm_signature_candidate']=g['nodes'][4].pop('jvm_signature')
        self.assertEqual(attach_provider_handlers(g)['nodes'][0]['android_provider_handler_count'],3)
    def test_unverified_route(self):
        g=fixture();g['nodes'][0]['android_provider_link_status']='ambiguous_authority'
        self.assertEqual(attach_provider_handlers(g)['nodes'][0]['android_provider_handler_status'],'unverified_provider')
    def test_exclude_unsupported_signature(self):
        g=fixture()
        for n in g['nodes'][4:7]:n['jvm_signature']='()V'
        self.assertEqual(attach_provider_handlers(g)['nodes'][0]['android_provider_handler_status'],'no_direct_handler')
