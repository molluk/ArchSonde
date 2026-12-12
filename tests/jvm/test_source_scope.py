# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from archsonde.jvm.source_scope import select_variant, source_walk, check_classpath_scope, prepare_source_scope


def graph():
    nodes, edges = [], []
    def node(id, kind, **extra):
        nodes.append(dict(id=id, kind=kind, **extra))
    def edge(source, target, kind):
        edges.append(dict(source=source, target=target, kind=kind))
    node('gradle::app','gradle_project_path')
    node('module:app','module_candidate',path='app')
    node('module:other','module_candidate',path='app/other')
    edge('gradle::app','module:app','maps_to_candidate')
    node('v','android_variant',name='freeDebug',module_id='module:app')
    edge('module:app','v','candidate_android_variant')
    for id, path in [('main','app/src/main/java'),('free','app/src/free/kotlin'),('debug','app/legacy'),('old','app/src/debug/java')]:
        node(id,'gradle_source_set',path=path,module_id='module:app',source_root_kind='java' if id!='free' else 'kotlin',source_root_status='superseded_candidate' if id=='old' else None)
        if id!='old': edge('v',id,'candidate_variant_source_set')
    for path, owner in [('app/src/main/java/A.java','module:app'),('app/src/main/java/B.kt','module:app'),('app/src/free/kotlin/C.kt','module:app'),('app/legacy/D.java','module:app'),('app/src/debug/java/Old.java','module:app'),('app/src/release/java/R.java','module:app'),('app/src/test/java/T.java','module:app'),('app/src/main/java/other/Nested.java','module:other'),('app/src/main/java/bad.kts','module:app')]:
        node(path,'file',path=path)
        edge(owner,path,'contains')
    return dict(schema_version=1,analysis='gradle_literals',nodes=nodes,edges=edges,diagnostics=[])


class SourceScopeTests(unittest.TestCase):
    def test_selection(self):
        files,meta=select_variant(graph(),':app','freeDebug')
        self.assertEqual(files,('app/legacy/D.java','app/src/free/kotlin/C.kt','app/src/main/java/A.java','app/src/main/java/B.kt'))
        self.assertEqual(meta['source_root_count'],3)
        self.assertEqual(meta['selected_file_count'],4)
        self.assertFalse(meta['source_scope_verified'])

    def test_no_fallback(self):
        for module,variant in [(':app','paidRelease'),(':other','freeDebug'),('app','freeDebug')]:
            with self.assertRaises(ValueError): select_variant(graph(),module,variant)
        with self.assertRaises(ValueError): prepare_source_scope(Path('.'), ':app')
        self.assertEqual(prepare_source_scope(Path('.')),(None,None))

    def test_partial_and_cross_module(self):
        g=graph();g['diagnostics'].append(dict(kind='source_root_replacement_partial',path='app/build.gradle'))
        with self.assertRaises(ValueError): select_variant(g,':app','freeDebug')
        g=graph();next(n for n in g['nodes'] if n['id']=='main')['path']='other/src/main/java'
        with self.assertRaises(ValueError): select_variant(g,':app','freeDebug')
        g=graph();g['edges'].append(dict(source='gradle::app',target='module:other',kind='maps_to_candidate'))
        with self.assertRaises(ValueError): select_variant(g,':app','freeDebug')

    def test_empty_and_budget(self):
        g=graph();g['edges']=[e for e in g['edges'] if e['kind']!='candidate_variant_source_set']
        self.assertEqual(select_variant(g,':app','freeDebug')[0],())
        with patch('archsonde.jvm.source_scope.MAX_SELECTED',3), self.assertRaises(ValueError): select_variant(graph(),':app','freeDebug')

    def test_walk_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'src').mkdir();(root/'src/A.java').touch();(root/'src/B.java').touch()
            self.assertEqual(list(source_walk(root,('src/A.java',))),[(str(root/'src'),[],['A.java'])])
            self.assertEqual(list(source_walk(root,())),[])
            with self.assertRaises(ValueError): list(source_walk(root,('src/No.java',)))
            (root/'alias').symlink_to(root/'src',target_is_directory=True)
            with self.assertRaises(ValueError): list(source_walk(root,('alias/A.java',)))
            with self.assertRaises(ValueError): list(source_walk(root,('../A.java',)))

    def test_classpath_scope(self):
        _,scope=select_variant(graph(),':app','freeDebug')
        check_classpath_scope(scope,dict(module=':app',configuration='freeDebugCompileClasspath'))
        check_classpath_scope(scope,None)
        for module,config in [(':other','freeDebugCompileClasspath'),(':app','freeReleaseCompileClasspath')]:
            with self.assertRaises(ValueError): check_classpath_scope(scope,dict(module=module,configuration=config))
