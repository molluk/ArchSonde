# SPDX-License-Identifier: GPL-3.0-only
"""Автономный unified diff: ни скриптов, ни сетевых ресурсов."""
from html import escape


def render_diff(graph,tr=str,language='en'):
    esc=lambda v:escape(str(v))
    label=lambda key:esc(tr('diff_'+key))
    if graph.get('analysis')!='git_file_diff':raise ValueError('Select a file diff snapshot')
    rows=[]
    for h in graph['nodes']:
        rows.append('<tr class="hunk"><td colspan="4">@@ -'+esc(h['git_diff_old_start'])+','+esc(h['git_diff_old_count'])+' +'+esc(h['git_diff_new_start'])+','+esc(h['git_diff_new_count'])+' @@</td></tr>')
        for r in h.get('git_diff_rows',[]):
            kind=r['kind']
            if kind not in {'add','delete','context'}:raise ValueError('Invalid diff row')
            rows.append('<tr class="'+kind+'"><td>'+esc(r['old_line'] if r['old_line'] is not None else '')+'</td><td>'+esc(r['new_line'] if r['new_line'] is not None else '')+'</td><td>'+{'add':'+','delete':'−','context':' '}[kind]+'</td><td><pre>'+esc(r['text'])+'</pre></td></tr>')
            if r.get('no_newline'):rows.append('<tr><td colspan="4" class="note">'+label('no_newline')+'</td></tr>')
    notice=label('binary') if not graph['git_diff_text'] else label('metadata') if not graph['git_diff_content'] else ''
    return ('<!doctype html><html lang="'+esc(language)+'"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>'+label('title')+'</title><style>body{font:14px system-ui,sans-serif;background:#f6f7f9;color:#27313c;margin:24px}h1{font-size:22px}code,pre{font-family:monospace}pre{margin:0;white-space:pre-wrap;overflow-wrap:anywhere;tab-size:4}table{border-collapse:collapse;width:100%;background:#fff}td{padding:3px 8px;vertical-align:top}td:nth-child(-n+3){width:1%;white-space:nowrap;color:#54616d;font-family:monospace;text-align:right}.hunk{background:#e5ebf5}.add{background:#e2f4e7}.delete{background:#fbe6e6}.note{color:#677380;font-style:italic}.wrap{overflow:auto}header{margin-bottom:20px}</style></head><body><header><h1>'+label('title')+'</h1><p><code>'+esc(graph['git_diff_old_path'])+'</code> → <code>'+esc(graph['git_diff_path'])+'</code></p><p><code>'+esc(graph['git_diff_before'])+'</code> → <code>'+esc(graph['git_diff_after'])+'</code></p><p>'+label(graph['git_diff_status'])+' · +'+esc(graph['git_diff_added'] if graph['git_diff_added'] is not None else '?')+' / −'+esc(graph['git_diff_deleted'] if graph['git_diff_deleted'] is not None else '?')+'</p><p>'+notice+'</p></header><div class="wrap"><table><thead><tr><th>'+label('old')+'</th><th>'+label('new')+'</th><th></th><th>'+label('line')+'</th></tr></thead><tbody>'+''.join(rows)+'</tbody></table></div></body></html>')
