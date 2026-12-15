# SPDX-License-Identifier: GPL-3.0-only
"""Conservative screen declaration and layout-use links over unified source snapshots."""
from collections import Counter, defaultdict
from pathlib import PurePosixPath
import re

ANALYZER='android_screen_links'
MAX_EDGES=100000
FQ=re.compile(r'[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)+\Z')
DESC=re.compile(r'L(?:[A-Za-z_$][A-Za-z0-9_$]*/)+[A-Za-z_$][A-Za-z0-9_$]*;\Z')
CID=re.compile(r'(?:[A-Za-z_$][A-Za-z0-9_$]*/)+[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*\Z')
API={
    ('Landroid/app/Activity;','setContentView','(I)V'):'setContentView',
    ('Landroidx/appcompat/app/AppCompatActivity;','setContentView','(I)V'):'setContentView',
    ('Landroid/view/LayoutInflater;','inflate','(ILandroid/view/ViewGroup;)Landroid/view/View;'):'inflate',
    ('Landroid/view/LayoutInflater;','inflate','(ILandroid/view/ViewGroup;Z)Landroid/view/View;'):'inflate',
}


def descriptor(n):
    d=n.get('jvm_descriptor')
    if n.get('jvm_identity_evidence') in {'javac_exact','k1_conservative'} and isinstance(d,str) and DESC.fullmatch(d):
        return d
    cid=n.get('kotlin_class_id')
    if (n.get('kotlin_symbol_evidence')=='fir_qualified_name' and n.get('kotlin_class_shape')=='reference'
            and isinstance(cid,str) and CID.fullmatch(cid)):
        package,_,name=cid.rpartition('/')
        return 'L'+package+'/'+name.replace('.','$')+';'
    return None


def scope(file,module):
    path=file.get('path')
    base=module.get('path')
    if not isinstance(path,str) or not isinstance(base,str):
        return None
    try:
        parts=PurePosixPath(path).relative_to(PurePosixPath(base)).parts
    except ValueError:
        return None
    if len(parts)<4 or parts[0]!='src' or parts[2] not in {'java','kotlin'}:
        return None
    return parts[1]


