# SPDX-License-Identifier: GPL-3.0-only
"""Compiler-backed Parcel shape acceptance with a synthetic Android API."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from archsonde.jvm.kotlin import kotlin_graph
from tests.jvm.test_fir_helper import local_jars

SOURCE='''package demo
import android.content.*
import android.os.*
const val PLAY=3
const val TOKEN="demo.I"
class Conn : ServiceConnection {
 override fun onServiceConnected(n: ComponentName, binder: IBinder) {
  val p=Parcel.obtain();p.writeInterfaceToken(TOKEN);p.writeInt(2);p.writeString("a");binder.transact(PLAY,p,null,0)
  val q=Parcel.obtain();q.writeString("b");q.writeInt(1);binder.transact(4,q,null,1)
  val empty=Parcel.obtain();binder.transact(5,empty,null,0)
  val alias=Parcel.obtain();val other=alias;other.writeInt(1);binder.transact(6,alias,null,0)
  val reset=Parcel.obtain();reset.writeInt(1);reset.setDataPosition(0);binder.transact(7,reset,null,0)
  val nested=Parcel.obtain();if(n!=null)nested.writeInt(1);binder.transact(8,nested,null,0)
  val token=Parcel.obtain();token.writeInterfaceToken(n.toString());binder.transact(9,token,null,0)
  val bad=Parcel.obtain();bad.writeInt(1);binder.transact(10,bad,empty,0)
  var mutable=Parcel.obtain();mutable.writeInt(1);binder.transact(11,mutable,null,0)
 }
 override fun onServiceDisconnected(n: ComponentName) {}
}
abstract class B : Binder() {
 override fun onTransact(code:Int,data:Parcel,reply:Parcel?,flags:Int):Boolean = when(code) {
  3 -> {data.enforceInterface(TOKEN);val x=data.readInt();val y=data.readString();true}
  4 -> {data.readInt();data.readString();true}
  5 -> true
  6 -> {val alias=data;alias.readInt();true}
  7 -> {data.setDataPosition(0);data.readInt();true}
  8 -> {if(flags!=0)data.readInt();true}
  9 -> {data.enforceInterface("demo.Other");true}
  10 -> {reply!!.readInt();true}
  else -> false
 }
}
abstract class Arrow : Binder() {
 override fun onTransact(code:Int,data:Parcel,reply:Parcel?,flags:Int):Boolean {
  when(code) { 3,4 -> {data.readInt();return true};else -> return false }
 }
}
'''


def check_parcel(test,**options):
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
        src=root/'src';src.mkdir();(src/'Client.kt').write_text(SOURCE,encoding='utf-8')
        g=kotlin_graph(src,class_dirs=[classes],**options)
        test.assertTrue(g['compiler_clean'],g['diagnostics'])
        seq='android_binder_parcel_sequence';tok='android_binder_parcel_token';code='android_binder_transaction_code'
        raw=[e for e in g['edges'] if e['kind']=='android_binder_client_call']
        test.assertEqual(len(raw),9)
        test.assertEqual({e[code]:(e[seq],e[tok]) for e in raw if seq in e},{3:('token,int,string','demo.I'),4:('string,int',''),5:('-','')})
        cases=[n for n in g['nodes'] if n['kind']=='android_binder_transaction_case']
        test.assertEqual(len(cases),10)
        test.assertEqual(sorted((n[code],n[seq],n[tok]) for n in cases if seq in n),
                         sorted([(3,'token,int,string','demo.I'),(4,'int,string',''),(5,'-',''),(9,'token','demo.Other'),(3,'int',''),(4,'int','')]))
        by_id={n['id']:n for n in cases}
        test.assertTrue(all(n['evidence']=='inferred' and n['offset_unit']=='utf16_source' for n in cases))
        for e in g['edges']:
            if e['kind']=='contains' and e['target'] in by_id:
                test.assertEqual({k:e.get(k) for k in (seq,tok,code)},{k:by_id[e['target']].get(k) for k in (seq,tok,code)})
        test.assertFalse(list(src.rglob('*.class')))
        (src/'Broken.kt').write_text('fun broken(){ missing() }',encoding='utf-8')
        partial=kotlin_graph(src,class_dirs=[classes],**options)
        test.assertFalse(partial['compiler_clean'])
        test.assertFalse(any(seq in item for item in [*partial['nodes'],*partial['edges']]))


@unittest.skipUnless(local_jars() and shutil.which('javac'),'FIR 1.9.0 and JDK required')
class FirParcelAcceptanceTests(unittest.TestCase):
    def test_parcel_shapes(self):
        check_parcel(self,experimental_fir=True)
