# SPDX-License-Identifier: GPL-3.0-only
import re
import unittest
from collections import namedtuple
from unittest.mock import patch
from archsonde.gradle.variants import parse_variants, candidates, attach_variants

Token = namedtuple('Token', 'kind value line')


def fixture(text):
    """Синтетические токены для изолированной проверки DSL."""
    result = []
    line = 1
    for m in re.finditer(r'"[^"\n]*"|\'[^\'\n]*\'|\n|[A-Za-z_]\w*|[^\s]', text):
        v = m.group()
        kind = 'newline' if v == '\n' else 'string' if v[0] in '\"\'' else 'identifier' if v[0].isalpha() or v[0]=='_' else 'symbol'
        result.append(Token(kind, v[1:-1] if kind=='string' else v, line))
        line += v=='\n'
    return result


class VariantTests(unittest.TestCase):
    def test_kotlin_two_dimensions(self):
        model = parse_variants(fixture('''android {
 buildTypes { getByName("debug") {}; getByName("release") {} }
 flavorDimensions += listOf("api", "mode")
 productFlavors {
  create("minApi24") { dimension = "api" }
  create("free") { dimension = "mode" }
  create("paid") { dimension = "mode" }
 }
}'''))
        self.assertEqual(model['issues'], [])
        items, issue = candidates(model)
        self.assertIsNone(issue)
        self.assertEqual([v[0] for v in items], ['minApi24FreeDebug','minApi24FreeRelease','minApi24PaidDebug','minApi24PaidRelease'])
        self.assertEqual(items[0][3], ('main','minApi24','free','minApi24Free','debug','minApi24FreeDebug'))
        self.assertEqual(model['types']['debug']['line'], 2)

    def test_groovy_single_dimension(self):
        model = parse_variants(fixture('android { buildTypes { release {} }; flavorDimensions "mode"; productFlavors { demo {}; full { dimension "mode" } } }'))
        self.assertEqual([v[0] for v in candidates(model)[0]], ['demoRelease','fullRelease'])
        self.assertNotIn('debug', model['types'])

    def test_filters_and_unsupported(self):
        for text in ('android { buildTypes { debug {} }; variantFilter {} }',
                     'android { buildTypes { debug {}; all {} } }',
                     'android { buildTypes { debug {}; debug {} } }',
                     'android { buildTypes { debug {} }; flavorDimensions += names }'):
            model = parse_variants(fixture(text))
            self.assertIn('debug', model['types'])
            self.assertEqual(candidates(model)[0], [])
            self.assertTrue(model['issues'])

    def test_unknown_dimensions_and_budget(self):
        model = parse_variants(fixture('android { buildTypes { debug {} }; productFlavors { demo {} } }'))
        self.assertEqual(candidates(model), ([], 'unknown_flavor_dimension'))
        model = parse_variants(fixture('android { buildTypes { debug {}; release {} } }'))
        with patch('archsonde.gradle.variants.MAX_VARIANTS', 1):
            self.assertEqual(candidates(model), ([], 'variant_budget'))

    def test_not_android_or_malformed(self):
        for text in ('subprojects { android { buildTypes { debug {} } } }',
                     'android { buildTypes { debug {} }', 'android { buildTypes { create(name) {} } }'):
            self.assertFalse(parse_variants(fixture(text))['types'])

    def test_graph_links_same_module_only(self):
        graph = dict(nodes=[dict(id='module:app',kind='module_candidate'),dict(id='file:app/build.gradle',kind='file'),
                            dict(id='s1',kind='gradle_source_set',module_id='module:app',source_set='main'),
                            dict(id='s2',kind='gradle_source_set',module_id='module:app',source_set='debug'),
                            dict(id='s3',kind='gradle_source_set',module_id='module:app',source_set='test'),
                            dict(id='s4',kind='gradle_source_set',module_id='module:other',source_set='main')],edges=[],diagnostics=[])
        model = parse_variants(fixture('android { buildTypes { debug {} } }'))
        attach_variants(graph,[('module:app','app/build.gradle',model)])
        variant = next(n for n in graph['nodes'] if n['kind']=='android_variant')
        self.assertEqual(variant['evidence'],'inferred')
        self.assertEqual(graph['android_variant_candidate_count'],1)
        self.assertEqual({e['target'] for e in graph['edges'] if e['kind']=='candidate_variant_source_set'}, {'s1','s2'})
        self.assertTrue(any(e['kind']=='declares_android_build_type' and e['line']==1 for e in graph['edges']))
