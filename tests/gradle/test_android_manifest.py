# SPDX-License-Identifier: GPL-3.0-only
"""Синтетические Android-контракты без сборки."""
from pathlib import Path
import tempfile
import unittest
from archsonde.gradle.analyzer import tokens, gradle_graph
from archsonde.gradle.android_manifest import literal_identity, package_requests, parse_manifest


class AndroidManifestTests(unittest.TestCase):
    def test_literal_identities_not_effective_package(self):
        t = tokens('android { namespace = "demo.ns"; defaultConfig { applicationId("demo.app") } }')
        self.assertEqual(literal_identity(t), {'namespace': ('demo.ns', 1), 'applicationId': ('demo.app', 1)})
        self.assertNotIn('applicationId', literal_identity(tokens('android { defaultConfig { applicationId = "demo.app" + suffix } }')))
        self.assertNotIn('namespace', literal_identity(tokens('android { namespace = "demo.a"; namespace = "demo.b" }')))

    def test_namespace_is_not_application_id(self):
        for declaration in ['namespace "demo"', 'namespace = "demo"', 'namespace("demo")']:
            with self.subTest(declaration=declaration):
                self.assertEqual(literal_identity(tokens('android { '+declaration+' }')),
                                 {'namespace': ('demo', 1)})
        self.assertEqual(literal_identity(tokens('android { namespace "demo"; defaultConfig { applicationId "demo" } }')),
                         {'namespace': ('demo', 1)})
        for declaration in ['namespace "demo..app"', 'namespace ".demo"', 'namespace "demo-app"',
                            'namespace "demo" + suffix', 'namespace "demo"; namespace "other"']:
            with self.subTest(declaration=declaration):
                self.assertNotIn('namespace',literal_identity(tokens('android { '+declaration+' }')))
        self.assertEqual(list(package_requests(tokens('intent.setPackage("demo");'))), [])

    def test_module_namespace_without_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'app').mkdir()
            (root/'settings.gradle').write_text("include ':app'",encoding='utf-8')
            (root/'app/build.gradle').write_text("android { namespace 'demo' }",encoding='utf-8')
            graph=gradle_graph(root)
            module=next(n for n in graph['nodes'] if n['id']=='module:app')
            self.assertEqual(module['android_namespace'],'demo')
            self.assertEqual(module['android_identity_source'],'app/build.gradle')

    def test_explicit_package_calls(self):
        s = '''// pm.getLaunchIntentForPackage("fake.app")
pm.getLaunchIntentForPackage("demo.peers");
pm.getLeanbackLaunchIntentForPackage("demo.tv");
intent.setPackage("demo.aggregator");
intent.setClassName("demo.peers", "demo.peers.Player");
new ComponentName("demo.tv", ".Main");
intent.setPackage(variable);
intent.setPackage("demo.bad" + suffix);
val fake = "getLaunchIntentForPackage(fake)"
'''
        rows = list(package_requests(tokens(s)))
        self.assertEqual([r[1] for r in rows], ['demo.peers','demo.tv','demo.aggregator','demo.peers','demo.tv'])
        self.assertEqual(rows[-1][2], '.Main')

    def test_manifest_security_and_filter_boundaries(self):
        with self.assertRaises(ValueError):
            parse_manifest('<!DOCTYPE manifest [<!ENTITY x "x">]><manifest/>')
        m = parse_manifest('<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="demo.app"><application><activity android:name=".Main"><intent-filter><action android:name="first"/><data android:scheme="demo"/></intent-filter><intent-filter><action android:name="second"/><data android:host="example.invalid"/></intent-filter></activity></application></manifest>')
        fs = m['components'][0]['filters']
        self.assertEqual(fs[0]['data'], [{'scheme':'demo'}])
        self.assertEqual(fs[1]['data'], [{'host':'example.invalid'}])

    def test_graph_preserves_manifest_variant_and_package_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entries = {
                'settings.gradle.kts':'include(":app")',
                'app/build.gradle.kts':'android { namespace = "demo.ns"; defaultConfig { applicationId = "demo.app" } }',
                'app/src/main/AndroidManifest.xml':'<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="demo.legacy"><queries><package android:name="demo.target"/></queries><application><activity android:name=".Main" android:exported="true"><intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LEANBACK_LAUNCHER"/></intent-filter></activity><provider android:name=".Provider" android:authorities="${applicationId}.catalog"/></application></manifest>',
                'app/src/debug/AndroidManifest.xml':'<manifest xmlns:android="http://schemas.android.com/apk/res/android"><application><activity android:name=".Debug"/></application></manifest>',
                'app/src/main/java/demo/Main.java':'class Main { void open() { pm.getLaunchIntentForPackage("demo.target"); }}',
            }
            for rel, content in entries.items():
                p = root / rel
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text(content,encoding='utf-8')
            g = gradle_graph(root)
            main = next(n for n in g['nodes'] if n['kind']=='android_component' and n['name']=='demo.ns.Main')
            self.assertEqual((main['android_manifest_package'],main['android_namespace'],main['android_application_id']), ('demo.legacy','demo.ns','demo.app'))
            self.assertEqual(main['android_exported'],'true')
            self.assertEqual(main['android_identity_source'],'app/build.gradle.kts')
            self.assertEqual(main['android_application_id_line'],1)
            self.assertTrue(any(n['kind']=='android_component' and n['source_set']=='debug' for n in g['nodes']))
            self.assertTrue(any(n.get('android_authorities')=='${applicationId}.catalog' for n in g['nodes']))
            self.assertTrue(any(n['kind']=='android_package_request' and n['evidence']=='inferred' for n in g['nodes']))
            self.assertEqual(g['android_contract_counts']['package_requests'],1)
            self.assertEqual(g,gradle_graph(root))

    def test_intent_field_nodes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for rel,body in {'app/src/main/AndroidManifest.xml':'<manifest/>','app/src/main/java/Main.java':'class Main { void open() { intent.putExtra("film_id", "NOT_EXPORTED"); intent.getLongExtra("film_id",0); }}'}.items():
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body,encoding='utf-8')
            graph=gradle_graph(root)
            fields=[n for n in graph['nodes'] if n['kind']=='android_intent_field']
            self.assertEqual([n['android_intent_operation'] for n in fields],['write','read'])
            self.assertNotIn('NOT_EXPORTED',str(fields))


    def test_imported_constants_in_android_graph(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            entries={
                'app/src/main/AndroidManifest.xml':'<manifest/>',
                'app/src/main/kotlin/demo/Contracts.kt':'package demo\nobject Contracts {\n const val PACKAGE = "demo.tv"\n const val KEY = "film_id"\n const val ACTION = "demo.OPEN"\n}\n',
                'app/src/main/java/demo/Main.java':'package demo; import demo.Contracts; class Main { void open() { intent.setPackage(Contracts.PACKAGE); intent.putExtra(Contracts.KEY, "NOT_EXPORTED"); intent.setAction(Contracts.ACTION); } }',
                'app/src/debug/java/demo/Other.java':'package demo; import demo.Contracts; class Other { void open() { intent.setPackage(Contracts.PACKAGE); } }'}
            for rel,body in entries.items():
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body,encoding='utf-8')
            graph=gradle_graph(root)
            nodes=[n for n in graph['nodes'] if n['kind'] in {'android_package_request','android_intent_field'}]
            self.assertEqual(len(nodes),3)
            self.assertEqual(graph['android_contract_counts']['constant_requests'],3)
            self.assertTrue(all(n['evidence']=='inferred' and n['android_constant_path']=='app/src/main/kotlin/demo/Contracts.kt' for n in nodes))
            self.assertNotIn('NOT_EXPORTED',str(nodes))
            self.assertEqual(next(n['android_target_package'] for n in nodes if n['kind']=='android_package_request'),'demo.tv')
            self.assertEqual({n['android_intent_key'] for n in nodes if n['kind']=='android_intent_field'},{'film_id','demo.OPEN'})

    def test_incomplete_constant_index_keeps_literals(self):
        from unittest.mock import patch
        from archsonde.gradle import android_manifest
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            entries={'app/src/main/AndroidManifest.xml':'<manifest/>',
                'app/src/main/java/demo/A.java':'package demo; import demo.C; class A { void f(){ i.setPackage(C.KEY); i.setPackage("demo.literal"); }}',
                'app/src/main/java/demo/C.java':'package demo; public class C { public static final String KEY = "demo.tv"; }'+' '*300}
            for rel,body in entries.items():
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body,encoding='utf-8')
            with patch.object(android_manifest,'MAX_FILE',200):
                graph=gradle_graph(root)
            self.assertTrue(graph['android_constant_index_partial'])
            self.assertEqual([n['android_target_package'] for n in graph['nodes'] if n['kind']=='android_package_request'],['demo.literal'])


    def test_intent_dispatch_steps_in_gradle_graph(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            entries={'app/src/main/AndroidManifest.xml':'<manifest/>',
                'app/src/main/java/Main.java':'class Main { void open() { Intent i = new Intent(); i.setPackage("demo.peers"); i.putExtra("film_id", "NOT_EXPORTED"); i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); startActivity(i); }}'}
            for rel,body in entries.items():
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body,encoding='utf-8')
            graph=gradle_graph(root)
            dispatch=next(n for n in graph['nodes'] if n['kind']=='android_intent_dispatch')
            self.assertEqual(dispatch['android_target_package'],'demo.peers')
            self.assertEqual(dispatch['android_flow_step_status'],'linked_steps')
            self.assertEqual(dispatch['android_flow_flags'],'FLAG_ACTIVITY_NEW_TASK')
            edges=[e for e in graph['edges'] if e['source']==dispatch['id'] and e['kind']=='interaction_android_flow_step']
            self.assertEqual([e['android_flow_order'] for e in edges],[1,2])
            self.assertNotIn('NOT_EXPORTED',str(dispatch)+str(edges))


    def test_provider_request_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            entries={'app/src/main/AndroidManifest.xml':'<manifest/>',
                'app/src/main/java/Main.java':'class Main { void f() { resolver.query(Uri.parse("content://demo.catalog/private?token=SECRET"),null); }}'}
            for rel,body in entries.items():
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body,encoding='utf-8')
            graph=gradle_graph(root)
            [node]=[n for n in graph['nodes'] if n['kind']=='android_provider_request']
            self.assertEqual(node['android_provider_authority'],'demo.catalog')
            self.assertNotIn('SECRET',str(node))


    def test_service_dispatch_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            entries={'app/src/main/AndroidManifest.xml':'<manifest/>',
                'app/src/main/java/Main.java':'class Main { void f() { Intent i = new Intent(); i.setClassName("demo.tv","demo.PlaybackService"); startService(i); }}'}
            for rel,body in entries.items():
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body,encoding='utf-8')
            graph=gradle_graph(root)
            [node]=[n for n in graph['nodes'] if n['kind']=='android_intent_dispatch']
            self.assertEqual(node['android_dispatch_operation'],'startService')
            self.assertEqual(node['android_flow_step_status'],'linked_steps')
            self.assertEqual(node['android_target_component'],'demo.PlaybackService')
