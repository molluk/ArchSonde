# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic Android API: FIR/K2 callback parameter calls, not runtime transactions."""
from collections import Counter
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from archsonde.jvm.kotlin import kotlin_graph
from archsonde.gradle.analyzer import tokens
from archsonde.core.android_flow import intent_dispatches, attach_dispatch_senders
from archsonde.core.android_connection import attach_connection_callbacks
from archsonde.core.android_binder_client import attach_binder_client_calls
from tests.jvm.test_fir_helper import local_jars

SOURCE='''package demo
import android.content.*
import android.os.*
abstract class Local : Binder() { fun play() {} }
class Good : ServiceConnection {
 override fun onServiceConnected(n: ComponentName, service: IBinder) {
  service.pingBinder()
  service.transact(1,null,null,0)
  service.queryLocalInterface("demo")
  (service as Local).play()
  val local = service as Local
  local.play()
 }
 override fun onServiceDisconnected(n: ComponentName) {}
}
class Bad : ServiceConnection {
 override fun onServiceConnected(n: ComponentName, service: IBinder) {
  val alias=service
  alias.pingBinder()
  var mutable=service as Local
  mutable.play()
  val closure={service.pingBinder()}
  (service as? Local)?.play()
 }
 override fun onServiceDisconnected(n: ComponentName) {}
}
class Fake { fun onServiceConnected(n: ComponentName,service: IBinder){service.pingBinder()} }
class Client {
 private val good=Good()
 private val bad=Bad()
 private val anon: ServiceConnection = object : ServiceConnection {
   override fun onServiceConnected(n: ComponentName, service: IBinder) {
     service.pingBinder()
   }
   override fun onServiceDisconnected(n: ComponentName) {}
 }
 fun bindGood(ctx: Context) {
   val i=Intent()
   ctx.bindService(i,good,0)
 }
 fun bindBad(ctx: Context) {
   val i=Intent()
   ctx.bindService(i,bad,0)
 }
 fun bindAnonymous(ctx: Context) {
   val i=Intent()
   ctx.bindService(i,anon,0)
 }
}
'''


def check_client(test, **options):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        stubs={
            'android/content/ComponentName.java':'package android.content; public class ComponentName {}',
            'android/content/Intent.java':'package android.content; public class Intent {}',
            'android/content/Context.java':'package android.content; public class Context { public boolean bindService(Intent i, ServiceConnection c, int f) { return false; } }',
            'android/content/ServiceConnection.java':'package android.content; import android.os.IBinder; public interface ServiceConnection { void onServiceConnected(ComponentName n, IBinder b); void onServiceDisconnected(ComponentName n); }',
            'android/os/IBinder.java':'package android.os; public interface IBinder { boolean pingBinder(); boolean isBinderAlive(); String getInterfaceDescriptor(); IInterface queryLocalInterface(String d); boolean transact(int c, Parcel in, Parcel out, int flags); interface DeathRecipient {} void linkToDeath(DeathRecipient d,int flags); boolean unlinkToDeath(DeathRecipient d,int flags); }',
            'android/os/Binder.java':'package android.os; public abstract class Binder implements IBinder {}',
            'android/os/IInterface.java':'package android.os; public interface IInterface {}',
            'android/os/Parcel.java':'package android.os; public class Parcel {}',
        }
        files=[]
        for rel,code in stubs.items():
            path=root/'api'/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(code,encoding='utf-8');files.append(str(path))
        classes=root/'classes';classes.mkdir()
        env={k:v for k,v in os.environ.items() if k not in {'JDK_JAVA_OPTIONS','JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVAC_OPTIONS','CLASSPATH'}}
        subprocess.run(['javac','-proc:none','-classpath',str(classes),'-d',str(classes),*files],env=env,check=True,timeout=30)
        src=root/'src';src.mkdir();(src/'Client.kt').write_text(SOURCE,encoding='utf-8')
        g=kotlin_graph(src,class_dirs=[classes],**options)
        test.assertTrue(g['compiler_clean'],g['diagnostics'])
        raw=[e for e in g['edges'] if e['kind']=='android_binder_client_call']
        test.assertEqual(Counter(e['android_binder_client_mode'] for e in raw),{'parameter_api':4,'direct_cast':1,'final_local_cast':1})
        test.assertEqual(len({e['source'] for e in raw}),2)
        test.assertTrue(all(e['evidence']=='inferred' and 'android_binder_cast_descriptor' not in e for e in raw))
        g=dict(g,nodes=[dict(n,project_id='client') for n in g['nodes']],edges=list(g['edges']))
        for i,(n,steps) in enumerate(intent_dispatches(tokens(SOURCE,source=True))):
            test.assertEqual(steps,[])
            g['nodes'].append(dict(n,id=f'dispatch:{i}',kind='android_intent_dispatch',path='Client.kt',project_id='client',android_flow_step_status='linked_steps'))
        r=attach_binder_client_calls(attach_connection_callbacks(attach_dispatch_senders(g)))
        test.assertEqual(r['android_binder_client_links'],{'client_call_candidates':2,'no_client_evidence':1})
        nodes={n['id']:n for n in r['nodes']}
        test.assertEqual(nodes['dispatch:0']['android_binder_client_call_count'],5)
        test.assertEqual(nodes['dispatch:0']['android_binder_client_cast_count'],2)
        test.assertEqual(nodes['dispatch:2']['android_binder_client_call_count'],1)
        test.assertTrue(nodes['dispatch:2']['android_connection_anonymous'])
        test.assertFalse(list(src.rglob('*.class')))
        (src/'Broken.kt').write_text('fun broken(){ missing() }',encoding='utf-8')
        partial=kotlin_graph(src,class_dirs=[classes],**options)
        test.assertFalse(partial['compiler_clean'])
        test.assertFalse(any(e['kind']=='android_binder_client_call' for e in partial['edges']))


@unittest.skipUnless(local_jars() and shutil.which('javac'),'FIR 1.9.0 and JDK required')
class FirClientAcceptanceTests(unittest.TestCase):
    def test_binder_client(self):
        check_client(self,experimental_fir=True)
