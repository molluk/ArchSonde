# SPDX-License-Identifier: GPL-3.0-only
import re
from collections import namedtuple
import unittest
from archsonde.gradle_artifacts import artifact_dependencies

Token = namedtuple('Token', 'kind value line')
CONFIG = re.compile(r'(?:api|implementation|testImplementation|runtimeOnly)\Z')


def fixture(text):
    """Синтетический поток лексем; интеграция с настоящим lexer проверяется отдельно."""
    result = []
    line = 1
    for m in re.finditer(r'"[^"\n]*"|\n|[A-Za-z_]\w*|[^\s]', text):
        v = m.group()
        kind = 'newline' if v == '\n' else 'string' if v.startswith('"') else 'identifier' if v[0].isalpha() else 'symbol'
        result.append(Token(kind, v[1:-1] if kind == 'string' else v, line))
        line += v == '\n'
    return result


class ArtifactTests(unittest.TestCase):
    def parse(self, text):
        return artifact_dependencies(fixture(text), CONFIG)

    def test_kotlin_and_groovy(self):
        self.assertEqual(self.parse('dependencies {\n implementation("demo:core:1.0")\n api "demo:ui:2.0-rc1"; testImplementation("demo:test:3") }'),
                         [('implementation','demo:core:1.0',2),('api','demo:ui:2.0-rc1',3),('testImplementation','demo:test:3',3)])

    def test_multiline(self):
        self.assertEqual(self.parse('dependencies {\n implementation(\n "demo:core:1.0"\n )\n}'), [('implementation','demo:core:1.0',2)])

    def test_dynamic_and_extended(self):
        for value in ('demo:core:1.+','demo:core:latest.release','demo:core:[1,2]','demo:core:1:tests','demo:core:1@aar','demo:core','demo:core:$v'):
            with self.subTest(value=value):
                self.assertEqual(self.parse('dependencies { implementation("'+value+'") }'), [])

    def test_nested_and_conditional(self):
        for text in ('subprojects { dependencies { implementation("demo:core:1") } }',
                     'dependencies { if (flag) { api("demo:core:1") } }',
                     'dependencies { if (flag) api("demo:core:1") }',
                     'dependencies { val x = api("demo:core:1") }'):
            self.assertEqual(self.parse(text), [])

    def test_expressions_and_wrappers(self):
        for expression in ('implementation(platform("demo:core:1"))','implementation("demo:core:1" + suffix)',
                           'implementation("demo:core:1") { exclude() }','implementation "demo:core:1" + suffix',
                           'implementation("demo:core:1")\n .also {}'):
            self.assertEqual(self.parse('dependencies { '+expression+' }'), [])

    def test_slash_ambiguity(self):
        self.assertEqual(self.parse('def x = /dependencies { api("demo:core:1") }/'), [])

    def test_multiline_conditions_and_nonstandalone_blocks(self):
        for text in ('dependencies { if (flag)\n api("demo:core:1") }',
                     'other.dependencies { api("demo:core:1") }',
                     'val x = dependencies { api("demo:core:1") }',
                     'dependencies { wrapper(\n api("demo:core:1")\n) }',
                     'dependencies { api("demo:core:1")'):
            self.assertEqual(self.parse(text), [])
        self.assertEqual(self.parse('dependencies\n{ api("demo:core:1") }'), [('api','demo:core:1',2)])
