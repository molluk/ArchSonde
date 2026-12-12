# SPDX-License-Identifier: GPL-3.0-only
import re
import unittest
from collections import namedtuple
from archsonde.gradle.custom_roots import custom_roots, attach_custom_roots

Token = namedtuple('Token', 'kind value line')


def fixture(text):
    """Синтетические лексемы для изолированного теста парсера."""
    result = []
    line = 1
    for m in re.finditer(r'"[^"\n]*"|\'[^\'\n]*\'|\n|[A-Za-z_]\w*|[^\s]', text):
        v = m.group()
        kind = 'newline' if v == '\n' else 'string' if v[0] in '\"\'' else 'identifier' if v[0].isalpha() or v[0]=='_' else 'symbol'
        result.append(Token(kind, v[1:-1] if kind=='string' else v, line))
        line += v=='\n'
    return result


class CustomRootTests(unittest.TestCase):
    def test_android_and_jvm_forms(self):
        self.assertEqual(custom_roots(fixture('android { sourceSets { getByName("main") { java.srcDirs("shared/java", "legacy/java") } } }')),
                         [('main','java','shared/java',1), ('main','java','legacy/java',1)])
        self.assertEqual(custom_roots(fixture("sourceSets { test { kotlin { srcDir 'checks/kotlin' } } }")),
                         [('test','kotlin','checks/kotlin',1)])

    def test_multiline_and_multiple_sets(self):
        self.assertEqual(custom_roots(fixture('sourceSets {\n main { java.srcDir(\n "extra/java"\n) }\n named("debug") { kotlin.srcDir("extra/kotlin") }\n}')),
                         [('main','java','extra/java',2), ('debug','kotlin','extra/kotlin',5)])

    def test_no_dynamic_or_replacement(self):
        for body in ('java.srcDir(path)', 'java.srcDirs = ["extra"]', 'java.setSrcDirs(["extra"])',
                     'java.srcDir("extra" + suffix)', 'java.srcDir("../outside")', 'java.srcDir("/tmp")',
                     'java.srcDir("build/generated")', 'java.srcDir("x/../y")', 'java.srcDir(".hidden")',
                     'java.srcDir("x//y")', 'if (flag) java.srcDir("extra")'):
            with self.subTest(body=body):
                self.assertEqual(custom_roots(fixture('sourceSets { main { '+body+' } }')), [])

    def test_no_nested_or_unclosed(self):
        for script in ('subprojects { sourceSets { main { java.srcDir("extra") } } }',
                       'sourceSets { main { java.srcDir("extra") }',
                       'sourceSets { main { wrapper { java.srcDir("extra") } } }'):
            self.assertEqual(custom_roots(fixture(script)), [])

    def test_attach_and_idempotence(self):
        graph = dict(nodes=[dict(id='project',kind='project'), dict(id='module:app',kind='module_candidate'),
                            dict(id='module:child',kind='module_candidate'),
                            dict(id='file:app/build.gradle',kind='file',path='app/build.gradle'),
                            dict(id='file:a',kind='file',path='app/shared/A.java',language='java'),
                            dict(id='file:b',kind='file',path='app/shared/B.kt',language='kotlin'),
                            dict(id='file:c',kind='file',path='app/shared/child/C.java',language='java')],
                     edges=[dict(source='module:app',target=fid,kind='contains') for fid in ('file:app/build.gradle','file:a','file:b')]+[dict(source='module:child',target='file:c',kind='contains')],diagnostics=[])
        roots=[('module:app','app/build.gradle','main','java','shared',4)]
        attach_custom_roots(graph, roots)
        root=next(n for n in graph['nodes'] if n['kind']=='gradle_source_set')
        self.assertEqual(root['path'],'app/shared')
        self.assertEqual([e['target'] for e in graph['edges'] if e['source']==root['id']], ['file:a'])
        edge=next(e for e in graph['edges'] if e['kind']=='declares_source_root')
        self.assertEqual((edge['path'],edge['line'],edge['evidence']),('app/build.gradle',4,'declared'))
        before=(len(graph['nodes']),len(graph['edges']))
        attach_custom_roots(graph, roots)
        self.assertEqual(before,(len(graph['nodes']),len(graph['edges'])))
