# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.android_connection import attach_connection_callbacks
from archsonde.core.android_flow import attach_dispatch_senders


def fixture(analyzer='kotlin_fir_1_9_experimental', op='bindService'):
    path='Client.kt'; common=dict(project_id='p',analyzer=analyzer,path=path)
    nodes=[dict(common,id='m',kind='method',name='run'),
           dict(common,id='api',kind='method_reference',name='android.content.Context.'+op),
           dict(common,id='c',kind='class',name='Conn',kotlin_class_shape='reference',kotlin_class_id='demo/Conn'),
           dict(common,id='cb',kind='method',name='onServiceConnected'),
           dict(common,id='other',kind='method',name='onServiceConnected'),
           dict(common,id='d',kind='android_intent_dispatch',line=10,android_dispatch_operation=op,android_flow_step_count=0,android_flow_step_status='linked_steps')]
    site=dict(source='m',path=path,line=10,offset=31,offset_unit='utf16_source',analyzer=analyzer,evidence='inferred')
    typed=dict(site,android_connection_operation=op)
    edges=[dict(site,target='api',kind='candidate_call',resolution='unindexed_target'),
           dict(typed,target='c',kind='android_connection_type'),dict(source='c',target='cb',kind='contains')]
    if op=='bindService':
        edges.append(dict(typed,target='cb',kind='android_connection_callback_type',android_connection_callback_name='onServiceConnected'))
    return attach_dispatch_senders(dict(nodes=nodes,edges=edges))


def outcome(graph, **kwargs):
    result=attach_connection_callbacks(graph,**kwargs)
    node=next(n for n in result['nodes'] if n['id']=='d')
    linked={e['target'] for e in result['edges'] if e['kind']=='interaction_android_connection_callback'}
    return node,linked


class FirConnectionTests(unittest.TestCase):
    def test_both_frontends(self):
        for analyzer in ('kotlin_fir_1_9_experimental','kotlin_k2_2_2_20_preview'):
            n,linked=outcome(fixture(analyzer))
            self.assertEqual(n['android_connection_status'],'callback_candidates')
            self.assertEqual(n['android_connection_descriptor'],'Ldemo/Conn;')
            self.assertEqual(n['android_connection_type_evidence'],'fir_resolved_class_id')
            self.assertEqual(linked,{'cb'})
            self.assertNotIn('android_connection_slot',n)

    def test_release_type_only(self):
        n,linked=outcome(fixture(op='unbindService'))
        self.assertEqual(n['android_connection_status'],'type_candidate')
        self.assertEqual(linked,set())

    def test_no_name_only_link(self):
        g=fixture();g['edges']=[e for e in g['edges'] if e['kind']!='android_connection_callback_type']
        n,linked=outcome(g)
        self.assertEqual(n['android_connection_status'],'no_direct_callback')
        self.assertEqual(linked,set())

    def test_wrong_site_analyzer_or_callback(self):
        for key,value in [('offset',32),('analyzer','javac'),('target','other'),('android_connection_callback_name','onNullBinding')]:
            g=fixture();next(e for e in g['edges'] if e['kind']=='android_connection_callback_type')[key]=value
            n,linked=outcome(g)
            self.assertEqual(n['android_connection_status'],'unverified_type')
            self.assertEqual(linked,set())

    def test_wrong_class_project_and_type_offset(self):
        for key,value in [('project_id','other'),('kotlin_class_shape','unsupported')]:
            g=fixture();next(n for n in g['nodes'] if n['id']=='c')[key]=value
            self.assertEqual(outcome(g)[0]['android_connection_status'],'unverified_type')
        g=fixture();next(e for e in g['edges'] if e['kind']=='android_connection_type')['offset']=32
        self.assertEqual(outcome(g)[0]['android_connection_status'],'unverified_type')

    def test_ambiguous_and_budget(self):
        g=fixture();g['edges'].append(dict(next(e for e in g['edges'] if e['kind']=='android_connection_callback_type')))
        self.assertEqual(outcome(g)[0]['android_connection_status'],'ambiguous_callback')
        g=fixture();g['edges'].append(dict(next(e for e in g['edges'] if e['kind']=='android_connection_type')))
        self.assertEqual(outcome(g)[0]['android_connection_status'],'ambiguous_connection')
        g=fixture();self.assertEqual(outcome(g,max_edges=len(g['edges'])+1)[0]['android_connection_status'],'budget_exceeded')

    def test_fir_cannot_borrow_java_evidence(self):
        g=fixture();next(n for n in g['nodes'] if n['id']=='d')['android_dispatch_api_evidence']='jvm_signature'
        self.assertEqual(outcome(g)[0]['android_connection_status'],'unverified_type')
