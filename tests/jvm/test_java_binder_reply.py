# SPDX-License-Identifier: GPL-3.0-only
"""Full Java adapter acceptance for reply shape evidence."""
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
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();p.writeInterfaceToken("demo.I");p.writeInt(2);binder.transact(3,p,r,0);r.readException();int x=r.readInt();String y=r.readString();p.recycle();r.recycle();}
  {final Parcel r=Parcel.obtain();final Parcel p=Parcel.obtain();binder.transact(4,p,r,0);r.readString();r.readInt();}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(5,p,r,0);}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(6,p,r,0);r.setDataPosition(0);r.readInt();}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(7,p,r,0);if(n!=null)r.readInt();}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(8,p,r,1);r.readInt();}
  {final Parcel p=Parcel.obtain();binder.transact(9,p,null,1);}
  {final Parcel p=Parcel.obtain();binder.transact(10,p,p,0);p.readInt();}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(11,p,r,0);r.readInt();r.readException();}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(12,p,r,0);r.recycle();r.readInt();}
 }
}
abstract class B extends Binder {
 protected boolean onTransact(int code,Parcel data,Parcel reply,int flags){
  switch(code){
   case 3: data.enforceInterface("demo.I");int x=data.readInt();reply.writeNoException();reply.writeInt(x);reply.writeString("a");return true;
   case 4: reply.writeInt(1);reply.writeString("a");return true;
   case 5: return true;
   case 6: reply.writeInt(1);return true;
   case 7: if(flags!=0)reply.writeInt(1);return true;
   case 8: reply.writeInt(1);return false;
   case 9: return true;
   case 10: reply.writeInt(1);data.readInt();return true;
   case 11: reply.writeInt(1);reply.writeNoException();return true;
   case 12: reply.writeInt(1);reply.setDataPosition(0);return true;
   default:return false;
  }
 }
}
'''


@unittest.skipUnless(shutil.which('java') and shutil.which('javac'),'JDK required')
class JavaReplyTests(unittest.TestCase):
    def test_response_shapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            stubs={
                'android/content/ComponentName.java':'package android.content; public class ComponentName {}',
                'android/content/ServiceConnection.java':'package android.content; import android.os.IBinder; public interface ServiceConnection {void onServiceConnected(ComponentName n,IBinder b); void onServiceDisconnected(ComponentName n);}',
                'android/os/IBinder.java':'package android.os; public interface IBinder {boolean transact(int c,Parcel in,Parcel out,int f);}',
                'android/os/Binder.java':'package android.os; public abstract class Binder implements IBinder {protected boolean onTransact(int c,Parcel in,Parcel out,int f){return false;}}',
                'android/os/Parcel.java':'package android.os; public class Parcel {public static Parcel obtain(){return new Parcel();} public void writeInt(int i){} public int readInt(){return 0;} public void writeString(String s){} public String readString(){return null;} public void writeInterfaceToken(String s){} public void enforceInterface(String s){} public void setDataPosition(int p){} public void readException(){} public void writeNoException(){} public void recycle(){}}',
            }
            files=[]
            for rel,code in stubs.items():
                p=root/'api'/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(code,encoding='utf-8');files.append(str(p))
            classes=root/'classes';classes.mkdir()
            env={k:v for k,v in os.environ.items() if k not in {'JDK_JAVA_OPTIONS','JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVAC_OPTIONS','CLASSPATH'}}
            subprocess.run(['javac','-proc:none','-classpath',str(classes),'-d',str(classes),*files],env=env,check=True,timeout=30)
            src=root/'src';src.mkdir();(src/'Reply.java').write_text(SOURCE,encoding='utf-8')
            g=java_graph(src,class_dirs=[classes])
            self.assertTrue(g['compiler_clean'],g['diagnostics'])
            seq='android_binder_parcel_sequence';reply='android_binder_reply_sequence';code='android_binder_transaction_code'
            raw=[e for e in g['edges'] if e['kind']=='android_binder_client_call']
            cases=[n for n in g['nodes'] if n['kind']=='android_binder_transaction_case']
            self.assertEqual(len(raw),10);self.assertEqual(len(cases),10)
            self.assertEqual({e[code]:e[reply] for e in raw if reply in e},{3:'exception,int,string',4:'string,int',5:'-',9:'none'})
            self.assertEqual({n[code]:n[reply] for n in cases if reply in n},{3:'exception,int,string',4:'int,string',5:'-',6:'int',9:'-'})
            self.assertEqual({e[code] for e in raw if seq in e},{3,4,5,6,7,9,11,12})
            by_id={n['id']:n for n in cases}
            for e in g['edges']:
                if e['kind']=='contains' and e['target'] in by_id:self.assertEqual(e.get(reply),by_id[e['target']].get(reply))
            self.assertFalse(list(src.rglob('*.class')))
            (src/'Broken.java').write_text('class Broken {void run(){missing();}}',encoding='utf-8')
            partial=java_graph(src,class_dirs=[classes])
            self.assertFalse(partial['compiler_clean'])
            self.assertFalse(any(reply in item for item in [*partial['nodes'],*partial['edges']]))
