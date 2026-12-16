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
final class Item implements Parcelable {public static final Parcelable.Creator<Item> CREATOR=p->null;}
final class Other implements Parcelable {public static final Parcelable.Creator<Other> CREATOR=p->null;}
class C implements ServiceConnection {
 public void onServiceDisconnected(ComponentName n){}
 public void onServiceConnected(ComponentName n,IBinder binder){
  {final byte[] bytes={1,2};final String[] strings={"x"};final Bundle bundle=new Bundle();final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();p.writeInterfaceToken("demo.I");p.writeInt(2);p.writeLong(7L);p.writeFloat(1.5f);p.writeDouble(2.5);p.writeBoolean(true);p.writeIntArray(null);p.writeLongArray(null);p.writeFloatArray(null);p.writeDoubleArray(null);p.writeBooleanArray(null);p.writeByteArray(bytes);p.writeCharArray(null);p.writeStringArray(strings);p.writeBundle(bundle);binder.transact(3,p,r,0);r.readException();int x=r.readInt();String y=r.readString();long v0=r.readLong();float v1=r.readFloat();double v2=r.readDouble();boolean v3=r.readBoolean();int[] v4=r.createIntArray();long[] v5=r.createLongArray();float[] v6=r.createFloatArray();double[] v7=r.createDoubleArray();boolean[] v8=r.createBooleanArray();byte[] v9=r.createByteArray();char[] v10=r.createCharArray();String[] v11=r.createStringArray();Bundle v12=r.readBundle();p.recycle();r.recycle();}
  {final Parcel r=Parcel.obtain();final Parcel p=Parcel.obtain();binder.transact(4,p,r,0);r.readString();r.readInt();}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(5,p,r,0);}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(6,p,r,0);r.setDataPosition(0);r.readInt();}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(7,p,r,0);if(n!=null)r.readInt();}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(8,p,r,1);r.readInt();}
  {final Parcel p=Parcel.obtain();binder.transact(9,p,null,1);}
  {final Parcel p=Parcel.obtain();binder.transact(10,p,p,0);p.readInt();}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(11,p,r,0);r.readInt();r.readException();}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(12,p,r,0);r.recycle();r.readInt();}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();p.writeByteArray(null,0,1);binder.transact(15,p,r,0);}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(16,p,r,0);r.readBundle(null);}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(17,p,r,0);r.readByteArray(null);}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();final Bundle b=new Bundle();b.putString("name","x");b.putLong("id",7L);p.writeBundle(b);binder.transact(18,p,r,0);final Bundle result=r.readBundle();int n1=result.getInt("count");}
  {final Parcel p=Parcel.obtain();final Bundle b=new Bundle();b.putInt("id",1);b.putLong("id",2L);p.writeBundle(b);binder.transact(19,p,null,0);}
  {final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();final Bundle parent=new Bundle();final Bundle child=new Bundle();child.putString("name","x");child.putLong("id",7L);parent.putBundle("user",child);parent.putInt("version",1);p.writeBundle(parent);binder.transact(20,p,r,0);r.readException();final Bundle answer=r.readBundle();final Bundle details=answer.getBundle("result");int count=details.getInt("count");}
  {final Parcel p=Parcel.obtain();final Bundle parent=new Bundle();final Bundle child=new Bundle();final Bundle deep=new Bundle();deep.putInt("id",1);child.putBundle("deep",deep);parent.putBundle("user",child);p.writeBundle(parent);binder.transact(21,p,null,0);}
  {final Parcel p=Parcel.obtain();final Bundle parent=new Bundle();final Bundle child=new Bundle();child.putInt("id",1);parent.putBundle("user",child);child.putInt("id",2);p.writeBundle(parent);binder.transact(22,p,null,0);}
  {final Parcel p=Parcel.obtain();final Bundle parent=new Bundle();final Bundle child=new Bundle();child.putInt("id",1);parent.putBundle("user",child);parent.putString("user","duplicate");p.writeBundle(parent);binder.transact(23,p,null,0);}
  {final Parcel p=Parcel.obtain();final Bundle parent=new Bundle();final Bundle child=new Bundle();Bundle alias=child;alias.putInt("id",1);parent.putBundle("user",child);p.writeBundle(parent);binder.transact(24,p,null,0);}
  {final Parcel p=Parcel.obtain();final Bundle parent=new Bundle();final Bundle child=new Bundle();child.putInt("a",1);child.putInt("b",1);child.putInt("c",1);child.putInt("d",1);child.putInt("e",1);child.putInt("f",1);child.putInt("g",1);child.putInt("h",1);parent.putBundle("user",child);p.writeBundle(parent);binder.transact(25,p,null,0);}
  {final Item value=new Item();final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();p.writeTypedObject(value,0);binder.transact(26,p,r,0);r.readException();final Item answer=r.readTypedObject(Item.CREATOR);}
  {final Item value=new Item();final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();p.writeTypedObject(value,0);binder.transact(27,p,r,0);r.readException();final Other answer=r.readTypedObject(Other.CREATOR);}
  {final Parcelable value=new Item();final Parcel p=Parcel.obtain();p.writeTypedObject(value,0);binder.transact(28,p,null,0);}
  {final Parcelable.Creator<Item> creator=Item.CREATOR;final Parcel p=Parcel.obtain();final Parcel r=Parcel.obtain();binder.transact(29,p,r,0);r.readTypedObject(creator);}
  {final Item value=new Item();final Parcel p=Parcel.obtain();p.writeTypedObject(value,2);binder.transact(30,p,null,0);}
  {final Item value=new Item();final Parcel p=Parcel.obtain();p.writeParcelable(value,0);binder.transact(31,p,null,0);}
 }
}
abstract class B extends Binder {
 protected boolean onTransact(int code,Parcel data,Parcel reply,int flags){
  switch(code){
   case 3: data.enforceInterface("demo.I");int x=data.readInt();long v0=data.readLong();float v1=data.readFloat();double v2=data.readDouble();boolean v3=data.readBoolean();int[] v4=data.createIntArray();long[] v5=data.createLongArray();float[] v6=data.createFloatArray();double[] v7=data.createDoubleArray();boolean[] v8=data.createBooleanArray();byte[] v9=data.createByteArray();char[] v10=data.createCharArray();String[] v11=data.createStringArray();Bundle v12=data.readBundle();reply.writeNoException();reply.writeInt(x);reply.writeString("a");reply.writeLong(v0);reply.writeFloat(v1);reply.writeDouble(v2);reply.writeBoolean(v3);reply.writeIntArray(v4);reply.writeLongArray(v5);reply.writeFloatArray(v6);reply.writeDoubleArray(v7);reply.writeBooleanArray(v8);reply.writeByteArray(v9);reply.writeCharArray(v10);reply.writeStringArray(v11);reply.writeBundle(v12);return true;
   case 4: reply.writeInt(1);reply.writeString("a");return true;
   case 5: return true;
   case 6: reply.writeInt(1);return true;
   case 7: if(flags!=0)reply.writeInt(1);return true;
   case 8: reply.writeInt(1);return false;
   case 9: return true;
   case 10: reply.writeInt(1);data.readInt();return true;
   case 11: reply.writeInt(1);reply.writeNoException();return true;
   case 12: reply.writeInt(1);reply.setDataPosition(0);return true;
   case 15: data.readBundle(null);return true;
   case 16: reply.writeByteArray(null,0,1);return true;
   case 17: data.readByteArray(null);return true;
   case 18: final Bundle incoming=data.readBundle();long id=incoming.getLong("id");final Bundle result=new Bundle();result.putInt("count",1);result.putString("extra","ok");reply.writeBundle(result);return true;
   case 19: return true;
   case 20: final Bundle request20=data.readBundle();final Bundle user20=request20.getBundle("user");long userId20=user20.getLong("id");reply.writeNoException();final Bundle answer20=new Bundle();final Bundle details20=new Bundle();details20.putInt("count",1);details20.putString("extra","ok");answer20.putBundle("result",details20);reply.writeBundle(answer20);return true;
   case 26: final Item value26=data.readTypedObject(Item.CREATOR);reply.writeNoException();reply.writeTypedObject(value26,1);return true;
   case 27: final Item value27=data.readTypedObject(Item.CREATOR);reply.writeNoException();reply.writeTypedObject(value27,1);return true;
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
                'android/os/BaseBundle.java':'package android.os; public class BaseBundle { public void putString(String k,String v){} public String getString(String k){return null;} public void putLong(String k,long v){} public long getLong(String k){return 0;} public void putInt(String k,int v){} public int getInt(String k){return 0;} }',
                'android/os/Bundle.java':'package android.os; public class Bundle extends BaseBundle { public void putBundle(String k,Bundle b){} public Bundle getBundle(String k){return null;} }',
                'android/os/Parcelable.java':'package android.os; public interface Parcelable { interface Creator<T> { T createFromParcel(Parcel p); } }',
                'android/os/Parcel.java':'package android.os; public class Parcel {public static Parcel obtain(){return new Parcel();} public void writeInt(int i){} public int readInt(){return 0;} public void writeString(String s){} public String readString(){return null;} public void writeInterfaceToken(String s){} public void enforceInterface(String s){} public void setDataPosition(int p){} public void readException(){} public void writeNoException(){} public void recycle(){} public void writeLong(long v){} public long readLong(){return 0;} public void writeFloat(float v){} public float readFloat(){return 0;} public void writeDouble(double v){} public double readDouble(){return 0;} public void writeBoolean(boolean v){} public boolean readBoolean(){return false;} public void writeIntArray(int[] v){} public int[] createIntArray(){return null;} public void writeLongArray(long[] v){} public long[] createLongArray(){return null;} public void writeFloatArray(float[] v){} public float[] createFloatArray(){return null;} public void writeDoubleArray(double[] v){} public double[] createDoubleArray(){return null;} public void writeBooleanArray(boolean[] v){} public boolean[] createBooleanArray(){return null;} public void writeByteArray(byte[] v){} public void writeByteArray(byte[] v,int offset,int len){} public void readByteArray(byte[] v){} public byte[] createByteArray(){return null;} public void writeCharArray(char[] v){} public char[] createCharArray(){return null;} public void writeStringArray(String[] v){} public String[] createStringArray(){return null;} public void writeBundle(Bundle b){} public Bundle readBundle(){return null;} public Bundle readBundle(ClassLoader loader){return null;} public <T extends Parcelable> void writeTypedObject(T v,int f){} public <T extends Parcelable> T readTypedObject(Parcelable.Creator<T> c){return null;} public void writeParcelable(Parcelable v,int f){} }',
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
            self.assertEqual(len(raw),27);self.assertEqual(len(cases),18)
            self.assertEqual({e[code]:e[reply] for e in raw if reply in e},{3:'exception,int,string,long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle',4:'string,int',5:'-',9:'none',18:'bundle[count:int]',20:'exception,bundle[result:bundle[count:int]]',26:'exception,typed_object[Ldemo/Item;]',27:'exception,typed_object[Ldemo/Other;]'})
            self.assertEqual({n[code]:n[reply] for n in cases if reply in n},{3:'exception,int,string,long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle',4:'int,string',5:'-',6:'int',9:'-',18:'bundle[count:int;extra:string]',19:'-',20:'exception,bundle[result:bundle[count:int;extra:string]]',26:'exception,typed_object[Ldemo/Item;]',27:'exception,typed_object[Ldemo/Item;]'})
            self.assertEqual({e[code] for e in raw if seq in e},{3,4,5,6,7,9,11,12,16,17,18,20,26,27,29})
            self.assertFalse(any(seq in n or reply in n for n in cases if n[code] in {15,16,17}))
            self.assertEqual(next(e[seq] for e in raw if e[code]==3),'token,int,long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle')
            self.assertEqual(next(n[seq] for n in cases if n[code]==3),'token,int,long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle')
            self.assertEqual(next(e[seq] for e in raw if e[code]==18),'bundle[id:long;name:string]')
            self.assertEqual(next(n[seq] for n in cases if n[code]==18),'bundle[id:long]')
            self.assertEqual(next(e[seq] for e in raw if e[code]==20),'bundle[user:bundle[id:long;name:string];version:int]')
            self.assertEqual(next(n[seq] for n in cases if n[code]==20),'bundle[user:bundle[id:long]]')
            self.assertFalse(any(seq in e or reply in e for e in raw if e[code] in range(21,26)))
            for i in (26,27):
                self.assertEqual(next(e[seq] for e in raw if e[code]==i),'typed_object[Ldemo/Item;]')
                self.assertEqual(next(n[seq] for n in cases if n[code]==i),'typed_object[Ldemo/Item;]')
            self.assertFalse(any(seq in e or reply in e for e in raw if e[code] in {28,30,31}))
            self.assertFalse(any(reply in e for e in raw if e[code]==29))
            by_id={n['id']:n for n in cases}
            for e in g['edges']:
                if e['kind']=='contains' and e['target'] in by_id:self.assertEqual(e.get(reply),by_id[e['target']].get(reply))
            self.assertFalse(list(src.rglob('*.class')))
            (src/'Broken.java').write_text('class Broken {void run(){missing();}}',encoding='utf-8')
            partial=java_graph(src,class_dirs=[classes])
            self.assertFalse(partial['compiler_clean'])
            self.assertFalse(any(reply in item for item in [*partial['nodes'],*partial['edges']]))
