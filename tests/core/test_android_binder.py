# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.android_binder import attach_binder_returns


def fixture(value='direct_new'):
    nodes=[dict(id='d',kind='android_intent_dispatch',project_id='client',android_dispatch_operation='bindService',android_service_status='handler_candidates'),
           dict(id='m',kind='method',project_id='server',path='Service.java',name='onBind',analyzer='javac',jvm_identity_evidence='javac_exact',jvm_signature='(Landroid/content/Intent;)Landroid/os/IBinder;'),
           dict(id='c',kind='class',project_id='server',path='Binder.java',line=3,analyzer='javac',jvm_identity_evidence='javac_exact',jvm_descriptor='Ldemo/B;')]
    edges=[dict(source='d',target='m',kind='interaction_android_service_handler',analyzer='workspace_android_service',evidence='inferred')]
    if value:
        nodes[1].update(android_binder_return_evidence=value,android_binder_return_line=7)
        if value!='null_literal':
            edges.append(dict(source='m',target='c',kind='android_binder_return_type',analyzer='javac',evidence='resolved',path='Service.java',line=7,offset=100,android_binder_return_evidence=value))
    return dict(nodes=nodes,edges=edges)


def outcome(g, **kwargs):
    r=attach_binder_returns(g,**kwargs)
    n=r['nodes'][0]
    links=[e for e in r['edges'] if e['kind']=='interaction_android_binder_return']
    return n,links


class BinderReturnTests(unittest.TestCase):
    def test_direct_and_field(self):
        for v in ('direct_new','final_field_new'):
            n,links=outcome(fixture(v))
            self.assertEqual(n['android_binder_status'],'binder_class_candidate')
            self.assertEqual(n['android_binder_descriptor'],'Ldemo/B;')
            self.assertEqual(n['android_binder_return_evidence'],v)
            self.assertEqual([(e['source'],e['target']) for e in links],[('d','c')])
            self.assertEqual(links[0]['evidence'],'inferred')

    def test_null_and_unknown(self):
        for v,s in [('null_literal','null_return'),(None,'no_return_evidence')]:
            n,links=outcome(fixture(v))
            self.assertEqual(n['android_binder_status'],s)
            self.assertEqual(links,[])
            self.assertNotIn('android_binder_descriptor',n)

    def test_wrong_service(self):
        g=fixture();g['nodes'][0]['android_service_status']='unresolved_service'
        self.assertEqual(outcome(g)[0]['android_binder_status'],'unverified_service')
        g=fixture();g['edges'].append(dict(g['edges'][0]))
        self.assertEqual(outcome(g)[0]['android_binder_status'],'unverified_service')

    def test_wrong_method_or_target(self):
        for i,k,v in [(1,'analyzer','kotlin_k2_2_2_20_preview'),(1,'project_id','client'),(2,'project_id','other'),(2,'jvm_identity_evidence','candidate'),(2,'kind','method')]:
            g=fixture();g['nodes'][i][k]=v
            n,links=outcome(g)
            self.assertEqual(n['android_binder_status'],'unverified_return')
            self.assertEqual(links,[])

    def test_wrong_return_site(self):
        for k,v in [('line',8),('path','Other.java'),('evidence','inferred'),('offset',-1),('android_binder_return_evidence','final_field_new')]:
            g=fixture();g['edges'][1][k]=v
            self.assertEqual(outcome(g)[0]['android_binder_status'],'unverified_return')

    def test_ambiguity_and_budget(self):
        g=fixture();g['edges'].append(dict(g['edges'][1]))
        self.assertEqual(outcome(g)[0]['android_binder_status'],'ambiguous_return')
        g=fixture();n,links=outcome(g,max_edges=len(g['edges']))
        self.assertEqual(n['android_binder_status'],'budget_exceeded')
        self.assertEqual(links,[])

    def test_no_links_to_nonbind(self):
        g=fixture();g['nodes'][0]['android_dispatch_operation']='startService'
        n,links=outcome(g)
        self.assertNotIn('android_binder_status',n)
        self.assertEqual(links,[])
