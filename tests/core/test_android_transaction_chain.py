# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.android_transaction_chain import transaction_record


class TransactionProtocolTests(unittest.TestCase):
    def setUp(self):
        tx='Landroidx/fragment/app/FragmentTransaction;'
        self.row=['screen_transaction','m','Main.java','4','10','90','25',tx,
                  'Landroidx/fragment/app/Fragment;','getChildFragmentManager','this','commit','requested','40,70']
        self.operations={('m','Main.java',10,p):dict(id=str(p),kind='android_fragment_operation',
                          android_screen_api_owner=tx) for p in (40,70)}
        self.method=dict(kind='method',path='Main.java',line=1)

    def test_order_and_evidence(self):
        key,meta,targets=transaction_record(self.row,self.method,self.operations)
        self.assertEqual(key,'screen-transaction:Main.java:10:90')
        self.assertEqual(targets,['40','70'])
        self.assertEqual(meta['android_tx_receiver'],'this')
        self.assertEqual(meta['android_tx_manager_getter'],'getChildFragmentManager')
        self.assertEqual(meta['android_tx_back_stack'],'requested')

    def test_reject_invalid(self):
        for index,value in [(8,'Lfake/Fragment;'),(10,'unknown'),(11,'fakeCommit'),
                            (13,'1'),(13,'40,40'),(13,'70,40'),(6,'99999')]:
            row=self.row.copy();row[index]=value
            with self.subTest(index=index,value=value),self.assertRaises(ValueError):
                transaction_record(row,self.method,self.operations)
        with self.assertRaises(ValueError):transaction_record(self.row,self.method,{})


    def test_fir_ranges_and_order(self):
        row=self.row.copy();row[13]='30:40,60:70'
        ops={('m','Main.java',a,b):self.operations[('m','Main.java',10,b)]
             for a,b in [(30,40),(60,70)]}
        key,meta,targets=transaction_record(row,self.method,ops,fir=True)
        self.assertEqual(key,'kt-screen-transaction:Main.java:10:90')
        self.assertEqual(targets,['40','70'])
        self.assertEqual(meta['android_screen_symbol_evidence'],'fir_direct_transaction_chain')
        for ranges in ['30:40,39:70','60:70,30:40','20:40,60:70','30:40,60:90','30:40,30:40','40,70','30:41,60:70']:
            row[13]=ranges
            with self.subTest(ranges=ranges),self.assertRaises(ValueError):
                transaction_record(row,self.method,ops,fir=True)


    def test_local_transaction_ranges(self):
        row=self.row.copy();row[0]='screen_local_transaction';row[13]='30:40,60:70'
        ops={('m','Main.java',a,b):self.operations[('m','Main.java',10,b)]
             for a,b in [(30,40),(60,70)]}
        key,meta,targets=transaction_record(row,self.method,ops)
        self.assertEqual(key,'screen-transaction:Main.java:10:90')
        self.assertEqual(targets,['40','70'])
        self.assertEqual(meta['android_screen_symbol_evidence'],'javac_local_transaction_chain')
        with self.assertRaises(ValueError):
            transaction_record(row,self.method,ops,fir=True)
        for ranges in ['30:40,39:70','60:70,30:40','20:40,60:70','30:40,60:90','30:40,30:40','40,70','30:41,60:70']:
            row[13]=ranges
            with self.subTest(ranges=ranges),self.assertRaises(ValueError):
                transaction_record(row,self.method,ops)
