# SPDX-License-Identifier: GPL-3.0-only
"""Separate source snapshots and synthetic Android APIs; no analyzed code execution."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from archsonde.jvm.java import java_graph
from archsonde.core.android_service import attach_service_handlers
from archsonde.core.android_binder import attach_binder_returns
from archsonde.core.android_connection import attach_connection_callbacks
from archsonde.core.android_binder_client import attach_binder_client_calls
from archsonde.core.android_binder_transaction import attach_binder_transactions
from tests.jvm.test_java_connections import attach

CLIENT='''package demo;
import android.content.*;
import android.os.*;
final class Conn implements ServiceConnection {
 static final int PLAY=1+2;
 public void onServiceConnected(ComponentName n,IBinder binder) {
  binder.transact(PLAY,null,null,0);
  binder.transact(4,null,null,0);
  int dynamic=5;
  binder.transact(dynamic,null,null,0);
  binder.transact(1+5,null,null,0);
  binder.transact(0x01000000,null,null,0);
  binder.pingBinder();
 }
 public void onServiceDisconnected(ComponentName n) {}
}
class Client {
 final Conn connection=new Conn();
 void start(Context ctx) {
  Intent i = new Intent();
  ctx.bindService(i, connection, 0);
 }
}
'''

SERVER='''package demo;
import android.app.Service;
import android.content.Intent;
import android.os.*;
class B extends Binder {
 static final int PLAY=3;
 @Override protected boolean onTransact(int code,Parcel data,Parcel reply,int flags) {
  switch(code) {
   case PLAY: return true;
   case 4: case 5: return true;
   case 0x01000000: return true;
   default: return false;
  }
 }
}
class S extends Service {
 final B binder=new B();
 @Override public IBinder onBind(Intent i) {return binder;}
}
class Other extends Binder {
 @Override protected boolean onTransact(int code,Parcel data,Parcel reply,int flags) {
  switch(code) {case 3,4 -> {return true;} default -> {return false;}}
 }
}
class WrongSelector extends Binder {
 @Override protected boolean onTransact(int code,Parcel data,Parcel reply,int flags) {
  switch(flags) {case 3:return true;default:return false;}
 }
}
class WrongPosition extends Binder {
 @Override protected boolean onTransact(int code,Parcel data,Parcel reply,int flags) {
  code=3;switch(code) {case 3:return true;default:return false;}
 }
}
class Fake {
 protected boolean onTransact(int code,Parcel data,Parcel reply,int flags) {
  switch(code) {case 3:return true;default:return false;}
 }
}
'''


@unittest.skipUnless(shutil.which('java') and shutil.which('javac'),'JDK required')
class JavaBinderTransactionTests(unittest.TestCase):
    def test_codes_and_two_projects(self):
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
            client=root/'client';client.mkdir();(client/'Client.java').write_text(CLIENT,encoding='utf-8')
            server=root/'server';src=server/'app/src/main/java/demo/Server.java';src.parent.mkdir(parents=True);src.write_text(SERVER,encoding='utf-8')
            c=java_graph(client,class_dirs=[classes]);s=java_graph(server,class_dirs=[classes])
            self.assertTrue(c['compiler_clean'],c['diagnostics']);self.assertTrue(s['compiler_clean'],s['diagnostics'])
            raw=[e for e in c['edges'] if e['kind']=='android_binder_client_call']
            self.assertEqual([e['android_binder_transaction_code'] for e in raw if 'android_binder_transaction_code' in e],[3,4])
            cases=[n for n in s['nodes'] if n['kind']=='android_binder_transaction_case']
            self.assertEqual(sorted(n['android_binder_transaction_code'] for n in cases),[3,3,4,4,5])
            # Preserve separate project IDs and introduce only the already-resolved manifest route fixture.
            g=attach(c,CLIENT)
            g['nodes'].extend(dict(n,id='server:'+n['id'],project_id='server') for n in s['nodes'])
            g['edges'].extend(dict(e,source='server:'+e['source'],target='server:'+e['target']) for e in s['edges'])
            d=next(n for n in g['nodes'] if n['id']=='dispatch:0')
            d.update(android_flow_origin='Intent',android_target_package='demo.server',android_target_component='demo.S')
            g['nodes'].extend([dict(id='request',kind='android_package_request',project_id='client',path='Client.java',android_api='setClassName',android_target_package='demo.server',android_target_component='demo.S',android_link_status='component_candidate'),
                               dict(id='manifest',kind='android_manifest',project_id='server',path='app/src/main/AndroidManifest.xml',source_set='main',module_id='app'),
                               dict(id='component',kind='android_component',project_id='server',android_component_type='service',android_component_class='demo.S')])
            g['edges'].extend([dict(source=d['id'],target='request',kind='interaction_android_flow_step',android_flow_role='route'),
                               dict(source='request',target='component',kind='interaction_android_package',analyzer='workspace_android_literals'),
                               dict(source='manifest',target='component',kind='contains')])
            r=attach_binder_transactions(attach_binder_client_calls(attach_binder_returns(attach_connection_callbacks(attach_service_handlers(g)))))
            nodes={n['id']:n for n in r['nodes']}
            self.assertEqual(nodes[d['id']]['android_binder_transaction_status'],'partial_candidates')
            self.assertEqual(nodes[d['id']]['android_binder_transaction_count'],2)
            links=[e for e in r['edges'] if e['kind']=='interaction_android_binder_transaction']
            self.assertEqual(sorted(e['android_binder_transaction_code'] for e in links),[3,4])
            target=next(e['target'] for e in r['edges'] if e['kind']=='interaction_android_binder_return')
            methods={e['target'] for e in r['edges'] if e['kind']=='contains' and e['source']==target}
            self.assertTrue(all(any(e['kind']=='contains' and e['target']==link['target'] and e['source'] in methods for e in r['edges']) for link in links))
            self.assertFalse(list(client.rglob('*.class'))+list(server.rglob('*.class')))
            (server/'Broken.java').write_text('class Broken {void run(){missing();}}',encoding='utf-8')
            partial=java_graph(server,class_dirs=[classes])
            self.assertFalse(partial['compiler_clean'])
            self.assertFalse(any(n['kind']=='android_binder_transaction_case' for n in partial['nodes']))
