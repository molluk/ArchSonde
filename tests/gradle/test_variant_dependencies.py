# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch
from archsonde.gradle.variant_dependencies import attach_variant_dependencies, configuration_scopes


def fixture():
    script = 'app/build.gradle.kts'
    nodes = [dict(id=v, kind='android_variant') for v in ('debug', 'release')]
    nodes += [dict(id='file:' + script, kind='file'), dict(id='file:other/build.gradle', kind='file')]
    nodes += [dict(id=x, kind='gradle_artifact') for x in ('base','debug-lib','release-lib','free-lib','full-lib','test-lib','other-lib')]
    nodes += [dict(id='core', kind='gradle_project_path'), dict(id='bundle', kind='gradle_bundle')]
    edges = []
    def request(target, config, kind='declares_artifact', path=script, **extra):
        edges.append(dict(source='file:' + path, target=target, kind=kind, path=path,
                          line=len(edges)+1, configuration=config, **extra))
    request('base','implementation')
    request('debug-lib','debugImplementation')
    request('release-lib','releaseRuntimeOnly')
    request('free-lib','freeApi','candidate_catalog_artifact',catalog_alias='libs.free',catalog_path='gradle/libs.versions.toml')
    request('full-lib','freeDebugCompileOnly','candidate_catalog_artifact',catalog_bundle='libs.bundles.ui')
    request('test-lib','testImplementation')
    request('test-lib','androidTestDebugImplementation')
    request('other-lib','implementation',path='other/build.gradle')
    request('core','debugImplementation','declares_dependency')
    request('bundle','freeImplementation','candidate_catalog_bundle')
    edges.append(dict(source='module:app',target='base',kind='candidate_uses_artifact',path=script,line=1,configuration='implementation'))
    variants = [('debug',script,('main','free','debug','freeDebug')), ('release',script,('main','paid','release','paidRelease'))]
    return dict(nodes=nodes,edges=edges,diagnostics=[]), variants


class VariantDependencyTests(unittest.TestCase):
    def test_scopes(self):
        configs = configuration_scopes(('main','free','debug','freeDebug','test','androidTestDebug','testFixtures'))
        self.assertEqual(configs['implementation'], ('main','implementation'))
        self.assertEqual(configs['freeDebugCompileOnly'], ('freeDebug','compileOnly'))
        self.assertNotIn('mainImplementation', configs)
        self.assertNotIn('testImplementation', configs)
        self.assertNotIn('androidTestDebugApi', configs)
        self.assertNotIn('debugKapt', configs)

    def test_variant_isolation_and_provenance(self):
        graph, variants = fixture()
        attach_variant_dependencies(graph, variants)
        edges = [e for e in graph['edges'] if e['kind']=='candidate_variant_dependency']
        self.assertEqual({e['target'] for e in edges if e['source']=='debug'}, {'base','debug-lib','free-lib','full-lib','core','bundle'})
        self.assertEqual({e['target'] for e in edges if e['source']=='release'}, {'base','release-lib'})
        self.assertEqual(graph['android_variant_dependency_count'],8)
        edge = next(e for e in edges if e['target']=='full-lib')
        self.assertEqual((edge['evidence'],edge['variant_scope'],edge['dependency_bucket'],edge['catalog_bundle'],edge['line']),
                         ('inferred','freeDebug','compileOnly','libs.bundles.ui',5))

    def test_idempotent(self):
        graph, variants = fixture()
        attach_variant_dependencies(graph, variants)
        before = len(graph['edges'])
        attach_variant_dependencies(graph, variants)
        self.assertEqual(len(graph['edges']),before)
        self.assertEqual(graph['android_variant_dependency_count'],8)

    def test_budget_no_partial_variant(self):
        graph, variants = fixture()
        with patch('archsonde.gradle.variant_dependencies.MAX_VARIANT_DEPENDENCIES', 2):
            attach_variant_dependencies(graph, variants)
        self.assertEqual(graph['android_variant_dependency_count'],2)
        self.assertTrue(all(e['source']=='release' for e in graph['edges'] if e['kind']=='candidate_variant_dependency'))
        self.assertEqual(graph['diagnostics'][0]['kind'],'android_variant_dependency_budget_exceeded')

    def test_no_variants(self):
        graph, _ = fixture()
        attach_variant_dependencies(graph, [])
        self.assertEqual(graph['android_variant_dependency_count'],0)
