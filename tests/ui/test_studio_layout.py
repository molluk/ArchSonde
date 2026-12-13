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
        self.assertEqual(p.locator('#graph circle.layout-shape').count(),9)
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

    def test_mouse_wheel_drag_branch_and_preview(self):
        self.open(demo_graph()); p=self.page
        canvas=p.locator('#graph'); module=p.locator('#graph g[data-id="module:app"] rect'); child=p.locator('#graph g[data-id="file:PlayerActivity"] rect')
        module.hover(); self.assertIn('PlayerActivity.kt',p.locator('#layout-preview').inner_text())
        self.assertTrue(p.locator('#layout-preview').is_visible())
        self.assertGreater(p.locator('#graph .layout-dim').count(),0)
        old=canvas.get_attribute('viewBox'); p.mouse.wheel(0,-100); p.wait_for_function('document.querySelector("#graph").getAttribute("viewBox")!=='+repr(old))
        self.assertLess(float(canvas.get_attribute('viewBox').split()[2]),float(old.split()[2]))
        p.locator('#layout-fit').click()
        m=float(module.get_attribute('x')); c=float(child.get_attribute('x'))
        box=module.bounding_box(); x=box['x']+box['width']/2;y=box['y']+box['height']/2
        p.mouse.move(x,y);p.keyboard.down('Shift');p.mouse.down();p.mouse.move(x+36,y+12,steps=8);p.mouse.up();p.keyboard.up('Shift')
        p.wait_for_function('Number(document.querySelector(\'#graph g[data-id="module:app"] rect\').getAttribute("x"))!=='+str(m))
        self.assertAlmostEqual(float(module.get_attribute('x'))-m,float(child.get_attribute('x'))-c,places=4)
        self.assertEqual(p.locator('#focus-name').inner_text(),'DEMO · Android TV Player')
        self.assertEqual(self.errors,[])

    def test_space_rotation_and_node_drag_preserve_graph(self):
        self.open(demo_graph());p=self.page
        p.locator('#layout-mode').select_option('space')
        canvas=p.locator('#graph'); circle=p.locator('#graph g[data-id="module:app"] circle.layout-shape')
        old=circle.get_attribute('cx'); edge=p.locator('#graph path[data-source="project"][data-target="module:app"]'); d=edge.get_attribute('d')
        box=canvas.bounding_box();x=box['x']+12;y=box['y']+12
        p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+100,y+25,steps=10);p.mouse.up()
        p.wait_for_function('document.querySelector(\'#graph g[data-id="module:app"] circle.layout-shape\').getAttribute("cx")!=='+repr(old))
        self.assertNotEqual(d,edge.get_attribute('d'))
        self.assertEqual(p.locator('#graph g[data-id]').count(),9)
        self.assertEqual(p.locator('#focus-name').inner_text(),'DEMO · Android TV Player')
        old=circle.get_attribute('cx');box=circle.bounding_box();x=box['x']+box['width']/2;y=box['y']+box['height']/2
        p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+45,y,steps=8);p.mouse.up()
        p.wait_for_function('document.querySelector(\'#graph g[data-id="module:app"] circle.layout-shape\').getAttribute("cx")!=='+repr(old))
        self.assertEqual(p.locator('#focus-name').inner_text(),'DEMO · Android TV Player')
        self.assertEqual(self.errors,[])

    def world_positions(self):
        return self.page.locator('#graph g[data-id]').evaluate_all(
            '(es)=>es.map(e=>({id:e.dataset.id,level:+e.dataset.level,ring:+e.dataset.ring,p:[+e.dataset.worldX,+e.dataset.worldY,+e.dataset.worldZ]}))')

    def test_dense_spatial_rings_and_isolation(self):
        import math
        g=dict(schema_version=1,nodes=[dict(id='project',kind='project',name='Root')],edges=[])
        for i in range(100):
            g['nodes'].append(dict(id=str(i),kind='file',name='File'+str(i)))
            g['edges'].append(dict(source='project',target=str(i),kind='contains',evidence='declared'))
        self.open(g);p=self.page
        p.locator('#layout-mode').select_option('space')
        world=self.world_positions()
        self.assertEqual(len(world),80)
        children=[n for n in world if n['level']==1]
        self.assertGreaterEqual(len({n['ring'] for n in children}),4)
        self.assertGreaterEqual(len({round(n['p'][1]) for n in children}),4)
        self.assertGreater(min(math.dist(a['p'],b['p']) for i,a in enumerate(world) for b in world[i+1:]),55)
        self.assertGreater(len({n['p'][2] for n in children}),50)
        p.locator('#layout-isolate').click()
        self.assertEqual(p.locator('#layout-mode').input_value(),'space-tree')
        self.assertTrue(p.locator('#layout-relation').is_enabled())
        self.assertEqual(len(self.world_positions()),80)
        self.assertEqual(self.errors,[])

    def test_spatial_tree_layers_and_network_edges(self):
        self.open(demo_graph());p=self.page
        p.locator('#layout-mode').select_option('space-tree')
        p.locator('#layout-depth').select_option('4')
        world=self.world_positions()
        self.assertEqual(len(world),25)
        self.assertEqual({n['level'] for n in world},set(range(5)))
        for level in range(4):
            self.assertLess(max(n['p'][1] for n in world if n['level']==level),
                            min(n['p'][1] for n in world if n['level']==level+1))
        edge=p.locator('#graph path[data-source="module:app"][data-target="module:player"]')
        self.assertEqual(edge.count(),0)
        p.locator('#layout-mode').select_option('space')
        self.assertEqual(edge.count(),1)
        before={n['id']:n['p'] for n in self.world_positions()}
        canvas=p.locator('#graph')
        circle=p.locator('#graph g[data-id="module:app"] circle.layout-shape')
        old=circle.get_attribute('cx')
        box=canvas.bounding_box();x=box['x']+5;y=box['y']+5
        p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+95,y+35,steps=10);p.mouse.up()
        p.wait_for_function('document.querySelector(\'#graph g[data-id="module:app"] circle.layout-shape\').getAttribute("cx")!=='+repr(old))
        self.assertEqual(before,{n['id']:n['p'] for n in self.world_positions()})
        p.locator('#layout-fit').click()
        circle.hover()
        self.assertIn('PlayerActivity.kt',p.locator('#layout-preview').inner_text())
        p.locator('#layout-mode').select_option('space-tree')
        p.locator('#search').fill('PlayerController.play')
        p.locator('#nodes button[data-id="PlayerController.play"]').click()
        p.locator('#layout-relation').select_option('calls')
        self.assertEqual(p.locator('#graph g[data-id="MediaPlayer.start"]').count(),1)
        self.assertEqual(self.errors,[])

    def test_overview_aggregation_and_navigation(self):
        graph=demo_graph()
        self.open(graph);p=self.page
        p.locator('#layout-mode').select_option('overview')
        groups=p.locator('#graph g[data-cluster]')
        self.assertEqual(groups.count(),3)
        self.assertEqual(sum(map(int,groups.evaluate_all('(es)=>es.map(e=>e.dataset.members)'))),24)
        self.assertGreater(p.locator('#graph path[data-count]').count(),0)
        app=groups.filter(has=p.locator('title',has_text=':app'))
        app.press('Enter')
        self.assertIn(':app',p.locator('#layout-overview-scope').inner_text())
        p.locator('#graph g[data-cluster]').first.press('Enter')
        self.assertEqual(p.locator('#graph g[data-id="file:PlayerActivity"]').count(),1)
        p.locator('#graph g[data-id="file:PlayerActivity"]').press('Enter')
        self.assertEqual(p.locator('#focus-name').inner_text(),'PlayerActivity.kt')
        p.locator('#layout-overview-up').click()
        self.assertIn(':app',p.locator('#layout-overview-scope').inner_text())
        p.locator('#layout-overview-home').click()
        self.assertEqual(groups.count(),3)
        p.locator('#search').fill('HttpClient.kt')
        p.locator('#nodes button[data-id="file:HttpClient"]').click()
        self.assertEqual(p.locator('#graph g[data-id="file:HttpClient"]').count(),1)
        self.assertIn('network/src/main/kotlin/demo',p.locator('#layout-overview-scope').inner_text())
        p.locator('#layout-mode').select_option('space')
        self.assertEqual(p.locator('#graph g[data-cluster]').count(),0)
        self.assertEqual(self.errors,[])

    def test_overview_large_directory_pages(self):
        g=dict(schema_version=1,nodes=[dict(id='project',kind='project',name='Root'),
            dict(id='module',kind='module_candidate',name='app')],edges=[
            dict(source='project',target='module',kind='contains',evidence='declared')])
        for i in range(201):
            g['nodes'].append(dict(id=str(i),kind='file',name='File'+str(i),path='app/src/main/java/demo/F'+str(i)+'.java'))
            g['edges'].append(dict(source='module',target=str(i),kind='contains',evidence='declared'))
        self.open(g);p=self.page
        p.locator('#layout-mode').select_option('overview')
        p.locator('#graph g[data-cluster]').first.press('Enter')
        p.locator('#graph g[data-cluster]').first.press('Enter')
        pages=p.locator('#graph g[data-cluster]')
        self.assertLessEqual(pages.count(),80)
        self.assertEqual(sum(map(int,pages.evaluate_all('(es)=>es.map(e=>e.dataset.members)'))),201)
        pages.first.press('Enter')
        self.assertGreater(p.locator('#graph g[data-id]').count(),0)
        self.assertLessEqual(p.locator('#graph g[data-id]').count(),80)
        self.assertEqual(self.errors,[])

    def test_inline_expansion_preserves_context_camera_and_edges(self):
        self.open(demo_graph());p=self.page
        p.locator('#layout-mode').select_option('overview')
        p.locator('#layout-overview-inline').check()
        app=p.locator('#graph g[data-cluster]').filter(has=p.locator('title',has_text=':app'))
        app_id=app.get_attribute('data-id')
        app=p.locator('#graph g[data-id="'+app_id+'"]')
        player=p.locator('#graph g[data-cluster]').filter(has=p.locator('title',has_text=':player'))
        player_id=player.get_attribute('data-id')
        before={n['id']:n['p'] for n in self.world_positions()}
        p.locator('#layout-zoom-in').click()
        camera=p.locator('#graph').get_attribute('viewBox')
        app.press('Enter')
        self.assertEqual(app.get_attribute('aria-expanded'),'true')
        after={n['id']:n['p'] for n in self.world_positions()}
        self.assertTrue(all(after[id]==pos for id,pos in before.items()))
        self.assertEqual(p.locator('#graph').get_attribute('viewBox'),camera)
        self.assertGreater(p.locator('#graph line[data-cluster-parent]').count(),0)
        self.assertEqual(p.locator('#graph path[data-source="'+app_id+'"]').count(),0)
        self.assertGreater(p.locator('#graph path[data-target="'+player_id+'"]').count(),0)
        folder=p.locator('#graph g[data-cluster]').filter(has=p.locator('title',has_text='app/src/main/kotlin/demo'))
        folder.press('Enter')
        self.assertEqual(p.locator('#graph g[data-id="file:PlayerActivity"]').count(),1)
        p.locator('#graph g[data-id="file:PlayerActivity"]').press('Enter')
        self.assertEqual(app.get_attribute('aria-expanded'),'true')
        self.assertEqual(p.locator('#graph').get_attribute('viewBox'),camera)
        app.press('Enter')
        self.assertEqual(app.get_attribute('aria-expanded'),'false')
        self.assertEqual(p.locator('#graph g[data-id="file:PlayerActivity"]').count(),0)
        self.assertEqual({n['id']:n['p'] for n in self.world_positions()},before)
        self.assertEqual(self.errors,[])

    def test_inline_budget_is_atomic_and_drill_down_remains_available(self):
        g=dict(schema_version=1,nodes=[dict(id='project',kind='project',name='Root'),
            dict(id='module',kind='module_candidate',name='app')],edges=[
            dict(source='project',target='module',kind='contains',evidence='declared')])
        for i in range(79):
            g['nodes'].append(dict(id=str(i),kind='file',name='File'+str(i),path='app/src/F'+str(i)+'.kt'))
            g['edges'].append(dict(source='module',target=str(i),kind='contains',evidence='declared'))
        self.open(g);p=self.page
        p.locator('#layout-mode').select_option('overview')
        p.locator('#layout-overview-inline').check()
        p.locator('#graph g[data-cluster]').first.press('Enter')
        folder=p.locator('#graph g[data-cluster]').filter(has=p.locator('title',has_text='app/src'))
        before=p.locator('#graph g[data-id]').count()
        folder.press('Enter')
        self.assertEqual(folder.get_attribute('aria-expanded'),'false')
        self.assertEqual(p.locator('#graph g[data-id]').count(),before)
        self.assertIn('studio_layout_overview_budget',p.locator('#layout-overview-notice').inner_text())
        p.locator('#layout-overview-inline').uncheck()
        p.locator('#graph g[data-cluster]').first.press('Enter')
        p.locator('#graph g[data-cluster]').first.press('Enter')
        self.assertEqual(p.locator('#graph g[data-id]').count(),79)
        self.assertEqual(self.errors,[])

    def test_layout_state_json_roundtrip_and_rejection(self):
        import json
        self.open(demo_graph());p=self.page
        p.locator('#layout-mode').select_option('overview')
        p.locator('#layout-overview-inline').check()
        p.locator('#graph g[data-cluster]').filter(has=p.locator('title',has_text=':app')).press('Enter')
        p.locator('#layout-zoom-in').click()
        before=self.world_positions()
        camera=p.locator('#graph').get_attribute('viewBox')
        p.locator('#layout-state-details summary').click()
        p.locator('#layout-state-export').click()
        raw=p.locator('#layout-state-json').input_value()
        p.locator('#layout-mode').select_option('tree')
        p.locator('#layout-state-import').click()
        self.assertEqual(p.locator('#layout-mode').input_value(),'overview')
        self.assertEqual(self.world_positions(),before)
        self.assertEqual(p.locator('#graph').get_attribute('viewBox'),camera)
        self.assertGreater(p.locator('#graph g[data-expanded=true]').count(),0)
        broken=json.loads(raw);broken['positions'][0][0]='missing-node'
        p.locator('#layout-state-json').fill(json.dumps(broken))
        p.locator('#layout-state-import').click()
        self.assertEqual(self.world_positions(),before)
        self.assertIn('studio_layout_state_invalid',p.locator('#layout-state-status').inner_text())
        self.assertEqual(self.errors,[])

    def test_layout_state_local_file_reload(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            report=Path(folder)/'studio.html'
            report.write_text(render_studio(demo_graph(),str),encoding='utf-8')
            p=self.page;p.goto(report.as_uri())
            p.locator('#layout-mode').select_option('space-tree')
            p.locator('#layout-depth').select_option('4')
            p.locator('#layout-zoom-in').click()
            before=self.world_positions();camera=p.locator('#graph').get_attribute('viewBox')
            p.locator('#layout-state-details summary').click()
            p.locator('#layout-state-save').click()
            self.assertIn('studio_layout_state_saved',p.locator('#layout-state-status').inner_text())
            p.reload()
            self.assertEqual(p.locator('#layout-mode').input_value(),'space-tree')
            self.assertEqual(self.world_positions(),before)
            self.assertEqual(p.locator('#graph').get_attribute('viewBox'),camera)
            p.locator('#layout-state-details summary').click()
            p.locator('#layout-state-forget').click()
            p.reload()
            self.assertEqual(p.locator('#layout-mode').input_value(),'tree')
            self.assertEqual(self.errors,[])

    def test_webgl_fallback_keeps_svg_interaction(self):
        self.page.add_init_script("""
            const original = HTMLCanvasElement.prototype.getContext;
            HTMLCanvasElement.prototype.getContext = function(type, ...args) {
                if (type === 'webgl') return null;
                return original.call(this, type, ...args);
            };
        """)
        # set_content does not navigate, so install the override in this document too.
        self.page.evaluate("HTMLCanvasElement.prototype.getContext = () => null")
        self.open(demo_graph());p=self.page
        self.assertTrue(p.locator('#layout-gpu').is_disabled())
        p.locator('#layout-mode').select_option('space')
        p.locator('#layout-gpu').check()
        self.assertIn('studio_layout_gpu_fallback',p.locator('#layout-gpu-status').inner_text())
        self.assertTrue(p.locator('#graph-gpu').is_hidden())
        self.assertFalse(p.locator('#graph').evaluate("(e)=>e.classList.contains('gpu-active')"))
        p.locator('#graph g[data-id="module:app"]').press('Enter')
        self.assertEqual(p.locator('#focus-name').inner_text(),':app')
        self.assertEqual(self.errors,[])

    def test_webgl_optional_backend_and_context_loss(self):
        self.open(demo_graph());p=self.page
        p.locator('#layout-mode').select_option('space-tree')
        before=self.world_positions()
        p.locator('#layout-gpu').check()
        if p.locator('#graph-gpu').is_hidden():
            self.skipTest('WebGL context unavailable')
        self.assertIn('studio_layout_gpu_active',p.locator('#layout-gpu-status').inner_text())
        self.assertEqual(self.world_positions(),before)
        p.locator('#layout-zoom-in').click()
        p.locator('#graph-gpu').evaluate("(e)=>e.dispatchEvent(new Event('webglcontextlost',{cancelable:true}))")
        self.assertTrue(p.locator('#graph-gpu').is_hidden())
        self.assertFalse(p.locator('#graph').evaluate("(e)=>e.classList.contains('gpu-active')"))
        self.assertEqual(self.world_positions(),before)
        self.assertEqual(self.errors,[])

    def test_extended_spatial_budget_and_state_roundtrip(self):
        g=dict(schema_version=1,nodes=[dict(id='project',kind='project',name='Root')],edges=[])
        for i in range(400):
            g['nodes'].append(dict(id=str(i),kind='file',name='File'+str(i)))
            g['edges'].append(dict(source='project',target=str(i),kind='contains',evidence='declared'))
        self.open(g);p=self.page
        self.assertTrue(p.locator('#layout-budget').is_disabled())
        p.locator('#layout-mode').select_option('space-tree')
        self.assertEqual(len(self.world_positions()),80)
        p.locator('#layout-budget').select_option('320')
        self.assertEqual(len(self.world_positions()),320)
        self.assertIn('studio_limit',p.locator('#limit').inner_text())
        self.assertIn('studio_layout_frame_cpu',p.locator('#layout-metrics').inner_text())
        p.locator('#layout-state-details summary').click()
        p.locator('#layout-state-export').click()
        p.locator('#layout-budget').select_option('80')
        self.assertEqual(len(self.world_positions()),80)
        p.locator('#layout-state-import').click()
        self.assertEqual(len(self.world_positions()),320)
        self.assertEqual(p.locator('#layout-budget').input_value(),'320')
        p.locator('#layout-mode').select_option('tree')
        self.assertEqual(p.locator('#graph g[data-id]').count(),80)
        self.assertEqual(self.errors,[])

    def test_motion_reuses_dom_and_restores_labels(self):
        self.open(demo_graph());p=self.page
        p.locator('#layout-mode').select_option('space')
        p.evaluate("window.originalNode=document.querySelector('#graph g[data-id=project]')")
        canvas=p.locator('#graph');box=canvas.bounding_box()
        x=box['x']+8;y=box['y']+8
        p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+90,y+30,steps=10)
        p.wait_for_function("document.querySelector('#graph').classList.contains('layout-moving')")
        self.assertTrue(p.evaluate("window.originalNode===document.querySelector('#graph g[data-id=project]')"))
        p.mouse.up()
        p.wait_for_function("!document.querySelector('#graph').classList.contains('layout-moving')")
        self.assertGreater(p.locator('#graph .layout-label').count(),0)
        self.assertEqual(self.errors,[])

    def test_extended_overview_budget_keeps_cluster_partition(self):
        g=dict(schema_version=1,nodes=[dict(id='project',kind='project',name='Root'),
            dict(id='module',kind='module_candidate',name='app')],edges=[
            dict(source='project',target='module',kind='contains',evidence='declared')])
        for i in range(79):
            g['nodes'].append(dict(id=str(i),kind='file',name='File'+str(i),path='app/src/F'+str(i)+'.kt'))
            g['edges'].append(dict(source='module',target=str(i),kind='contains',evidence='declared'))
        self.open(g);p=self.page
        p.locator('#layout-mode').select_option('overview')
        module=p.locator('#graph g[data-cluster]').first
        module_id=module.get_attribute('data-id')
        p.locator('#layout-overview-inline').check()
        module.press('Enter')
        folder=p.locator('#graph g[data-cluster]').filter(has=p.locator('title',has_text='app/src'))
        folder.press('Enter')
        self.assertEqual(folder.get_attribute('aria-expanded'),'false')
        p.locator('#layout-budget').select_option('320')
        p.locator('#graph g[data-id="'+module_id+'"]').press('Enter')
        folder.press('Enter')
        self.assertEqual(folder.get_attribute('aria-expanded'),'true')
        self.assertEqual(len(self.world_positions()),83)
        self.assertEqual(self.errors,[])

    def test_workspace_panels_and_focus_keep_camera(self):
        self.open(demo_graph());p=self.page
        p.locator('#layout-mode').select_option('space')
        p.locator('#layout-zoom-in').click()
        camera=p.locator('#graph').get_attribute('viewBox')
        positions=self.world_positions()
        p.locator('#layout-panel-nodes').click()
        self.assertTrue(p.locator('#studio-nodes').is_hidden())
        p.locator('#layout-panel-details').click()
        self.assertTrue(p.locator('#studio-details').is_hidden())
        p.locator('#layout-panel-relations').click()
        self.assertTrue(p.locator('#studio-relations').is_hidden())
        p.locator('#layout-panel-details').click()
        p.locator('#layout-focus').click()
        self.assertTrue(p.locator('#studio-details').is_hidden())
        self.assertTrue(p.locator('#layout-panel-details').is_disabled())
        p.keyboard.press('Escape')
        self.assertTrue(p.locator('#studio-details').is_visible())
        self.assertTrue(p.locator('#studio-nodes').is_hidden())
        self.assertEqual(p.locator('#graph').get_attribute('viewBox'),camera)
        self.assertEqual(self.world_positions(),positions)
        self.assertEqual(self.errors,[])

    def test_minimap_keyboard_pointer_and_neighbors(self):
        self.open(demo_graph());p=self.page
        p.locator('#layout-mode').select_option('space')
        mini=p.locator('#layout-minimap')
        self.assertTrue(mini.is_visible())
        p.wait_for_function("document.querySelector('#layout-minimap .mini-camera').hasAttribute('width')")
        before=p.locator('#graph').get_attribute('viewBox')
        mini.press('ArrowRight')
        after=p.locator('#graph').get_attribute('viewBox')
        self.assertNotEqual(before,after)
        self.assertEqual(before.split()[2:],after.split()[2:])
        box=mini.bounding_box()
        p.mouse.click(box['x']+box['width']*.35,box['y']+box['height']*.35)
        self.assertNotEqual(after,p.locator('#graph').get_attribute('viewBox'))
        p.locator('#layout-minimap-toggle').uncheck()
        self.assertTrue(mini.is_hidden())
        p.locator('#layout-minimap-toggle').check()
        p.locator('#layout-mode').select_option('neighbors')
        self.assertTrue(mini.is_hidden())
        self.assertTrue(p.locator('#layout-minimap-toggle').is_disabled())
        self.assertEqual(self.errors,[])

    def test_dependency_filter_and_shortest_path(self):
        g=dict(schema_version=1,nodes=[dict(id=n,kind='class',name=n) for n in ('project','a','b','c')],edges=[
            dict(source='project',target='a',kind='calls',evidence='resolved'),
            dict(source='a',target='b',kind='calls',evidence='resolved'),
            dict(source='project',target='b',kind='calls',evidence='candidate'),
            dict(source='b',target='c',kind='contains',evidence='declared')])
        self.open(g);p=self.page
        p.locator('#layout-mode').select_option('network')
        p.locator('#studio-analysis summary').click()
        p.locator('#analysis-use-start').click()
        p.locator('#nodes button[data-id=b]').click()
        p.locator('#analysis-use-end').click()
        p.locator('#analysis-run').click()
        self.assertEqual(p.locator('#analysis-result button').count(),2)
        self.assertEqual(p.locator('#graph path.path-edge').count(),1)
        p.locator('#analysis-verified').check()
        p.locator('#analysis-run').click()
        self.assertEqual(p.locator('#analysis-result button').count(),3)
        self.assertEqual(p.locator('#graph path.path-edge').count(),2)
        p.locator('#analysis-swap').click()
        p.locator('#analysis-run').click()
        self.assertIn('studio_analysis_no_path',p.locator('#analysis-status').inner_text())
        p.locator('#analysis-kind').select_option(label='contains')
        self.assertEqual(p.locator('#graph path[data-source=project]').count(),0)
        p.locator('#analysis-reset-filter').click()
        self.assertEqual(p.locator('#graph path[data-source=project]').count(),2)
        self.assertEqual(self.errors,[])

    def test_cyclic_groups_follow_filters(self):
        g=dict(schema_version=1,nodes=[dict(id=n,kind='class',name=n) for n in ('project','a','b','c','d')],edges=[
            dict(source='project',target='a',kind='calls',evidence='resolved'),
            dict(source='a',target='b',kind='calls',evidence='resolved'),
            dict(source='b',target='a',kind='calls',evidence='candidate'),
            dict(source='c',target='c',kind='calls',evidence='resolved'),
            dict(source='b',target='d',kind='calls',evidence='resolved')])
        self.open(g);p=self.page
        p.locator('#layout-mode').select_option('network')
        p.locator('#studio-cycles summary').click()
        p.locator('#cycles-run').click()
        self.assertEqual(p.locator('#cycles-groups button').count(),2)
        self.assertEqual(p.locator('#cycles-members button').count(),2)
        self.assertEqual(p.locator('#graph path.cycle-edge').count(),2)
        p.locator('#cycles-groups button[data-group="1"]').click()
        self.assertEqual(p.locator('#cycles-members button').count(),1)
        p.locator('#cycles-members button[data-id=c]').click()
        self.assertEqual(p.locator('#graph g[data-id=c] .cycle-node').count(),1)
        p.locator('#studio-analysis summary').click()
        p.locator('#analysis-verified').check()
        self.assertEqual(p.locator('#cycles-groups button').count(),0)
        p.locator('#cycles-run').click()
        self.assertEqual(p.locator('#cycles-groups button').count(),1)
        self.assertEqual(p.locator('#cycles-members button[data-id=c]').count(),1)
        p.locator('#cycles-clear').click()
        self.assertEqual(p.locator('#graph .cycle-node').count(),0)
        self.assertEqual(self.errors,[])
