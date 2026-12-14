# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.jvm.kotlin_binder import apply_binder_record
from archsonde.core.android_binder import attach_binder_returns
from archsonde.core.android_service import handler

ANALYZERS=('kotlin_fir_1_9_experimental','kotlin_k2_2_2_20_preview')
HANDLER=('binder_handler','m','Service.kt','3')
RETURN=('binder_return','m','c','Service.kt','4','100','direct_new')
NULL=('binder_return','m','','Service.kt','4','100','null_literal')


def fixture(analyzer=ANALYZERS[0]):
    nodes={'d':dict(id='d',kind='android_intent_dispatch',project_id='client',android_dispatch_operation='bindService',android_service_status='handler_candidates'),
           'm':dict(id='m',kind='method',project_id='server',path='Service.kt',line=3,name='onBind',analyzer=analyzer,kotlin_symbol_evidence='fir_qualified_name'),
           'c':dict(id='c',kind='class',project_id='server',path='Binder.kt',line=1,analyzer=analyzer,kotlin_class_id='demo/Outer.B',kotlin_class_shape='reference')}
    edges=[dict(source='d',target='m',kind='interaction_android_service_handler',analyzer='workspace_android_service',evidence='inferred')]
    def add(source,target,kind,path,evidence,**extra):
        edges.append(dict(source=source,target=target,kind=kind,path=path,evidence=evidence,analyzer=analyzer,**extra))
    def apply(row):
        apply_binder_record(row,nodes,{'Service.kt','Binder.kt'},add)
    return nodes,edges,apply


def outcome(nodes,edges,**kwargs):
    graph=attach_binder_returns(dict(nodes=list(nodes.values()),edges=edges),**kwargs)
    return graph['nodes'][0],[e for e in graph['edges'] if e['kind']=='interaction_android_binder_return']


class FirBinderTests(unittest.TestCase):
    def test_both_frontends(self):
        for analyzer in ANALYZERS:
            for evidence in ('direct_new','final_field_new'):
                nodes,edges,apply=fixture(analyzer)
                apply(HANDLER);apply((*RETURN[:-1],evidence))
                n,links=outcome(nodes,edges)
                self.assertEqual(n['android_binder_status'],'binder_class_candidate')
                self.assertEqual(n['android_binder_descriptor'],'Ldemo/Outer$B;')
                self.assertEqual(n['android_binder_type_evidence'],'fir_class_id_projection')
                self.assertEqual(n['android_binder_return_evidence'],evidence)
                self.assertEqual([(e['source'],e['target']) for e in links],[('d','c')])
                self.assertNotIn('jvm_signature',nodes['m'])
                self.assertNotIn('jvm_descriptor',nodes['c'])

    def test_null_is_not_unknown(self):
        for rows,status in [([HANDLER,NULL],'null_return'),([HANDLER],'no_return_evidence')]:
            nodes,edges,apply=fixture()
            for row in rows:apply(row)
            n,links=outcome(nodes,edges)
            self.assertEqual(n['android_binder_status'],status)
            self.assertEqual(links,[])
            self.assertNotIn('android_binder_descriptor',n)

    def test_handler_only_for_exact_onbind(self):
        nodes,edges,apply=fixture()
        self.assertIsNone(handler(nodes['m'],{'onBind':'(Landroid/content/Intent;)Landroid/os/IBinder;'}))
        apply(HANDLER)
        self.assertEqual(handler(nodes['m'],{'onBind':'(Landroid/content/Intent;)Landroid/os/IBinder;'}),'onBind')
        self.assertIsNone(handler(nodes['m'],{'onBind':'()V'}))
        nodes['m']['kotlin_is_suspend']=True
        self.assertIsNone(handler(nodes['m'],{'onBind':'(Landroid/content/Intent;)Landroid/os/IBinder;'}))

    def test_invalid_decoder_records(self):
        for row in (RETURN,('binder_handler','m','Wrong.kt','3'),('binder_handler','c','Binder.kt','1'),('binder_handler','m','Service.kt','4')):
            nodes,edges,apply=fixture()
            with self.assertRaises(ValueError):apply(row)
        for row in (('binder_return','m','missing','Service.kt','4','100','direct_new'),('binder_return','m','c','Service.kt','2','100','direct_new')):
            nodes,edges,apply=fixture();apply(HANDLER)
            with self.assertRaises(ValueError):apply(row)
        nodes,edges,apply=fixture();apply(HANDLER)
        with self.assertRaises(ValueError):apply(HANDLER)
        apply(RETURN)
        with self.assertRaises(ValueError):apply(RETURN)

    def test_bad_class_or_method_evidence(self):
        for key,value in [('kotlin_class_shape','unsupported'),('analyzer','javac'),('jvm_identity_evidence','javac_exact')]:
            nodes,edges,apply=fixture();apply(HANDLER);nodes['c'][key]=value
            with self.assertRaises(ValueError):apply(RETURN)
        nodes,edges,apply=fixture();apply(HANDLER);apply(RETURN);nodes['m'].pop('android_binder_handler_evidence')
        self.assertEqual(outcome(nodes,edges)[0]['android_binder_status'],'unverified_service')

    def test_cross_project_and_edge_provenance(self):
        for key,value in [('analyzer','javac'),('evidence','resolved'),('line',5),('offset',-1)]:
            nodes,edges,apply=fixture();apply(HANDLER);apply(RETURN);edges[-1][key]=value
            self.assertEqual(outcome(nodes,edges)[0]['android_binder_status'],'unverified_return')
        nodes,edges,apply=fixture();apply(HANDLER);apply(RETURN);nodes['c']['project_id']='client'
        self.assertEqual(outcome(nodes,edges)[0]['android_binder_status'],'unverified_return')

    def test_duplicate_and_budget(self):
        nodes,edges,apply=fixture();apply(HANDLER);apply(RETURN)
        self.assertEqual(outcome(nodes,edges,max_edges=len(edges))[0]['android_binder_status'],'budget_exceeded')
        edges.append(dict(edges[-1]))
        self.assertEqual(outcome(nodes,edges)[0]['android_binder_status'],'ambiguous_return')
