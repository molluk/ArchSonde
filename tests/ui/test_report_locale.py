# SPDX-License-Identifier: GPL-3.0-only
"""Проверка локализации отчёта и экранирования внешних строк."""
import unittest
from archsonde.ui.report import render_comparison_html


class ReportLocaleTests(unittest.TestCase):
    def test_translated_labels_and_unmodified_symbols(self):
        graph = dict(analysis='android_binary', revision='abc', complete=True, diagnostics_count=0)
        report = dict(left=graph, right=graph, counts={'matched': 1}, rows=[dict(status='matched', identity=['class', 'Player'], left=[dict(id='x', name='Player')], right=[])], uncomparable=dict(left=[], right=[]))
        strings = {'report_title': 'Порівняння', 'report_left': 'Слева', 'status_matched': 'Совпадает'}
        html = render_comparison_html(report, lambda key: strings.get(key, key), 'uk')
        self.assertIn('lang="uk"', html)
        self.assertIn('Порівняння', html)
        self.assertIn('Слева', html)
        self.assertIn('Совпадает', html)
        self.assertIn('Player', html)
        self.assertIn('android_binary', html)

    def test_untrusted_translations_and_symbols_escaped(self):
        graph = dict(analysis='binary')
        report = dict(left=graph, right=graph, counts={}, rows=[dict(status='matched', identity=['<script>'], left=[dict(id='x', name='<script>')], right=[])], uncomparable=dict(left=[], right=[]))
        html = render_comparison_html(report, lambda key: '<script>', 'en" onclick="x')
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)
        self.assertNotIn('lang="en" onclick=', html)
        self.assertIn('Content-Security-Policy', html)
