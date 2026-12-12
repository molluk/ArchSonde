# SPDX-License-Identifier: GPL-3.0-only
"""Регрессии расхождений версий без разрешения зависимостей."""
from pathlib import Path
import tempfile
import unittest
from archsonde.gradle import gradle_graph
from archsonde.gradle.versions import attach_version_groups


class VersionGroupTests(unittest.TestCase):
    def build(self, script, catalog=''):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'demo'
            root.mkdir()
            (root/'settings.gradle.kts').write_text('include(":app")')
            (root/'app').mkdir()
            (root/'app/build.gradle.kts').write_text(script)
            if catalog:
                (root/'gradle').mkdir()
                (root/'gradle/libs.versions.toml').write_text(catalog)
            return gradle_graph(root)

    def test_literal_and_catalog_group(self):
        g = self.build('dependencies {\n implementation("demo:ui:1.0")\n api(libs.ui)\n testImplementation("demo:ui:1.0")\n}',
                       '[libraries]\nui="demo:ui:2.0"\nunused="demo:ui:3.0"')
        family = next(n for n in g['nodes'] if n['kind'] == 'gradle_artifact_family')
        self.assertEqual(family['id'], 'gradle_artifact_family:demo:ui')
        self.assertEqual(family['requested_version_count'], 2)
        edges = [e for e in g['edges'] if e['kind'] == 'requested_artifact_version']
        self.assertEqual([(e['target'], e['request_count']) for e in edges],
                         [('gradle_artifact:demo:ui:1.0', 2), ('gradle_artifact:demo:ui:2.0', 1)])
        d = next(d for d in g['diagnostics'] if d['kind'] == 'multiple_requested_versions')
        self.assertEqual(d['requested_versions'], ['1.0', '2.0'])
        self.assertFalse(d['resolution_verified'])
        self.assertEqual(d['scope'], 'snapshot')
        self.assertEqual(g['artifact_version_group_count'], 1)
        self.assertTrue(any(e['source'] == 'project' and e['target'] == family['id'] for e in g['edges']))

    def test_unused_catalog_and_repeated_version(self):
        g = self.build('dependencies { api("demo:ui:1"); implementation("demo:ui:1") }',
                       '[libraries]\nunused="demo:ui:2"')
        self.assertEqual(g['artifact_version_group_count'], 0)
        self.assertFalse(any(d['kind'] == 'multiple_requested_versions' for d in g['diagnostics']))

    def test_different_artifacts_are_separate(self):
        g = self.build('dependencies { api("a:ui:1"); api("b:ui:2"); api("a:core:3") }')
        self.assertEqual(g['artifact_version_group_count'], 0)

    def test_same_line_requests_counted_separately(self):
        g = self.build('dependencies { api("a:ui:1"); api("a:ui:1"); api("a:ui:2") }')
        edges = [e for e in g['edges'] if e['kind'] == 'requested_artifact_version']
        self.assertEqual([e['request_count'] for e in edges], [2, 1])

    def test_idempotent_and_deterministic(self):
        text = 'dependencies { api("a:ui:2"); api("a:ui:1"); api("b:core:4"); api("b:core:3") }'
        g = self.build(text)
        before = (len(g['nodes']), len(g['edges']), len(g['diagnostics']))
        self.assertEqual(g['artifact_version_group_count'], 2)
        attach_version_groups(g)
        self.assertEqual(before, (len(g['nodes']), len(g['edges']), len(g['diagnostics'])))
        self.assertEqual(g, self.build(text))
