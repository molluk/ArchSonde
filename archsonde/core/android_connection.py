# SPDX-License-Identifier: GPL-3.0-only
"""Типизированный Java ServiceConnection и прямые callback-кандидаты."""
from collections import Counter, defaultdict
from archsonde.core.android_binding import BIND_SIGNATURE, UNBIND_SIGNATURE
from archsonde.core.android_service import handler

CALLBACKS = {
    'onServiceConnected': '(Landroid/content/ComponentName;Landroid/os/IBinder;)V',
    'onServiceDisconnected': '(Landroid/content/ComponentName;)V',
    'onBindingDied': '(Landroid/content/ComponentName;)V',
    'onNullBinding': '(Landroid/content/ComponentName;)V',
}
CONNECTION_STATUSES = ('not_linked','unverified_dispatch','no_typed_connection',
                       'ambiguous_connection','unverified_type','no_direct_callback',
                       'ambiguous_callback','budget_exceeded','callback_candidates','type_candidate')


def attach_connection_callbacks(graph, max_edges=100000):
    """Сопоставляем только конкретный call site и класс, атрибутированные javac."""
    nodes = {n['id']: dict(n) for n in graph['nodes']}
    edges = list(graph['edges'])
    senders, calls, types, children = (defaultdict(list) for _ in range(4))
    for e in edges:
        if e['kind']=='interaction_android_dispatch':
            senders[e['target']].append(e['source'])
        elif e['kind']=='contains':
            children[e['source']].append(nodes[e['target']])
        elif e['kind']=='android_connection_type':
            types[(e['source'],e.get('path'),e.get('line'),e.get('android_connection_operation'))].append(e)
        elif e['kind']=='calls' and e.get('analyzer')=='javac' and e.get('evidence')=='resolved':
            n=nodes[e['target']]
            op=n.get('jvm_name')
            if (n.get('kind')=='method_reference'
                    and n.get('jvm_descriptor') in {'Landroid/content/Context;','Landroid/content/ContextWrapper;','Landroid/app/Activity;'}
                    and ((op=='bindService' and n.get('jvm_signature')==BIND_SIGNATURE)
                         or (op=='unbindService' and n.get('jvm_signature')==UNBIND_SIGNATURE))):
                calls[(e['source'],e.get('path'),e.get('line'),op)].append(e)
    counts=Counter()
    for n in nodes.values():
        op=n.get('android_dispatch_operation')
        if n.get('kind')!='android_intent_dispatch' or op not in {'bindService','unbindService'}:
            continue
        status,count='unverified_dispatch',0
        owners=senders[n['id']]
        if (len(owners)==1 and n.get('android_flow_status')=='dispatch_candidate'
                and n.get('android_flow_step_status')=='linked_steps'
                and n.get('android_dispatch_api_evidence')=='jvm_signature'):
            method=nodes[owners[0]]
            project=n.get('project_id')
            k=(method['id'],n.get('path'),n.get('line'),op)
            typed,sites=types[k],calls[k]
            status='no_typed_connection'
            if len(typed)>1 or len(sites)>1:
                status='ambiguous_connection'
            elif typed:
                e=typed[0];cls=nodes[e['target']]
                if (not project or method.get('project_id')!=project or method.get('path')!=n.get('path')
                        or method.get('kind')!='method' or cls.get('project_id')!=project
                        or cls.get('kind')!='class' or cls.get('jvm_identity_evidence')!='javac_exact'
                        or not cls.get('jvm_descriptor') or e.get('analyzer')!='javac'
                        or e.get('evidence')!='resolved' or len(sites)!=1
                        or type(e.get('offset')) is not int or e.get('offset')!=sites[0].get('offset')):
                    status='unverified_type'
                else:
                    groups=defaultdict(list)
                    if op=='bindService':
                        for child in children[cls['id']]:
                            if (child.get('project_id')==project and child.get('path')==cls.get('path')
                                    and child.get('jvm_identity_evidence')=='javac_exact'
                                    and (name:=handler(child,CALLBACKS))):
                                groups[name].append(child)
                    if any(len(g)!=1 for g in groups.values()):
                        status='ambiguous_callback'
                    elif len(edges)+1+len(groups)>max_edges:
                        status='budget_exceeded'
                    else:
                        status=('type_candidate' if op=='unbindService' else
                                'callback_candidates' if groups else 'no_direct_callback')
                        count=len(groups)
                        n['android_connection_descriptor']=cls['jvm_descriptor']
                        if e.get('android_connection_slot') and e.get('android_connection_slot_kind') in {'field','parameter','local_variable'}:
                            n['android_connection_slot']=e['android_connection_slot']
                            n['android_connection_slot_kind']=e['android_connection_slot_kind']
                        def add(target,kind):
                            edges.append(dict(source=n['id'],target=target['id'],kind=kind,
                                evidence='inferred',analyzer='workspace_android_connection',
                                resolution='javac_typed_connection_candidate',path=target.get('path'),line=target.get('line')))
                        add(cls,'interaction_android_connection')
                        for _,(cb,) in sorted(groups.items()):
                            add(cb,'interaction_android_connection_callback')
        n['android_connection_status']=status
        n['android_connection_callback_count']=count
        counts[status]+=1
    return dict(graph,nodes=list(nodes.values()),edges=edges,
                android_connection_links=dict(sorted(counts.items())),
                limitations=[*graph.get('limitations',[]),
                    'Java compiler-clean final source ServiceConnection type candidates and direct callback signatures only; declaration slots are not runtime instances; no callback timing, API availability or lifetime proof'])
