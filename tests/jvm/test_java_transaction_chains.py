# SPDX-License-Identifier: GPL-3.0-only
import shutil
import tempfile
import unittest
from pathlib import Path
from archsonde.jvm.java import java_graph


@unittest.skipUnless(shutil.which('java'),'JDK required')
class JavaTransactionChainTests(unittest.TestCase):
    def test_direct_chains_and_unmatched(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            sources={
              'androidx/fragment/app/Fragment.java':'package androidx.fragment.app; public class Fragment {public FragmentManager getChildFragmentManager(){return null;} public FragmentManager getParentFragmentManager(){return null;}}',
              'androidx/fragment/app/FragmentManager.java':'package androidx.fragment.app; public class FragmentManager {public FragmentTransaction beginTransaction(){return null;}}',
              'androidx/fragment/app/FragmentTransaction.java':'package androidx.fragment.app; public class FragmentTransaction {public FragmentTransaction add(int id,Fragment f){return this;} public FragmentTransaction hide(Fragment f){return this;} public FragmentTransaction show(Fragment f){return this;} public FragmentTransaction addToBackStack(String tag){return this;} public FragmentTransaction custom(){return this;} public int commit(){return 0;} public void commitNow(){}}',
              'demo/Main.java':'''package demo;
import androidx.fragment.app.*;
class Main extends Fragment {
 void run(Fragment other,FragmentManager manager,FragmentTransaction tx) {
 getChildFragmentManager().beginTransaction().add(1,new Main()).hide(this).addToBackStack("tag").commit();
 this.getParentFragmentManager().beginTransaction().show(this).commitNow();
 other.getChildFragmentManager().beginTransaction().show(this).commit();
 manager.beginTransaction().show(this).commit();
 tx.show(this).commit();
 manager.beginTransaction().show(this).custom().commit();
 manager.beginTransaction().commit();
 manager.beginTransaction().show(this);
 }
}'''}
            for rel,body in sources.items():
                path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(body,encoding='utf-8')
            graph=java_graph(root)
            self.assertTrue(graph['compiler_clean'],graph['diagnostics'])
            chains=sorted((n for n in graph['nodes'] if n['kind']=='android_fragment_transaction'),key=lambda n:n['line'])
            self.assertEqual(len(chains),4)
            self.assertEqual([n['android_tx_receiver'] for n in chains],['this','this','other_or_implicit','unknown'])
            self.assertEqual([n['android_tx_step_count'] for n in chains],[2,1,1,1])
            self.assertEqual(chains[0]['android_tx_back_stack'],'requested')
            self.assertEqual(chains[1]['android_tx_commit'],'commitNow')
            steps=[e for e in graph['edges'] if e['source']==chains[0]['id'] and e['kind']=='screen_transaction_step']
            self.assertEqual([e['android_tx_order'] for e in steps],[1,2])
            nodes={n['id']:n for n in graph['nodes']}
            self.assertEqual([nodes[e['target']]['android_screen_api'] for e in steps],['add','hide'])

    def test_local_transaction_symbols_and_barriers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            sources={
              'androidx/fragment/app/Fragment.java':'package androidx.fragment.app; public class Fragment {public FragmentManager getChildFragmentManager(){return null;} public FragmentManager getParentFragmentManager(){return null;}}',
              'androidx/fragment/app/FragmentManager.java':'package androidx.fragment.app; public class FragmentManager {public FragmentTransaction beginTransaction(){return null;}}',
              'androidx/fragment/app/FragmentTransaction.java':'package androidx.fragment.app; public class FragmentTransaction {public FragmentTransaction add(int id,Fragment f){return this;} public FragmentTransaction hide(Fragment f){return this;} public FragmentTransaction show(Fragment f){return this;} public FragmentTransaction addToBackStack(String tag){return this;} public FragmentTransaction custom(){return this;} public int commit(){return 0;} public void commitNow(){} public int commitAllowingStateLoss(){return 0;} public void commitNowAllowingStateLoss(){}}',
              'demo/Main.java':'''package demo;
import androidx.fragment.app.*;
class Main extends Fragment {
 static class R { static class id {static int host=1;} }
 void valid(Fragment child) {
  final FragmentTransaction tx=getChildFragmentManager().beginTransaction();
  tx.add(R.id.host,new Main()); tx.hide(child); tx.addToBackStack("tag"); tx.commit();
 }
 void inferred(Fragment other) {
  var tx=other.getParentFragmentManager().beginTransaction();
  tx.show(this);tx.commitNow();
 }
 void mutable(FragmentManager m) {
  FragmentTransaction tx=m.beginTransaction();tx.show(this);tx.commitAllowingStateLoss();
  tx=m.beginTransaction();tx.show(this);tx.commit();
 }
 void nested(FragmentManager m,boolean flag) {if(flag){var tx=m.beginTransaction();tx.show(this);tx.commitNowAllowingStateLoss();}}
 void alias(FragmentManager m) {var tx=m.beginTransaction();var alias=tx;alias.show(this);tx.commit();}
 void reassign(FragmentManager m) {var tx=m.beginTransaction();tx=m.beginTransaction();tx.show(this);tx.commit();}
 void branch(FragmentManager m,boolean flag){var tx=m.beginTransaction();if(flag) tx.show(this);tx.commit();}
 void unrelated(FragmentManager m){var tx=m.beginTransaction();tx.show(this);other();tx.commit();}
 void unknown(FragmentManager m){var tx=m.beginTransaction();tx.show(this);tx.custom();tx.commit();}
 void noCommit(FragmentManager m){var tx=m.beginTransaction();tx.show(this);}
 void empty(FragmentManager m){var tx=m.beginTransaction();tx.commit();}
 void argCall(FragmentManager m){var tx=m.beginTransaction();tx.show(arg(tx));tx.commit();}
 void capture(FragmentManager m){var tx=m.beginTransaction();tx.show(new Main(){void f(){tx.commit();}});tx.commit();}
 void fluent(FragmentManager m){var tx=m.beginTransaction();tx.show(this).commit();}
 Fragment arg(FragmentTransaction tx){return this;} void other(){}
}'''}
            for rel,body in sources.items():
                path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(body,encoding='utf-8')
            graph=java_graph(root)
            self.assertTrue(graph['compiler_clean'],graph['diagnostics'])
            chains=sorted((n for n in graph['nodes'] if n['kind']=='android_fragment_transaction'),key=lambda n:n['offset'])
            self.assertEqual(len(chains),4)
            self.assertTrue(all(n['android_screen_symbol_evidence']=='javac_local_transaction_chain' for n in chains))
            self.assertEqual([n['android_tx_receiver'] for n in chains],['this','other_or_implicit','unknown','unknown'])
            self.assertEqual([n['android_tx_commit'] for n in chains],['commit','commitNow','commitAllowingStateLoss','commitNowAllowingStateLoss'])
            self.assertEqual([n['android_tx_step_count'] for n in chains],[2,1,1,1])
            self.assertEqual(chains[0]['android_tx_back_stack'],'requested')
            idx={n['id']:n for n in graph['nodes']}
            parents={e['target']:idx[e['source']]['name'] for e in graph['edges'] if e['kind']=='contains' and idx[e['target']]['kind']=='android_fragment_transaction'}
            self.assertEqual([parents[n['id']] for n in chains],['valid','inferred','mutable','nested'])
            steps=[e for e in graph['edges'] if e['source']==chains[0]['id'] and e['kind']=='screen_transaction_step']
            self.assertEqual([e['android_tx_order'] for e in steps],[1,2])
            self.assertEqual([idx[e['target']]['android_screen_api'] for e in steps],['add','hide'])
            self.assertTrue(all(e['resolution']=='javac_local_receiver_chain' for e in steps))
