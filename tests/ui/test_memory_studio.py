# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from archsonde.ui.memory_studio import (MemoryReport, MAX_PAGE, analyze, session_url,
                                       analyze_graph, export_graph, save_catalog_graph)
from archsonde.core.i18n import Catalog


class MemoryStudioTests(unittest.TestCase):
    def test_large_report_and_stale_urls(self):
        r = MemoryReport()
        self.assertIsNone(r.get(''))
        data = b'x' * (15 * 1024 * 1024)
        first = r.replace(data)
        self.assertIs(r.get(first), data)
        self.assertIsNone(r.get(first + '?x=1'))
        self.assertIsNone(r.get('https://session/1/index.html'))
        second = r.replace(b'new')
        self.assertNotEqual(first, second)
        self.assertIsNone(r.get(first))
        self.assertEqual(r.get(second), b'new')
        with self.assertRaises(ValueError):
            r.replace(b'x' * (MAX_PAGE + 1))
        self.assertEqual(r.get(second), b'new')

    def test_export_only_on_request_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'report.html'
            r = MemoryReport()
            r.replace(b'<html>hello</html>')
            self.assertFalse(path.exists())
            r.export(path)
            self.assertEqual(path.read_bytes(), r.data)
            r.replace(b'new')
            with self.assertRaises(FileExistsError):
                r.export(path)
            self.assertEqual(path.read_bytes(), b'<html>hello</html>')

    def test_demo_and_project_in_memory(self):
        catalog = Catalog(Path(__file__).resolve().parents[2] / 'archsonde' / 'locales')
        tr = lambda key: catalog.text(key, 'ru')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'Main.kt').write_text('class Main', encoding='utf-8')
            before = list(root.iterdir())
            data, nodes, edges, complete = analyze(root, 'inventory', tr, 'ru')
            self.assertIn(b'ArchSonde', data)
            self.assertGreaterEqual(nodes, 2)
            self.assertEqual(before, list(root.iterdir()))
            demo, nodes, edges, complete = analyze('', 'demo', tr, 'ru')
            self.assertIn(b'ArchSonde', demo)
            self.assertGreater(nodes, 2)
            self.assertFalse(complete)

    def test_invalid_inputs(self):
        for revision in (0, -1, '1'):
            with self.assertRaises(ValueError):
                session_url(revision)
        with self.assertRaises(ValueError):
            analyze('.', 'unknown', str, 'en')
        with self.assertRaises(ValueError):
            analyze('.', 'kotlin', str, 'en')


    def test_unified_mixed_sources_routes_and_preserves_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            structure = {'nodes': [{'kind': 'file', 'path': 'A.java'},
                                   {'kind': 'file', 'path': 'B.kt'}]}
            java = {'analysis': 'java_source', 'compiler_clean': False}
            kotlin = {'analysis': 'kotlin_source', 'compiler_clean': True}
            merged = {'analysis': 'unified_source', 'complete': False}
            stages = []
            with patch('archsonde.ui.memory_studio.explore_graph', return_value=structure) as gradle, \
                 patch('archsonde.jvm.java.java_graph', return_value=java) as j, \
                 patch('archsonde.jvm.kotlin.kotlin_graph', return_value=kotlin) as k, \
                 patch('archsonde.core.unified.merge_snapshots', return_value=merged) as merge:
                result = analyze_graph(root, 'unified', '/opt/kotlin', '/opt/jdk/bin/java', stages.append)
                self.assertIs(result, merged)
                gradle.assert_called_once_with(root.resolve(), 'gradle')
                j.assert_called_once_with(root.resolve(), java_executable=Path('/opt/jdk/bin/java'))
                k.assert_called_once_with(root.resolve(), Path('/opt/kotlin'),
                                          java_executable=Path('/opt/jdk/bin/java'), k2_preview=True)
                merge.assert_called_once_with(structure, [java, kotlin])
                self.assertEqual(stages, ['structure', 'java', 'kotlin', 'merge'])
                self.assertFalse(result['complete'])

    def test_unified_skips_absent_languages_and_requires_k2(self):
        with tempfile.TemporaryDirectory() as tmp:
            structure = {'nodes': [{'kind': 'file', 'path': 'build.gradle.kts'}]}
            with patch('archsonde.ui.memory_studio.explore_graph', return_value=structure), \
                 patch('archsonde.jvm.java.java_graph') as j, \
                 patch('archsonde.jvm.kotlin.kotlin_graph') as k, \
                 patch('archsonde.core.unified.merge_snapshots') as merge:
                self.assertIs(analyze_graph(tmp, 'unified'), structure)
                structure['nodes'].append({'kind': 'file', 'path': 'A.kt'})
                with self.assertRaisesRegex(ValueError, 'Kotlin 2.2.20'):
                    analyze_graph(tmp, 'unified')
                j.assert_not_called()
                k.assert_not_called()
                merge.assert_not_called()

    def test_unified_java_only_does_not_require_kotlin(self):
        with tempfile.TemporaryDirectory() as tmp:
            structure = {'nodes': [{'kind': 'file', 'path': 'A.java'}]}
            with patch('archsonde.ui.memory_studio.explore_graph', return_value=structure), \
                 patch('archsonde.jvm.java.java_graph') as j, \
                 patch('archsonde.jvm.kotlin.kotlin_graph') as k, \
                 patch('archsonde.core.unified.merge_snapshots') as merge:
                self.assertIs(analyze_graph(tmp, 'unified'), merge.return_value)
                merge.assert_called_once_with(structure, [j.return_value])
                k.assert_not_called()

    def test_json_export_and_reload_exact_graph(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'graph.json'
            graph = analyze_graph('', 'demo')
            self.assertFalse(path.exists())
            export_graph(graph, path)
            self.assertEqual(analyze_graph(path, 'snapshot'), graph)
            with self.assertRaises(FileExistsError):
                export_graph({'different': True}, path)
            self.assertEqual(analyze_graph(path, 'snapshot'), graph)
            with self.assertRaises(ValueError):
                export_graph(None, Path(tmp) / 'empty.json')
            self.assertFalse((Path(tmp) / 'empty.json').exists())


    def test_catalog_explicit_save_and_exact_history(self):
        from archsonde.core.project_catalog import history, load
        from archsonde.core.workspace import workspace_graph
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'project'
            root.mkdir()
            db = Path(tmp) / 'catalog.sqlite3'
            (root / 'Main.kt').write_text('class Main', encoding='utf-8')
            first = analyze_graph(root, 'inventory')
            self.assertFalse(db.exists())
            a = save_catalog_graph(db, 'launcher', first)
            self.assertTrue(a['inserted'])
            self.assertFalse(save_catalog_graph(db, 'launcher', first)['inserted'])
            (root / 'Other.java').write_text('class Other {}', encoding='utf-8')
            second = analyze_graph(root, 'inventory')
            b = save_catalog_graph(db, 'launcher', second)
            self.assertNotEqual(a['snapshot'], b['snapshot'])
            self.assertEqual(len(history(db, 'launcher')['items']), 2)
            old, _ = load(db, 'launcher', a['snapshot'])
            self.assertEqual(old['projects'][0]['graph'], first)
            displayed = analyze_graph(db, 'catalog', 'launcher', a['snapshot'])
            self.assertEqual(displayed, workspace_graph(old))
            self.assertEqual(load(db, 'launcher')[1], b['snapshot'])
            with self.assertRaises(ValueError):
                save_catalog_graph(db, 'nested', displayed)
            with self.assertRaises(ValueError):
                save_catalog_graph(db, 'bad name', first)
            self.assertEqual(len(history(db)['items']), 1)

    def test_catalog_rejects_demo_before_creating_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'not-created.sqlite3'
            with self.assertRaises(ValueError):
                save_catalog_graph(db, 'demo', analyze_graph('', 'demo'))
            self.assertFalse(db.exists())


    def test_architecture_and_git_report_slots_are_independent(self):
        architecture = MemoryReport()
        git = MemoryReport('git')
        a = architecture.replace(b'architecture')
        g = git.replace(b'git history')
        self.assertNotEqual(a, g)
        self.assertIsNone(architecture.get(g))
        self.assertIsNone(git.get(a))
        second = git.replace(b'git diff')
        self.assertIsNone(git.get(g))
        self.assertEqual(git.get(second), b'git diff')
        self.assertEqual(architecture.get(a), b'architecture')
        with self.assertRaises(ValueError):
            MemoryReport('unexpected')


    def test_screen_slot_invalidation_never_reuses_url(self):
        r = MemoryReport('screens')
        first = r.replace(b'old screens')
        r.clear()
        self.assertEqual(r.url, '')
        self.assertIsNone(r.get(first))
        second = r.replace(b'new screens')
        self.assertNotEqual(first, second)
        self.assertIsNone(r.get(first))
        self.assertEqual(r.get(second), b'new screens')
