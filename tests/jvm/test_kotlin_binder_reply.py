# SPDX-License-Identifier: GPL-3.0-only
"""Compiler-backed reply shape acceptance with a synthetic Android API."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from archsonde.jvm.kotlin import kotlin_graph
from tests.jvm.test_fir_helper import local_jars

SCENARIOS={
    3:'val p=Parcel.obtain();val r=Parcel.obtain();p.writeInterfaceToken(TOKEN);p.writeInt(2);binder.transact(3,p,r,0);r.readException();val x=r.readInt();val y=r.readString();p.recycle();r.recycle()',
    4:'val r=Parcel.obtain();val p=Parcel.obtain();binder.transact(4,p,r,0);r.readString();r.readInt()',
    5:'val p=Parcel.obtain();val r=Parcel.obtain();binder.transact(5,p,r,0)',
    6:'val p=Parcel.obtain();val r=Parcel.obtain();binder.transact(6,p,r,0);r.setDataPosition(0);r.readInt()',
    7:'val p=Parcel.obtain();val r=Parcel.obtain();binder.transact(7,p,r,0);if(n!=null)r.readInt()',
    8:'val p=Parcel.obtain();val r=Parcel.obtain();binder.transact(8,p,r,1);r.readInt()',
    9:'val p=Parcel.obtain();binder.transact(9,p,null,1)',
    10:'val p=Parcel.obtain();binder.transact(10,p,p,0);p.readInt()',
    11:'val p=Parcel.obtain();val r=Parcel.obtain();binder.transact(11,p,r,0);r.readInt();r.readException()',
    12:'val p=Parcel.obtain();val r=Parcel.obtain();binder.transact(12,p,r,0);r.recycle();r.readInt()',
    13:'val p=Parcel.obtain();val r=Parcel.obtain();binder.transact(13,p,r,0);val alias=r;alias.readInt()',
    14:'val p=Parcel.obtain();var r=Parcel.obtain();binder.transact(14,p,r,0);r.readInt()',
}
SOURCE='''package demo
import android.os.*
import android.content.*
const val TOKEN="demo.I"
'''
for i,body in SCENARIOS.items():
    SOURCE+=f'class C{i} : ServiceConnection {{\n override fun onServiceDisconnected(n:ComponentName) {{}}\n override fun onServiceConnected(n:ComponentName,binder:IBinder) {{ {body} }}\n}}\n'
SOURCE+='''abstract class B : Binder() {
 override fun onTransact(code:Int,data:Parcel,reply:Parcel,flags:Int):Boolean = when(code) {
  3 -> { data.enforceInterface(TOKEN);val x=data.readInt();reply.writeNoException();reply.writeInt(x);reply.writeString("a");true }
  4 -> {reply.writeInt(1);reply.writeString("a");true}
  5 -> true
  6 -> {reply.writeInt(1);true}
  7 -> {if(flags!=0)reply.writeInt(1);true}
  8 -> {reply.writeInt(1);false}
  9 -> true
  10 -> {reply.writeInt(1);data.readInt();true}
  11 -> {reply.writeInt(1);reply.writeNoException();true}
  12 -> {reply.writeInt(1);reply.setDataPosition(0);true}
  13 -> {val alias=reply;alias.writeInt(1);true}
  14 -> {reply.writeInt(1);true}
  else -> false
 }
}
abstract class Group : Binder() {
 override fun onTransact(code:Int,data:Parcel,reply:Parcel,flags:Int):Boolean {
  when(code) {3,4 -> {data.readInt();reply.writeInt(1);return true};else -> return false}
 }
}
'''


def check_reply(test,**options):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        stubs={
            'android/content/ComponentName.java':'package android.content; public class ComponentName {}',
            'android/content/ServiceConnection.java':'package android.content; import android.os.IBinder; public interface ServiceConnection {void onServiceConnected(ComponentName n,IBinder b); void onServiceDisconnected(ComponentName n);}',
            'android/os/IBinder.java':'package android.os; public interface IBinder {boolean transact(int c,Parcel in,Parcel out,int f);}',
            'android/os/Binder.java':'package android.os; public abstract class Binder implements IBinder {protected boolean onTransact(int c,Parcel in,Parcel out,int f){return false;}}',
            'android/os/Parcel.java':'package android.os; public class Parcel { public static Parcel obtain(){return new Parcel();} public void writeInt(int i){} public int readInt(){return 0;} public void writeString(String s){} public String readString(){return null;} public void writeInterfaceToken(String s){} public void enforceInterface(String s){} public void setDataPosition(int p){} public void readException(){} public void writeNoException(){} public void recycle(){} }',
        }
        files=[]
        for rel,code in stubs.items():
            p=root/'api'/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(code,encoding='utf-8');files.append(str(p))
        classes=root/'classes';classes.mkdir()
        env={k:v for k,v in os.environ.items() if k not in {'JDK_JAVA_OPTIONS','JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVAC_OPTIONS','CLASSPATH'}}
        subprocess.run(['javac','-proc:none','-classpath',str(classes),'-d',str(classes),*files],env=env,check=True,timeout=30)
        src=root/'src';src.mkdir();(src/'Reply.kt').write_text(SOURCE,encoding='utf-8')
        g=kotlin_graph(src,class_dirs=[classes],**options)
        test.assertTrue(g['compiler_clean'],g['diagnostics'])
        seq='android_binder_parcel_sequence';reply='android_binder_reply_sequence';code='android_binder_transaction_code'
        raw=[e for e in g['edges'] if e['kind']=='android_binder_client_call']
        cases=[n for n in g['nodes'] if n['kind']=='android_binder_transaction_case']
        test.assertEqual(len(raw),12);test.assertEqual(len(cases),14)
        test.assertEqual({e[code]:e[reply] for e in raw if reply in e},{3:'exception,int,string',4:'string,int',5:'-',9:'none'})
        test.assertEqual(sorted((n[code],n[reply]) for n in cases if reply in n),
                         sorted([(3,'exception,int,string'),(4,'int,string'),(5,'-'),(6,'int'),(9,'-'),(14,'int'),(3,'int'),(4,'int')]))
        test.assertEqual({e[code] for e in raw if seq in e},{3,4,5,6,7,9,11,12,13})
        test.assertEqual(sum(seq in n for n in cases),9)
        by_id={n['id']:n for n in cases}
        for e in g['edges']:
            if e['kind']=='contains' and e['target'] in by_id:
                test.assertEqual(e.get(reply),by_id[e['target']].get(reply))
        test.assertFalse(list(src.rglob('*.class')))
        (src/'Broken.kt').write_text('fun broken(){ missing() }',encoding='utf-8')
        partial=kotlin_graph(src,class_dirs=[classes],**options)
        test.assertFalse(partial['compiler_clean'])
        test.assertFalse(any(reply in item for item in [*partial['nodes'],*partial['edges']]))


@unittest.skipUnless(local_jars() and shutil.which('javac'),'FIR 1.9.0 and JDK required')
class FirReplyAcceptanceTests(unittest.TestCase):
    def test_reply_shapes(self):
        check_reply(self,experimental_fir=True)
