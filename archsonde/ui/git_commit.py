# SPDX-License-Identifier: GPL-3.0-only
"""Локальный список файлов коммита и точные входы для сравнения."""
from html import escape


def render_commit_files(graph,tr=str,language='en'):
    if graph.get('analysis')!='git_commit_files' or len(graph['nodes'])>2000:
        raise ValueError('Invalid commit files snapshot')
    esc=lambda v:escape(str(v))
    label=lambda k:esc(tr('commit_files_'+k))
    rows=[];parent=graph.get('git_commit_parent')
    for n in graph['nodes']:
        if n.get('kind')!='git_commit_file':raise ValueError('Invalid commit file node')
        old,new=n.get('git_file_old_path'),n.get('git_file_new_path')
        ready=bool(parent and n.get('git_file_diff_candidate'))
        details=('<details><summary>'+label('diff_input')+'</summary><dl><dt>'+label('before')+'</dt><dd><code>'+esc(parent)+'</code></dd><dt>'+label('after')+'</dt><dd><code>'+esc(graph['revision'])+'</code></dd><dt>'+label('old_path')+'</dt><dd><code>'+esc(old or new)+'</code></dd><dt>'+label('new_path')+'</dt><dd><code>'+esc(new or old)+'</code></dd></dl></details>') if ready else label('diff_unavailable')
        rows.append('<tr><td>'+esc(n['git_change_status'])+'</td><td><code>'+esc(old or '—')+'</code></td><td><code>'+esc(new or '—')+'</code></td><td>'+esc(n['git_file_old_mode'])+' → '+esc(n['git_file_new_mode'])+'</td><td>'+details+'</td></tr>')
    parents='<ol>'+''.join('<li><code>'+esc(p)+'</code></li>' for p in graph['git_commit_parents'])+'</ol>'
    return ('<!doctype html><html lang="'+esc(language)+'"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>'+label('title')+'</title><style>body{font:14px system-ui,sans-serif;background:#f6f7f9;color:#27313c;margin:24px}table{border-collapse:collapse;width:100%;background:white;text-align:left}th,td{padding:8px;border-bottom:1px solid #ddd;vertical-align:top;overflow-wrap:anywhere}th{background:#e9edf2}code{font-family:monospace}dd{margin:0 0 6px}summary{cursor:pointer}h1{font-size:22px}.wrap{overflow:auto}</style></head><body><h1>'+label('title')+'</h1><p><code>'+esc(graph['revision'])+'</code> · '+esc(graph['git_subject'])+'</p><p>'+esc(graph['git_author'])+' · '+esc(graph['git_commit_date'])+'</p><p>'+label('before')+': <code>'+esc(parent or label('root'))+'</code></p><details><summary>'+label('parents')+'</summary>'+parents+'</details><p>'+esc(len(rows))+' / '+esc(graph['git_commit_file_count'])+(' · '+label('partial') if not graph['complete'] else '')+'</p><div class="wrap"><table><thead><tr>'+''.join('<th>'+label(k)+'</th>' for k in ('status','old_path','new_path','mode','diff_input'))+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div></body></html>')
