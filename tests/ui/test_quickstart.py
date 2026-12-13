# SPDX-License-Identifier: GPL-3.0-only
import tempfile
from pathlib import Path
import unittest
from archsonde.ui.quickstart import demo_graph, explore_graph


class QuickstartTests(unittest.TestCase):
    def test_demo_is_deterministic_and_explicitly_illustrative(self):
        graph = demo_graph()
        self.assertEqual(graph, demo_graph())
        self.assertEqual(graph['analysis'], 'illustrative_demo')
        self.assertFalse(graph['complete'])
        ids = {n['id'] for n in graph['nodes']}
        self.assertEqual(len(ids), len(graph['nodes']))
        self.assertTrue(all(n['evidence']=='illustrative' for n in graph['nodes']))
        self.assertTrue(all(e['source'] in ids and e['target'] in ids and e['evidence']=='illustrative' for e in graph['edges']))
        self.assertIn('PlayerController.play', ids)
        self.assertTrue(any(e['source']=='PlayerController.play' and e['target']=='MediaPlayer.prepare' for e in graph['edges']))

    def test_real_inventory_is_not_demo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'build.gradle').write_text('not executed')
            (root/'Player.kt').write_text('class Player')
            graph = explore_graph(root)
            self.assertEqual(graph['analysis'], 'inventory')
            self.assertIn('file:Player.kt', {n['id'] for n in graph['nodes']})
            self.assertNotIn('PlayerController.play', {n['id'] for n in graph['nodes']})
            with self.assertRaises(ValueError): explore_graph(root, 'execute')

    def test_missing_project_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(OSError): explore_graph(Path(tmp)/'missing')
