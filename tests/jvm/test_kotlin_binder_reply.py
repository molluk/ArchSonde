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
    3:'val bytes=byteArrayOf(1,2);val strings=arrayOf("x");val bundle=Bundle();val p=Parcel.obtain();val r=Parcel.obtain();p.writeInterfaceToken(TOKEN);p.writeInt(2);p.writeLong(7L);p.writeFloat(1.5f);p.writeDouble(2.5);p.writeBoolean(true);p.writeIntArray(null);p.writeLongArray(null);p.writeFloatArray(null);p.writeDoubleArray(null);p.writeBooleanArray(null);p.writeByteArray(bytes);p.writeCharArray(null);p.writeStringArray(strings);p.writeBundle(bundle);binder.transact(3,p,r,0);r.readException();val x=r.readInt();val y=r.readString();val v0=r.readLong();val v1=r.readFloat();val v2=r.readDouble();val v3=r.readBoolean();val v4=r.createIntArray();val v5=r.createLongArray();val v6=r.createFloatArray();val v7=r.createDoubleArray();val v8=r.createBooleanArray();val v9=r.createByteArray();val v10=r.createCharArray();val v11=r.createStringArray();val v12=r.readBundle();p.recycle();r.recycle()',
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
    15:'val p=Parcel.obtain();val r=Parcel.obtain();p.writeByteArray(null,0,1);binder.transact(15,p,r,0)',
    16:'val p=Parcel.obtain();val r=Parcel.obtain();binder.transact(16,p,r,0);r.readBundle(null)',
    17:'val p=Parcel.obtain();val r=Parcel.obtain();binder.transact(17,p,r,0);r.readByteArray(null)',
    18:'val p=Parcel.obtain();val r=Parcel.obtain();val b=Bundle();b.putString("name","x");b.putLong(KEY,7L);p.writeBundle(b);binder.transact(18,p,r,0);val result=r.readBundle();val count=result.getInt("count")',
    19:'val p=Parcel.obtain();val b=Bundle();b.putInt("id",1);b.putLong("id",2L);p.writeBundle(b);binder.transact(19,p,null,0)',
    20:'val p=Parcel.obtain();val b=Bundle();b.putInt(n.toString(),1);p.writeBundle(b);binder.transact(20,p,null,0)',
    21:'val p=Parcel.obtain();val r=Parcel.obtain();val b=Bundle();val alias=b;alias.putInt("id",1);p.writeBundle(b);binder.transact(21,p,r,0)',
    22:'val p=Parcel.obtain();val r=Parcel.obtain();val b=Bundle();p.writeBundle(b);binder.transact(22,p,r,0);val result=r.readBundle();result.getInt("count",1)',
    23:'val p=Parcel.obtain();val r=Parcel.obtain();val parent=Bundle();val child=Bundle();child.putString("name","x");child.putLong(KEY,7L);parent.putBundle("user",child);parent.putInt("version",1);p.writeBundle(parent);binder.transact(23,p,r,0);r.readException();val answer=r.readBundle();val details=answer.getBundle("result");val count=details.getInt("count")',
    24:'val p=Parcel.obtain();val parent=Bundle();val child=Bundle();val deep=Bundle();deep.putInt("id",1);child.putBundle("deep",deep);parent.putBundle("user",child);p.writeBundle(parent);binder.transact(24,p,null,0)',
    25:'val p=Parcel.obtain();val parent=Bundle();val child=Bundle();child.putInt("id",1);parent.putBundle("user",child);child.putInt("id",2);p.writeBundle(parent);binder.transact(25,p,null,0)',
    26:'val p=Parcel.obtain();val parent=Bundle();val child=Bundle();child.putInt("id",1);parent.putBundle("user",child);parent.putString("user","duplicate");p.writeBundle(parent);binder.transact(26,p,null,0)',
    27:'val p=Parcel.obtain();val parent=Bundle();val child=Bundle();val alias=child;alias.putInt("id",1);parent.putBundle("user",child);p.writeBundle(parent);binder.transact(27,p,null,0)',
    28:'val p=Parcel.obtain();val parent=Bundle();val child=Bundle();child.putInt("a",1);child.putInt("b",1);child.putInt("c",1);child.putInt("d",1);child.putInt("e",1);child.putInt("f",1);child.putInt("g",1);child.putInt("h",1);parent.putBundle("user",child);p.writeBundle(parent);binder.transact(28,p,null,0)',
    29:'val p=Parcel.obtain();val r=Parcel.obtain();binder.transact(29,p,r,0);val result=r.readBundle();val child=result.getBundle("user");val deep=child.getBundle("deep");val id=deep.getInt("id")',
    30:'val p=Parcel.obtain();val r=Parcel.obtain();binder.transact(30,p,r,0);val result=r.readBundle();val child=result.getBundle("user");val alias=child;val id=alias.getInt("id")',
}
SOURCE='''package demo
import android.os.*
import android.content.*
const val TOKEN="demo.I"
const val KEY="id"
'''
for i,body in SCENARIOS.items():
    SOURCE+=f'class C{i} : ServiceConnection {{\n override fun onServiceDisconnected(n:ComponentName) {{}}\n override fun onServiceConnected(n:ComponentName,binder:IBinder) {{ {body} }}\n}}\n'
