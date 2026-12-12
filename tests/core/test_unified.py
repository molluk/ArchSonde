# SPDX-License-Identifier: GPL-3.0-only
"""Проверки объединения снимков и сохранения доказательств."""
import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import subprocess
from unittest.mock import patch

from archsonde.core.unified import merge_snapshots, merge_files, fingerprint
from archsonde.jvm.kotlin import compiler_jars, kotlin_graph
from archsonde.jvm.java import java_graph
from archsonde.core.workspace_links import link_calls


def k1_ready():
    try:
        compiler_jars()
        return bool(shutil.which('java'))
    except (OSError, ValueError):
        return False


def structure(name='demo'):
    nodes=[dict(id='project',kind='project',name=name),dict(id='module:app',kind='module_candidate',path='app'),dict(id='file:app/A.java',kind='file',path='app/A.java'),dict(id='file:app/B.kt',kind='file',path='app/B.kt'),dict(id='gradle::app',kind='gradle_project_path')]
    edges=[dict(source='project',target='module:app',kind='contains',evidence='inferred'),dict(source='module:app',target='file:app/A.java',kind='contains',evidence='inferred'),dict(source='module:app',target='file:app/B.kt',kind='contains',evidence='inferred'),dict(source='gradle::app',target='module:app',kind='maps_to_candidate',evidence='inferred')]
    return dict(schema_version=1,analysis='gradle_literals',nodes=nodes,edges=edges,limitations=['literal only'])


def source(analysis='java_source',path='app/A.java',name='demo'):
    return dict(schema_version=1,analysis=analysis,nodes=[dict(id='project',kind='project',name=name),dict(id='f',kind='file',path=path),dict(id='c',kind='class',name='Player'),dict(id='m',kind='method',name='play'),dict(id='r',kind='method_reference',name='other')],edges=[dict(source='project',target='f',kind='contains'),dict(source='f',target='c',kind='contains'),dict(source='c',target='m',kind='contains'),dict(source='m',target='r',kind='candidate_call',evidence='inferred')],diagnostics=[dict(kind='partial')])


