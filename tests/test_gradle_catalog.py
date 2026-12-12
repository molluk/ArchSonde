# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.gradle_catalog import parse_catalog
from archsonde.gradle import CONFIG, tokens
from archsonde.gradle_artifacts import artifact_dependencies


class CatalogTests(unittest.TestCase):
    def test_forms(self):
        items, stats = parse_catalog('''
[versions]
okhttp = "4.12.0"
[libraries]
ok-http = { module = "com.squareup.okhttp3:okhttp", version.ref = "okhttp" }
junit = "junit:junit:4.13.2"
ui_core = { group = "demo", name = "ui", version = "1.0" }
''')
        self.assertEqual(items, {
            'libs.ok.http': ('ok-http', 'com.squareup.okhttp3:okhttp:4.12.0'),
            'libs.junit': ('junit', 'junit:junit:4.13.2'),
            'libs.ui.core': ('ui_core', 'demo:ui:1.0')})
        self.assertFalse(any(stats.values()))

    def test_collisions_and_prefixes(self):
        items, stats = parse_catalog('''
[libraries]
foo-bar = "a:b:1"
foo_bar = "a:b:2"
core = "a:c:1"
core-ui = "a:d:1"
''')
        self.assertEqual(items, {'libs.core.ui': ('core-ui', 'a:d:1')})
        self.assertEqual(stats['ambiguous_accessors'], 2)

    def test_unsupported(self):
        items, stats = parse_catalog('''
[versions]
rich = { strictly = "1.0" }
[libraries]
missing = { module = "a:b", version.ref = "unknown" }
rich = { module = "a:b", version.ref = "rich" }
dynamic = "a:b:1.+"
versionless = { module = "a:b" }
plugins = "a:b:1"
''')
        self.assertEqual(items, {})
        self.assertEqual(stats['unsupported_aliases'], 5)

    def test_invalid_and_budget(self):
        for text in ('[libraries', 'libraries = 1', 'x' * (1024 * 1024 + 1)):
            with self.subTest(text=text[:15]), self.assertRaises(ValueError):
                parse_catalog(text)

    def test_script_references(self):
        text = '''dependencies {
  implementation(libs.ok.http)
  api libs.junit
  testImplementation(
      libs.ui.core
  )
}'''
        self.assertEqual(artifact_dependencies(tokens(text), CONFIG, catalog=True),
                         [('implementation','libs.ok.http',2), ('api','libs.junit',3),
                          ('testImplementation','libs.ui.core',4)])
        self.assertEqual(artifact_dependencies(tokens(text), CONFIG), [])

    def test_nonliteral_references(self):
        for expr in ('implementation(libs.bundles.ui)', 'api(libs.plugins.foo)',
                     'api(libs.foo.get())', 'api(platform(libs.foo))',
                     'api(libs.foo + x)', 'api(libs.foo) { exclude() }',
                     'if (flag) api(libs.foo)'):
            self.assertEqual(artifact_dependencies(tokens('dependencies { '+expr+' }'), CONFIG, catalog=True), [])

    def test_bundle_and_plugin_requests(self):
        from archsonde.gradle_artifacts import plugin_requests
        self.assertEqual(artifact_dependencies(tokens('dependencies { implementation(libs.bundles.ui) }'), CONFIG, catalog=True, namespace='bundles'),
                         [('implementation','libs.bundles.ui',1)])
        text = 'plugins {\n alias(libs.plugins.android.app) apply false\n alias(libs.plugins.kotlin) \n alias(libs.plugins.other) apply true\n}'
        self.assertEqual(plugin_requests(tokens(text)), [('false','libs.plugins.android.app',2), ('default','libs.plugins.kotlin',3), ('true','libs.plugins.other',4)])
        for text in ('plugins { alias(libs.plugins.foo) version "1" }',
                     'plugins { alias(libs.plugins.foo) apply variable }',
                     'plugins { alias(libs.plugins.foo).apply(false) }',
                     'subprojects { plugins { alias(libs.plugins.foo) } }',
                     'plugins { alias(libs.plugins.foo)\n apply false }'):
            self.assertEqual(plugin_requests(tokens(text)), [])
