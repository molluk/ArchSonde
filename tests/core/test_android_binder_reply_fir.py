# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.android_binder_reply import compare_reply
from tests.core.test_android_binder_reply import exchange
from tests.core.test_android_binder_parcel import inspect
from tests.core.test_android_binder_transaction_fir import mixed,FIR


class MixedReplyTests(unittest.TestCase):
    def test_every_pair(self):
        for c in ('javac',*FIR):
            for s in ('javac',*FIR):
                with self.subTest(client=c,server=s):
                    n,es=inspect(exchange(g=mixed(c,s)))
                    self.assertEqual(n['android_binder_reply_status'],'match_candidates')
                    self.assertEqual(es[0]['android_binder_reply_status'],'matching_sequence')
                    self.assertEqual(es[0]['android_binder_reply_client_sequence'],'exception,int,string')
                    self.assertEqual(es[0]['android_binder_reply_server_sequence'],'exception,int,string')

    def test_extended_every_pair(self):
        seq='exception,long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle'
        for c in ('javac',*FIR):
            for s in ('javac',*FIR):
                with self.subTest(client=c,server=s):
                    n,es=inspect(exchange(seq,seq,mixed(c,s)))
                    self.assertEqual(es[0]['android_binder_reply_status'],'matching_sequence')
                    self.assertEqual(n['android_binder_reply_status'],'match_candidates')
                    self.assertEqual(inspect(exchange(seq,seq+',int',mixed(c,s)))[1][0]['android_binder_reply_status'],'sequence_mismatch')

    def test_flat_bundle_every_pair(self):
        for c in ('javac',*FIR):
            for s in ('javac',*FIR):
                for left,right,status in [('bundle[id:long]','bundle[id:long;name:string]','matching_sequence'),
                    ('bundle[id:int]','bundle[id:long]','sequence_mismatch'),
                    ('bundle[id:long]','bundle','partial_evidence')]:
                    with self.subTest(c=c,s=s,left=left,right=right):
                        _,es=inspect(exchange(left,right,mixed(c,s)))
                        self.assertEqual(es[0]['android_binder_reply_status'],status)

    def test_mixed_mismatch(self):
        for c,s in [('javac',FIR[0]),(FIR[1],'javac'),(FIR[0],FIR[1])]:
            for left,right in [('int,string','string,int'),('exception,int','int')]:
                n,es=inspect(exchange(left,right,mixed(c,s)))
                self.assertEqual(n['android_binder_reply_status'],'mismatch_candidates')
                self.assertEqual(es[0]['android_binder_reply_status'],'sequence_mismatch')
                self.assertEqual(n['android_binder_transaction_status'],'transaction_candidates')

    def test_empty_none_unknown(self):
        for c,s,status in [('-','-','match_candidates'),('none','int','not_requested'),('','int','partial_evidence'),('','','no_reply_evidence')]:
            n,es=inspect(exchange(c,s,mixed(FIR[0],FIR[1])))
            self.assertEqual(n['android_binder_reply_status'],status)

    def test_provenance(self):
        for where,i in [('edges',1),('edges',2),('nodes',5),('edges',5)]:
            g=exchange(g=mixed(FIR[0],FIR[1]));g[where][i]['android_binder_reply_sequence']='-'
            n,es=inspect(g)
            self.assertEqual(n['android_binder_reply_status'],'partial_evidence')
            self.assertEqual(es[0]['android_binder_reply_status'],'unverified_evidence')

    def test_unsupported_or_mixed_endpoint(self):
        g=exchange(g=mixed(FIR[0],FIR[1]));site,raw,case,label=g['edges'][1],g['edges'][2],g['nodes'][5],g['edges'][5]
        for records in [(site,dict(raw,analyzer='other'),case,label),(site,raw,case,dict(label,analyzer=FIR[0])),(dict(site,analyzer='other'),raw,case,label)]:
            self.assertEqual(compare_reply(*records),{'android_binder_reply_status':'unverified_evidence'})
