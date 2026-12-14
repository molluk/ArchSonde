# SPDX-License-Identifier: GPL-3.0-only
"""Компактный офлайн-граф истории: топологические строки и дорожки родителей."""
import base64
import hashlib
from html import escape
from archsonde.integrations.git_history import HASH, MAX_COMMITS

SEARCH_SCRIPT = """(()=>{const q=document.getElementById('history-search'),count=document.getElementById('history-count'),rows=Array.from(document.querySelectorAll('tbody tr'));const update=()=>{const value=q.value.trim().toLocaleLowerCase();let n=0;for(const row of rows){const match=row.textContent.toLocaleLowerCase().includes(value);row.classList.toggle('match',!!value&&match);row.classList.toggle('dim',!!value&&!match);if(match)n++;}count.textContent=n+' / '+rows.length;};q.addEventListener('input',update);update();})();"""

COLORS=('#4677bd','#a56738','#458b74','#9364a7','#ad5166','#758148')


def history_layout(graph):
    """Дорожки активных родителей, без выдуманных рёбер между коммитами."""
    nodes=graph['nodes']; edges=graph['edges']
    if len(nodes)>MAX_COMMITS or len(edges)>10000:
        raise ValueError('History graph budget exceeded')
    ids={n['id']:i for i,n in enumerate(nodes)}
    if len(ids)!=len(nodes) or any(n.get('kind')!='git_commit' or not isinstance(n['id'],str)
                                  or not HASH.fullmatch(n['id']) or n.get('git_commit')!=n['id']
                                  or type(n.get('git_order')) is not int or n['git_order']!=i+1
                                  or type(n.get('git_omitted_parents')) is not int or n['git_omitted_parents']<0
                                  for i,n in enumerate(nodes)):
        raise ValueError('Invalid history nodes')
    if any(e.get('kind')!='git_history_parent' or e['source'] not in ids or e['target'] not in ids
           or ids[e['source']]>=ids[e['target']] for e in edges):
        raise ValueError('Invalid history parent edge')
    parents={n['id']:[] for n in nodes}
    for e in edges:
        parents[e['source']].append(e['target'])
    active=[]; rows=[]; width=1
    for n in nodes:
        commit=n['id']
        if commit not in active:
            if None in active:active[active.index(None)]=commit
            else:active.append(commit)
        before=list(active);lane=active.index(commit);active[lane]=None
        connections=[]
        for parent in parents[commit]:
            if parent not in active:
                if None in active:active[active.index(None)]=parent
                else:active.append(parent)
            connections.append((lane,active.index(parent)))
        for i,other in enumerate(before):
            if other is not None and other!=commit:connections.append((i,active.index(other)))
        while active and active[-1] is None:active.pop()
        width=max(width,len(before),len(active));rows.append((lane,connections,before))
    return width,rows


