# SPDX-License-Identifier: GPL-3.0-only
"""Проверки безопасного локального отчёта и навигации в Chromium."""
import shutil
import tempfile
import unittest
from pathlib import Path
from archsonde.ui.studio import render_studio


def fixture():
    return dict(schema_version=1, complete=False, nodes=[dict(id='project', name='Demo'), dict(id='method:1', name='play'), dict(id='method:2', name='<script>evil</script>')], edges=[dict(source='project', target='method:1', kind='contains', evidence='declared'), dict(source='method:1', target='method:2', kind='calls', evidence='resolved')])


class StudioTests(unittest.TestCase):
    def test_escaping_and_csp(self):
        page = render_studio(fixture(), lambda k: k, 'ru')
        self.assertNotIn('<script>evil</script>', page)
        self.assertIn(r'\u003cscript\u003e', page)
        self.assertIn('sha256-', page)
        self.assertIn('lang="ru"', page)


    def test_jvm_identity_and_cross_language_provenance(self):
        graph=fixture()
        graph['nodes'][1].update(jvm_descriptor='Ldemo/Api;',jvm_name='play',jvm_signature='(I)V',
                                 jvm_identity_evidence='k1_conservative',external_identity='Ldemo/Api;->play(I)V',source_set='main',source_root_kind='kotlin',module_id='module:app')
        graph['edges'][1].update(analyzer='mixed_source_identity',external_reference='ref:1',
                                 original_resolution='resolved_external')
        graph['cross_language_links']=dict(matched=1,ambiguous=0,unmatched=0,dependency_blocked=0,budget_exceeded=0)
        page=render_studio(graph,lambda k:k,'en')
        self.assertIn('"jvm_descriptor":"Ldemo/Api;"',page)
        self.assertIn('"external_identity":"Ldemo/Api;->play(I)V"',page)
        self.assertIn('"analyzer":"mixed_source_identity"',page)
        self.assertIn('"cross_language_links"',page)
        self.assertIn('"source_set":"main"',page)

    def test_gradle_artifact_metadata(self):
        graph = fixture()
        graph['nodes'].append(dict(id='gradle_artifact:demo:core:1.0', kind='gradle_artifact',
                                   name='demo:core:1.0', artifact_group='demo',
                                   artifact_name='core', requested_version='1.0'))
        graph['edges'].append(dict(source='project', target='gradle_artifact:demo:core:1.0',
                                   kind='declares_artifact', evidence='declared',
                                   configuration='testImplementation', path='build.gradle.kts', line=4,
                                   catalog_alias='libs.core', catalog_path='gradle/libs.versions.toml', catalog_key='core'))
        page = render_studio(graph, str)
        for field in ('"artifact_group":"demo"', '"artifact_name":"core"',
                      '"requested_version":"1.0"', '"configuration":"testImplementation"',
                      '"catalog_alias":"libs.core"', '"catalog_path":"gradle/libs.versions.toml"'):
            self.assertIn(field, page)
        self.assertIn('e.configuration', page)

    def test_version_groups_metadata(self):
        graph = fixture()
        graph['nodes'][0].update(kind='gradle_artifact_family', requested_version_count=2)
        graph['edges'][0].update(kind='requested_artifact_version', request_count=3)
        graph['artifact_version_group_count'] = 1
        page = render_studio(graph, str)
        for value in ('"requested_version_count":2', '"request_count":3', '"artifact_version_group_count":1'):
            self.assertIn(value, page)

    def test_invalid_graph(self):
        graph = fixture()
        graph['edges'][0]['target'] = 'absent'
        with self.assertRaises(ValueError):
            render_studio(graph, str)

    def test_browser_navigation(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright unavailable')
        chromium = shutil.which('chromium') or shutil.which('google-chrome')
        if not chromium:
            self.skipTest('Local Chromium unavailable')
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
            path = Path(tmp) / 'studio.html'
            path.write_text(render_studio(fixture(), lambda k: k, 'ru'), encoding='utf-8')
            browser = p.chromium.launch(executable_path=chromium, args=['--no-sandbox'])
            try:
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.set_content(path.read_text(encoding="utf-8"))
                page.locator('#search').fill('play')
                page.locator('#nodes button').click()
                self.assertEqual(page.locator('#focus-name').inner_text(), 'play')
                page.locator('#outgoing button').click()
                self.assertEqual(page.locator('#focus-name').inner_text(), '<script>evil</script>')
                page.locator('#back').click()
                self.assertEqual(page.locator('#focus-name').inner_text(), 'play')
                page.locator('#forward').click()
                self.assertEqual(page.locator('#focus-name').inner_text(), '<script>evil</script>')
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def test_workspace_browser_filter(self):
        """Скрытие промежуточного проекта не создаёт прямого ребра."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright unavailable')
        chromium = shutil.which('chromium') or shutil.which('google-chrome')
        if not chromium:
            self.skipTest('Local Chromium unavailable')
        import json
        from archsonde.core.workspace import workspace_graph
        from tests.core.test_workspace import fixture
        session = fixture()
        session['view']['focus'] = 'app:@project'
        session['view']['search'] = ''
        graph = workspace_graph(session)
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=chromium, args=['--no-sandbox'])
            try:
                page = browser.new_page()
                page.set_content(render_studio(graph, str))
                self.assertEqual(page.locator('#focus-name').inner_text(), 'app')
                page.locator('[data-project="sdk"]').uncheck()
                self.assertEqual(page.locator('#nodes button[data-id^="sdk:"]').count(), 0)
                self.assertEqual(page.locator('#outgoing button[data-id="adv:@project"]').count(), 0)
                page.locator('#select-none').click()
                self.assertEqual(page.locator('#nodes button').count(), 0)
                page.locator('#select-all').click()
                self.assertEqual(page.locator('#nodes button').count(), 9)
                page.locator('#export-view').click()
                state = json.loads(page.locator('#view-json').input_value())
                self.assertEqual(state['projects'], ['app','sdk','adv'])
            finally:
                browser.close()

    def test_error_map_browser(self):
        """Проверяем независимый выбор ошибок и подсветку существующего ребра."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright unavailable')
        chromium = shutil.which('chromium') or shutil.which('google-chrome')
        if not chromium:
            self.skipTest('Local Chromium unavailable')
        from archsonde.runtime.logs import inspect_logs
        from tests.runtime.test_logs import graph
        g = graph()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'log.txt'
            path.write_text('ERROR VLC secret\n at demo.Player.play(Player.java:12)\n at demo.Player.run(Player.java:23)\nERROR HTTP failure', encoding='utf-8')
            report = inspect_logs(g, path)
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=chromium, args=['--no-sandbox'])
                try:
                    page = browser.new_page()
                    page.set_content(render_studio(g, str, log_report=report))
                    page.locator('[data-error="error:1"]').check()
                    self.assertEqual(page.locator('#graph .error-edge').count(), 1)
                    self.assertNotIn('secret', page.locator('#log-excerpts').inner_text())
                    page.locator('#errors-all').click()
                    self.assertEqual(page.locator('#error-list input:checked').count(), 2)
                    page.locator('#errors-none').click()
                    self.assertEqual(page.locator('#graph .error-edge').count(), 0)
                    self.assertEqual(page.locator('#log-excerpts').inner_text(), '')
                finally:
                    browser.close()

    def test_error_search_and_affected_navigation(self):
        """Поиск не снимает выбор, а затронутые узлы доступны отдельно от графа."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright unavailable')
        chromium = shutil.which('chromium') or shutil.which('google-chrome')
        if not chromium:
            self.skipTest('Local Chromium unavailable')
        from archsonde.runtime.logs import inspect_logs
        from tests.runtime.test_logs import graph
        g = graph()
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
            path = Path(tmp) / 'log.txt'
            path.write_text('ERROR VLC\n at demo.Player.play(Player.java:12)\nERROR HTTP failure', encoding='utf-8')
            browser = p.chromium.launch(executable_path=chromium, args=['--no-sandbox'])
            try:
                page = browser.new_page(viewport={'width': 1600, 'height': 900})
                page.set_content(render_studio(g, str, log_report=inspect_logs(g,path)))
                page.locator('[data-error="error:1"]').check()
                page.locator('#error-search').fill('network')
                self.assertEqual(page.locator('#error-list>div:visible').count(),1)
                self.assertTrue(page.locator('[data-error="error:1"]').is_checked())
                page.locator('#affected-nodes button[data-id="a"]').click()
                self.assertEqual(page.locator('#focus-name').inner_text(),'play')
            finally:
                browser.close()
