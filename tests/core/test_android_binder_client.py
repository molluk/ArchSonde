# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.android_binder_client import attach_binder_client_calls


def fixture():
    nodes=[dict(id='d',kind='android_intent_dispatch',project_id='p',android_dispatch_operation='bindService',android_connection_status='callback_candidates'),
           dict(id='c',kind='class',project_id='p',path='C.java'),
           dict(id='cb',kind='method',name='onServiceConnected',project_id='p',path='C.java',analyzer='javac',jvm_identity_evidence='javac_exact',jvm_signature='(Landroid/content/ComponentName;Landroid/os/IBinder;)V'),
           dict(id='api',kind='method_reference',project_id='p',analyzer='javac',jvm_identity_evidence='javac_exact',jvm_descriptor='Landroid/os/IBinder;',jvm_name='pingBinder',jvm_signature='()Z'),
           dict(id='local',kind='class',project_id='p',jvm_descriptor='Ldemo/B;'),
           dict(id='play',kind='method',project_id='p',analyzer='javac',jvm_identity_evidence='javac_exact',jvm_name='play',jvm_signature='()V')]
    common=dict(source='d',analyzer='workspace_android_connection',evidence='inferred',resolution='javac_typed_connection_candidate')
    edges=[dict(common,target='c',kind='interaction_android_connection'),dict(common,target='cb',kind='interaction_android_connection_callback'),dict(source='c',target='cb',kind='contains'),dict(source='local',target='play',kind='contains')]
    for offset,target,mode,cast in [(100,'api','parameter_api',''),(200,'play','direct_cast','Ldemo/B;'),(300,'play','final_local_cast','Ldemo/B;')]:
        call=dict(source='cb',target=target,path='C.java',line=3,offset=offset,analyzer='javac',evidence='resolved')
        edges.extend([dict(call,kind='calls'),dict(call,kind='android_binder_client_call',android_binder_client_mode=mode,android_binder_cast_descriptor=cast)])
    return dict(nodes=nodes,edges=edges)


def outcome(g,**kw):
    r=attach_binder_client_calls(g,**kw)
    return r['nodes'][0],[e for e in r['edges'] if e['kind']=='interaction_android_binder_client_call']


class BinderClientTests(unittest.TestCase):
    def test_three_sites(self):
        n,links=outcome(fixture())
        self.assertEqual(n['android_binder_client_status'],'client_call_candidates')
        self.assertEqual(n['android_binder_client_call_count'],3)
        self.assertEqual(n['android_binder_client_cast_count'],2)
        self.assertEqual([e['offset'] for e in links],[100,200,300])
        self.assertTrue(all(e['evidence']=='inferred' for e in links))

    def test_missing_evidence(self):
        g=fixture();g['edges']=[e for e in g['edges'] if e['kind']!='android_binder_client_call']
        self.assertEqual(outcome(g)[0]['android_binder_client_status'],'no_client_evidence')

    def test_callback_validation(self):
        for key,value in [('project_id','other'),('jvm_signature','()V'),('analyzer','kotlin_k2_2_2_20_preview')]:
            g=fixture();g['nodes'][2][key]=value
            self.assertEqual(outcome(g)[0]['android_binder_client_status'],'unverified_callback')
        g=fixture();g['edges'].append(dict(g['edges'][1]));self.assertEqual(outcome(g)[0]['android_binder_client_status'],'ambiguous_callback')

    def test_exact_call_site(self):
        for key,value in [('offset',101),('path','Other.java'),('evidence','inferred'),('analyzer','other')]:
            g=fixture();g['edges'][5][key]=value
            n,links=outcome(g);self.assertEqual(n['android_binder_client_status'],'unverified_call');self.assertEqual(links,[])

    def test_target_provenance(self):
        for key,value in [('jvm_signature','()V'),('jvm_descriptor','Ldemo/Fake;'),('project_id','other')]:
            g=fixture();g['nodes'][3][key]=value
            self.assertEqual(outcome(g)[0]['android_binder_client_status'],'unverified_call')
        g=fixture();g['edges'][7]['android_binder_cast_descriptor']='Ldemo/Other;'
        self.assertEqual(outcome(g)[0]['android_binder_client_status'],'unverified_call')

    def test_duplicate_and_budget(self):
        g=fixture();g['edges'].append(dict(g['edges'][5]))
        self.assertEqual(outcome(g)[0]['android_binder_client_status'],'ambiguous_call')
        g=fixture();n,links=outcome(g,max_edges=len(g['edges'])+2)
        self.assertEqual(n['android_binder_client_status'],'budget_exceeded');self.assertEqual(links,[])

    def test_unbind_ignored(self):
        g=fixture();g['nodes'][0]['android_dispatch_operation']='unbindService'
        n,links=outcome(g);self.assertNotIn('android_binder_client_status',n);self.assertEqual(links,[])
