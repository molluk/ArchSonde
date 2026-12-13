# SPDX-License-Identifier: GPL-3.0-only
"""Офлайн-отчёт сравнения: переводим интерфейс, но не исходные идентификаторы."""
from html import escape
from pathlib import Path
from archsonde.core.i18n import Catalog


def render_comparison_html(report, text, language):
    """Все переводы и данные графа экранируются как обычный текст."""
    def esc(value):
        return escape(str(value))

    def tr(key):
        return esc(text(key))

    def cell(items):
        if not items:
            return '<span>—</span>'
        return '<ul>' + ''.join('<li><code>' + esc(n.get('name', n['id'])) + '</code><br><small>' + esc(n.get('path', n['id'])) + '</small>' + ('<br><code>' + esc(' · '.join(n['residual_identity'][1:])) + '</code>' if 'residual_identity' in n else '') + '</li>' for n in items) + '</ul>'

    def row(item):
        return '<tr><th scope="row">' + tr('status_' + item['status']) + '<br><small>' + esc(' · '.join(item['identity'])) + '</small></th><td>' + cell(item['left']) + '</td><td>' + cell(item['right']) + '</td></tr>'

    def metadata(side):
        fields = report[side]
        return '<p>' + tr('report_' + side) + ': ' + '; '.join(tr('report_' + k) + ': ' + esc(fields.get(k)) for k in ('analysis', 'revision', 'complete', 'diagnostics_count')) + '</p>'

    head = '<!doctype html><html lang="' + esc(language) + '"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>' + tr('report_title') + '</title><style>body{font:1rem system-ui,sans-serif;margin:1.25rem;line-height:1.5;color-scheme:light dark}table{border-collapse:collapse;width:100%;table-layout:fixed}th,td{border:1px solid #888;padding:.7rem;vertical-align:top;overflow-wrap:anywhere;text-align:left}th:first-child{width:24%}ul{margin:0;padding-left:1.1rem}small{font-size:.85rem}caption{text-align:left;font-weight:bold;margin-bottom:.5rem}</style><h1>' + tr('report_title') + '</h1>'
    summary = '<p>' + ', '.join(tr('status_' + k) + ': ' + esc(v) for k, v in report['counts'].items()) + '</p><p>' + tr('report_limits') + '</p>'
    summary += metadata('left') + metadata('right')
    headers = '<table><caption>' + tr('report_rows') + '</caption><thead><tr><th scope="col">' + tr('report_identity') + '</th><th scope="col">' + tr('report_left') + ': ' + esc(report['left']['analysis']) + '</th><th scope="col">' + tr('report_right') + ': ' + esc(report['right']['analysis']) + '</th></tr></thead><tbody>'
    candidate_section = ''
    if 'kotlin_binary_candidates' in report:
        candidates = report['kotlin_binary_candidates']
        candidate_section = '<h2>' + tr('report_kotlin_candidates') + '</h2><p>' + tr('report_kotlin_candidate_limits') + '</p>'
        candidate_section += '<p>' + ', '.join(tr('status_' + k) + ': ' + esc(v) for k, v in candidates['counts'].items()) + '</p>'
        if candidates.get('identity_mode') == 'mapping_aliases':
            candidate_section += '<h3>' + tr('report_mapping_aliases') + '</h3><p>' + tr('report_mapping_alias_limits') + '</p><p><code>' + esc(candidates['mapping_sha256']) + '</code></p>'
            if candidates['mapping_unsupported_metadata']:
                candidate_section += '<p>' + tr('report_mapping_unsupported') + '</p>'
        if 'coverage' in candidates:
            coverage = candidates['coverage']
            candidate_section += '<h3>' + tr('report_candidate_coverage') + '</h3><p>' + '; '.join(
                tr('coverage_' + k) + ': ' + esc(coverage[k]) for k in (
                    'source_methods', 'projected_methods', 'matched_methods', 'ambiguous_methods',
                    'unmatched_methods', 'unprojected_methods', 'binary_declaration_skip_diagnostics')) + '</p>'
            if coverage['unprojected_reasons']:
                candidate_section += '<p>' + '; '.join(tr('coverage_reason_' + k) + ': ' + esc(v)
                    for k, v in coverage['unprojected_reasons'].items()) + '</p>'
        if 'provenance' in candidates:
            provenance = candidates['provenance']
            candidate_section += '<h3>' + tr('report_candidate_provenance') + '</h3><p>' + tr('report_provenance_limits') + '</p><ul>'
            for key in ('source_graph_sha256', 'binary_graph_sha256', 'binary_artifact_sha256'):
                candidate_section += '<li>' + tr('provenance_' + key) + ': <code>' + esc(provenance.get(key) or '—') + '</code></li>'
            for key in ('kotlin_files', 'dex_entries'):
                item = provenance[key]
                candidate_section += '<li>' + tr('provenance_' + key) + ': ' + esc(item['hashed_count']) + '/' + esc(item['count']) + ' <code>' + esc(item.get('sha256') or '—') + '</code></li>'
            candidate_section += '</ul>'
        if 'build_evidence' in candidates:
            evidence = candidates['build_evidence']
            candidate_section += '<h3>' + tr('report_build_evidence') + '</h3><p>' + tr('report_build_evidence_limits') + '</p>'
            candidate_section += '<p>' + tr('build_evidence_' + evidence['status']) + ' · <code>' + esc(evidence['claim_sha256']) + '</code></p><ul>'
            for key, status in evidence['checks'].items():
                candidate_section += '<li>' + tr('build_field_' + key) + ': ' + tr('build_check_' + status) + '</li>'
            candidate_section += '</ul>'
            observation = evidence.get('claim', {}).get('gradle_observation')
            if observation:
                candidate_section += '<h4>' + tr('report_gradle_observation') + '</h4><p>' + tr('report_gradle_observation_limits') + '</p><ul>'
                for key in ('compile_task', 'package_task', 'baseline_sha256'):
                    candidate_section += '<li><code>' + esc(observation[key]) + '</code></li>'
                candidate_section += '</ul>'
        candidate_headers = headers.replace(tr('report_rows'), tr('report_kotlin_candidates'), 1)
        candidate_section += candidate_headers + ''.join(map(row, candidates['rows'])) + '</tbody></table>'
    return head + summary + headers + ''.join(map(row, report['rows'])) + '</tbody></table>' + candidate_section + '<h2>' + tr('report_unknown') + '</h2><table><thead><tr><th scope="col">' + tr('report_left') + '</th><th scope="col">' + tr('report_right') + '</th></tr></thead><tbody><tr><td>' + cell(report['uncomparable']['left']) + '</td><td>' + cell(report['uncomparable']['right']) + '</td></tr></tbody></table></html>'

def render_html(report, catalog=None, language='en', fallback='en'):
    """Локализуем представление отдельно от вычисления сравнения."""
    if catalog is None:
        catalog = Catalog(Path(__file__).parent.parent / 'locales')
    return render_comparison_html(report, lambda key: catalog.text(key, language, fallback), language)