def attach_screen_links(graph):
    if graph.get('analysis')!='unified_source':
        return graph
    if 'android_screen_links' in graph:
        return graph
    nodes={n['id']:dict(n) for n in graph['nodes']}
    edges=list(graph['edges'])
    declarations=[n for n in nodes.values() if n.get('kind') in {'android_fragment_slot','android_navigation_destination'} or
                  (n.get('kind')=='android_component' and n.get('android_component_type')=='activity')]
    uses=[n for n in nodes.values() if n.get('kind')=='android_layout_use']
    if not declarations and not uses:
        return graph
    clean={c['analysis'] for c in graph.get('components',[]) if c.get('compiler_clean') is True}
    file_modules,method_owners=defaultdict(set),defaultdict(set)
    for e in edges:
        if e['kind']!='contains':
            continue
        a,b=nodes[e['source']],nodes[e['target']]
        if a.get('kind')=='module_candidate' and b.get('kind')=='file':
            file_modules[b['id']].add(a['id'])
        elif a.get('kind')=='class' and b.get('kind')=='method':
            method_owners[b['id']].add(a['id'])
    files=defaultdict(list)
    for n in nodes.values():
        if n.get('kind')=='file':
            files[n.get('path')].append(n)
    def class_scope(n):
        fs=files.get(n.get('path'),[])
        if len(fs)!=1 or fs[0].get('semantic_analysis')!=n.get('source_analysis'):
            return None
        ms=file_modules[fs[0]['id']]
        if len(ms)!=1:
            return None
        module=next(iter(ms))
        ss=scope(fs[0],nodes[module])
        return (module,ss) if ss else None
    classes=defaultdict(list)
    class_scopes={}
    for n in nodes.values():
        if n.get('kind')!='class' or n.get('source_analysis') not in clean:
            continue
        ctx=class_scope(n)
        if ctx:
            class_scopes[n['id']]=ctx
            d=descriptor(n)
            if d:
                classes[(ctx[0],d)].append((ctx[1],n))
    counts=Counter()
    def add(a,b,kind,resolution):
        if len(edges)>=MAX_EDGES:
            return False
        e=dict(source=a['id'],target=b['id'],kind=kind,evidence='inferred',
               analyzer=ANALYZER,resolution=resolution,path=a.get('path'))
        if type(a.get('line')) is int:
            e['line']=a['line']
        edges.append(e)
        return True
    for n in declarations:
        name=n.get({'android_fragment_slot':'android_fragment_class','android_navigation_destination':'android_nav_class'}.get(n['kind'],'android_component_class'))
        module,ss=n.get('module_id'),n.get('source_set')
        status='unresolved_name'
        if isinstance(name,str) and FQ.fullmatch(name) and module and ss:
            candidates=[c for source_set,c in classes.get((module,'L'+name.replace('.','/')+';'),())
                        if source_set in {ss,'main'}]
            status='ambiguous_class' if len(candidates)>1 else 'unmatched_class'
            if len(candidates)==1:
                status='class_candidate' if add(n,candidates[0],'candidate_screen_class',
                        'same_module_source_set_class_identity') else 'budget_exceeded'
        n['android_screen_class_status']=status
        counts[status]+=1
    # A lexical use and one exact semantic call must agree on source file, line and API.
    # FIR external callable IDs alone do not establish the int overload.
    call_index=defaultdict(list)
    for e in graph['edges']:
        if e.get('kind') not in {'calls','candidate_call'} or e.get('evidence')=='unresolved':
            continue
        method,target=nodes[e['source']],nodes[e['target']]
        if (method.get('kind')!='method' or target.get('kind')!='method_reference' or
                method.get('source_analysis') not in clean or target.get('source_analysis')!=method.get('source_analysis') or
                target.get('jvm_identity_evidence') not in {'javac_exact','k1_conservative'} or
                e.get('path')!=method.get('path') or type(e.get('line')) is not int):
            continue
        api=API.get((target.get('jvm_descriptor'),target.get('jvm_name'),target.get('jvm_signature')))
        if api:
            call_index[(e['path'],e['line'],api)].append(method)
    use_index=defaultdict(list)
    for n in uses:
        use_index[(n.get('path'),n.get('line'),n.get('android_screen_api'))].append(n)
    semantic_keys={(n.get('path'),n.get('line'),n.get('android_screen_api')) for n in nodes.values()
                   if n.get('kind')=='android_semantic_layout_use' and n.get('source_analysis') in clean
                   and n.get('android_screen_symbol_evidence') in {'javac_exact_screen_call','fir_android_api_shape'}}
    for key,group in use_index.items():
        matches=call_index.get(key,[])
        status='unmatched_call'
        if key in semantic_keys:
            status='superseded_semantic'
        elif len(group)!=1 or len(matches)>1:
            status='ambiguous_call'
        elif len(matches)==1:
            n=group[0]
            owner_ids=method_owners[matches[0]['id']]
            if len(owner_ids)==1:
                owner=nodes[next(iter(owner_ids))]
                if class_scopes.get(owner['id'])==(n.get('module_id'),n.get('source_set')):
                    status='owner_candidate' if add(n,owner,'candidate_screen_use_owner',
                        'unique_same_line_exact_api') else 'budget_exceeded'
                    # The forward edge is for screen-tree traversal; original call is preserved.
                    if status=='owner_candidate':
                        edges[-1]=dict(edges[-1],source=owner['id'],target=n['id'])
        for n in group:
            n['android_screen_owner_status']=status
            counts[status]+=1
    return dict(graph,nodes=list(nodes.values()),edges=edges,android_screen_links=dict(counts),
                limitations=[*graph.get('limitations',[]),
                    'Screen links are inferred from unique same-module class identity and same-line exact Android API candidates on clean compiler snapshots. Class subtype, R owner, effective variant, runtime ownership and snapshot equivalence unverified; cross-module/custom roots not inferred; attributed FIR layout calls are handled separately.'])
