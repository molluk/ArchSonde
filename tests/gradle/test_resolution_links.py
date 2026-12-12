# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archsonde.gradle.classpath import classpath_graph
from archsonde.gradle.dependency_graph import resolution_graph
from archsonde.gradle.resolution_links import link_resolution


def fixture(root):
    def comp(name, version):
        return dict(kind='module', group='demo', name=name, version=version)
    entries = []
    for file, coordinate in [('a.jar', comp('a', '2')), ('a-extra.jar', comp('a', '2')),
                             ('wrong.jar', comp('a', '1')), ('b.jar', comp('b', '1')), ('opaque.jar', None)]:
        (root/file).write_bytes(b'fixture')
        entry = dict(path=file, kind='jar')
        if coordinate:
            entry['component'] = coordinate
        entries.append(entry)
    manifest = root/'cp.json'
    manifest.write_text(json.dumps(dict(schema_version=2, module=':app', configuration='debugCompileClasspath', entries=entries)))
    report = dict(schema_version=1, module=':app', configuration='debugCompileClasspath',
                  components=[dict(kind='root'), comp('a','2'), comp('b','1'), comp('b','1'), comp('bom','1')],
                  dependencies=[{'from':0,'to':1,'constraint':False}, {'from':1,'to':2,'constraint':False},
                                {'from':2,'to':1,'constraint':False}, {'from':0,'to':4,'constraint':True},
                                {'from':1,'to':None,'constraint':False}])
    return classpath_graph(manifest, root), resolution_graph(report, ':app', 'debugCompileClasspath')


class ResolutionLinksTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cp, self.rr = fixture(Path(temp.name))

    def test_exact_join_and_ambiguity(self):
        result = link_resolution(self.cp,self.rr)
        links = [e for e in result['edges'] if e['kind']=='candidate_component_artifact']
        names = {n['id']: n['name'] for n in result['nodes']}
        self.assertEqual([(names[e['source']],names[e['target']]) for e in links], [('demo:a:2','a.jar'),('demo:a:2','a-extra.jar')])
        self.assertEqual((result['resolution_artifact_matches'],result['resolution_artifact_ambiguous'],result['resolution_artifact_unmatched']), (2,1,2))
        self.assertTrue(all(e['evidence']=='inferred' for e in links))
        self.assertFalse(result['snapshot_verified'])
        self.assertEqual(len(result['resolution_graph_sha256']),64)
        self.assertEqual(result,link_resolution(self.cp,self.rr))

    def test_preserves_cycles_constraints_unresolved(self):
        result = link_resolution(self.cp,self.rr)
        ids = {n['id'] for n in result['nodes']}
        self.assertTrue(all(e['source'] in ids and e['target'] in ids for e in result['edges']))
        self.assertEqual(len(ids),len(result['nodes']))
        self.assertEqual(sum(e['kind']=='reported_dependency' for e in result['edges']),4)
        self.assertEqual(result['dependency_constraint_count'],1)
        self.assertEqual(result['unresolved_dependency_count'],1)
        self.assertEqual(result['resolved_component_count'],4)
        self.assertEqual(self.cp['analysis'],'classpath_manifest')

    def test_scope_mismatch(self):
        node = next(n for n in self.rr['nodes'] if n['kind']=='gradle_resolution')
        for field,value in [('configuration','releaseCompileClasspath'),('module_id','gradle::other')]:
            old=node[field];node[field]=value
            with self.assertRaises(ValueError): link_resolution(self.cp,self.rr)
            node[field]=old

    def test_orphan_and_collision(self):
        self.cp['edges'].pop()
        with self.assertRaises(ValueError): link_resolution(self.cp,self.rr)
        self.cp,self.rr=fixture(Path(self._temp_root()))
        self.cp['nodes'].append(dict(id='resolution:gradle_resolved_component:1',kind='opaque'))
        with self.assertRaises(ValueError): link_resolution(self.cp,self.rr)

    def _temp_root(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);return temp.name

    def test_reconciled_input(self):
        self.cp['analysis']='classpath_reconciliation'
        self.cp['classpath_match_count']=9
        self.assertEqual(link_resolution(self.cp,self.rr)['classpath_match_count'],9)

    def test_budget(self):
        with patch('archsonde.gradle.resolution_links.MAX_EDGES',len(self.cp['edges'])), self.assertRaises(ValueError):
            link_resolution(self.cp,self.rr)
