# SPDX-License-Identifier: GPL-3.0-only
import unittest
from tests.core.test_android_binder_client import fixture, outcome

FIR=('kotlin_fir_1_9_experimental','kotlin_k2_2_2_20_preview')


def fir_fixture(analyzer=FIR[0],anonymous=False):
    g=fixture()
    for n in g['nodes'][1:]:
        n['analyzer']=analyzer
        for k in ('jvm_identity_evidence','jvm_signature','jvm_name','jvm_descriptor'):n.pop(k,None)
    g['nodes'][1].update({'android_connection_anonymous':True} if anonymous else {'kotlin_class_shape':'reference','kotlin_class_id':'demo/Conn'})
    g['nodes'][3]['name']='android.os.IBinder.pingBinder'
    g['nodes'][4].update(kotlin_class_shape='reference',kotlin_class_id='demo/B')
    g['nodes'][5]['name']='play'
    for e in g['edges']:
        if e.get('resolution')=='javac_typed_connection_candidate':e['resolution']='fir_typed_connection_candidate'
        elif e.get('analyzer')=='javac':
            e.update(analyzer=analyzer,offset_unit='utf16_source')
            if e['kind']=='android_binder_client_call':
                e['evidence']='inferred';cast=e.pop('android_binder_cast_descriptor')
                e['android_binder_cast_class_id']='demo/B' if cast else ''
            elif e['target']=='api':e.update(kind='candidate_call',resolution='unindexed_target',evidence='inferred')
            else:e['resolution']='resolved'
    return g


class FirClientTests(unittest.TestCase):
    def test_frontends_and_anonymous(self):
        for analyzer in FIR:
            for anonymous in (False,True):
                n,links=outcome(fir_fixture(analyzer,anonymous))
                self.assertEqual(n['android_binder_client_status'],'client_call_candidates')
                self.assertEqual(n['android_binder_client_call_count'],3)
                self.assertEqual(n['android_binder_client_cast_count'],2)
                self.assertEqual([e['android_binder_cast_class_id'] for e in links],['','demo/B','demo/B'])
                self.assertTrue(all(e['resolution']=='fir_callback_parameter_use_candidate' and 'android_binder_cast_descriptor' not in e for e in links))

    def test_fir_api_requires_external_evidence(self):
        for key,value in [('name','demo.Fake.pingBinder'),('jvm_identity_evidence','javac_exact')]:
            g=fir_fixture();g['nodes'][3][key]=value
            self.assertEqual(outcome(g)[0]['android_binder_client_status'],'unverified_call')
        g=fir_fixture();g['edges'][4]['resolution']='resolved'
        self.assertEqual(outcome(g)[0]['android_binder_client_status'],'unverified_call')

    def test_fir_cast_requires_source_class(self):
        for key,value in [('kotlin_class_id','demo/Other'),('project_id','other'),('kotlin_class_shape','unsupported')]:
            g=fir_fixture();g['nodes'][4][key]=value
            self.assertEqual(outcome(g)[0]['android_binder_client_status'],'unverified_call')
        g=fir_fixture();g['edges'][7]['android_binder_cast_descriptor']='Ldemo/B;'
        self.assertEqual(outcome(g)[0]['android_binder_client_status'],'unverified_call')

    def test_no_exact_jvm_callback_or_mixed_frontend(self):
        g=fir_fixture();g['nodes'][2]['jvm_identity_evidence']='javac_exact'
        self.assertEqual(outcome(g)[0]['android_binder_client_status'],'unverified_callback')
        g=fir_fixture();g['edges'][5]['analyzer']=FIR[1]
        self.assertEqual(outcome(g)[0]['android_binder_client_status'],'unverified_call')

    def test_same_site_required(self):
        g=fir_fixture();g['edges'][5]['offset']+=1
        self.assertEqual(outcome(g)[0]['android_binder_client_status'],'unverified_call')
        g=fir_fixture();g['edges'].append(dict(g['edges'][5]))
        self.assertEqual(outcome(g)[0]['android_binder_client_status'],'ambiguous_call')

    def test_budget_and_unknown(self):
        g=fir_fixture();self.assertEqual(outcome(g,max_edges=len(g['edges']))[0]['android_binder_client_status'],'budget_exceeded')
        g['edges']=[e for e in g['edges'] if e['kind']!='android_binder_client_call']
        self.assertEqual(outcome(g)[0]['android_binder_client_status'],'no_client_evidence')