SOURCE+='''abstract class B : Binder() {
 override fun onTransact(code:Int,data:Parcel,reply:Parcel,flags:Int):Boolean = when(code) {
  3 -> { data.enforceInterface(TOKEN);val x=data.readInt();val v0=data.readLong();val v1=data.readFloat();val v2=data.readDouble();val v3=data.readBoolean();val v4=data.createIntArray();val v5=data.createLongArray();val v6=data.createFloatArray();val v7=data.createDoubleArray();val v8=data.createBooleanArray();val v9=data.createByteArray();val v10=data.createCharArray();val v11=data.createStringArray();val v12=data.readBundle();reply.writeNoException();reply.writeInt(x);reply.writeString("a");reply.writeLong(v0);reply.writeFloat(v1);reply.writeDouble(v2);reply.writeBoolean(v3);reply.writeIntArray(v4);reply.writeLongArray(v5);reply.writeFloatArray(v6);reply.writeDoubleArray(v7);reply.writeBooleanArray(v8);reply.writeByteArray(v9);reply.writeCharArray(v10);reply.writeStringArray(v11);reply.writeBundle(v12);true }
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
  15 -> {data.readBundle(null);true}
  16 -> {reply.writeByteArray(null,0,1);true}
  17 -> {data.readByteArray(null);true}
  18 -> {val incoming=data.readBundle();val id=incoming.getLong(KEY);val result=Bundle();result.putInt("count",1);result.putString("extra","ok");reply.writeBundle(result);true}
  19 -> true
  20 -> true
  21 -> true
  22 -> {val incoming=data.readBundle();val count=incoming.getInt("count",1);true}
  23 -> {val incoming=data.readBundle();val user=incoming.getBundle("user");val id=user.getLong(KEY);reply.writeNoException();val result=Bundle();val details=Bundle();details.putInt("count",1);details.putString("extra","ok");result.putBundle("result",details);reply.writeBundle(result);true}
  29 -> {val incoming=data.readBundle();val user=incoming.getBundle("user");val deep=user.getBundle("deep");val id=deep.getInt("id");true}
  30 -> {val incoming=data.readBundle();val user=incoming.getBundle("user");val alias=user;val id=alias.getInt("id");true}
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
            'android/os/BaseBundle.java':'package android.os; public class BaseBundle { public void putString(String k,String v){} public String getString(String k){return null;} public void putLong(String k,long v){} public long getLong(String k){return 0;} public void putInt(String k,int v){} public int getInt(String k){return 0;} public int getInt(String k,int fallback){return fallback;} }',
            'android/os/Bundle.java':'package android.os; public class Bundle extends BaseBundle { public void putBundle(String k,Bundle b){} public Bundle getBundle(String k){return null;} }',
            'android/os/Parcel.java':'package android.os; public class Parcel { public static Parcel obtain(){return new Parcel();} public void writeInt(int i){} public int readInt(){return 0;} public void writeString(String s){} public String readString(){return null;} public void writeInterfaceToken(String s){} public void enforceInterface(String s){} public void setDataPosition(int p){} public void readException(){} public void writeNoException(){} public void recycle(){} public void writeLong(long v){} public long readLong(){return 0;} public void writeFloat(float v){} public float readFloat(){return 0;} public void writeDouble(double v){} public double readDouble(){return 0;} public void writeBoolean(boolean v){} public boolean readBoolean(){return false;} public void writeIntArray(int[] v){} public int[] createIntArray(){return null;} public void writeLongArray(long[] v){} public long[] createLongArray(){return null;} public void writeFloatArray(float[] v){} public float[] createFloatArray(){return null;} public void writeDoubleArray(double[] v){} public double[] createDoubleArray(){return null;} public void writeBooleanArray(boolean[] v){} public boolean[] createBooleanArray(){return null;} public void writeByteArray(byte[] v){} public void writeByteArray(byte[] v,int offset,int len){} public void readByteArray(byte[] v){} public byte[] createByteArray(){return null;} public void writeCharArray(char[] v){} public char[] createCharArray(){return null;} public void writeStringArray(String[] v){} public String[] createStringArray(){return null;} public void writeBundle(Bundle b){} public Bundle readBundle(){return null;} public Bundle readBundle(ClassLoader loader){return null;} }',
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
        test.assertEqual(len(raw),28);test.assertEqual(len(cases),25)
        test.assertEqual({e[code]:e[reply] for e in raw if reply in e},{3:'exception,int,string,long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle',4:'string,int',5:'-',9:'none',18:'bundle[count:int]',23:'exception,bundle[result:bundle[count:int]]'})
        test.assertEqual(sorted((n[code],n[reply]) for n in cases if reply in n),
                         sorted([(3,'exception,int,string,long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle'),(4,'int,string'),(5,'-'),(6,'int'),(9,'-'),(14,'int'),(3,'int'),(4,'int'),(18,'bundle[count:int;extra:string]'),(19,'-'),(20,'-'),(21,'-'),(23,'exception,bundle[result:bundle[count:int;extra:string]]')]))
        test.assertEqual({e[code] for e in raw if seq in e},{3,4,5,6,7,9,11,12,13,16,17,18,22,23,29,30})
        test.assertFalse(any(seq in n or reply in n for n in cases if n[code] in {15,16,17,22,29,30}))
        test.assertEqual(sum(seq in n for n in cases),14)
        test.assertEqual(next(e[seq] for e in raw if e[code]==3),'token,int,long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle')
        test.assertEqual([n[seq] for n in cases if n[code]==3 and n.get(reply)=='exception,int,string,long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle'],['token,int,long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle'])
        test.assertEqual(next(e[seq] for e in raw if e[code]==18),'bundle[id:long;name:string]')
        test.assertEqual(next(n[seq] for n in cases if n[code]==18),'bundle[id:long]')
        test.assertEqual(next(e[seq] for e in raw if e[code]==22),'bundle[]')
        test.assertEqual(next(e[seq] for e in raw if e[code]==23),'bundle[user:bundle[id:long;name:string];version:int]')
        test.assertEqual(next(n[seq] for n in cases if n[code]==23),'bundle[user:bundle[id:long]]')
        test.assertFalse(any(seq in e or reply in e for e in raw if e[code] in range(24,29)))
        test.assertFalse(any(reply in e for e in raw if e[code] in {29,30}))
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
