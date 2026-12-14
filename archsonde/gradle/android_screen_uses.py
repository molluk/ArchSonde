# SPDX-License-Identifier: GPL-3.0-only
"""Bounded lexical layout-use candidates; no resource symbol resolution."""
from collections import defaultdict
from pathlib import Path, PurePosixPath
import re

RESOURCE=re.compile(r'[a-z][a-z0-9_]*\Z')
MAX_FILE=1024*1024
MAX_READ=16*1024*1024
MAX_NODES=50000
MAX_EDGES=100000
MAX_VARIANTS=32
ANALYZER='android_screen_literals'


def layout_uses(tokens):
    # Require the complete first literal-shaped argument on the API line.
    ts=[t for t in tokens if t.kind!='newline']
    for i,t in enumerate(ts):
        if t.kind!='identifier' or t.value not in {'setContentView','inflate'}:
            continue
        if i+7>=len(ts):
            continue
        if i and ts[i-1].value in {'`',':'}:
            continue
        group=ts[i:i+8]
        if any(x.line!=t.line for x in group):
            continue
        if [x.value for x in group[1:6]]!=['(','R','.','layout','.']:
            continue
        if [x.kind for x in group[1:7]]!=['symbol','identifier','symbol','identifier','symbol','identifier']:
            continue
        if not RESOURCE.fullmatch(group[6].value):
            continue
        if group[7].kind!='symbol' or group[7].value!=(')' if t.value=='setContentView' else ','):
            continue
        yield t.value,group[6].value,t.line


def attach_layout_uses(graph,root,tokenize):
    nodes,edges=graph['nodes'],graph['edges']
    layouts=defaultdict(list)
    for n in nodes:
        if n.get('kind')=='android_layout':
            layouts[(n.get('module_id'),n.get('source_set'),n.get('android_layout_resource'))].append(n['id'])
    if not layouts:
        return graph
    root=Path(root).resolve(strict=True)
    index={n['id']:n for n in nodes}
    owners=defaultdict(set)
    for e in edges:
        if e['kind']=='contains' and index[e['source']].get('kind')=='module_candidate' and index[e['target']].get('kind')=='file':
            owners[e['target']].add(e['source'])
    remaining=MAX_READ
    counts=dict(uses=0,resource_candidates=0,skipped=0)
    def skip(path,reason):
        counts['skipped']+=1
        graph['diagnostics'].append(dict(kind='android_screen_use_partial',path=path,reason=reason))
    for n in sorted(index.values(),key=lambda n:n['id']):
        if n.get('kind')!='file' or len(owners[n['id']])!=1:
            continue
        rel=n['path']
        if not rel.endswith(('.java','.kt')):
            continue
        module=next(iter(owners[n['id']]))
        try:
            parts=PurePosixPath(rel).relative_to(PurePosixPath(index[module]['path'])).parts
        except ValueError:
            continue
        if len(parts)<4 or parts[0]!='src' or parts[2] not in {'java','kotlin'}:
            continue
        source_set=parts[1]
        if remaining<=0 or len(nodes)>=MAX_NODES or len(edges)>=MAX_EDGES:
            skip(rel,'budget')
            break
        path=root/rel
        try:
            if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file():
                raise ValueError('unsafe source')
            allowed=min(MAX_FILE,remaining)
            with path.open('rb') as stream:
                raw=stream.read(allowed+1)
            remaining=max(0,remaining-len(raw))
            if len(raw)>allowed:
                raise ValueError('source budget')
            text=raw.decode('utf-8-sig')
        except (OSError,ValueError):
            skip(rel,'unreadable_or_budget')
            continue
        if 'R' not in text or ('setContentView' not in text and 'inflate' not in text):
            continue
        for i,(api,resource,line) in enumerate(layout_uses(tokenize(text))):
            if len(nodes)>=MAX_NODES or len(edges)>=MAX_EDGES:
                skip(rel,'budget')
                break
            key='android_layout_use:'+rel+':'+str(i)
            candidates=sorted(set(layouts.get((module,source_set,resource),())) |
                              set(layouts.get((module,'main',resource),())))
            status='resource_candidate' if candidates else 'unmatched_resource'
            if len(candidates)>MAX_VARIANTS or len(edges)+1+len(candidates)>MAX_EDGES:
                status='budget_exceeded';candidates=[];skip(rel,'resource_budget')
            nodes.append(dict(id=key,kind='android_layout_use',name=api+' · R.layout.'+resource,
                              path=rel,line=line,evidence='inferred',analyzer=ANALYZER,
                              module_id=module,source_set=source_set,android_layout_resource=resource,
                              android_screen_api=api,android_screen_resource_status=status))
            edges.append(dict(source=n['id'],target=key,kind='contains',path=rel,line=line,
                              evidence='inferred',analyzer=ANALYZER))
            for target in candidates:
                edges.append(dict(source=key,target=target,kind='candidate_screen_layout_resource',
                                  evidence='inferred',analyzer=ANALYZER,path=rel,line=line,
                                  resolution='same_module_resource_name_R_owner_unverified'))
            counts['uses']+=1
            counts['resource_candidates']+=len(candidates)
    graph['android_screen_uses']=counts
    graph['limitations'].append('Layout-use literals: unqualified R.layout first argument, same-line only; resource owner and selected AGP variant unverified, not runtime inflation.')
    return graph
