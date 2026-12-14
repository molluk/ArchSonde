# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic Android API: full Java helper and Parcel decoder regression."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from archsonde.jvm.java import java_graph

SOURCE='''package demo;
import android.os.*;import android.content.*;
class C implements ServiceConnection {
 public void onServiceDisconnected(ComponentName n){}
 public void onServiceConnected(ComponentName n,IBinder binder){
  final Parcel p=Parcel.obtain();p.writeInterfaceToken("demo.I");p.writeInt(2);p.writeString("a");binder.transact(3,p,null,0);
  final Parcel q=Parcel.obtain();q.writeString("b");q.writeInt(1);binder.transact(4,q,null,1);
  final Parcel empty=Parcel.obtain();binder.transact(5,empty,null,0);
  final Parcel alias=Parcel.obtain();Parcel other=alias;other.writeInt(1);binder.transact(6,alias,null,0);
  final Parcel reset=Parcel.obtain();reset.writeInt(1);reset.setDataPosition(0);binder.transact(7,reset,null,0);
  final Parcel nested=Parcel.obtain();if(n!=null)nested.writeInt(1);binder.transact(8,nested,null,0);
  final Parcel token=Parcel.obtain();token.writeInterfaceToken(n.toString());binder.transact(9,token,null,0);
  final Parcel bad=Parcel.obtain();bad.writeInt(1);binder.transact(10,bad,empty,0);
 }
}
abstract class B extends Binder {
 protected boolean onTransact(int code,Parcel data,Parcel reply,int flags){
  switch(code){
   case 3: data.enforceInterface("demo.I");int x=data.readInt();String y=data.readString();return true;
   case 4: data.readInt();data.readString();return true;
   case 5:return true;
   case 6: Parcel alias=data;alias.readInt();return true;
   case 7: data.setDataPosition(0);data.readInt();return true;
   case 8: if(flags!=0)data.readInt();return true;
   case 9: data.enforceInterface("demo.Other");return true;
   case 10: reply.readInt();return true;
   default:return false;
  }
 }
}
abstract class Arrow extends Binder {protected boolean onTransact(int code,Parcel data,Parcel reply,int flags){switch(code){case 3,4 -> {data.readInt();return true;} default -> {return false;}}}}
'''


@unittest.skipUnless(shutil.which('java') and shutil.which('javac'),'JDK required')
class JavaParcelTests(unittest.TestCase):
    def test_request_shapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            stubs={
                'android/content/ComponentName.java':'package android.content; public class ComponentName {}',
                'android/content/ServiceConnection.java':'package android.content; import android.os.IBinder; public interface ServiceConnection {void onServiceConnected(ComponentName n,IBinder b); void onServiceDisconnected(ComponentName n);}',
                'android/os/IBinder.java':'package android.os; public interface IBinder {boolean transact(int c,Parcel in,Parcel out,int f);}',
                'android/os/Binder.java':'package android.os; public abstract class Binder implements IBinder {protected boolean onTransact(int c,Parcel in,Parcel out,int f){return false;}}',
                'android/os/Parcel.java':'package android.os; public class Parcel { public static Parcel obtain(){return new Parcel();} public void writeInt(int i){} public int readInt(){return 0;} public void writeString(String s){} public String readString(){return null;} public void writeInterfaceToken(String s){} public void enforceInterface(String s){} public void setDataPosition(int p){} }',
            }
            files=[]
            for rel,code in stubs.items():
                p=root/'api'/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(code,encoding='utf-8');files.append(str(p))
            classes=root/'classes';classes.mkdir()
            env={k:v for k,v in os.environ.items() if k not in {'JDK_JAVA_OPTIONS','JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVAC_OPTIONS','CLASSPATH'}}
            subprocess.run(['javac','-proc:none','-classpath',str(classes),'-d',str(classes),*files],env=env,check=True,timeout=30)
            src=root/'src';src.mkdir();(src/'Client.java').write_text(SOURCE,encoding='utf-8')
            g=java_graph(src,class_dirs=[classes])
            self.assertTrue(g['compiler_clean'],g['diagnostics'])
            seq='android_binder_parcel_sequence';tok='android_binder_parcel_token';code='android_binder_transaction_code'
            raw=[e for e in g['edges'] if e['kind']=='android_binder_client_call']
            self.assertEqual(len(raw),8)
            self.assertEqual({e[code]:(e[seq],e[tok]) for e in raw if seq in e},{3:('token,int,string','demo.I'),4:('string,int',''),5:('-','')})
            cases=[n for n in g['nodes'] if n['kind']=='android_binder_transaction_case']
            self.assertEqual(len(cases),10)
            self.assertEqual(sorted((n[code],n[seq],n[tok]) for n in cases if seq in n),
                             sorted([(3,'token,int,string','demo.I'),(4,'int,string',''),(5,'-',''),(9,'token','demo.Other'),(3,'int',''),(4,'int','')]))
            by_id={n['id']:n for n in cases}
            for e in g['edges']:
                if e['kind']=='contains' and e['target'] in by_id:
                    self.assertEqual({k:e.get(k) for k in (seq,tok,code)},{k:by_id[e['target']].get(k) for k in (seq,tok,code)})
            self.assertFalse(list(src.rglob('*.class')))
            (src/'Broken.java').write_text('class Broken {void run(){missing();}}',encoding='utf-8')
            partial=java_graph(src,class_dirs=[classes])
            self.assertFalse(partial['compiler_clean'])
            self.assertFalse(any(seq in item for item in [*partial['nodes'],*partial['edges']]))
