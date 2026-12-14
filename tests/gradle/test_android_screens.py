# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archsonde.core.graph import scan
from archsonde.gradle.android_screens import attach_android_screens
from archsonde.gradle import gradle_graph


class ScreenInventoryTests(unittest.TestCase):
    def write(self,root,path,text):
        target=root/path
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(text,encoding='utf-8')

    def fixture(self,root):
        self.write(root,'settings.gradle',"include ':app', ':other'")
        for module in ('app','other'):
            self.write(root,module+'/build.gradle','')
        prefix='app/src/main/res/'
        self.write(root,prefix+'layout/main.xml',
            '<FrameLayout xmlns:android="http://schemas.android.com/apk/res/android">'
            +'<FrameLayout>'*24
            +'<fragment android:id="@+id/content" android:name="demo.ContentFragment"/>'
            +'<include layout="@layout/child"/>'
            +'</FrameLayout>'*24+'</FrameLayout>')
        for folder in ('layout','layout-land'):
            self.write(root,prefix+folder+'/child.xml','<TextView/>')
        self.write(root,'app/src/debug/res/layout/child.xml','<TextView/>')
        self.write(root,'other/src/main/res/layout/child.xml','<TextView/>')
        self.write(root,prefix+'layout/broken.xml','<!DOCTYPE x [<!ENTITY y "no">]><x/>')

    def test_deep_nesting_variants_and_include(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.fixture(root)
            g=attach_android_screens(scan(root),root)
            self.assertEqual(g,attach_android_screens(scan(root),root))
            fragment=next(n for n in g['nodes'] if n['kind']=='android_fragment_slot')
            self.assertEqual(fragment['android_xml_depth'],25)
            self.assertEqual(fragment['android_xml_order'],0)
            self.assertEqual(fragment['android_fragment_class'],'demo.ContentFragment')
            self.assertEqual(fragment['android_view_id'],'content')
            self.assertEqual(fragment['module_id'],'module:app')
            links=[e for e in g['edges'] if e['kind']=='candidate_layout_include']
            self.assertEqual(len(links),2)
            self.assertTrue(all(e['evidence']=='inferred' and '/main/' in e['target'] and 'android_layout:app/' in e['target'] for e in links))
            self.assertEqual(g['android_screen_inventory']['skipped'],1)

    def test_gradle_pipeline_and_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.fixture(root)
            g=gradle_graph(root)
            self.assertEqual(g['android_screen_inventory']['fragments'],1)
            with patch('archsonde.gradle.android_screens.MAX_DEPTH',4):
                limited=attach_android_screens(scan(root),root)
            self.assertEqual(limited['android_screen_inventory']['fragments'],0)
            self.assertTrue(any(d.get('reason')=='tree_budget' for d in limited['diagnostics']))

    def test_include_cycle_stays_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.write(root,'build.gradle','')
            self.write(root,'src/main/res/layout/loop.xml','<include layout="@layout/loop"/>')
            g=attach_android_screens(scan(root),root)
            self.assertEqual(g['android_screen_inventory']['elements'],1)
            self.assertEqual(g['android_screen_inventory']['include_links'],1)
