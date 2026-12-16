# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.android_binder_reply import reply_fields,reply_summary
from archsonde.core.android_binder_parcel import parcel_fields
from tests.core.test_android_binder_parcel import inspect,shaped
from tests.core.test_android_binder_transaction import fixture
from tests.core.test_android_binder_transaction_fir import mixed,FIR


def exchange(c='exception,int,string',s='exception,int,string',g=None):
    if g is None:g=shaped()
    for e in g['edges'][1:3]:e.update(reply_fields(c,client=True))
    g['nodes'][5].update(reply_fields(s));g['edges'][5].update(reply_fields(s))
    return g


class ReplyTests(unittest.TestCase):
    def test_validation(self):
        for seq in ('none','token','int,exception','exception,exception','parcelable','int,',','.join(['string']*33),None):
            with self.subTest(seq=seq),self.assertRaises(ValueError):reply_fields(seq)
        self.assertEqual(reply_fields('none',client=True),{'android_binder_reply_sequence':'none'})
        self.assertEqual(reply_fields(''),{})

    def test_extended_shapes_and_budget(self):
        seq='exception,long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle'
        self.assertEqual(reply_fields(seq)['android_binder_reply_sequence'],seq)
        max_seq=','.join(['boolean_array']*32)
        self.assertEqual(reply_fields(max_seq)['android_binder_reply_sequence'],max_seq)
        with self.assertRaises(ValueError):reply_fields(max_seq+',int')
        for a,b in [('long','double'),('boolean','int'),('int_array','long_array')]:
            self.assertEqual(inspect(exchange(a,b))[1][0]['android_binder_reply_status'],'sequence_mismatch')

    def test_flat_bundle_reply_direction(self):
        for client,server,status in [
            ('exception,bundle[id:long]','exception,bundle[id:long;name:string]','matching_sequence'),
            ('bundle[id:int]','bundle[id:long]','sequence_mismatch'),
            ('bundle[id:long]','bundle[]','sequence_mismatch'),
            ('bundle','bundle[id:long]','partial_evidence'),
        ]:
            with self.subTest(client=client,server=server):
                _,edges=inspect(exchange(client,server))
                self.assertEqual(edges[0]['android_binder_reply_status'],status)
        with self.assertRaises(ValueError):reply_fields('bundle[id:bundle]')
    
    def test_matching(self):
        n,es=inspect(exchange());self.assertEqual(n['android_binder_reply_status'],'match_candidates')
        self.assertEqual(n['android_binder_reply_match_count'],1)
        self.assertEqual(es[0]['android_binder_reply_client_sequence'],'exception,int,string')
        self.assertEqual(es[0]['android_binder_reply_server_sequence'],'exception,int,string')
        self.assertEqual(inspect(exchange('-','-'))[0]['android_binder_reply_status'],'match_candidates')

    def test_mismatch_independent_of_request(self):
        for c,s in [('int,string','string,int'),('exception,int','int'),('-','int')]:
            n,es=inspect(exchange(c,s));self.assertEqual(n['android_binder_reply_status'],'mismatch_candidates')
            self.assertEqual(n['android_binder_reply_mismatch_count'],1)
            self.assertEqual(es[0]['android_binder_reply_status'],'sequence_mismatch')
            self.assertEqual(n['android_binder_parcel_status'],'match_candidates')
            self.assertEqual(n['android_binder_transaction_status'],'transaction_candidates')
        n,es=inspect(exchange(g=shaped('int,string','string,int','','')))
        self.assertEqual(n['android_binder_reply_status'],'match_candidates');self.assertEqual(n['android_binder_parcel_status'],'mismatch_candidates')

    def test_none_vs_unknown(self):
        n,es=inspect(exchange('none','int'));self.assertEqual(n['android_binder_reply_status'],'not_requested')
        self.assertEqual(es[0]['android_binder_reply_status'],'no_reply_requested')
        self.assertEqual(inspect(exchange('','int'))[0]['android_binder_reply_status'],'partial_evidence')
        self.assertEqual(inspect(exchange('int',''))[0]['android_binder_reply_status'],'partial_evidence')
        self.assertEqual(inspect(fixture())[0]['android_binder_reply_status'],'no_reply_evidence')

    def test_provenance(self):
        for where,i in [('edges',1),('edges',2),('nodes',5),('edges',5)]:
            g=exchange();g[where][i]['android_binder_reply_sequence']='-'
            n,es=inspect(g);self.assertEqual(es[0]['android_binder_reply_status'],'unverified_evidence')
            self.assertEqual(n['android_binder_reply_status'],'partial_evidence')

    def test_mixed_old_snapshot(self):
        g=mixed(FIR[0],'javac');n,es=inspect(exchange('','int',g));self.assertEqual(n['android_binder_reply_status'],'partial_evidence')
        n,es=inspect(mixed(FIR[1],FIR[0]));self.assertEqual(n['android_binder_reply_status'],'no_reply_evidence')

    def test_partial_budget(self):
        g=exchange();g['nodes'][0]['android_binder_client_call_count']=2
        for e in g['edges'][1:3]:g['edges'].append(dict(e,offset=90,android_binder_transaction_code=4))
        n,es=inspect(g);self.assertEqual(n['android_binder_reply_status'],'partial_evidence')
        n,es=inspect(exchange(),max_edges=6);self.assertEqual(n['android_binder_reply_status'],'no_transaction_candidates');self.assertFalse(es)

    def test_summary(self):
        self.assertEqual(reply_summary('transaction_candidates',['matching_sequence','no_reply_requested'])['android_binder_reply_status'],'match_candidates')
        self.assertEqual(reply_summary('partial_candidates',['no_reply_requested'])['android_binder_reply_status'],'partial_evidence')
        self.assertEqual(reply_summary('transaction_candidates',['matching_sequence','sequence_mismatch'])['android_binder_reply_status'],'mismatch_candidates')


    def test_nested_bundle_reply_direction(self):
        client='exception,bundle[result:bundle[count:int]]'
        server='exception,bundle[result:bundle[count:int;extra:string]]'
        self.assertEqual(inspect(exchange(client,server))[1][0]['android_binder_reply_status'],'matching_sequence')
        self.assertEqual(inspect(exchange(server,client))[1][0]['android_binder_reply_status'],'sequence_mismatch')
        self.assertEqual(inspect(exchange(client,'exception,bundle[result:bundle[count:long]]'))[1][0]['android_binder_reply_status'],'sequence_mismatch')


    def test_nested_bundle_all_frontend_pairs(self):
        for client in ('javac', *FIR):
            for server in ('javac', *FIR):
                for mismatch in (False, True):
                    with self.subTest(client=client,server=server,mismatch=mismatch):
                        g=mixed(client,server)
                        request_writer='bundle[user:bundle[id:long;name:string];version:int]'
                        request_reader='bundle[user:bundle[id:int]]' if mismatch else 'bundle[user:bundle[id:long]]'
                        for e in g['edges'][1:3]:
                            e.update(parcel_fields(request_writer,''))
                        g['nodes'][5].update(parcel_fields(request_reader,''))
                        g['edges'][5].update(parcel_fields(request_reader,''))
                        reply_writer='exception,bundle[result:bundle[count:int;extra:string]]'
                        reply_reader='exception,bundle[result:bundle[count:long]]' if mismatch else 'exception,bundle[result:bundle[count:int]]'
                        _,edges=inspect(exchange(reply_reader,reply_writer,g))
                        self.assertEqual(len(edges),1)
                        expected='sequence_mismatch' if mismatch else 'matching_sequence'
                        self.assertEqual(edges[0]['android_binder_parcel_status'],expected)
                        self.assertEqual(edges[0]['android_binder_reply_status'],expected)


    def test_typed_object_reply_is_partial_or_mismatch(self):
        op='exception,typed_object[Ldemo/Item;]'
        self.assertEqual(reply_fields(op)['android_binder_reply_sequence'],op)
        for other,status,summary in [(op,'partial_evidence','partial_evidence'),
                ('exception,typed_object[Ldemo/Other;]','sequence_mismatch','mismatch_candidates')]:
            n,edges=inspect(exchange(other,op))
            self.assertEqual(edges[0]['android_binder_reply_status'],status)
            self.assertEqual(n['android_binder_reply_status'],summary)
