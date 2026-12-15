# SPDX-License-Identifier: GPL-3.0-only
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from archsonde.jvm.kotlin import kotlin_graph, compiler_jars
from archsonde.jvm.kotlin_toolchain import require_k2
from archsonde.gradle import gradle_graph
from archsonde.core.unified import merge_snapshots


class KotlinScreenTests(unittest.TestCase):
    def check_frontend(self,k2,kotlin_home=None):
        if not shutil.which('java') or not shutil.which('javac'):
            self.skipTest('JDK required')
        try:
            require_k2(kotlin_home) if k2 else compiler_jars(kotlin_home)
        except (OSError,ValueError):
            if kotlin_home is not None:
                raise
            self.skipTest('Pinned Kotlin compiler unavailable')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);project=root/'project';project.mkdir();stubs=root/'stubs';classes=root/'classes';classes.mkdir()
            sources={
                'android/app/Activity.java':'package android.app; public class Activity {public void setContentView(int id){} public void setContentView(android.view.View v){}}',
                'android/view/View.java':'package android.view; public class View {}',
                'android/view/ViewGroup.java':'package android.view; public class ViewGroup extends View {}',
                'android/view/LayoutInflater.java':'package android.view; public class LayoutInflater {public View inflate(int id,ViewGroup p,boolean a){return null;} public View inflate(int id,ViewGroup p){return null;}}',
                'androidx/fragment/app/Fragment.java':'package androidx.fragment.app; public class Fragment {}',
                'androidx/fragment/app/FragmentTransaction.java':'package androidx.fragment.app; public class FragmentTransaction {public FragmentTransaction add(int id,Fragment f){return this;} public FragmentTransaction replace(int id,Fragment f,String tag){return this;} public FragmentTransaction add(Fragment f,String tag){return this;} public FragmentTransaction show(Fragment f){return this;} public FragmentTransaction hide(Fragment f){return this;} public FragmentTransaction remove(Fragment f){return this;} public FragmentTransaction attach(Fragment f){return this;} public FragmentTransaction detach(Fragment f){return this;}}',
                'demo/R.java':'package demo; public class R {public static class layout {public static int main=1;} public static class id {public static int host=2;}}',
                'other/R.java':'package other; public class R {public static class layout {public static int main=1;}}'}
            for rel,body in sources.items():
                path=stubs/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(body,encoding='utf-8')
            subprocess.run(['javac','-d',str(classes),*map(str,stubs.rglob('*.java'))],check=True,timeout=60)
            path=project/'app/src/main/kotlin/demo/Screen.kt';path.parent.mkdir(parents=True)
            path.write_text('''package demo
import android.app.Activity
import android.view.*
import androidx.fragment.app.*
import demo.R.layout.main as imported
class Child : Fragment()
class Screen : Activity() {
    fun run(i: LayoutInflater, tx: FragmentTransaction, child: Child, dyn: Int) {
        setContentView(R.layout.main)
        setContentView(other.R.layout.main)
        setContentView(imported)
        setContentView(dyn)
        setContentView(View())
        i.inflate(R.layout.main, null, false)
        tx.add(R.id.host, Child()).replace(R.id.host, child, "tag").show(child).hide(child).remove(child).attach(child).detach(child)
        tx.add(Child(), "dialog")
        tx.add(dyn, Child())
        tx.show(null)
        Fake().setContentView(R.layout.main)
    }
}
class Fake { fun setContentView(x: Int) {} }
''',encoding='utf-8')
            (project/'settings.gradle').write_text("include ':app'",encoding='utf-8')
            (project/'app/build.gradle').write_text("android { namespace 'demo' }",encoding='utf-8')
            layout=project/'app/src/main/res/layout/main.xml';layout.parent.mkdir(parents=True)
            layout.write_text('<FrameLayout xmlns:android="http://schemas.android.com/apk/res/android" android:id="@+id/host"/>',encoding='utf-8')
            g=kotlin_graph(project,kotlin_home=kotlin_home,class_dirs=[classes],experimental_fir=not k2,k2_preview=k2)
            self.assertTrue(g['compiler_clean'],g['diagnostics'])
            calls=[n for n in g['nodes'] if n['kind'] in {'android_semantic_layout_use','android_fragment_operation'}]
            self.assertEqual(len(calls),15)
            self.assertEqual(len({(n['offset'],n['end_offset']) for n in calls}),15)
            self.assertTrue(all(n['android_screen_symbol_evidence']=='fir_android_api_shape' and 'jvm_signature' not in n for n in calls))
            self.assertEqual(sum(n.get('android_screen_fragment_evidence')=='direct_new' for n in calls),3)
            self.assertEqual(sum(n.get('android_screen_fragment_evidence')=='static_type' for n in calls),6)
            structure=gradle_graph(project)
            module=next(n for n in structure['nodes'] if n['id']=='module:app')
            self.assertEqual(module.get('android_namespace'),'demo')
            self.assertEqual(sum(n.get('android_screen_resource_owner')=='Ldemo/R;' and n.get('android_screen_resource_kind')=='layout' for n in calls),3)
            self.assertEqual(sum(n.get('android_screen_resource_owner')=='Lother/R;' for n in calls),1)
            merged=merge_snapshots(structure,[g])
            edges=[e for e in merged['edges'] if e.get('analyzer')=='android_attributed_screens']
            status=[(n.get('android_screen_api'),n.get('android_screen_resource_owner'),
                     n.get('android_screen_owner_status'),n.get('android_screen_resource_status'))
                    for n in merged['nodes'] if n['kind'] in {'android_semantic_layout_use','android_fragment_operation'}]
            self.assertEqual(sum(e['kind']=='candidate_screen_layout_resource' for e in edges),3,status)
            self.assertEqual(sum(e['kind']=='candidate_screen_container' for e in edges),2)
            self.assertEqual(sum(e['kind']=='candidate_screen_fragment_class' for e in edges),3)

    def test_fir(self):
        self.check_frontend(False)

    def test_k2(self):
        self.check_frontend(True)
