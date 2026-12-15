# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from archsonde.gradle.android_navigation import attach_navigation

NS='xmlns:android="http://schemas.android.com/apk/res/android" xmlns:app="http://schemas.android.com/apk/res-auto"'


def navigation(body,attrs=''):
    return '<navigation '+NS+' '+attrs+'>'+body+'</navigation>'


class NavigationTests(unittest.TestCase):
    def fixture(self,root,documents):
        nodes=[dict(id='module:app',kind='module_candidate',path='app'),dict(id='module:other',kind='module_candidate',path='other'),
               dict(id='host',kind='android_fragment_slot',path='app/src/main/res/layout/main.xml',module_id='module:app',source_set='main',android_nav_graph_resource='main')]
        for path,text in documents.items():
            file=root/path;file.parent.mkdir(parents=True,exist_ok=True);file.write_text(text,encoding='utf-8')
            nodes.append(dict(id='file:'+path,kind='file',path=path))
        return dict(nodes=nodes,edges=[],diagnostics=[],limitations=[])

    def test_nested_start_actions_and_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path='app/src/main/res/navigation/main.xml'
            xml=navigation('<fragment android:id="@+id/home" android:name="demo.Home"><action android:id="@+id/open" app:destination="@id/detail"/></fragment><navigation android:id="@+id/nested" app:startDestination="@id/detail"><dialog android:id="@+id/detail" android:name="demo.Detail"/></navigation>', 'app:startDestination="@id/home"')
            g=attach_navigation(self.fixture(root,{path:xml}),root);idx={n['id']:n for n in g['nodes']}
            links=[(e['kind'],idx[e['target']].get('android_nav_id')) for e in g['edges'] if e['kind'].startswith('candidate_nav_')]
            self.assertCountEqual(links,[('candidate_nav_start','home'),('candidate_nav_start','detail'),('candidate_nav_destination','detail'),('candidate_nav_host',None)])
            self.assertEqual(next(n for n in g['nodes'] if n.get('android_nav_id')=='detail')['android_nav_class'],'demo.Detail')
            self.assertEqual(attach_navigation(g,root),g)

    def test_variants_includes_and_no_cross_document_actions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);main='app/src/main/res/navigation/main.xml';child=navigation('<fragment android:id="@+id/remote"/>')
            docs={main:navigation('<include app:graph="@navigation/child"/><action app:destination="@id/remote"/>'),
                  'app/src/main/res/navigation/child.xml':child,'app/src/main/res/navigation-land/child.xml':child,
                  'app/src/debug/res/navigation/child.xml':child,'other/src/main/res/navigation/child.xml':child}
            g=attach_navigation(self.fixture(root,docs),root)
            links=[e for e in g['edges'] if e['kind']=='candidate_nav_include']
            self.assertEqual(len(links),2)
            self.assertTrue(all('app/src/main/' in e['target'] for e in links))
            self.assertFalse(any(e['kind']=='candidate_nav_destination' for e in g['edges']))

    def test_ambiguous_and_non_direct_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path='app/src/main/res/navigation/main.xml'
            xml=navigation('<navigation android:id="@+id/nested"><fragment android:id="@+id/detail"/></navigation><fragment android:id="@+id/duplicate"/><dialog android:id="@+id/duplicate"/><action app:destination="@id/duplicate"/>','app:startDestination="@id/detail"')
            g=attach_navigation(self.fixture(root,{path:xml}),root)
            self.assertFalse(any(e['kind'] in {'candidate_nav_start','candidate_nav_destination'} for e in g['edges']))
            self.assertEqual(g['android_navigation']['ambiguous_target'],1)
            self.assertEqual(g['android_navigation']['unmatched_target'],1)

    def test_partial_and_dtd(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path='app/src/main/res/navigation/main.xml'
            docs={path:navigation('<navigation android:id="@+id/nested"><fragment android:id="@+id/detail"/></navigation>','app:startDestination="@id/nested"'),
                  'app/src/main/res/navigation/bad.xml':'<!DOCTYPE navigation [<!ENTITY x "bad">]><navigation/>'}
            with patch('archsonde.gradle.android_navigation.MAX_DEPTH',2):
                g=attach_navigation(self.fixture(root,docs),root)
            self.assertFalse(any(e['kind'].startswith('candidate_nav_') for e in g['edges']))
            self.assertEqual(g['android_navigation']['skipped'],2)
            self.assertTrue(any(n.get('android_nav_status')=='partial_graph' for n in g['nodes']))
