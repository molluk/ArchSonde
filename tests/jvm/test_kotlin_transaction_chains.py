# SPDX-License-Identifier: GPL-3.0-only
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from archsonde.jvm.kotlin import kotlin_graph, compiler_jars
from archsonde.jvm.kotlin_toolchain import require_k2


def check_chains(test, *, kotlin_home=None, k2=False):
    if not shutil.which('java') or not shutil.which('javac'):
        test.skipTest('JDK required')
    try:
        require_k2(kotlin_home) if k2 else compiler_jars(kotlin_home)
    except (OSError,ValueError):
        if kotlin_home is not None:
            raise
        test.skipTest('Pinned Kotlin compiler unavailable')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);project=root/'project';project.mkdir();stubs=root/'stubs';classes=root/'classes';classes.mkdir()
        sources={
            'Fragment.java':'package androidx.fragment.app; public class Fragment { public FragmentManager getChildFragmentManager(){return null;} public FragmentManager getParentFragmentManager(){return null;} }',
            'FragmentManager.java':'package androidx.fragment.app; public class FragmentManager { public FragmentTransaction beginTransaction(){return null;} }',
            'FragmentTransaction.java':'package androidx.fragment.app; public class FragmentTransaction { public FragmentTransaction add(int id, Fragment f){return this;} public FragmentTransaction hide(Fragment f){return this;} public FragmentTransaction show(Fragment f){return this;} public FragmentTransaction addToBackStack(String tag){return this;} public FragmentTransaction custom(){return this;} public int commit(){return 0;} public void commitNow(){} public int commitAllowingStateLoss(){return 0;} public void commitNowAllowingStateLoss(){} }'}
        for name,body in sources.items():
            p=stubs/'androidx/fragment/app'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body,encoding='utf-8')
        subprocess.run(['javac','--release','17','-d',str(classes),*map(str,stubs.rglob('*.java'))],check=True,timeout=60)
        (project/'Main.kt').write_text('''package demo
import androidx.fragment.app.*
class Main : Fragment() {
 fun run(other: Fragment, manager: FragmentManager, tx: FragmentTransaction) {
  childFragmentManager.beginTransaction().add(1, Main()).hide(this).addToBackStack("tag").commit()
  this.parentFragmentManager.beginTransaction().show(this).commitNow()
  other.childFragmentManager.beginTransaction().show(this).commit()
  manager.beginTransaction().show(this).commit()
  getChildFragmentManager().beginTransaction().show(this).commitAllowingStateLoss()
  getParentFragmentManager().beginTransaction().show(this).commitNowAllowingStateLoss()
  tx.show(this).commit()
  manager.beginTransaction().show(this).custom().commit()
  manager.beginTransaction().commit()
  manager.beginTransaction().show(this)
 }
 fun locals(manager: FragmentManager, other: Fragment, flag: Boolean) {
  val first = childFragmentManager.beginTransaction()
  first.add(1, Main())
  first.hide(this)
  first.addToBackStack("local")
  first.commit()
  var second: FragmentTransaction = manager.beginTransaction()
  second.show(other)
  second.commitNow()
  if (flag) {
   val nested = parentFragmentManager.beginTransaction()
   nested.show(this)
   nested.commitAllowingStateLoss()
  }
  val aliasSource = manager.beginTransaction()
  val alias = aliasSource
  aliasSource.show(this)
  aliasSource.commit()
  var changed = manager.beginTransaction()
  changed = manager.beginTransaction()
  changed.show(this)
  changed.commit()
  val interrupted = manager.beginTransaction()
  interrupted.show(this)
  other.toString()
  interrupted.commit()
  val unknown = manager.beginTransaction()
  unknown.custom()
  unknown.show(this)
  unknown.commit()
  val conditional = manager.beginTransaction()
  if (flag) conditional.show(this)
  conditional.commit()
  val fluent = manager.beginTransaction()
  fluent.show(this).commit()
  val empty = manager.beginTransaction()
  empty.commit()
  val unfinished = manager.beginTransaction()
  unfinished.show(this)
 }
 fun Main.extensionReceiver(other: Main) {
  // Same static type does not make an extension receiver the enclosing class instance.
  this.childFragmentManager.beginTransaction().show(other).commit()
 }
}
''',encoding='utf-8')
        g=kotlin_graph(project,kotlin_home=kotlin_home,class_dirs=[classes],experimental_fir=not k2,k2_preview=k2)
        test.assertTrue(g['compiler_clean'],g['diagnostics'])
        chains=sorted((n for n in g['nodes'] if n['kind']=='android_fragment_transaction' and n['android_screen_symbol_evidence']=='fir_direct_transaction_chain'),key=lambda n:n['line'])
        test.assertEqual(len(chains),7)
        test.assertEqual([n['android_tx_receiver'] for n in chains],['this','this','other_or_implicit','unknown','this','this','other_or_implicit'])
        test.assertEqual([n.get('android_tx_manager_getter') for n in chains],['getChildFragmentManager','getParentFragmentManager','getChildFragmentManager',None,'getChildFragmentManager','getParentFragmentManager','getChildFragmentManager'])
        test.assertEqual([n['android_tx_commit'] for n in chains],['commit','commitNow','commit','commit','commitAllowingStateLoss','commitNowAllowingStateLoss','commit'])
        test.assertEqual([n['android_tx_step_count'] for n in chains],[2,1,1,1,1,1,1])
        test.assertEqual(chains[0]['android_tx_back_stack'],'requested')
        test.assertTrue(all(n['android_screen_symbol_evidence']=='fir_direct_transaction_chain' for n in chains))
        idx={n['id']:n for n in g['nodes']}
        steps=[e for e in g['edges'] if e['source']==chains[0]['id'] and e['kind']=='screen_transaction_step']
        test.assertEqual([e['android_tx_order'] for e in steps],[1,2])
        test.assertEqual([idx[e['target']]['android_screen_api'] for e in steps],['add','hide'])
        locals_=sorted((n for n in g['nodes'] if n['kind']=='android_fragment_transaction'
                        and n['android_screen_symbol_evidence']=='fir_local_transaction_chain'),key=lambda n:n['line'])
        test.assertEqual(len(locals_),3,locals_)
        test.assertEqual([n['android_tx_receiver'] for n in locals_],['this','unknown','this'])
        test.assertEqual([n['android_tx_commit'] for n in locals_],['commit','commitNow','commitAllowingStateLoss'])
        test.assertEqual([n['android_tx_step_count'] for n in locals_],[2,1,1])
        test.assertEqual(locals_[0]['android_tx_back_stack'],'requested')
        for n,expected in zip(locals_,[['add','hide'],['show'],['show']]):
            steps=[e for e in g['edges'] if e['source']==n['id'] and e['kind']=='screen_transaction_step']
            test.assertEqual([e['android_tx_order'] for e in steps],list(range(1,len(expected)+1)))
            test.assertEqual([idx[e['target']]['android_screen_api'] for e in steps],expected)
            test.assertTrue(all(e['resolution']=='fir_local_symbol_chain' for e in steps))


class KotlinTransactionChainTests(unittest.TestCase):
    def test_fir(self):
        check_chains(self)

    def test_k2(self):
        check_chains(self,k2=True)
