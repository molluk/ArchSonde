# SPDX-License-Identifier: GPL-3.0-only
"""Локальная таблица изменений архитектуры; не интерпретирует данные как HTML."""
from html import escape

from archsonde.core.revision_delta import MAX_OUTPUT, STATUSES, canonical


def render_delta(graph, text, language='en'):
    """Сохраняем оба ID, точные координаты и статусы; никаких внешних ресурсов."""
    if graph.get('analysis') != 'revision_delta' or graph.get('schema_version') != 1:
        raise ValueError('Expected revision delta snapshot')
    if len(graph['nodes']) > 50000 or len(graph['edges']) > 100000 or len(canonical(graph)) > MAX_OUTPUT:
        raise ValueError('Revision delta report budget exceeded')
    nodes = {n['id']: n for n in graph['nodes']}
    if len(nodes) != len(graph['nodes']) or any(e['source'] not in nodes or e['target'] not in nodes for e in graph['edges']):
        raise ValueError('Invalid revision delta graph')

    def esc(v):
        return escape(str(v if v is not None else '—'))

    def tr(k):
        return esc(text(k))

    def cell(value):
        return '<td>' + esc(value) + '</td>'

    def status(v):
        if v not in STATUSES:
            raise ValueError('Invalid delta status')
        return '<td class="' + v + '">' + tr('delta_' + v) + '</td>'

    def table(title, keys, rows):
        return ('<h2>' + tr(title) + '</h2><table><thead><tr>' +
                ''.join('<th scope="col">' + tr(k) + '</th>' for k in keys) +
                '</tr></thead><tbody>' + ''.join('<tr>' + row + '</tr>' for row in rows) + '</tbody></table>')

    def location(n, side):
        prefix = 'delta_' + side + '_'
        return ' · '.join(str(n[prefix+k]) for k in ('id','path','line') if prefix+k in n) or '—'

    summary = ''.join('<p>' + tr('delta_' + side) + ': <code>' + esc(graph.get('delta_' + side)) +
                      '</code> · SHA-256 <code>' + esc(graph.get('delta_' + side + '_sha256')) + '</code></p>'
                      for side in ('before','after'))
    summary += '<p>' + tr('delta_analysis') + ': ' + esc(graph.get('delta_analysis')) + '</p>'
    for key in ('delta_before_unknown','delta_after_unknown','delta_ambiguous_identities',
                'delta_before_skipped_edges','delta_after_skipped_edges','delta_before_clean',
                'delta_after_clean','delta_before_complete','delta_after_complete'):
        summary += '<p>' + tr(key) + ': ' + esc(graph.get(key)) + '</p>'
    for key in ('delta_node_counts','delta_edge_counts'):
        summary += '<p>' + tr(key) + ': ' + ' · '.join(
            tr('delta_' + s) + ' ' + esc(graph.get(key, {}).get(s, 0)) for s in STATUSES) + '</p>'
    node_rows = (status(n['delta_status']) + cell(n['kind']) + cell(n.get('delta_identity')) +
                 cell(location(n,'before')) + cell(location(n,'after')) for n in graph['nodes'])
    edge_rows = (status(e['delta_status']) + cell(e['kind']) +
                 cell(nodes[e['source']].get('delta_identity')) + cell(nodes[e['target']].get('delta_identity')) +
                 cell(' · '.join(str(e[k]) for k in ('evidence','configuration','variant_scope','dependency_bucket','resolution') if k in e)) +
                 cell(e['delta_before_count']) + cell(e['delta_after_count']) for e in graph['edges'])
    return ('<!doctype html><html lang="' + esc(language) + '"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            '<title>' + tr('delta_title') + '</title><style>'
            'body{font:1rem system-ui;margin:1.25rem;color-scheme:light dark;line-height:1.5}'
            'table{width:100%;border-collapse:collapse;table-layout:fixed}th,td{border:1px solid #888;padding:.5rem;'
            'vertical-align:top;overflow-wrap:anywhere;text-align:left}p{overflow-wrap:anywhere}'
            '.before_only{color:#bc5050;font-weight:bold}.after_only{color:#318653;font-weight:bold}'
            '.changed{color:#ad8000;font-weight:bold}</style><h1>' + tr('delta_title') +
            '</h1><p>' + tr('delta_limits') + '</p>' + summary +
            table('delta_nodes', ('delta_status','delta_kind','delta_identity','delta_before','delta_after'), node_rows) +
            table('delta_edges', ('delta_status','delta_kind','delta_source','delta_target','delta_evidence','delta_before','delta_after'), edge_rows) +
            '</html>')