class UnifiedTests(unittest.TestCase):
    def test_shared_paths_and_namespaces(self):
        g=structure();a=source();b=source('kotlin_source','app/B.kt');old=copy.deepcopy([g,a,b]);r=merge_snapshots(g,[a,b]);n={n['id']:n for n in r['nodes']}
        self.assertEqual(len(n),11)
        self.assertEqual(r['merge']['path_matches'],2)
        self.assertEqual(r['merge']['suppressed_root_edges'],2)
        self.assertIn('semantic:java_source:m',n);self.assertIn('semantic:kotlin_source:m',n)
        self.assertEqual([e['source'] for e in r['edges'] if e['kind']=='contains' and e['target']=='file:app/A.java'],['module:app'])
        self.assertEqual([e['evidence'] for e in r['edges'] if e['kind']=='candidate_call'],['inferred','inferred'])
        self.assertEqual(r['components'][0]['sha256'],fingerprint(g))
        self.assertEqual(r['components'][0]['limitations'],['literal only'])
        self.assertEqual([g,a,b],old)
        self.assertFalse(r['snapshot_verified'])

    def test_missing_file_and_hash(self):
        g=structure();a=source(path='app/Other.java');r=merge_snapshots(g,[a]);self.assertEqual(r['merge']['source_only_files'],1)
        self.assertTrue(any(e['source']=='project' and e['target']=='semantic:java_source:f' for e in r['edges']))
        self.assertEqual(r['diagnostics'][0]['kind'],'source_file_missing_from_structure')
        a=source();a['nodes'][1]['sha256']='a'*64;g['nodes'][2]['sha256']='a'*64
        self.assertEqual(merge_snapshots(g,[a])['merge']['hash_matches'],1)
        g['nodes'][2]['sha256']='b'*64
        with self.assertRaises(ValueError): merge_snapshots(g,[a])

    def test_invalid_inputs(self):
        for sources in ([],[source(),source()],[source(name='other')],[source(path='../A.java')],[source(path='app/B.kt')],[source(path='C:/A.java')]):
            with self.subTest(sources=sources),self.assertRaises(ValueError): merge_snapshots(structure(),sources)
        a=source();a['edges'][0]['target']='missing'
        with self.assertRaises(ValueError): merge_snapshots(structure(),[a])
        a=source();a['nodes'].append(dict(id='other',kind='file',path='app/A.java'))
        with self.assertRaises(ValueError): merge_snapshots(structure(),[a])

    def test_file_io_and_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);s=root/'gradle.json';a=root/'java graph.json';s.write_text(json.dumps(structure()));a.write_text(json.dumps(source()))
            self.assertEqual(merge_files(s,[a])['analysis'],'unified_source')
            with patch('archsonde.core.unified.MAX_BYTES',s.stat().st_size):
                with self.assertRaises(ValueError): merge_files(s,[a])
            with patch('archsonde.core.unified.MAX_NODES',5):
                with self.assertRaises(ValueError): merge_snapshots(structure(),[source()])

    def test_existing_workspace_linker(self):
        from tests.core.test_workspace_links import fixture
        g=fixture();ref=next(n for n in g['nodes'] if n['id']=='app:ref');ref.update(source_analysis='java_source',source_node_id=ref['original_id'],original_id='semantic:java_source:'+ref['original_id'])
        self.assertEqual(link_calls(g)['cross_project_links']['matched'],1)


    @staticmethod
    def _structure_for(root, paths):
        nodes=[dict(id='project',kind='project',name=root.name)]
        nodes.extend(dict(id='file:'+path,kind='file',path=path) for path in paths)
        edges=[dict(source='project',target=n['id'],kind='contains',evidence='declared') for n in nodes[1:]]
        return dict(schema_version=1,analysis='inventory',nodes=nodes,edges=edges)

    @unittest.skipUnless(k1_ready(), 'Kotlin 1.9.0 and JDK required')
    def test_kotlin_calls_java_source_by_jvm_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);java_file=root/'app/demo/JavaApi.java';kotlin_file=root/'app/KotlinCaller.kt'
            java_file.parent.mkdir(parents=True)
            java_file.write_text('package demo; public class JavaApi { public void greet(String value) {} }',encoding='utf-8')
            kotlin_file.write_text('package demo\nclass KotlinCaller { fun run(api: JavaApi) { api.greet("x") } }\n',encoding='utf-8')
            java=java_graph(root);kotlin=kotlin_graph(root)
            self.assertTrue(java['compiler_clean'],java['diagnostics'])
            self.assertTrue(kotlin['compiler_clean'],kotlin['diagnostics'])
            self.assertEqual(kotlin['java_source_roots'],1)
            graph=merge_snapshots(self._structure_for(root,['app/demo/JavaApi.java','app/KotlinCaller.kt']),[java,kotlin])
            self.assertEqual(graph['cross_language_links']['matched'],1)
            edge=next(e for e in graph['edges'] if e.get('analyzer')=='mixed_source_identity')
            nodes={n['id']:n for n in graph['nodes']}
            self.assertEqual((nodes[edge['source']]['name'],nodes[edge['target']]['name']),('run','greet'))
            self.assertEqual(edge['resolution'],'cross_language_identity')
            self.assertEqual(edge['evidence'],'inferred')

    @unittest.skipUnless(k1_ready() and shutil.which('kotlinc'), 'Kotlin 1.9.0 and JDK required')
    def test_java_calls_kotlin_compiled_source_by_exact_overload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/'app/demo';src.mkdir(parents=True);classes=root/'classes';classes.mkdir()
            kotlin_file=src/'KotlinApi.kt';java_file=src/'JavaCaller.java'
            kotlin_file.write_text('package demo\nclass KotlinApi { fun play(value: Int) {} ; fun play(value: Long) {} }\n',encoding='utf-8')
            java_file.write_text('package demo; public class JavaCaller { void run() { new KotlinApi().play(1); } }',encoding='utf-8')
            subprocess.run([shutil.which('kotlinc'),str(kotlin_file),'-d',str(classes)],check=True,capture_output=True,timeout=60)
            java=java_graph(root,class_dirs=[classes]);kotlin=kotlin_graph(root,class_dirs=[classes])
            self.assertTrue(java['compiler_clean'],java['diagnostics'])
            self.assertTrue(kotlin['compiler_clean'],kotlin['diagnostics'])
            graph=merge_snapshots(self._structure_for(root,['app/demo/KotlinApi.kt','app/demo/JavaCaller.java']),[java,kotlin])
            self.assertEqual(graph['cross_language_links']['matched'],1)
            edge=next(e for e in graph['edges'] if e.get('analyzer')=='mixed_source_identity')
            nodes={n['id']:n for n in graph['nodes']}
            self.assertEqual((nodes[edge['source']]['name'],nodes[edge['target']]['name']),('run','play'))
            self.assertEqual(nodes[edge['target']]['jvm_signature'],'(I)V')


    @unittest.skipUnless(k1_ready(), 'Kotlin 1.9.0 and JDK required')
    def test_kotlin_unsupported_jvm_shapes_are_not_linkable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'Api.kt').write_text('''@JvmInline value class UserId(val raw: Int)
class Api {
    fun normal(value: Int) {}
    suspend fun suspended() {}
    fun withValue(value: UserId) {}
    internal fun internalOnly() {}
}
''',encoding='utf-8')
            graph=kotlin_graph(root)
            self.assertTrue(graph['compiler_clean'],graph['diagnostics'])
            methods={n['name']:n for n in graph['nodes'] if n['kind']=='method'}
            self.assertEqual(methods['normal']['jvm_identity_evidence'],'k1_conservative')
            for name in ('suspended','withValue','internalOnly'):
                self.assertNotIn('jvm_identity_evidence',methods[name])

    def test_real_language_graphs(self):
        try: compiler_jars()
        except (OSError,ValueError): self.skipTest('Kotlin 1.9.0 required')
        if not shutil.which('java'): self.skipTest('JDK required')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'app').mkdir();(root/'app/A.java').write_text('class A { void run() { play(); } void play() {} }');(root/'app/B.kt').write_text('class B { fun run() { play() }; fun play() {} }')
            a=java_graph(root);b=kotlin_graph(root);self.assertTrue(a['compiler_clean'],a['diagnostics']);self.assertTrue(b['compiler_clean'],b['diagnostics'])
            g=merge_snapshots(structure(root.name),[a,b]);n={n['id']:n for n in g['nodes']}
            calls=[e for e in g['edges'] if e['kind']=='calls']
            self.assertEqual(len(calls),2)
            self.assertEqual({e['source_analysis'] for e in calls},{'java_source','kotlin_source'})
            self.assertTrue(all(n[e['source']]['name']=='run' and n[e['target']]['name']=='play' for e in calls))
            self.assertEqual(g['merge']['path_matches'],2)
