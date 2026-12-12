# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.gradle.source_sets import attach_source_sets, infer_source_set


class GradleSourceSetTests(unittest.TestCase):
    def test_standard_source_roots(self):
        self.assertEqual(infer_source_set('app/src/main/java/demo/App.java'), ('main','java','app/src/main/java'))
        self.assertEqual(infer_source_set('app/src/test/kotlin/demo/Feature.kt'), ('test','kotlin','app/src/test/kotlin'))
        self.assertEqual(infer_source_set('app/src/freeDebug/kotlin/demo/Feature.kt'), ('freeDebug','kotlin','app/src/freeDebug/kotlin'))
        self.assertIsNone(infer_source_set('app/src/main/resources/config.xml'))
        self.assertIsNone(infer_source_set('../outside/src/main/java/Evil.java'))
        self.assertIsNone(infer_source_set('/absolute/src/main/java/Evil.java'))

    def test_builds_module_source_set_file_hierarchy(self):
        graph=dict(nodes=[dict(id='project',kind='project'),dict(id='module:app',kind='module_candidate'),
                          dict(id='file:app/src/main/java/demo/App.java',kind='file',path='app/src/main/java/demo/App.java'),
                          dict(id='file:app/src/main/kotlin/demo/Feature.kt',kind='file',path='app/src/main/kotlin/demo/Feature.kt'),
                          dict(id='file:app/src/test/java/demo/AppTest.java',kind='file',path='app/src/test/java/demo/AppTest.java'),
                          dict(id='file:app/src/main/resources/config.xml',kind='file',path='app/src/main/resources/config.xml')],
                    edges=[dict(source='project',target='module:app',kind='contains'),
                           dict(source='module:app',target='file:app/src/main/java/demo/App.java',kind='contains'),
                           dict(source='module:app',target='file:app/src/main/kotlin/demo/Feature.kt',kind='contains'),
                           dict(source='module:app',target='file:app/src/test/java/demo/AppTest.java',kind='contains'),
                           dict(source='module:app',target='file:app/src/main/resources/config.xml',kind='contains')],diagnostics=[])
        result=attach_source_sets(graph)
        sets={n['source_set']+'|'+n['source_root_kind']:n for n in result['nodes'] if n['kind']=='gradle_source_set'}
        self.assertEqual(set(sets),{'main|java','main|kotlin','test|java'})
        self.assertEqual(result['source_set_count'],3)
        self.assertTrue(any(e['source']=='module:app' and e['target']==sets['main|java']['id'] and e['kind']=='contains_source_set' for e in result['edges']))
        self.assertTrue(any(e['source']==sets['main|kotlin']['id'] and e['target']=='file:app/src/main/kotlin/demo/Feature.kt' and e['kind']=='contains' for e in result['edges']))

    def test_multiple_source_roots_keep_distinct_nodes(self):
        graph=dict(nodes=[dict(id='project',kind='project'),dict(id='module:app',kind='module_candidate'),
                          dict(id='file:app/src/main/java/A.java',kind='file',path='app/src/main/java/A.java'),
                          dict(id='file:app/extra/src/main/java/B.java',kind='file',path='app/extra/src/main/java/B.java')],
                   edges=[dict(source='module:app',target='file:app/src/main/java/A.java',kind='contains'),
                          dict(source='module:app',target='file:app/extra/src/main/java/B.java',kind='contains')],diagnostics=[])
        result=attach_source_sets(graph)
        roots={n['path'] for n in result['nodes'] if n['kind']=='gradle_source_set'}
        self.assertEqual(roots,{'app/src/main/java','app/extra/src/main/java'})
        self.assertEqual(result['source_set_count'],2)

    def test_idempotent_and_ambiguous_owner(self):
        graph=dict(nodes=[dict(id='project',kind='project'),dict(id='module:a',kind='module_candidate'),dict(id='module:b',kind='module_candidate'),
                          dict(id='file:src/main/java/A.java',kind='file',path='src/main/java/A.java')],
                   edges=[dict(source='module:a',target='file:src/main/java/A.java',kind='contains'),dict(source='module:b',target='file:src/main/java/A.java',kind='contains')],diagnostics=[])
        attach_source_sets(graph)
        self.assertEqual(graph['source_set_count'],0)
        self.assertEqual(graph['diagnostics'][0]['kind'],'ambiguous_source_set_owner')
        attach_source_sets(graph)
        self.assertEqual(len(graph['nodes']),4)


if __name__ == '__main__':
    unittest.main()
