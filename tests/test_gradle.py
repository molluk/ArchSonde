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

    def test_nonstandard_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'settings.gradle').write_text("include ':app'\nproject(':app').projectDir = file('other')")
            (root / 'build.gradle').write_text("dependencies { implementation project(':app') }")
            graph = gradle_graph(root)
            self.assertFalse(any(e['kind'] == 'candidate_depends_on' for e in graph['edges']))
            self.assertTrue(any(e['kind'] == 'declares_dependency' for e in graph['edges']))
            self.assertTrue(any(d['kind'] == 'nonstandard_mapping' for d in graph['diagnostics']))


if __name__ == '__main__':
    unittest.main()
