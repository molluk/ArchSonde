# SPDX-License-Identifier: GPL-3.0-only
"""Map compiler-attributed Android screen calls to bounded local XML candidates."""
from collections import Counter, defaultdict
from archsonde.core.android_screen_links import descriptor, scope

MAX_EDGES=100000
MAX_TARGETS=32
KINDS={'android_semantic_layout_use','android_fragment_operation','android_fragment_transaction'}


def attach_attributed_screens(graph):
    if graph.get('analysis')!='unified_source' or 'android_attributed_screens' in graph:
        return graph
    calls=[n for n in graph['nodes'] if n.get('kind') in KINDS]
    if not calls:
        return graph
    nodes={n['id']:dict(n) for n in graph['nodes']};edges=list(graph['edges'])
    clean={c['analysis'] for c in graph.get('components',[]) if c.get('compiler_clean') is True}
    files={n.get('path'):n for n in nodes.values() if n.get('kind')=='file'}
    modules,owners,parents=defaultdict(set),defaultdict(set),defaultdict(set)
    for e in edges:
        if e['kind']!='contains':continue
        a,b=nodes[e['source']],nodes[e['target']]
        if a.get('kind')=='module_candidate' and b.get('kind')=='file':modules[b['id']].add(a['id'])
        elif a.get('kind')=='class' and b.get('kind')=='method':owners[b['id']].add(a['id'])
        elif a.get('kind')=='method' and b.get('kind') in KINDS:parents[b['id']].add(a['id'])
    def context(n):
        f=files.get(n.get('path'),{})
        ms=modules.get(f.get('id'),set())
        if len(ms)!=1 or f.get('semantic_analysis')!=n.get('source_analysis'):return None
        module=next(iter(ms));ss=scope(f,nodes[module])
        return (module,ss) if ss else None
    resources,classes=defaultdict(list),defaultdict(list)
    for n in nodes.values():
        kind=n.get('kind');module=n.get('module_id');ss=n.get('source_set')
        if kind=='android_layout':resources[(module,ss,'layout',n.get('android_layout_resource'))].append(n)
        elif kind in {'android_layout_element','android_fragment_slot','android_layout_include'} and n.get('android_view_id'):
            resources[(module,ss,'id',n['android_view_id'])].append(n)
        elif kind=='class' and n.get('source_analysis') in clean:
            ctx=context(n);d=descriptor(n)
            if ctx and d:classes[(ctx[0],ctx[1],d)].append(n)
    counts=Counter()
    def add(a,b,kind,resolution,call):
        if len(edges)>=MAX_EDGES:return False
        edges.append(dict(source=a['id'],target=b['id'],kind=kind,evidence='inferred',analyzer='android_attributed_screens',
                          resolution=resolution,path=call['path'],line=call['line'],offset=call['offset']))
        return True
    for original in calls:
        n=nodes[original['id']];ctx=context(n);ps=parents[n['id']]
        status='unmatched_owner'
        evidence=({'fir_direct_transaction_chain','fir_local_transaction_chain'} if n.get('source_analysis')=='kotlin_source' else {'javac_exact_transaction_chain','javac_local_transaction_chain'}) if n['kind']=='android_fragment_transaction' else (
            {'fir_android_api_shape'} if n.get('source_analysis')=='kotlin_source' else {'javac_exact_screen_call'})
        if n.get('source_analysis') not in clean or n.get('android_screen_symbol_evidence') not in evidence:
            status='unverified_call';ctx=None
        if ctx and len(ps)==1:
            m=nodes[next(iter(ps))];cs=owners[m['id']]
            if m.get('path')==n.get('path') and m.get('source_analysis')==n.get('source_analysis') and len(cs)==1:
                cls=nodes[next(iter(cs))]
                if context(cls)==ctx:
                    status='owner_candidate' if add(cls,n,'candidate_screen_use_owner','attributed_method_owner',n) else 'budget_exceeded'
        n['android_screen_owner_status']=status;counts[status]+=1
        if status!='owner_candidate':continue
        module,ss=ctx;n.update(module_id=module,source_set=ss)
        kind=n.get('android_screen_resource_kind');name=n.get('android_screen_resource_name')
        if kind:
            ns=nodes[module].get('android_namespace')
            expected='L'+ns.replace('.','/')+'/R;' if isinstance(ns,str) and ns and ns!='android' else None
            rs='opaque_resource' if not name else 'namespace_unverified'
            if name and expected and n.get('android_screen_resource_owner')==expected:
                group=[r for s in sorted({ss,'main'}) for r in resources[(module,s,kind,name)]]
                rs='resource_candidate' if group else 'unmatched_resource'
                if len(group)>MAX_TARGETS or len(edges)+len(group)>MAX_EDGES:rs='budget_exceeded'
                else:
                    for r in group:add(n,r,'candidate_screen_layout_resource' if kind=='layout' else 'candidate_screen_container','namespace_and_resource_symbol_candidate',n)
            n['android_screen_resource_status']=rs;counts[rs]+=1
        if n['kind']=='android_fragment_operation':
            fs='opaque_fragment'
            if n.get('android_screen_fragment_evidence')=='static_type':fs='static_type_only'
            elif n.get('android_screen_fragment_evidence')=='direct_new':
                group=[c for s in sorted({ss,'main'}) for c in classes[(module,s,n.get('android_screen_fragment_descriptor'))]]
                fs='ambiguous_class' if len(group)>1 else 'unmatched_class'
                if len(group)==1:fs='class_candidate' if add(n,group[0],'candidate_screen_fragment_class','direct_new_source_class_candidate',n) else 'budget_exceeded'
            n['android_screen_class_status']=fs;counts[fs]+=1
    return dict(graph,nodes=list(nodes.values()),edges=edges,android_attributed_screens=dict(counts),
                limitations=[*graph.get('limitations',[]),'Attributed Java/FIR screen calls: API and field/type symbols; FIR shape is not exact JVM identity; XML candidates require literal module namespace, not verified AGP resource table. Static fragment types are not instance identities; direct new is only a source class candidate. Direct and bounded local Java transaction chains are static evidence only; runtime hierarchy and execution unverified.'])
