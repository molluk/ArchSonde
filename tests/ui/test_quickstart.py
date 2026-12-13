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

    def test_cli_html_demo_and_explore(self):
        import json
        import re
        from archsonde.cli.dispatch import main
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'settings.gradle').write_text("include ':app'", encoding='utf-8')
            (root/'app').mkdir()
            (root/'app/build.gradle').write_text('', encoding='utf-8')
            for args, analysis, expected in (
                (['graph','demo'], 'demo', 'PlayerController.play'),
                (['graph','explore',str(root),'--analyzer','inventory'], 'inventory', 'file:app/build.gradle'),
                (['graph','explore',str(root),'--analyzer','gradle'], 'gradle', 'gradle::app'),
            ):
                with self.subTest(analysis=analysis):
                    output = root/(analysis+'.html')
                    self.assertEqual(main(['--lang','ru',*args,'--output',str(output)]),0)
                    html = output.read_text(encoding='utf-8')
                    self.assertIn('ArchSonde', html)
                    raw = re.search(r'<script type="application/json" id="data">(.*?)</script>',html).group(1)
                    data = json.loads(raw)
                    self.assertIn(expected, {n['id'] for n in data['nodes']})
                    self.assertNotEqual(main(['--lang','ru',*args,'--output',str(output)]),0)

    def test_demo_browser(self):
        import shutil
        from archsonde.ui.studio import render_studio
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright unavailable')
        browser_path = shutil.which('chromium') or shutil.which('google-chrome')
        if not browser_path:
            self.skipTest('Local Chromium unavailable')
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=browser_path, args=['--no-sandbox'])
            try:
                page = browser.new_page()
                page.set_content(render_studio(demo_graph(),str))
                page.locator('#search').fill('PlayerController.play')
                page.locator('#nodes button[data-id="PlayerController.play"]').click()
                self.assertEqual(page.locator('#focus-name').inner_text(),'play')
                self.assertEqual(page.locator('#outgoing button[data-id="MediaPlayer.prepare"]').count(),1)
            finally:
                browser.close()
