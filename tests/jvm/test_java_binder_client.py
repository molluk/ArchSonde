# SPDX-License-Identifier: GPL-3.0-only
"""Compiler-to-workspace Binder client call candidates with synthetic Android API."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from collections import Counter
from archsonde.jvm.java import java_graph
from archsonde.core.android_connection import attach_connection_callbacks
from archsonde.core.android_binder_client import attach_binder_client_calls
from tests.jvm.test_java_connections import attach

SOURCE='''package demo;
import android.os.*;
import android.content.*;
abstract class Local extends Binder {
 public void play(){}
 public static void staticCall(){}
}
abstract class Base implements ServiceConnection {
 public void onServiceDisconnected(ComponentName n){}
}
final class Good extends Base {
 public void onServiceConnected(ComponentName n, IBinder service) {
  service.pingBinder();
  service.transact(1,null,null,0);
  service.queryLocalInterface("demo");
  ((Local)service).play();
  final Local local=(Local)service;
  local.play();
  Local mutable=(Local)service;
  mutable.play();
  IBinder alias=service;
  alias.pingBinder();
  ((Local)service).staticCall();
  Runnable r=()->service.pingBinder();
 }
}
final class Mutable extends Base {
 public void onServiceConnected(ComponentName n, IBinder service) {
  service.pingBinder();
  service=null;
 }
}
class Fake {
 public void onServiceConnected(ComponentName n, IBinder service) {
  service.pingBinder();
 }
}
class Client {
 private final Good good=new Good();
 private final Mutable mutable=new Mutable();
 void start(Context ctx) {
  Intent i = new Intent();
  ctx.bindService(i, good, 0);
 }
 void second(Context ctx) {
  Intent i = new Intent();
  ctx.bindService(i, mutable, 0);
 }
}
'''


@unittest.skipUnless(shutil.which('java') and shutil.which('javac'),'JDK required')
class JavaBinderClientTests(unittest.TestCase):
    def test_client_parameter_uses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            stubs={
                'android/content/ComponentName.java':'package android.content; public class ComponentName {}',
                'android/content/Intent.java':'package android.content; public class Intent {}',
                'android/content/Context.java':'package android.content; public class Context { public boolean bindService(Intent i, ServiceConnection c, int f) { return false; } }',
                'android/content/ServiceConnection.java':'package android.content; import android.os.IBinder; public interface ServiceConnection { void onServiceConnected(ComponentName n, IBinder b); void onServiceDisconnected(ComponentName n); }',
                'android/os/IBinder.java':'package android.os; public interface IBinder { boolean pingBinder(); boolean isBinderAlive(); String getInterfaceDescriptor(); IInterface queryLocalInterface(String d); boolean transact(int c, Parcel in, Parcel out, int flags); interface DeathRecipient {} void linkToDeath(DeathRecipient d, int flags); boolean unlinkToDeath(DeathRecipient d,int flags); }',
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
            src=root/'src';src.mkdir();(src/'Client.java').write_text(SOURCE,encoding='utf-8')
            g=java_graph(src,class_dirs=[classes])
            self.assertTrue(g['compiler_clean'],g['diagnostics'])
            raw=[e for e in g['edges'] if e['kind']=='android_binder_client_call']
            self.assertEqual(Counter(e['android_binder_client_mode'] for e in raw),{'parameter_api':3,'direct_cast':1,'final_local_cast':1})
            self.assertEqual(len({e['source'] for e in raw}),1)
            self.assertEqual(len({e['offset'] for e in raw}),5)
            r=attach_binder_client_calls(attach_connection_callbacks(attach(g,SOURCE)))
            self.assertEqual(r['android_binder_client_links'],{'client_call_candidates':1,'no_client_evidence':1})
            nodes={n['id']:n for n in r['nodes']}
            self.assertEqual(nodes['dispatch:0']['android_binder_client_call_count'],5)
            self.assertEqual(nodes['dispatch:0']['android_binder_client_cast_count'],2)
            links=[e for e in r['edges'] if e['kind']=='interaction_android_binder_client_call']
            self.assertEqual({nodes[e['target']]['jvm_name'] for e in links},{'pingBinder','transact','queryLocalInterface','play'})
            self.assertFalse(any(e['source']=='dispatch:1' for e in links))
            self.assertFalse(list(src.rglob('*.class')))
            (src/'Broken.java').write_text('class Broken { void run(){ missing(); } }',encoding='utf-8')
            partial=java_graph(src,class_dirs=[classes])
            self.assertFalse(partial['compiler_clean'])
            self.assertFalse(any(e['kind']=='android_binder_client_call' for e in partial['edges']))
