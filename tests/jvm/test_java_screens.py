# SPDX-License-Identifier: GPL-3.0-only
import shutil
import tempfile
import unittest
from pathlib import Path
from archsonde.jvm.java import java_graph
from archsonde.gradle import gradle_graph
from archsonde.core.unified import merge_snapshots


@unittest.skipUnless(shutil.which('java'),'JDK required')
class JavaScreenTests(unittest.TestCase):
    def test_attributed_fragment_operations_and_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            stubs={
                'android/app/Activity.java':'package android.app; public class Activity {public void setContentView(int id){} public void setContentView(android.view.View v){}}',
                'android/view/View.java':'package android.view; public class View {}',
                'android/view/ViewGroup.java':'package android.view; public class ViewGroup extends View {}',
                'android/view/LayoutInflater.java':'package android.view; public class LayoutInflater {public View inflate(int id,ViewGroup p,boolean a){return null;} public View inflate(int id,ViewGroup p){return null;}}',
                'androidx/fragment/app/Fragment.java':'package androidx.fragment.app; public class Fragment {}',
                'androidx/fragment/app/FragmentTransaction.java':'package androidx.fragment.app; public class FragmentTransaction {public FragmentTransaction add(int id,Fragment f){return this;} public FragmentTransaction replace(int id,Fragment f,String tag){return this;} public FragmentTransaction add(Fragment f,String tag){return this;} public FragmentTransaction show(Fragment f){return this;} public FragmentTransaction hide(Fragment f){return this;} public FragmentTransaction remove(Fragment f){return this;} public FragmentTransaction attach(Fragment f){return this;} public FragmentTransaction detach(Fragment f){return this;}}',
                'demo/R.java':'package demo; public class R {public static class layout {public static int main=1;} public static class id {public static int host=2;}}',
                'other/R.java':'package other; public class R {public static class layout {public static int main=1;}}',
                'demo/Main.java':'''package demo;
import android.app.Activity;import android.view.*;import androidx.fragment.app.*;
class Child extends Fragment {} class Fake {void setContentView(int x){}}
class Main extends Activity {
 void run(LayoutInflater i, FragmentTransaction tx, Child child,int dyn) {
 setContentView(R.layout.main);setContentView(other.R.layout.main);setContentView(dyn);setContentView(new View());
 i.inflate(R.layout.main,null,false);new Fake().setContentView(R.layout.main);
 tx.add(R.id.host,new Child()).replace(R.id.host,child,"tag").show(child).hide(child).remove(child).attach(child).detach(child);
 tx.add(new Child(),"dialog");tx.add(dyn, new Child());tx.show(null);
 }
}'''}
            for rel,text in stubs.items():
                p=root/'app/src/main/java'/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text,encoding='utf-8')
            (root/'settings.gradle').write_text("include ':app'",encoding='utf-8')
            (root/'app/build.gradle').write_text("android { namespace 'demo' }",encoding='utf-8')
            layout=root/'app/src/main/res/layout/main.xml';layout.parent.mkdir(parents=True)
            layout.write_text('<FrameLayout xmlns:android="http://schemas.android.com/apk/res/android" android:id="@+id/host"/>',encoding='utf-8')
            source=java_graph(root)
            self.assertTrue(source['compiler_clean'],source.get('diagnostics'))
            calls=[n for n in source['nodes'] if n['kind'] in {'android_fragment_operation','android_semantic_layout_use'}]
            self.assertEqual(len(calls),14)
            self.assertEqual(len({(n['offset'],n['end_offset']) for n in calls}),14)
            self.assertEqual(sum(n.get('android_screen_fragment_evidence')=='direct_new' for n in calls),3)
            self.assertEqual(sum(n.get('android_screen_fragment_evidence')=='static_type' for n in calls),6)
            merged=merge_snapshots(gradle_graph(root),[source])
            edges=[e for e in merged['edges'] if e.get('analyzer')=='android_attributed_screens']
            self.assertEqual(sum(e['kind']=='candidate_screen_layout_resource' for e in edges),2)
            self.assertEqual(sum(e['kind']=='candidate_screen_container' for e in edges),2)
            self.assertEqual(sum(e['kind']=='candidate_screen_fragment_class' for e in edges),3)
