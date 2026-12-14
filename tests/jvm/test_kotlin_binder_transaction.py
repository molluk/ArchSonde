# SPDX-License-Identifier: GPL-3.0-only
"""FIR/K2 compiler-to-workspace integration on separate synthetic projects."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from archsonde.jvm.kotlin import kotlin_graph
from archsonde.gradle.analyzer import tokens
from archsonde.core.android_flow import intent_dispatches, attach_dispatch_senders
from archsonde.core.android_service import attach_service_handlers
from archsonde.core.android_connection import attach_connection_callbacks
from archsonde.core.android_binder import attach_binder_returns
from archsonde.core.android_binder_client import attach_binder_client_calls
from archsonde.core.android_binder_transaction import attach_binder_transactions
from tests.jvm.test_fir_helper import local_jars

CLIENT='''package demo
import android.content.*
import android.os.*
const val PLAY=3
const val COMPUTED=1+5
class Conn : ServiceConnection {
 override fun onServiceConnected(n: ComponentName, binder: IBinder) {
  binder.transact(PLAY,null,null,0)
  binder.transact(4,null,null,0)
  binder.transact(COMPUTED,null,null,0)
  val dynamic=5
  binder.transact(dynamic,null,null,0)
  binder.transact(1+5,null,null,0)
  binder.transact(0x01000000,null,null,0)
 }
 override fun onServiceDisconnected(n: ComponentName) {}
}
class Client {
 private val connection=Conn()
 fun start(ctx: Context) {
  val i=Intent()
  ctx.bindService(i,connection,0)
 }
}
'''

SERVER='''package demo
import android.app.Service
import android.content.Intent
import android.os.*
const val PLAY=3
const val COMPUTED=1+5
class B : Binder() {
 override fun onTransact(code:Int,data:Parcel?,reply:Parcel?,flags:Int):Boolean = when(code) {
  PLAY -> true
  4,5 -> true
  in 8..10 -> true
  COMPUTED -> true
  0x01000000 -> true
  else -> false
 }
}
class Other : Binder() {
 override fun onTransact(code:Int,data:Parcel?,reply:Parcel?,flags:Int):Boolean {
  when(code) { 3 -> return true; else -> return false }
 }
}
class Wrong : Binder() {
 override fun onTransact(code:Int,data:Parcel?,reply:Parcel?,flags:Int):Boolean = when(flags) {3 -> true; else -> false}
}
class S : Service() { override fun onBind(i: Intent): IBinder = B() }
'''


def check_transactions(test,**options):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        stubs={
            'android/content/ComponentName.java':'package android.content; public class ComponentName {}',
            'android/content/Intent.java':'package android.content; public class Intent {}',
            'android/content/Context.java':'package android.content; public class Context { public boolean bindService(Intent i,ServiceConnection c,int f){return false;} }',
            'android/content/ServiceConnection.java':'package android.content; import android.os.IBinder; public interface ServiceConnection {void onServiceConnected(ComponentName n,IBinder b); void onServiceDisconnected(ComponentName n);}',
            'android/os/IBinder.java':'package android.os; public interface IBinder {boolean pingBinder(); boolean transact(int c,Parcel in,Parcel out,int f);}',
            'android/os/Parcel.java':'package android.os; public class Parcel {}',
            'android/os/Binder.java':'package android.os; public class Binder implements IBinder {public boolean pingBinder(){return true;} public boolean transact(int c,Parcel in,Parcel out,int f){return false;} protected boolean onTransact(int c,Parcel in,Parcel out,int f){return false;}}',
            'android/app/Service.java':'package android.app; public abstract class Service {public abstract android.os.IBinder onBind(android.content.Intent i);}',
        }
        files=[]
        for rel,code in stubs.items():
            p=root/'api'/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(code,encoding='utf-8');files.append(str(p))
        classes=root/'classes';classes.mkdir()
        env={k:v for k,v in os.environ.items() if k not in {'JDK_JAVA_OPTIONS','JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVAC_OPTIONS','CLASSPATH'}}
        subprocess.run(['javac','-proc:none','-classpath',str(classes),'-d',str(classes),*files],env=env,check=True,timeout=30)
        client=root/'client';client.mkdir();(client/'Client.kt').write_text(CLIENT,encoding='utf-8')
        server=root/'server';src=server/'app/src/main/kotlin/demo/Server.kt';src.parent.mkdir(parents=True);src.write_text(SERVER,encoding='utf-8')
        c=kotlin_graph(client,class_dirs=[classes],**options);s=kotlin_graph(server,class_dirs=[classes],**options)
        test.assertTrue(c['compiler_clean'],c['diagnostics']);test.assertTrue(s['compiler_clean'],s['diagnostics'])
        raw=[e for e in c['edges'] if e['kind']=='android_binder_client_call']
        test.assertEqual(len(raw),6)
        test.assertEqual([e['android_binder_transaction_code'] for e in raw if 'android_binder_transaction_code' in e],[3,4])
        cases=[n for n in s['nodes'] if n['kind']=='android_binder_transaction_case']
        test.assertEqual(sorted(n['android_binder_transaction_code'] for n in cases),[3,3,4,5])
        test.assertTrue(all(n['evidence']=='inferred' and n['offset_unit']=='utf16_source' for n in cases))
        g=dict(c,nodes=[dict(n,project_id='client') for n in c['nodes']],edges=list(c['edges']))
        for i,(n,steps) in enumerate(intent_dispatches(tokens(CLIENT,source=True))):
            test.assertEqual(steps,[])
            g['nodes'].append(dict(n,id=f'dispatch:{i}',kind='android_intent_dispatch',path='Client.kt',project_id='client',android_flow_step_status='linked_steps'))
        g=attach_dispatch_senders(g)
        g['nodes'].extend(dict(n,id='server:'+n['id'],project_id='server') for n in s['nodes'])
        g['edges'].extend(dict(e,source='server:'+e['source'],target='server:'+e['target']) for e in s['edges'])
        d=next(n for n in g['nodes'] if n['id']=='dispatch:0')
        d.update(android_flow_origin='Intent',android_target_package='demo.server',android_target_component='demo.S')
        g['nodes'].extend([dict(id='request',kind='android_package_request',project_id='client',path='Client.kt',android_api='setClassName',android_target_package='demo.server',android_target_component='demo.S',android_link_status='component_candidate'),
                           dict(id='manifest',kind='android_manifest',project_id='server',path='app/src/main/AndroidManifest.xml',source_set='main',module_id='app'),
                           dict(id='component',kind='android_component',project_id='server',android_component_type='service',android_component_class='demo.S')])
        g['edges'].extend([dict(source=d['id'],target='request',kind='interaction_android_flow_step',android_flow_role='route'),
                           dict(source='request',target='component',kind='interaction_android_package',analyzer='workspace_android_literals'),
                           dict(source='manifest',target='component',kind='contains')])
        r=attach_binder_transactions(attach_binder_client_calls(attach_binder_returns(attach_connection_callbacks(attach_service_handlers(g)))))
        nodes={n['id']:n for n in r['nodes']}
        test.assertEqual(nodes[d['id']]['android_binder_transaction_status'],'partial_candidates')
        test.assertEqual(nodes[d['id']]['android_binder_transaction_count'],2)
        links=[e for e in r['edges'] if e['kind']=='interaction_android_binder_transaction']
        test.assertEqual(sorted(e['android_binder_transaction_code'] for e in links),[3,4])
        test.assertTrue(all(e.get('offset_unit')=='utf16_source' for e in links))
        target=next(e['target'] for e in r['edges'] if e['kind']=='interaction_android_binder_return')
        methods={e['target'] for e in r['edges'] if e['kind']=='contains' and e['source']==target}
        test.assertTrue(all(any(e['kind']=='contains' and e['target']==link['target'] and e['source'] in methods for e in r['edges']) for link in links))
        test.assertFalse(list(client.rglob('*.class'))+list(server.rglob('*.class')))
        (server/'Broken.kt').write_text('fun broken(){ missing() }',encoding='utf-8')
        partial=kotlin_graph(server,class_dirs=[classes],**options)
        test.assertFalse(partial['compiler_clean'])
        test.assertFalse(any(n['kind']=='android_binder_transaction_case' or n.get('android_binder_transaction_handler_evidence') for n in partial['nodes']))


@unittest.skipUnless(local_jars() and shutil.which('javac'),'FIR 1.9.0 and JDK required')
class FirTransactionAcceptanceTests(unittest.TestCase):
    def test_binder_transactions(self):
        check_transactions(self,experimental_fir=True)
