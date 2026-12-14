# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.android_binder_transaction import attach_binder_transactions,TRANSACT_SIGNATURE


def fixture():
    nodes=[dict(id='d',kind='android_intent_dispatch',project_id='client',android_dispatch_operation='bindService',android_binder_client_status='client_call_candidates',android_binder_client_call_count=1,android_binder_status='binder_class_candidate',android_binder_type_evidence='javac_exact',android_binder_descriptor='Ldemo/B;'),
           dict(id='cb',kind='method',name='onServiceConnected',project_id='client',path='Client.java',analyzer='javac'),
           dict(id='api',kind='method_reference',project_id='client',analyzer='javac',jvm_identity_evidence='javac_exact',jvm_descriptor='Landroid/os/IBinder;',jvm_name='transact',jvm_signature=TRANSACT_SIGNATURE),
           dict(id='b',kind='class',project_id='server',path='B.java',analyzer='javac',jvm_identity_evidence='javac_exact',jvm_descriptor='Ldemo/B;'),
           dict(id='m',kind='method',name='onTransact',project_id='server',path='B.java',analyzer='javac',jvm_identity_evidence='javac_exact',jvm_signature=TRANSACT_SIGNATURE),
           dict(id='case',kind='android_binder_transaction_case',project_id='server',path='B.java',line=8,offset=150,analyzer='javac',evidence='resolved',android_binder_transaction_code=3)]
    site=dict(target='api',path='Client.java',line=5,offset=80,android_binder_client_mode='parameter_api',android_binder_transaction_code=3)
    edges=[dict(source='d',target='cb',kind='interaction_android_connection_callback',analyzer='workspace_android_connection',evidence='inferred'),
           dict(site,source='d',kind='interaction_android_binder_client_call',analyzer='workspace_android_binder_client',evidence='inferred',resolution='callback_parameter_use_candidate'),
           dict(site,source='cb',kind='android_binder_client_call',analyzer='javac',evidence='resolved'),
           dict(source='d',target='b',kind='interaction_android_binder_return',analyzer='workspace_android_binder',evidence='inferred'),
           dict(source='b',target='m',kind='contains'),
           dict(source='m',target='case',kind='contains',analyzer='javac',evidence='resolved',resolution='javac_transaction_case_label',path='B.java',line=8,offset=150,android_binder_transaction_code=3)]
    return dict(nodes=nodes,edges=edges)


def outcome(g,**kw):
    r=attach_binder_transactions(g,**kw)
    n=r['nodes'][0]
    return n['android_binder_transaction_status'],[e for e in r['edges'] if e['kind']=='interaction_android_binder_transaction']


class BinderTransactionTests(unittest.TestCase):
    def test_candidate(self):
        g=fixture();s,edges=outcome(g)
        self.assertEqual(s,'transaction_candidates')
        self.assertEqual([(e['source'],e['target'],e['android_binder_transaction_code'],e['offset'],e['evidence']) for e in edges],[('d','case',3,80,'inferred')])
        self.assertNotIn('android_binder_transaction_status',g['nodes'][0])

    def test_unknown_and_invalid_codes(self):
        g=fixture()
        for e in g['edges'][1:3]:e.pop('android_binder_transaction_code')
        self.assertEqual(outcome(g),('no_constant_code',[]))
        for code in (0,0x01000000,True,'3',-1):
            g=fixture()
            for e in g['edges'][1:3]:e['android_binder_transaction_code']=code
            self.assertEqual(outcome(g),('unverified_client',[]))

    def test_no_transaction(self):
        g=fixture();g['nodes'][2].update(jvm_name='pingBinder',jvm_signature='()Z')
        self.assertEqual(outcome(g),('no_transaction_calls',[]))

    def test_exact_client_site(self):
        for key,value in [('offset',81),('android_binder_transaction_code',4),('analyzer','other'),('evidence','inferred')]:
            g=fixture();g['edges'][2][key]=value
            self.assertEqual(outcome(g),('unverified_client',[]))
        g=fixture();g['nodes'][1]['analyzer']='kotlin_k2_2_2_20_preview'
        self.assertEqual(outcome(g),('unverified_client',[]))

    def test_server_identity(self):
        for key,value in [('project_id','client'),('jvm_descriptor','Ldemo/Other;'),('analyzer','other')]:
            g=fixture();g['nodes'][3][key]=value
            self.assertEqual(outcome(g),('unverified_server',[]))
        g=fixture();g['edges'].append(dict(g['edges'][3]))
        self.assertEqual(outcome(g),('unverified_server',[]))

    def test_case_provenance_and_unknown(self):
        g=fixture();g['edges'].pop()
        self.assertEqual(outcome(g),('no_case_evidence',[]))
        for key,value in [('offset',151),('path','Other.java'),('analyzer','other'),('project_id','client')]:
            g=fixture();g['nodes'][5][key]=value
            self.assertEqual(outcome(g),('unverified_case',[]))
        g=fixture();g['nodes'][5]['android_binder_transaction_code']=g['edges'][5]['android_binder_transaction_code']=4
        self.assertEqual(outcome(g),('unmatched_code',[]))

    def test_ambiguity_and_budget(self):
        g=fixture();g['nodes'].append(dict(g['nodes'][5],id='case2'));g['edges'].append(dict(g['edges'][5],target='case2'))
        self.assertEqual(outcome(g),('ambiguous_case',[]))
        g=fixture();self.assertEqual(outcome(g,max_edges=len(g['edges'])),('budget_exceeded',[]))

    def test_partial_and_repeated_sites(self):
        g=fixture();g['nodes'][0]['android_binder_client_call_count']=2
        for e in g['edges'][1:3]:g['edges'].append(dict(e,offset=81,android_binder_transaction_code=4))
        s,edges=outcome(g);self.assertEqual(s,'partial_candidates');self.assertEqual(len(edges),1)
        for e in g['edges'][-2:]:e['android_binder_transaction_code']=3
        s,edges=outcome(g);self.assertEqual(s,'transaction_candidates');self.assertEqual({e['offset'] for e in edges},{80,81})

    def test_unbind_ignored(self):
        g=fixture();g['nodes'][0]['android_dispatch_operation']='unbindService'
        r=attach_binder_transactions(g)
        self.assertEqual(r['android_binder_transaction_links'],{})
