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


if __name__ == '__main__':
    unittest.main()
