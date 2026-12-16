# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.android_binder_parcel import parcel_fields,compare_parcel,parcel_summary
from tests.core.test_android_binder_transaction import fixture,outcome
from tests.core.test_android_binder_transaction_fir import mixed,FIR
from archsonde.core.android_binder_transaction import attach_binder_transactions


def shaped(client='token,int,string',server='token,int,string',ct='demo.I',st='demo.I'):
    g=fixture()
    for e in g['edges'][1:3]:e.update(parcel_fields(client,ct))
    g['nodes'][5].update(parcel_fields(server,st));g['edges'][5].update(parcel_fields(server,st))
    return g


def inspect(g,**kw):
    r=attach_binder_transactions(g,**kw)
    return r['nodes'][0],[e for e in r['edges'] if e['kind']=='interaction_android_binder_transaction']


class ParcelTests(unittest.TestCase):
    def test_shape_validation(self):
        self.assertEqual(parcel_fields('',''),{})
        self.assertEqual(parcel_fields('-','')['android_binder_parcel_sequence'],'-')
        for seq,token in [('','demo.I'),('int,token','demo.I'),('token,token','demo.I'),('token',''),('int','demo.I'),('token','bad token'),('parcelable',''),(',int',''),(','.join(['string']*33),''),(None,'')]:
            with self.subTest(seq=seq,token=token),self.assertRaises(ValueError):parcel_fields(seq,token)

    def test_extended_shapes_and_budget(self):
        seq='long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle'
        self.assertEqual(parcel_fields(seq,'')['android_binder_parcel_sequence'],seq)
        max_seq=','.join(['boolean_array']*32)
        self.assertEqual(parcel_fields(max_seq,'')['android_binder_parcel_sequence'],max_seq)
        with self.assertRaises(ValueError):parcel_fields(max_seq+',int','')
        for a,b in [('long','double'),('boolean','int'),('int_array','long_array'),('byte_array','byte_array,byte_array')]:
            self.assertEqual(inspect(shaped(a,b,'',''))[1][0]['android_binder_parcel_status'],'sequence_mismatch')

    def test_flat_bundle_contract(self):
        for writer,reader,status in [
            ('bundle[id:long;name:string]','bundle[id:long]','matching_sequence'),
            ('bundle[id:long]','bundle[id:int]','sequence_mismatch'),
            ('bundle[]','bundle[id:int]','sequence_mismatch'),
            ('bundle[id:long]','bundle','partial_evidence'),
            ('bundle','bundle[id:long]','partial_evidence'),
            ('bundle','bundle','matching_sequence'),
            ('bundle[id:long],int','int,bundle[id:long]','sequence_mismatch'),
        ]:
            with self.subTest(writer=writer,reader=reader):
                _,edges=inspect(shaped(writer,reader,'',''))
                self.assertEqual(edges[0]['android_binder_parcel_status'],status)
        for bad in ('bundle[id:parcelable]','bundle[z:int;a:int]','bundle[id:int;id:long]',
                    'bundle[bad key:int]','bundle[id:bundle]','bundle[', 'bundle['+';'.join(f'k{i}:int' for i in range(9))+']'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):parcel_fields(bad,'')
    
    def test_matching(self):
        n,edges=inspect(shaped())
        self.assertEqual(n['android_binder_parcel_status'],'match_candidates')
        self.assertEqual(n['android_binder_parcel_match_count'],1)
        self.assertEqual(edges[0]['android_binder_parcel_status'],'matching_sequence')
        self.assertEqual(edges[0]['android_binder_parcel_client_sequence'],'token,int,string')
        self.assertEqual(edges[0]['android_binder_parcel_server_token'],'demo.I')
        self.assertEqual(inspect(shaped('-','-','',''))[0]['android_binder_parcel_status'],'match_candidates')

    def test_order_and_token_mismatch(self):
        for c,s,ct,st,status in [('int,string','string,int','','','sequence_mismatch'),('token,int','token,int','demo.I','demo.J','token_mismatch'),('token','-','demo.I','','token_mismatch'),('-','int','','','sequence_mismatch')]:
            n,edges=inspect(shaped(c,s,ct,st))
            self.assertEqual(n['android_binder_parcel_status'],'mismatch_candidates')
            self.assertEqual(n['android_binder_parcel_mismatch_count'],1)
            self.assertEqual(edges[0]['android_binder_parcel_status'],status)
            self.assertEqual(n['android_binder_transaction_status'],'transaction_candidates')

    def test_missing_evidence(self):
        n,edges=inspect(fixture())
        self.assertEqual(n['android_binder_parcel_status'],'no_parcel_evidence')
        self.assertEqual(edges[0]['android_binder_parcel_status'],'no_parcel_evidence')
        n,edges=inspect(shaped('','int','',''))
        self.assertEqual(n['android_binder_parcel_status'],'partial_evidence')
        self.assertNotIn('android_binder_parcel_client_sequence',edges[0])

    def test_provenance(self):
        for record in [('edges',2),('edges',5),('nodes',5)]:
            g=shaped();g[record[0]][record[1]]['android_binder_parcel_token']='demo.Other'
            n,edges=inspect(g)
            self.assertEqual(n['android_binder_parcel_status'],'partial_evidence')
            self.assertEqual(edges[0]['android_binder_parcel_status'],'unverified_evidence')
        g=shaped();g['edges'][1].pop('android_binder_parcel_token')
        self.assertEqual(inspect(g)[1][0]['android_binder_parcel_status'],'unverified_evidence')

    def test_old_snapshots_missing_evidence(self):
        for c,s in [(FIR[0],'javac'),('javac',FIR[1]),(FIR[0],FIR[1])]:
            n,edges=inspect(mixed(c,s))
            self.assertEqual(n['android_binder_parcel_status'],'no_parcel_evidence')
            self.assertEqual(edges[0]['android_binder_parcel_status'],'no_parcel_evidence')

    def test_partial_transaction_and_budget(self):
        g=shaped();g['nodes'][0]['android_binder_client_call_count']=2
        for e in g['edges'][1:3]:g['edges'].append(dict(e,offset=90,android_binder_transaction_code=4))
        n,edges=inspect(g);self.assertEqual(n['android_binder_transaction_status'],'partial_candidates')
        self.assertEqual(n['android_binder_parcel_status'],'partial_evidence')
        self.assertEqual(n['android_binder_parcel_match_count'],1)
        n,edges=inspect(shaped(),max_edges=6)
        self.assertEqual(n['android_binder_parcel_status'],'no_transaction_candidates');self.assertFalse(edges)

    def test_summary(self):
        self.assertEqual(parcel_summary('transaction_candidates',['matching_sequence','token_mismatch','no_parcel_evidence']),dict(android_binder_parcel_status='mismatch_candidates',android_binder_parcel_match_count=1,android_binder_parcel_mismatch_count=1))
        self.assertEqual(parcel_summary('transaction_candidates',['matching_sequence','no_parcel_evidence'])['android_binder_parcel_status'],'partial_evidence')


    def test_nested_bundle_request_direction(self):
        for writer,reader,status in [
            ('bundle[user:bundle[id:long;name:string];version:int]','bundle[user:bundle[id:long]]','matching_sequence'),
            ('bundle[user:bundle[id:long]]','bundle[user:bundle[id:int]]','sequence_mismatch'),
            ('bundle[user:bundle[]]','bundle[user:bundle[id:int]]','sequence_mismatch'),
            ('bundle[user:bundle[id:long]]','bundle','partial_evidence'),
        ]:
            with self.subTest(writer=writer,reader=reader):
                self.assertEqual(inspect(shaped(writer,reader,'',''))[1][0]['android_binder_parcel_status'],status)


    def test_typed_object_request_is_partial_or_mismatch(self):
        op='typed_object[Ldemo/Item;]'
        self.assertEqual(parcel_fields(op,'')['android_binder_parcel_sequence'],op)
        for other,status,summary in [(op,'partial_evidence','partial_evidence'),
                ('typed_object[Ldemo/Other;]','sequence_mismatch','mismatch_candidates'),
                ('bundle','sequence_mismatch','mismatch_candidates')]:
            n,edges=inspect(shaped(op,other,'',''))
            self.assertEqual(edges[0]['android_binder_parcel_status'],status)
            self.assertEqual(n['android_binder_parcel_status'],summary)
        for invalid in ('typed_object','typed_object[Ldemo//Item;]','bundle[user:typed_object[Ldemo/Item;]]'):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                parcel_fields(invalid,'')
