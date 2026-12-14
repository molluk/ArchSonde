# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.android_binder_parcel import parcel_fields,compare_parcel
from tests.core.test_android_binder_parcel import inspect
from tests.core.test_android_binder_transaction_fir import mixed,FIR


def shaped(client,server,cs='token,int,string',ss='token,int,string',ct='demo.I',st='demo.I'):
    g=mixed(client,server)
    for e in g['edges'][1:3]:e.update(parcel_fields(cs,ct))
    g['nodes'][5].update(parcel_fields(ss,st));g['edges'][5].update(parcel_fields(ss,st))
    return g


class MixedParcelTests(unittest.TestCase):
    def test_every_pair(self):
        for client in ('javac',*FIR):
            for server in ('javac',*FIR):
                with self.subTest(client=client,server=server):
                    n,edges=inspect(shaped(client,server))
                    self.assertEqual(n['android_binder_parcel_status'],'match_candidates')
                    self.assertEqual(edges[0]['android_binder_parcel_status'],'matching_sequence')
                    self.assertEqual(edges[0]['android_binder_parcel_client_token'],'demo.I')
                    self.assertEqual(edges[0]['android_binder_parcel_server_sequence'],'token,int,string')

    def test_extended_every_pair(self):
        seq='token,long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle'
        for c in ('javac',*FIR):
            for s in ('javac',*FIR):
                with self.subTest(client=c,server=s):
                    n,es=inspect(shaped(c,s,seq,seq))
                    self.assertEqual(es[0]['android_binder_parcel_status'],'matching_sequence')
                    self.assertEqual(n['android_binder_parcel_status'],'match_candidates')
                    self.assertEqual(inspect(shaped(c,s,seq,seq+',int'))[1][0]['android_binder_parcel_status'],'sequence_mismatch')

    def test_flat_bundle_every_pair(self):
        for c in ('javac',*FIR):
            for s in ('javac',*FIR):
                for left,right,status in [('bundle[id:long;name:string]','bundle[id:long]','matching_sequence'),
                    ('bundle[id:long]','bundle[id:int]','sequence_mismatch'),
                    ('bundle[id:long]','bundle','partial_evidence')]:
                    with self.subTest(c=c,s=s,left=left,right=right):
                        _,es=inspect(shaped(c,s,left,right,'',''))
                        self.assertEqual(es[0]['android_binder_parcel_status'],status)

    def test_mixed_mismatch(self):
        for c,s in [('javac',FIR[0]),(FIR[1],'javac'),(FIR[0],FIR[1])]:
            for args,status in [(dict(ss='token,string,int'),'sequence_mismatch'),(dict(st='demo.Other'),'token_mismatch')]:
                n,edges=inspect(shaped(c,s,**args))
                self.assertEqual(n['android_binder_parcel_status'],'mismatch_candidates')
                self.assertEqual(edges[0]['android_binder_parcel_status'],status)
                self.assertEqual(n['android_binder_transaction_status'],'transaction_candidates')

    def test_empty_and_partial(self):
        n,edges=inspect(shaped(FIR[0],FIR[1],'-','-','',''))
        self.assertEqual(n['android_binder_parcel_status'],'match_candidates')
        n,edges=inspect(shaped('javac',FIR[0],'-','','',''))
        self.assertEqual(n['android_binder_parcel_status'],'partial_evidence')
        self.assertNotIn('android_binder_parcel_server_sequence',edges[0])

    def test_mixed_provenance(self):
        for where,index in [('edges',1),('edges',2),('nodes',5),('edges',5)]:
            g=shaped(FIR[1],FIR[0]);g[where][index]['android_binder_parcel_token']='demo.Other'
            n,edges=inspect(g)
            self.assertEqual(n['android_binder_parcel_status'],'partial_evidence')
            self.assertEqual(edges[0]['android_binder_parcel_status'],'unverified_evidence')

    def test_unknown_frontend(self):
        g=shaped(FIR[0],FIR[1]);raw=dict(g['edges'][2],analyzer='other')
        self.assertEqual(compare_parcel(g['edges'][1],raw,g['nodes'][5],g['edges'][5]),{'android_binder_parcel_status':'unsupported_frontend'})
