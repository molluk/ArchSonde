# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch
from archsonde.gradle_catalog_extras import parse_extras

LIBS = {'libs.core': ('core', 'demo:core:1'), 'libs.ui': ('ui', 'demo:ui:2')}


class CatalogExtrasTests(unittest.TestCase):
    def test_bundles_and_plugins(self):
        b, p, stats = parse_extras('''
[versions]
agp = "8.5.2"
[bundles]
ui-kit = ["core", "ui"]
[plugins]
android-app = { id = "com.android.application", version.ref = "agp" }
other = "demo.plugin:1.0"
''', LIBS)
        self.assertEqual(b['libs.bundles.ui.kit'], ('ui-kit', (('core','libs.core','demo:core:1'), ('ui','libs.ui','demo:ui:2'))))
        self.assertEqual(p['libs.plugins.android.app'], ('android-app', ('com.android.application','8.5.2')))
        self.assertEqual(p['libs.plugins.other'], ('other', ('demo.plugin','1.0')))
        self.assertFalse(any(stats.values()))

    def test_bundle_all_or_nothing(self):
        b, _, stats = parse_extras('[bundles]\nmissing=["core","absent"]\nduplicate=["core","core"]\nempty=[]\nwrong=[1]\n', LIBS)
        self.assertEqual(b, {})
        self.assertEqual(stats['unsupported_bundles'], 4)

    def test_plugin_versions(self):
        _, p, stats = parse_extras('''
[versions]
rich = { strictly = "1" }
[plugins]
missing = { id = "demo.plugin", version.ref = "missing" }
rich = { id = "demo.plugin", version.ref = "rich" }
dynamic = "demo.plugin:1.+"
''', LIBS)
        self.assertEqual(p, {})
        self.assertEqual(stats['unsupported_plugins'], 3)

    def test_collisions_and_prefixes(self):
        b, _, stats = parse_extras('[bundles]\nfoo-bar=["core"]\nfoo_bar=["ui"]\nbase=["core"]\nbase-ui=["ui"]\n', LIBS)
        self.assertEqual(set(b), {'libs.bundles.base.ui'})
        self.assertEqual(stats['unsupported_bundles'], 3)

    def test_budget_and_sections(self):
        with patch('archsonde.gradle_catalog_extras.MAX_TOTAL_MEMBERS', 1):
            b, _, stats = parse_extras('[bundles]\na=["core"]\nb=["ui"]', LIBS)
            self.assertEqual(set(b), {'libs.bundles.a'})
            self.assertEqual(stats['unsupported_bundles'], 1)
        for text in ('bundles=1', '[plugins', 'x' * (1024 * 1024 + 1)):
            with self.assertRaises(ValueError):
                parse_extras(text, LIBS)
