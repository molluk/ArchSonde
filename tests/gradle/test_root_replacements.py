# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.gradle.custom_roots import attach_custom_roots
from archsonde.gradle.root_replacements import parse_root_replacements, attach_root_replacements
from tests.gradle.test_gradle_custom_roots import fixture


class RootReplacementTests(unittest.TestCase):
    def test_kotlin_order(self):
        ops, issue = parse_root_replacements(fixture('''android { sourceSets { getByName("main") {
 java.srcDir("before")
 java.setSrcDirs(listOf("first", "second"))
 java.srcDir("after")
 java.setSrcDirs(listOf("final"))
 java.srcDir("last")
} } }'''))
        self.assertIsNone(issue)
        self.assertEqual([(o[2],o[3]) for o in ops], [('add',('before',)),('replace',('first','second')),('add',('after',)),('replace',('final',)),('add',('last',))])
        self.assertEqual(ops[1][4],3)

    def test_groovy_and_empty(self):
        ops, issue = parse_root_replacements(fixture('sourceSets { main { java.srcDirs = ["legacy/java"]; kotlin { setSrcDirs([]) } } }'))
        self.assertIsNone(issue)
        self.assertEqual(ops,[('main','java','replace',('legacy/java',),1),('main','kotlin','replace',(),1)])

    def test_unknown_not_empty(self):
        for expr in ('java.setSrcDirs(variable)', 'java.srcDirs = ["../outside"]',
                     'java.srcDirs = ["extra"]; java.srcDir(variable)',
                     'java.srcDirs = ["extra"]; java.srcDirs.clear()',
                     'java.srcDirs = ["extra"]; if (flag) java.srcDir("more")'):
            with self.subTest(expr=expr):
                ops, issue = parse_root_replacements(fixture('sourceSets { main { '+expr+' } }'))
                self.assertEqual(ops,[])
                self.assertIsNotNone(issue)

    def test_scope_and_plain_add(self):
        self.assertEqual(parse_root_replacements(fixture('sourceSets { main { java.srcDirs("extra") } }')),([],None))
        for script in ('subprojects { sourceSets { main { java.srcDirs = [] } } }',
                       'sourceSets { all { java.srcDirs = [] } }',
                       'sourceSets { main { java.srcDirs = [] }',
                       'sourceSets { main { java.srcDirs = [] } }; sourceSets.main.java.srcDir("extra")'):
            ops, issue = parse_root_replacements(fixture(script))
            self.assertEqual(ops,[])
            self.assertIsNotNone(issue)

    def graph(self):
        root = dict(id='default', kind='gradle_source_set', module_id='module:app', source_set='main', source_root_kind='java', path='app/src/main/java')
        other = dict(root, id='other', module_id='module:other')
        kotlin = dict(root, id='kotlin', source_root_kind='kotlin', path='app/src/main/kotlin')
        return dict(nodes=[dict(id='module:app',kind='module_candidate'),dict(id='file:app/build.gradle',kind='file'),
                           dict(id='file:a',kind='file',path='app/src/main/java/A.java',language='java'),root,other,kotlin],
                    edges=[dict(source='module:app',target='file:a',kind='contains'),dict(source='default',target='file:a',kind='contains')],diagnostics=[])

    def test_graph_order_and_idempotence(self):
        graph = self.graph()
        script = 'app/build.gradle'
        ops, _ = parse_root_replacements(fixture('sourceSets { main { java.srcDir("before"); java.srcDirs = ["extra"]; java.srcDir("after") } }'))
        attach_custom_roots(graph,[('module:app',script,s,k,p,line) for s,k,_,paths,line in ops for p in paths])
        models = [('module:app',script,ops)]
        attach_root_replacements(graph,models)
        statuses = {n['path']:n.get('source_root_status') for n in graph['nodes'] if n.get('kind')=='gradle_source_set' and n.get('module_id')=='module:app'}
        self.assertEqual(statuses,{'app/src/main/java':'superseded_candidate','app/src/main/kotlin':None,'app/before':'superseded_candidate','app/extra':'replacement_candidate','app/after':'replacement_candidate'})
        self.assertNotIn('source_root_status',next(n for n in graph['nodes'] if n['id']=='other'))
        self.assertTrue(any(e['source']=='default' and e['target']=='file:a' for e in graph['edges']))
        self.assertEqual(graph['source_root_replacement_count'],1)
        count = len(graph['edges'])
        attach_root_replacements(graph,models)
        self.assertEqual(len(graph['edges']),count)

    def test_empty_and_incomplete(self):
        graph = self.graph()
        attach_root_replacements(graph,[('module:app','app/build.gradle',[('main','java','replace',(),1)])])
        self.assertEqual(next(n for n in graph['nodes'] if n['id']=='default')['source_root_status'],'superseded_candidate')
        graph = self.graph()
        attach_root_replacements(graph,[('module:app','app/build.gradle',[('main','java','replace',('missing',),1)])])
        self.assertNotIn('source_root_status',next(n for n in graph['nodes'] if n['id']=='default'))
        self.assertEqual(graph['diagnostics'][0]['kind'],'source_root_replacement_incomplete')
