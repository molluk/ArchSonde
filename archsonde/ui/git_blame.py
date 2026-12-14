# SPDX-License-Identifier: GPL-3.0-only
"""Локальная таблица Git Blame без внешних ресурсов."""
from html import escape
from archsonde.integrations.git_history import HASH
from archsonde.integrations.git_diff import MAX_LINES


def render_blame(graph,tr=str,language='en'):
    esc=lambda v:escape(str(v));label=lambda k:esc(tr('blame_'+k))
    if graph.get('analysis')!='git_file_blame':raise ValueError('Select a file blame snapshot')
    total=graph['git_blame_total_lines']
    if type(total) is not int or not 0<=total<=MAX_LINES or len(graph['nodes'])>MAX_LINES:raise ValueError('Invalid blame budget')
    rows=[];expected=1
    for n in graph['nodes']:
        start,end,count=(n[k] for k in ('git_blame_start','git_blame_end','git_blame_count'))
        sha=n['git_commit']
        if any(type(v) is not int for v in (start,end,count)) or start!=expected or end!=start+count-1 or count<1 or end>total or not isinstance(sha,str) or not HASH.fullmatch(sha):raise ValueError('Invalid blame range')
        expected=end+1;lines=n.get('git_blame_lines',[])
        if not isinstance(lines,list) or (graph['git_blame_content'] and len(lines)!=count) or (not graph['git_blame_content'] and lines):raise ValueError('Invalid blame content')
        origin=esc(n['git_blame_origin_path'])+' : '+esc(n['git_blame_origin_line'])
        commit='<details><summary><code>'+esc(sha[:12])+'</code> '+esc(n['git_subject'])+'</summary><code>'+esc(sha)+'</code><p>'+origin+'</p></details>'
        if n.get('git_blame_boundary'):commit+='<small>'+label('boundary')+'</small>'
        source=''.join('<div class="line"><span>'+str(start+i)+'</span><pre>'+esc(s)+'</pre></div>' for i,s in enumerate(lines))
        rows.append('<tr><td>'+str(start)+(('–'+str(end)) if start!=end else '')+'</td><td>'+commit+'</td><td>'+esc(n['git_author'])+'</td><td><time>'+esc(n['git_author_date'])+'</time></td><td>'+source+'</td></tr>')
    if expected!=total+1:raise ValueError('Incomplete blame coverage')
    return ('<!doctype html><html lang="'+esc(language)+'"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>'+label('title')+'</title><style>body{font:14px system-ui,sans-serif;margin:24px;background:#f6f7f9;color:#27313c}h1{font-size:22px}table{border-collapse:collapse;width:100%;background:white;text-align:left}td,th{padding:8px;vertical-align:top;border-bottom:1px solid #e0e4e9}th{position:sticky;top:0;background:#e5eaf1}code,time{white-space:nowrap}summary{cursor:pointer}.line{display:flex;gap:12px;align-items:baseline}.line span{color:#687482;text-align:right;min-width:3em}pre{white-space:pre-wrap;overflow-wrap:anywhere;margin:0;tab-size:4}small{color:#6c7784}.wrap{overflow:auto}</style></head><body><h1>'+label('title')+'</h1><p><code>'+esc(graph['git_blame_path'])+'</code> · <code>'+esc(graph['revision'])+'</code> · '+str(total)+' '+label('lines')+'</p><p>'+label('notice')+'</p>'+('<p>'+label('partial')+'</p>' if not graph['complete'] else '')+('<p>'+label('metadata')+'</p>' if not graph['git_blame_content'] else '')+'<div class="wrap"><table><thead><tr>'+''.join('<th>'+label(k)+'</th>' for k in ('range','commit','author','date','source'))+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div></body></html>')
