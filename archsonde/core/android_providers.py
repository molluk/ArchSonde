# SPDX-License-Identifier: GPL-3.0-only
"""Кандидаты обращений ContentResolver: только authority, без пути и данных URI."""
from collections import Counter, defaultdict
import re
from urllib.parse import urlsplit
from archsonde.core.android_constants import argument

APIS = frozenset({'query','insert','bulkInsert','update','delete','getType',
                  'openInputStream','openOutputStream','openFileDescriptor','call'})
AUTHORITY = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,159}\Z')
OWNER = 'Landroid/content/ContentResolver;'


def provider_requests(tokens, resolver=None):
    """Распознаём только прямой первый аргумент Uri.parse(...), не произвольный URI."""
    ts = [t for t in tokens if t.kind != 'newline']
    for i,t in enumerate(ts):
        if t.kind != 'identifier' or t.value not in APIS or i < 2:
            continue
        if ts[i-1].kind != 'symbol' or ts[i-1].value != '.':
            continue
        prefix = ts[i+1:i+6]
        if len(prefix)!=5 or [p.value for p in prefix[:4]] != ['(','Uri','.','parse'] or prefix[4].value!='(':
            continue
        r = argument(ts,i+6,resolver)
        if r is None:
            continue
        raw,end,meta = r
        if end+1>=len(ts) or ts[end].kind!='symbol' or ts[end].value!=')' or ts[end+1].kind!='symbol' or ts[end+1].value not in {',',')'}:
            continue
        try:
            uri=urlsplit(raw)
            if not raw.startswith('content://') or not AUTHORITY.fullmatch(uri.netloc):
                continue
        except ValueError:
            continue
        yield dict(android_api=t.value,android_provider_authority=uri.netloc,
                   android_provider_parse_line=prefix[3].line,line=t.line,**meta)


def attach_provider_links(graph,max_edges=100000):
    """Квалифицированный API и точный authority; не доказательство доступа."""
    nodes={n['id']:dict(n) for n in graph['nodes']}
    edges=list(graph['edges'])
    authorities,calls,parses,requests=(defaultdict(list) for _ in range(4))
    counts=Counter()
    for n in nodes.values():
        if n.get('kind')=='android_component' and n.get('android_component_type')=='provider' and n.get('source_set')=='main':
            raw=n.get('android_authorities','')
            if isinstance(raw,str):
                for authority in set(raw.split(';')):
                    if AUTHORITY.fullmatch(authority):
                        authorities[authority].append(n)
        elif n.get('kind')=='android_provider_request':
            requests[(n.get('project_id'),n.get('path'),n.get('line'),n.get('android_api'))].append(n)
    for e in edges:
        if e['kind'] not in {'calls','candidate_call','unresolved_call'}:
            continue
        source,target=nodes[e['source']],nodes[e['target']]
        if (source.get('kind')!='method' or target.get('kind')!='method_reference'
                or not source.get('project_id') or source.get('project_id')!=target.get('project_id')
                or source.get('path')!=e.get('path') or type(e.get('line')) is not int):
            continue
        key=(source['project_id'],e['path'],e['line'])
        api=target.get('jvm_name')
        if (target.get('jvm_descriptor')==OWNER and api in APIS
                and str(target.get('jvm_signature','')).startswith('(Landroid/net/Uri;')):
            calls[(*key,api)].append(source['id'])
        elif (target.get('jvm_descriptor')=='Landroid/net/Uri;' and api=='parse'
              and target.get('jvm_signature')=='(Ljava/lang/String;)Landroid/net/Uri;'):
            parses[key].append(source['id'])
        elif not target.get('jvm_descriptor') and e.get('resolution')=='unindexed_target':
            name=target.get('name','')
            if isinstance(name,str) and name.startswith('android.content.ContentResolver.') and name.rsplit('.',1)[-1] in APIS:
                calls[(*key,name.rsplit('.',1)[-1])].append(source['id'])
            elif name=='android.net.Uri.parse':
                parses[key].append(source['id'])
    def add(source,target,kind,status):
        if len(edges)>=max_edges:
            return False
        edges.append(dict(source=source,target=target,kind=kind,evidence='inferred',
                          analyzer='workspace_android_provider',resolution=status))
        return True
    for key,group in requests.items():
        owners=calls.get(key,[])
        for n in group:
            parse=parses.get((key[0],key[1],n.get('android_provider_parse_line')),[])
            if len(group)!=1 or len(owners)>1 or len(parse)>1:
                status='ambiguous_api'
            elif len(owners)!=1 or parse!=owners:
                status='unmatched_api'
            else:
                status='api_candidate' if add(owners[0],n['id'],'interaction_android_provider_request','same_method_qualified_calls') else 'budget_exceeded'
            n['android_provider_api_status']=status
            matches=authorities.get(n.get('android_provider_authority'),[])
            n['android_provider_match_count']=len(matches)
            if status!='api_candidate':
                link='unverified_api'
            elif not matches:
                link='unmatched_authority'
            elif len(matches)>1:
                link='ambiguous_authority'
            else:
                target=matches[0]
                if target.get('project_id')==n.get('project_id'):
                    link='same_project'
                elif not target.get('project_id'):
                    link='unmatched_authority'
                else:
                    # exported=false does not exclude URI grants; access is not resolved here.
                    link='provider_candidate' if add(n['id'],target['id'],'interaction_android_content_provider','authority_candidate_access_unverified') else 'budget_exceeded'
            n['android_provider_link_status']=link
            counts[link]+=1
    return dict(graph,nodes=list(nodes.values()),edges=edges,android_provider_links=dict(sorted(counts.items())),
                limitations=[*graph.get('limitations',[]),
                    'ContentResolver candidates require direct Uri.parse and matching qualified calls; literal main-manifest authority only; permissions, URI grants, paths, variants and runtime access unverified'])
