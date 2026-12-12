# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch
from archsonde.gradle.resolution import component_fields, reconcile_classpath


def graphs(config='debugCompileClasspath'):
    owner, module, variant = 'gradle::app', 'module:app', 'debug'
    nodes = [dict(id='project', kind='project'), dict(id=owner, kind='gradle_project_path'),
             dict(id=module, kind='module_candidate'), dict(id=variant, kind='android_variant', module_id=module, name='debug')]
    edges = [dict(source=owner, target=module, kind='maps_to_candidate'), dict(source=module, target=variant, kind='candidate_android_variant')]
    for name, bucket in [('base','implementation'), ('changed','api'), ('runtime','runtimeOnly'), ('missing','compileOnly'), ('ambiguous','implementation')]:
        nodes.append(dict(id=name, kind='gradle_artifact', artifact_group='demo', artifact_name=name, requested_version='1'))
        edges.append(dict(source=variant, target=name, kind='candidate_variant_dependency', dependency_bucket=bucket, path='app/build.gradle', line=3, configuration=bucket))
    nodes.append(dict(id='unrelated',kind='gradle_artifact',artifact_group='demo',artifact_name='other',requested_version='1'))
    cp = dict(id='cp',kind='gradle_classpath',module_id=owner,configuration=config)
    entries = [dict(id=str(i),kind='classpath_entry',resolved_group='demo',resolved_name=name,resolved_version=version) for i,(name,version) in enumerate([('base','1'),('changed','2'),('runtime','1'),('ambiguous','1'),('ambiguous','2'),('other','1')])]
    entries.append(dict(id='unknown',kind='classpath_entry',name='missing-1.jar'))
    snapshot = dict(schema_version=1,analysis='classpath_manifest',nodes=[dict(id='project',kind='project'),dict(id=owner,kind='gradle_project_path'),cp,*entries],edges=[dict(source='cp',target=n['id'],kind='reported_classpath_entry') for n in entries])
    return dict(schema_version=1,analysis='gradle_literals',nodes=nodes,edges=edges),snapshot


class ResolutionTests(unittest.TestCase):
    def test_schema(self):
        base = dict(path='demo.jar',kind='jar')
        entry = dict(base,component=dict(kind='module',group='demo',name='lib',version='1.2+3'))
        self.assertEqual(component_fields(base,1),{})
        self.assertEqual(component_fields(entry,2),dict(resolved_group='demo',resolved_name='lib',resolved_version='1.2+3'))
        with self.assertRaises(ValueError): component_fields(entry,1)
        with self.assertRaises(ValueError): component_fields(dict(entry,component=dict(entry['component'],group='../secret')),2)

    def test_match_and_scope(self):
        structure,snapshot=graphs()
        result=reconcile_classpath(structure,snapshot)
        edges=[e for e in result['edges'] if e['kind']=='candidate_resolved_artifact']
        self.assertEqual({(e['source'],e['resolution']) for e in edges},{('base','same_version'),('changed','different_version'),('ambiguous','multiple_reported_versions')})
        self.assertEqual(result['classpath_match_count'],3)
        self.assertEqual(result['classpath_unmatched_request_count'],1)
        self.assertEqual(result['classpath_unmatched_entry_count'],3)
        self.assertTrue(all(e['evidence']=='inferred' and e['line']==3 for e in edges))
        self.assertFalse(result['snapshot_verified'])
        self.assertEqual(result,reconcile_classpath(structure,snapshot))
        self.assertEqual(len(structure['edges']),7)

    def test_runtime_and_unknown_variant(self):
        result=reconcile_classpath(*graphs('debugRuntimeClasspath'))
        self.assertTrue(any(e['source']=='runtime' and e['kind']=='candidate_resolved_artifact' for e in result['edges']))
        result=reconcile_classpath(*graphs('releaseCompileClasspath'))
        self.assertEqual(result['classpath_match_count'],0)
        self.assertEqual(result['diagnostics'][0]['kind'],'classpath_variant_scope_unverified')

    def test_wrong_module_and_budget(self):
        structure,snapshot=graphs()
        next(n for n in snapshot['nodes'] if n['id']=='cp')['module_id']='gradle::other'
        with self.assertRaises(ValueError): reconcile_classpath(structure,snapshot)
        with patch('archsonde.gradle.resolution.MAX_EDGES', 12), self.assertRaises(ValueError): reconcile_classpath(*graphs())

    def test_ambiguous_mapping(self):
        structure,snapshot=graphs()
        structure['nodes'].append(dict(id='module:other',kind='module_candidate'))
        structure['edges'].append(dict(source='gradle::app',target='module:other',kind='maps_to_candidate'))
        self.assertEqual(reconcile_classpath(structure,snapshot)['classpath_match_count'],0)
