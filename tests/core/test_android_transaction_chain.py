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
