# SPDX-License-Identifier: GPL-3.0-only
"""Проверяем реальные переключатели раскладок в локальном Chromium."""
import shutil
import unittest
from archsonde.ui.quickstart import demo_graph
from archsonde.ui.studio import render_studio


class StudioLayoutTests(unittest.TestCase):
    def setUp(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright unavailable')
        chromium = shutil.which('chromium') or shutil.which('google-chrome')
        if not chromium:
            self.skipTest('Local Chromium unavailable')
        p = sync_playwright().start()
        self.addCleanup(p.stop)
        browser = p.chromium.launch(executable_path=chromium, args=['--no-sandbox'])
        self.addCleanup(browser.close)
        self.page = browser.new_page(viewport={'width':1440,'height':900})
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))

    def open(self, graph):
        self.page.set_content(render_studio(graph,str))

    def test_tree_and_network_preserve_edges(self):
        g=demo_graph(); self.open(g); p=self.page
        self.assertEqual(p.locator('#layout-mode').input_value(),'tree')
        root=p.locator('#graph g[data-id="project"] rect')
        child=p.locator('#graph g[data-id="module:app"] rect')
        self.assertLess(float(root.get_attribute('y')),float(child.get_attribute('y')))
        self.assertEqual(p.locator('#graph g[data-id]').count(),9)
        self.assertEqual(p.locator('#graph path[data-source="module:app"][data-target="module:player"]').count(),0)
        p.locator('#layout-mode').select_option('network')
        self.assertEqual(p.locator('#graph circle').count(),9)
        self.assertEqual(p.locator('#graph path[data-source="module:app"][data-target="module:player"]').count(),1)
        edges={(e['source'],e['target']) for e in g['edges']}
        self.assertTrue(set(map(tuple,p.locator('#graph path[data-source]').evaluate_all('(items)=>items.map(e=>[e.dataset.source,e.dataset.target])'))) <= edges)
        before=p.locator('#graph').get_attribute('viewBox')
        p.locator('#layout-zoom-in').click()
        self.assertNotEqual(before,p.locator('#graph').get_attribute('viewBox'))
        p.locator('#layout-fit').click()
        self.assertEqual(before,p.locator('#graph').get_attribute('viewBox'))
        self.assertEqual(self.errors,[])

    def test_call_tree_cycles_and_navigation(self):
        g=demo_graph()
        g['edges'].append(dict(source='MediaPlayer.start',target='PlayerController.play',kind='calls',evidence='illustrative'))
        self.open(g);p=self.page
        p.locator('#search').fill('PlayerController.play')
        p.locator('#nodes button[data-id="PlayerController.play"]').click()
        p.locator('#layout-relation').select_option('calls')
        p.locator('#layout-depth').select_option('4')
        self.assertEqual(p.locator('#graph g[data-id="MediaPlayer.start"]').count(),1)
        self.assertEqual(p.locator('#graph g[data-id="PlayerController.play"]').count(),1)
        self.assertEqual(p.locator('#graph path[data-source="MediaPlayer.start"][data-target="PlayerController.play"]').count(),0)
        p.locator('#graph g[data-id="MediaPlayer.prepare"]').press('Enter')
        self.assertEqual(p.locator('#focus-name').inner_text(),'prepare')
        p.locator('#back').click()
        self.assertEqual(p.locator('#focus-name').inner_text(),'play')
        p.locator('#layout-mode').select_option('neighbors')
        self.assertEqual(p.locator('#graph g[data-id="MediaPlayer.prepare"]').count(),1)
        self.assertEqual(self.errors,[])

    def test_large_graph_limits_and_pan(self):
        g=dict(schema_version=1,nodes=[dict(id='project',kind='project',name='Root')],edges=[])
        for i in range(100):
            g['nodes'].append(dict(id=str(i),kind='file',name='File'+str(i)))
            g['edges'].append(dict(source='project',target=str(i),kind='contains',evidence='declared'))
        self.open(g);p=self.page
        self.assertEqual(p.locator('#layout-depth').input_value(),'1')
        self.assertEqual(p.locator('#graph g[data-id]').count(),80)
        self.assertIn('studio_limit',p.locator('#limit').inner_text())
        p.locator('#layout-mode').select_option('network')
        self.assertEqual(p.locator('#graph g[data-id]').count(),80)
        before=p.locator('#graph').get_attribute('viewBox')
        box=p.locator('#graph').bounding_box()
        p.mouse.move(box['x']+5,box['y']+5);p.mouse.down();p.mouse.move(box['x']+50,box['y']+40,steps=5);p.mouse.up()
        self.assertNotEqual(before,p.locator('#graph').get_attribute('viewBox'))
        self.assertEqual(self.errors,[])

    def test_log_mode_preserves_neighbor_default(self):
        graph=demo_graph()
        report=dict(analysis='log_inspection',errors=[])
        self.page.set_content(render_studio(graph,str,log_report=report))
        self.assertEqual(self.page.locator('#layout-mode').input_value(),'neighbors')
        self.assertEqual(self.errors,[])