def render_history(graph,tr=str,language='en'):
    """Содержимое коммитов экранируется; CSP разрешает только фиксированный поиск."""
    label=lambda key:escape(tr('history_'+key))
    esc=lambda value:escape(str(value))
    width,layout=history_layout(graph);w=20*width+20;records=[]
    if sum(len(connections) for _,connections,_ in layout)>100000:
        raise ValueError('History layout budget exceeded')
    digest=base64.b64encode(hashlib.sha256(SEARCH_SCRIPT.encode('utf-8')).digest()).decode('ascii')
    scope=graph.get('history_scope','revision')
    if scope not in {'revision','local_branches','first_parent_renames'}:
        raise ValueError('Invalid history scope')
    roots=graph.get('history_roots',[])
    if not isinstance(roots,list) or len(roots)>128 or any(not isinstance(t,dict) or not isinstance(t.get('ref'),str) or not isinstance(t.get('revision'),str) or not HASH.fullmatch(t['revision']) for t in roots):
        raise ValueError('Invalid history roots')
    tips=('<details><summary>'+label('roots')+' ('+str(len(roots))+')</summary><ul>'+''.join('<li>'+esc(t['ref'])+' · <code>'+esc(t['revision'])+'</code></li>' for t in roots)+'</ul></details>') if roots else ''
    revision=graph.get('revision')
    revision_label='<code>'+esc(revision[:12])+'</code>' if isinstance(revision,str) else label('all_local_branches')
    incoming={e['target'] for e in graph['edges'] if e['kind']=='git_history_parent'}
    for n,(lane,connections,_) in zip(graph['nodes'],layout):
        x=lambda i:20*i+10
        lines=[]
        for i,j in connections:
            y=20 if i==lane else 0
            lines.append(f'<path d="M{x(i)} {y} C{x(i)} 32 {x(j)} 32 {x(j)} 40" stroke="{COLORS[j%len(COLORS)]}"/>')
        if n['id'] in incoming:
            lines.append(f'<path d="M{x(lane)} 0 V20" stroke="{COLORS[lane%len(COLORS)]}"/>')
        lines.append(f'<circle cx="{x(lane)}" cy="20" r="5" fill="{COLORS[lane%len(COLORS)]}" stroke="none"/>')
        svg=f'<svg width="{w}" height="40" viewBox="0 0 {w} 40" preserveAspectRatio="none" aria-hidden="true" fill="none" stroke-width="2">'+''.join(lines)+'</svg>'
        details=f'<details><summary>{esc(n["git_subject"]) or esc(n["git_commit"][:12])}</summary><code>{esc(n["git_commit"])}</code><pre>{esc(n["git_body"])}</pre><small>{label("author_date")}: {esc(n["git_author_date"])} · {label("omitted")}: {n["git_omitted_parents"]}</small></details>'
        if scope=='first_parent_renames':
            changed=esc(n.get('git_change_status',''))+' · '+esc(n.get('path',''))
            if n.get('git_previous_path'):
                changed=esc(n['git_change_status'])+' · '+esc(n['git_previous_path'])+' → '+esc(n.get('path',''))
            details+='<small class="path">'+changed+'</small>'
        if n.get('git_text_truncated'):
            details += '<small>'+label('text_truncated')+'</small>'
        records.append(f'<tr><td class="lanes" style="min-width:{w}px;width:{w}px">{svg}</td><td>{n["git_order"]}</td><td><code>{esc(n["git_commit"][:12])}</code></td><td>{details}</td><td>{esc(n["git_author"])}</td><td><time>{esc(n["git_commit_date"])}</time></td><td>{esc(n["git_refs"])}</td></tr>')
    return ('<!doctype html><html lang="'+esc(language)+'"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; script-src \'sha256-'+digest+'\'"><title>'+label('title')+'</title><style>body{font:14px system-ui,sans-serif;margin:24px;color:#26313c;background:#f6f7f9}h1{font-size:22px;margin-bottom:8px}table{border-collapse:collapse;width:100%;background:white;text-align:left}th,td{padding:8px;border-bottom:1px solid #e3e6eb;vertical-align:top}th{position:sticky;top:0;background:#e9edf2}tbody tr{height:40px}td.lanes{padding:0;line-height:0;position:relative}td.lanes svg{display:block;position:absolute;top:0;left:0;width:100%;height:100%}code,time{white-space:nowrap}pre{white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer;font-weight:500}td{overflow-wrap:anywhere}small{color:#53616e}header p{max-width:1000px}.wrap{overflow:auto}.path{display:block;margin-top:5px}tr.match td:not(.lanes){background:#e7f0fc}tr.dim td:not(.lanes){opacity:.45}.search{display:flex;gap:8px;align-items:center;margin:12px 0}.search input{min-width:12em;padding:6px}</style></head><body><header><h1>'+label('title')+'</h1><p><code>'+esc(graph['history_path'])+'</code> · '+esc(graph['history_ref'])+' · '+revision_label+' · '+str(len(records))+'</p><p>'+label('projection_'+scope)+'</p>'+tips+(' <p>'+label('partial')+'</p>' if not graph['complete'] else '')+'<div class="search"><label for="history-search">'+label('search')+'</label><input id="history-search" type="search"><span id="history-count" role="status"></span></div></header><div class="wrap"><table><thead><tr>'+''.join('<th>'+label(k)+'</th>' for k in ('graph','number','commit','subject','author','date','refs'))+'</tr></thead><tbody>'+''.join(records)+'</tbody></table></div><script>'+SEARCH_SCRIPT+'</script></body></html>')
