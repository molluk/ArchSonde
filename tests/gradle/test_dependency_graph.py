# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archsonde.gradle.dependency_graph import resolution_graph, validated_resolution, INIT


def fixture():
    def comp(name, version):
        return dict(kind='module', group='demo', name=name, version=version)
    def dep(a, b, name, version, constraint=False):
        return {'from':a,'to':b,'constraint':constraint,'request':dict(group='demo',name=name,version=version)}
    return dict(schema_version=1,module=':app',configuration='debugCompileClasspath',
                components=[dict(kind='root'),comp('a','2'),comp('b','1'),dict(kind='opaque')],
                dependencies=[dep(0,1,'a','1'),dep(1,2,'b','1'),dep(2,1,'a','2'),dep(0,2,'b','1',True),
                              dep(0,None,'missing','1'),dep(1,3,'project','1')])


class ResolutionGraphTests(unittest.TestCase):
    def test_graph_counts_cycle_and_constraints(self):
        data=fixture();g=resolution_graph(data,':app','debugCompileClasspath')
        self.assertEqual(g['resolved_component_count'],3)
        self.assertEqual(g['direct_dependency_count'],2)
        self.assertEqual(g['transitive_dependency_count'],3)
        self.assertEqual(g['dependency_constraint_count'],1)
        self.assertEqual(g['unresolved_dependency_count'],1)
        self.assertEqual([e['resolution'] for e in g['edges'][1:]],['different_version','same_version','same_version','same_version','unresolved','identity_unknown'])
        self.assertEqual(g['edges'][4]['kind'],'reported_constraint')
        self.assertEqual(g['edges'][2]['dependency_origin'],'non_root')
        self.assertEqual(g,resolution_graph(data,':app','debugCompileClasspath'))
        self.assertFalse(g['complete'])

    def test_substitution_and_partial_selector(self):
        data=fixture();data['dependencies'][0]['request']['name']='other'
        del data['dependencies'][1]['request']['version']
        g=resolution_graph(data,':app','debugCompileClasspath')
        self.assertEqual(g['edges'][1]['resolution'],'different_component')
        self.assertEqual(g['edges'][2]['resolution'],'identity_unknown')

    def test_bad_references_and_schema(self):
        for key,value in [('from',True),('to',99),('constraint',1),('request',dict(group='../private',name='x'))]:
            data=fixture();data['dependencies'][0][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): resolution_graph(data,':app','debugCompileClasspath')
        with self.assertRaises(ValueError): resolution_graph(fixture(),':other','debugCompileClasspath')
        data=fixture();data['components'][0]=dict(kind='opaque')
        with self.assertRaises(ValueError): resolution_graph(data,':app','debugCompileClasspath')

    def test_budget_and_empty(self):
        with patch('archsonde.gradle.dependency_graph.MAX_DEPENDENCIES',5),self.assertRaises(ValueError): resolution_graph(fixture(),':app','debugCompileClasspath')
        data=fixture();data['components']=[dict(kind='root')];data['dependencies']=[]
        self.assertEqual(resolution_graph(data,':app','debugCompileClasspath')['resolved_component_count'],0)

    def test_report_validation_and_no_artifact_resolution(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'result.json';p.write_text(json.dumps(fixture()))
            raw,count=validated_resolution(p,':app','debugCompileClasspath')
            self.assertEqual(count,6);self.assertEqual(json.loads(raw)['analysis'],'gradle_resolution')
            p.write_text('{"schema_version":1,"schema_version":1}')
            with self.assertRaises(ValueError): validated_resolution(p,':app','debugCompileClasspath')
        self.assertIn('cfg.incoming.resolutionResult',INIT)
        self.assertNotIn('cfg.files',INIT)
        self.assertNotIn('incoming.artifacts',INIT)

    @patch('archsonde.gradle.collect_classpath.subprocess.run')
    def test_export_mode(self, run):
        from archsonde.gradle.collect_classpath import collect_classpath
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'settings.gradle').touch();gradle=root/'gradle';gradle.touch(mode=0o700)
            out=root/'graph.json'
            with self.assertRaises(ValueError): collect_classpath(root,gradle,':app','debugCompileClasspath',out,resolution_only=True)
            run.assert_not_called()
            def fake(argv, **kwargs):
                self.assertEqual(argv[-1],':app:archsondeExportResolution')
                self.assertIn('--offline',argv)
                self.assertFalse(kwargs['shell'])
                self.assertEqual(Path(argv[argv.index('--init-script')+1]).read_text(),INIT)
                Path(kwargs['env']['ARCHSONDE_EXPORT_FILE']).write_text(json.dumps(fixture()))
            run.side_effect=fake
            result=collect_classpath(root,gradle,':app','debugCompileClasspath',out,trust_build=True,resolution_only=True)
            self.assertEqual(result['dependency_count'],6)
            self.assertEqual(json.loads(out.read_text())['analysis'],'gradle_resolution')
            with self.assertRaises(ValueError): collect_classpath(root,gradle,':app','debugCompileClasspath',out,trust_build=True,resolution_only=True)
            self.assertEqual(run.call_count,1)
