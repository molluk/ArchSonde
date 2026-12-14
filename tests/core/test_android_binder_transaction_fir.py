# SPDX-License-Identifier: GPL-3.0-only
import unittest
from tests.core.test_android_binder_transaction import fixture, outcome

FIR=('kotlin_fir_1_9_experimental','kotlin_k2_2_2_20_preview')


def mixed(client='javac',server='javac'):
    g=fixture();d,cb,api,cls,m,case=g['nodes'];callback,site,raw,ret,_,label=g['edges']
    if client in FIR:
        cb.update(analyzer=client,path='Client.kt')
        api.update(analyzer=client,name='android.os.IBinder.transact')
        for k in ('jvm_descriptor','jvm_name','jvm_signature','jvm_identity_evidence'):api.pop(k)
        callback['resolution']='fir_typed_connection_candidate'
        site.update(path='Client.kt',offset_unit='utf16_source',resolution='fir_callback_parameter_use_candidate')
        raw.update(path='Client.kt',offset_unit='utf16_source',analyzer=client,evidence='inferred')
    if server in FIR:
        d['android_binder_type_evidence']='fir_class_id_projection'
        cls.update(path='B.kt',analyzer=server,kotlin_class_shape='reference',kotlin_class_id='demo/B')
        cls.pop('jvm_descriptor');cls.pop('jvm_identity_evidence')
        m.update(path='B.kt',analyzer=server,kotlin_symbol_evidence='fir_qualified_name',android_binder_transaction_handler_evidence='fir_direct_binder_override')
        m.pop('jvm_signature');m.pop('jvm_identity_evidence')
        case.update(path='B.kt',analyzer=server,evidence='inferred',offset_unit='utf16_source')
        ret['resolution']='fir_service_binder_return_candidate'
        label.update(path='B.kt',analyzer=server,evidence='inferred',resolution='fir_transaction_case_label',offset_unit='utf16_source')
    return g


class MixedTransactionTests(unittest.TestCase):
    def test_all_language_pairs(self):
        for client in ('javac',*FIR):
            for server in ('javac',*FIR):
                with self.subTest(client=client,server=server):
                    s,edges=outcome(mixed(client,server))
                    self.assertEqual(s,'transaction_candidates')
                    self.assertEqual(len(edges),1)
                    self.assertEqual(edges[0]['android_binder_transaction_code'],3)
                    self.assertEqual(edges[0].get('offset_unit'),'utf16_source' if client in FIR else None)

    def test_fir_client_provenance(self):
        for i,key,value in [(1,'offset_unit','bytes'),(2,'analyzer',FIR[1]),(2,'evidence','resolved'),(2,'android_binder_transaction_code',4)]:
            g=mixed(FIR[0]);g['edges'][i][key]=value
            self.assertEqual(outcome(g),('unverified_client',[]))
        g=mixed(FIR[0]);g['nodes'][2]['jvm_identity_evidence']='javac_exact'
        self.assertEqual(outcome(g),('unverified_client',[]))

    def test_fir_server_identity(self):
        for key,value in [('kotlin_class_shape','generic_reference'),('kotlin_class_id','demo/Other'),('jvm_identity_evidence','javac_exact')]:
            g=mixed(server=FIR[0]);g['nodes'][3][key]=value
            self.assertEqual(outcome(g),('unverified_server',[]))
        g=mixed(server=FIR[0]);g['nodes'][0]['android_binder_type_evidence']='javac_exact'
        self.assertEqual(outcome(g),('unverified_server',[]))

    def test_fir_method_and_label_provenance(self):
        g=mixed(server=FIR[0]);g['nodes'][4].pop('android_binder_transaction_handler_evidence')
        self.assertEqual(outcome(g),('no_case_evidence',[]))
        for i,key,value in [(4,'jvm_signature','()Z'),(4,'analyzer',FIR[1]),(5,'offset_unit','bytes'),(5,'evidence','resolved')]:
            g=mixed(server=FIR[0]);g['nodes'][i][key]=value
            self.assertEqual(outcome(g),('unverified_case',[]))

    def test_mixed_ambiguity_and_budget(self):
        g=mixed(FIR[0],FIR[1]);self.assertEqual(outcome(g,max_edges=len(g['edges'])),('budget_exceeded',[]))
        g['nodes'].append(dict(g['nodes'][5],id='duplicate'));g['edges'].append(dict(g['edges'][5],target='duplicate'))
        self.assertEqual(outcome(g),('ambiguous_case',[]))

    def test_mixed_partial(self):
        g=mixed(FIR[1],FIR[0]);g['nodes'][0]['android_binder_client_call_count']=2
        for e in g['edges'][1:3]:g['edges'].append(dict(e,offset=90,android_binder_transaction_code=4))
        s,edges=outcome(g);self.assertEqual(s,'partial_candidates');self.assertEqual(len(edges),1)
