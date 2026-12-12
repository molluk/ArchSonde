# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import tempfile
import unittest
from archsonde.gradle import dependencies, gradle_graph, includes


class GradleTests(unittest.TestCase):
    def test_includes(self):
        self.assertEqual(includes('include(":app",\n ":core")\n// include(":fake")\ninclude ":ui"'),
                         [(':app', 1), (':core', 2), (':ui', 4)])
        self.assertEqual(includes('include(":a", name)\ninclude(":b" + suffix)\nif (flag) { include(":c") }'), [])

    def test_dependency_forms(self):
        text = '''dependencies {
    implementation(project(":core"))
    api project(':ui')
    debugImplementation(project(path = ":debug"))
    testImplementation project(path: ':test')
    // implementation(project(":fake"))
    val ignored = "implementation(project(':string'))"
    /* implementation(project(":fake2")) */
    implementation(project(":dynamic" + name))
    implementation(project(variable))
}'''
        self.assertEqual(dependencies(text), [('implementation', ':core', 2), ('api', ':ui', 3),
                         ('debugImplementation', ':debug', 4), ('testImplementation', ':test', 5)])

    def test_ambiguous_and_nested(self):
        self.assertEqual(dependencies('subprojects { dependencies { implementation(project(":core")) } }'), [])
        self.assertEqual(dependencies('def x = /dependencies { api project(":fake") }/'), [])

    def test_graph(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'settings.gradle.kts').write_text('include(":app", ":core")')
            for name in ('app', 'core'):
                (root / name).mkdir()
                (root / name / 'build.gradle.kts').touch()
            (root / 'app/build.gradle.kts').write_text('dependencies { implementation(project(":core")); api(project(":missing")) }')
            graph = gradle_graph(root)
            self.assertEqual(graph['analysis'], 'gradle_literals')
            edges = graph['edges']
            self.assertTrue(any(e['source'] == 'gradle::app' and e['target'] == 'gradle::core' and e['kind'] == 'candidate_depends_on' and e['evidence'] == 'inferred' for e in edges))
            self.assertTrue(any(n['id'] == 'gradle::missing' and n['evidence'] == 'unresolved' for n in graph['nodes']))
            self.assertEqual(graph, gradle_graph(root))


    def test_source_set_hierarchy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'settings.gradle.kts').write_text('include(":app")',encoding='utf-8')
            (root/'app/build.gradle.kts').parent.mkdir(parents=True)
            (root/'app/build.gradle.kts').write_text('',encoding='utf-8')
            sources={
                'app/src/main/java/demo/App.java':'package demo; class App {}',
                'app/src/main/kotlin/demo/Feature.kt':'package demo\nclass Feature',
                'app/src/test/java/demo/AppTest.java':'package demo; class AppTest {}',
                'app/src/main/resources/config.xml':'<config/>',
            }
            for rel,content in sources.items():
                path=root/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(content,encoding='utf-8')
            graph=gradle_graph(root)
            sets={(n['source_set'],n['source_root_kind']):n for n in graph['nodes'] if n['kind']=='gradle_source_set'}
            self.assertEqual(set(sets),{('main','java'),('main','kotlin'),('test','java')})
            self.assertEqual(graph['source_set_count'],3)
            self.assertTrue(any(e['source']=='module:app' and e['target']==sets[('main','java')]['id'] and e['kind']=='contains_source_set' for e in graph['edges']))
            self.assertTrue(any(e['source']==sets[('main','kotlin')]['id'] and e['target']=='file:app/src/main/kotlin/demo/Feature.kt' and e['kind']=='contains' for e in graph['edges']))

    def test_nonstandard_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'settings.gradle').write_text("include ':app'\nproject(':app').projectDir = file('other')")
            (root / 'build.gradle').write_text("dependencies { implementation project(':app') }")
            graph = gradle_graph(root)
            self.assertFalse(any(e['kind'] == 'candidate_depends_on' for e in graph['edges']))
            self.assertTrue(any(e['kind'] == 'declares_dependency' for e in graph['edges']))
            self.assertTrue(any(d['kind'] == 'nonstandard_mapping' for d in graph['diagnostics']))

    def test_external_artifact_graph(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'settings.gradle.kts').write_text('include(":app")')
            (root / 'app').mkdir()
            (root / 'app/build.gradle.kts').write_text(
                'dependencies {\n implementation("demo:core:1.0")\n api("demo:core:1.0")\n'
                ' testImplementation("demo:core:2.0")\n implementation("demo:bad:1.+")\n'
                ' // api("demo:fake:1")\n}')
            graph = gradle_graph(root)
            artifacts = {n['name']: n for n in graph['nodes'] if n['kind'] == 'gradle_artifact'}
            self.assertEqual(set(artifacts), {'demo:core:1.0', 'demo:core:2.0'})
            self.assertEqual(artifacts['demo:core:1.0']['requested_version'], '1.0')
            declared = [e for e in graph['edges'] if e['kind'] == 'declares_artifact']
            self.assertEqual([(e['configuration'], e['line']) for e in declared],
                             [('implementation', 2), ('api', 3), ('testImplementation', 4)])
            self.assertTrue(all(e['evidence'] == 'declared' for e in declared))
            candidates = [e for e in graph['edges'] if e['kind'] == 'candidate_uses_artifact']
            self.assertEqual(len(candidates), 3)
            self.assertTrue(all(e['source'] == 'gradle::app' and e['evidence'] == 'inferred' for e in candidates))
            self.assertEqual(graph, gradle_graph(root))

    def test_version_catalog_graph(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'gradle').mkdir()
            (root/'gradle/libs.versions.toml').write_text('[versions]\nv="1.2"\n[libraries]\nui-core={module="demo:ui",version.ref="v"}\n')
            (root/'settings.gradle.kts').write_text('include(":app")')
            (root/'app').mkdir()
            (root/'app/build.gradle.kts').write_text('dependencies {\n implementation(libs.ui.core)\n api(libs.missing)\n}')
            g = gradle_graph(root)
            self.assertTrue(any(n['id']=='file:gradle/libs.versions.toml' for n in g['nodes']))
            declarations = [e for e in g['edges'] if e['kind']=='catalog_declares_artifact']
            self.assertEqual(len(declarations),1)
            self.assertNotIn('line',declarations[0])
            references = [e for e in g['edges'] if e['kind']=='candidate_catalog_artifact']
            self.assertEqual(len(references),1)
            self.assertEqual((references[0]['target'],references[0]['catalog_key'],references[0]['line'],references[0]['evidence']),
                             ('gradle_artifact:demo:ui:1.2','ui-core',2,'inferred'))
            self.assertTrue(any(d['kind']=='catalog_reference_unresolved' and d['catalog_alias']=='libs.missing' for d in g['diagnostics']))
            self.assertEqual(g,gradle_graph(root))
            # Переназначение каталога исключает связывание даже существующего файла.
            (root/'settings.gradle.kts').write_text('include(":app")\ndependencyResolutionManagement { defaultLibrariesExtensionName = "deps" }')
            self.assertFalse(any(e['kind']=='candidate_catalog_artifact' for e in gradle_graph(root)['edges']))

    def test_catalog_bundles_and_plugins(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'gradle').mkdir()
            (root/'gradle/libs.versions.toml').write_text('[libraries]\na="demo:ui:1"\nb="demo:ui:2"\n[bundles]\nui=["a","b"]\n[plugins]\nandroid="com.android.application:8.5.2"')
            (root/'settings.gradle.kts').write_text('include(":app")')
            (root/'build.gradle.kts').write_text('plugins { alias(libs.plugins.android) apply false }')
            (root/'app').mkdir()
            (root/'app/build.gradle.kts').write_text('plugins { alias(libs.plugins.android) }\ndependencies { implementation(libs.bundles.ui) }')
            graph = gradle_graph(root)
            self.assertEqual(sum(n['kind']=='gradle_bundle' for n in graph['nodes']),1)
            self.assertEqual(sum(n['kind']=='gradle_plugin' for n in graph['nodes']),1)
            self.assertEqual(graph['artifact_version_group_count'],1)
            members = [e for e in graph['edges'] if e['kind']=='candidate_catalog_artifact']
            self.assertEqual(len(members),2)
            self.assertTrue(all(e['catalog_bundle']=='libs.bundles.ui' for e in members))
            requests = [e for e in graph['edges'] if e['kind']=='candidate_catalog_plugin']
            self.assertEqual({(e['path'],e['plugin_apply']) for e in requests}, {('build.gradle.kts','false'),('app/build.gradle.kts','default')})
            self.assertTrue(all(e['evidence']=='inferred' for e in requests))
            self.assertEqual(graph,gradle_graph(root))

    def test_custom_source_roots_graph(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'settings.gradle.kts').write_text('include(":app")')
            (root/'app/shared/java').mkdir(parents=True)
            (root/'app/shared/java/Demo.java').write_text('class Demo {}')
            (root/'app/build.gradle.kts').write_text('android {\n sourceSets { getByName("main") { java.srcDir("shared/java") } }\n}')
            graph = gradle_graph(root)
            sid = 'gradle_source_set:module:app:main:java:app/shared/java'
            self.assertTrue(any(n['id']==sid and n['evidence']=='inferred' for n in graph['nodes']))
            self.assertTrue(any(e['source']=='file:app/build.gradle.kts' and e['target']==sid and e['kind']=='declares_source_root' and e['line']==2 for e in graph['edges']))
            self.assertTrue(any(e['source']==sid and e['target']=='file:app/shared/java/Demo.java' and e['kind']=='contains' for e in graph['edges']))
            self.assertEqual(graph,gradle_graph(root))

    def test_android_variant_graph(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'settings.gradle.kts').write_text('include(":app")')
            for source_set in ('main','demo','debug','demoDebug','test'):
                directory = root/'app/src'/source_set/'java'
                directory.mkdir(parents=True)
                (directory/'Demo.java').write_text('class Demo {}')
            (root/'app/build.gradle.kts').write_text('android {\n buildTypes { getByName("debug") {} }\n flavorDimensions += listOf("mode")\n productFlavors { create("demo") { dimension = "mode" } }\n}')
            graph = gradle_graph(root)
            self.assertEqual(graph['android_variant_candidate_count'],1)
            variant = next(n for n in graph['nodes'] if n['kind']=='android_variant')
            self.assertEqual(variant['name'],'demoDebug')
            self.assertEqual(variant['evidence'],'inferred')
            nodes = {n['id']:n for n in graph['nodes']}
            self.assertEqual({nodes[e['target']]['source_set'] for e in graph['edges'] if e['source']==variant['id'] and e['kind']=='candidate_variant_source_set'}, {'main','demo','debug','demoDebug'})
            self.assertEqual(graph,gradle_graph(root))

    def test_android_variant_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'settings.gradle.kts').write_text('include(":app",":core")')
            (root/'app').mkdir()
            (root/'core').mkdir()
            (root/'core/build.gradle.kts').write_text('dependencies { implementation("demo:other:1") }')
            (root/'app/build.gradle.kts').write_text('''
android {
 buildTypes { debug {}; release {} }
 flavorDimensions += listOf("mode")
 productFlavors { create("free") { dimension = "mode" } }
}
dependencies {
 implementation("demo:base:1")
 debugImplementation(project(":core"))
 releaseRuntimeOnly("demo:release:1")
 freeDebugImplementation("demo:debug:1")
 testImplementation("demo:test:1")
}
''')
            graph = gradle_graph(root)
            nodes = {n['id']:n for n in graph['nodes']}
            found = {}
            for edge in graph['edges']:
                if edge['kind']=='candidate_variant_dependency':
                    found.setdefault(nodes[edge['source']]['name'],set()).add(edge['target'])
                    self.assertEqual(edge['path'],'app/build.gradle.kts')
                    self.assertEqual(edge['evidence'],'inferred')
            self.assertEqual(found,{'freeDebug':{'gradle_artifact:demo:base:1','gradle::core','gradle_artifact:demo:debug:1'},
                                    'freeRelease':{'gradle_artifact:demo:base:1','gradle_artifact:demo:release:1'}})
            self.assertEqual(graph['android_variant_dependency_count'],5)
            self.assertEqual(graph,gradle_graph(root))

    def test_android_variant_root_replacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'settings.gradle.kts').write_text('include(":app")')
            for source_root in ('src/main/java','src/main/kotlin','legacy/java','after/java'):
                directory = root/'app'/source_root
                directory.mkdir(parents=True)
                (directory/('Demo.kt' if source_root.endswith('kotlin') else 'Demo.java')).write_text('class Demo')
            (root/'app/build.gradle.kts').write_text('''
android {
 buildTypes { debug {} }
 sourceSets {
  getByName("main") {
   java.setSrcDirs(listOf("legacy/java"))
   java.srcDir("after/java")
  }
 }
}
''')
            graph = gradle_graph(root)
            nodes = {n['id']:n for n in graph['nodes']}
            variant = next(n for n in graph['nodes'] if n['kind']=='android_variant')
            roots = {nodes[e['target']]['path'] for e in graph['edges'] if e['source']==variant['id'] and e['kind']=='candidate_variant_source_set'}
            self.assertEqual(roots,{'app/legacy/java','app/after/java','app/src/main/kotlin'})
            old = next(n for n in graph['nodes'] if n['kind']=='gradle_source_set' and n['path']=='app/src/main/java')
            self.assertEqual(old['source_root_status'],'superseded_candidate')
            self.assertIn('file:app/src/main/java/Demo.java',nodes)
            self.assertEqual(graph['source_root_replacement_count'],1)
            self.assertTrue(any(e['source']==variant['id'] and e['kind']=='candidate_variant_root_policy' for e in graph['edges']))
            self.assertEqual(graph,gradle_graph(root))


if __name__ == '__main__':
    unittest.main()
