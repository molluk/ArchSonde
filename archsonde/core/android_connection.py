# SPDX-License-Identifier: GPL-3.0-only
"""Типизированный Java/FIR ServiceConnection и прямые callback-кандидаты."""
from collections import Counter, defaultdict
from archsonde.core.android_binding import BIND_SIGNATURE, UNBIND_SIGNATURE
from archsonde.core.android_service import handler
from archsonde.core.android_chain import class_descriptor
from archsonde.core.android_binding_fields import valid_scope, attach_field_releases

CALLBACKS = {
    'onServiceConnected': '(Landroid/content/ComponentName;Landroid/os/IBinder;)V',
    'onServiceDisconnected': '(Landroid/content/ComponentName;)V',
    'onBindingDied': '(Landroid/content/ComponentName;)V',
    'onNullBinding': '(Landroid/content/ComponentName;)V',
}
FIR = {'kotlin_fir_1_9_experimental','kotlin_k2_2_2_20_preview'}
CONNECTION_STATUSES = ('not_linked','unverified_dispatch','no_typed_connection',
                       'ambiguous_connection','unverified_type','no_direct_callback',
                       'ambiguous_callback','budget_exceeded','callback_candidates','type_candidate')


def attach_connection_callbacks(graph, max_edges=100000):
    """Сопоставляем только конкретный call site и класс, атрибутированные javac/FIR."""
    nodes = {n['id']: dict(n) for n in graph['nodes']}
    edges = list(graph['edges'])
    senders, calls, types, children, callbacks, scopes = (defaultdict(list) for _ in range(6))
    raw_scopes=[];verified={}
    for e in edges:
        if e['kind']=='interaction_android_dispatch':
            senders[e['target']].append(e['source'])
        elif e['kind']=='contains':
            children[e['source']].append(nodes[e['target']])
        elif e['kind']=='android_connection_type':
            types[(e['source'],e.get('path'),e.get('line'),e.get('android_connection_operation'))].append(e)
        elif e['kind']=='android_connection_scope':
            scopes[(e['source'],e.get('path'),e.get('line'),e.get('android_connection_operation'))].append(e)
            raw_scopes.append(e)
        elif e['kind']=='android_connection_callback_type':
            callbacks[(e['source'],e.get('path'),e.get('line'),e.get('android_connection_operation'))].append(e)
        elif e['kind']=='candidate_call' and e.get('analyzer') in FIR and e.get('resolution')=='unindexed_target' and e.get('evidence')=='inferred':
            n=nodes[e['target']]
            owner,_,op=n.get('name','').rpartition('.')
            if n.get('kind')=='method_reference' and owner in {'android.content.Context','android.content.ContextWrapper','android.app.Activity'} and op in {'bindService','unbindService'}:
                calls[(e['source'],e.get('path'),e.get('line'),op)].append(e)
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
        n['android_binding_field_status']='no_scope'
        owners=senders[n['id']]
        if (len(owners)==1 and n.get('android_flow_status')=='dispatch_candidate'
                and n.get('android_flow_step_status')=='linked_steps'
                and n.get('android_dispatch_api_evidence') in {'jvm_signature','fir_qualified_name'}):
            method=nodes[owners[0]]
            project=n.get('project_id')
            k=(method['id'],n.get('path'),n.get('line'),op)
            typed,sites=types[k],calls[k]
            if scopes[k]:n['android_binding_field_status']='unverified_scope'
            status='no_typed_connection'
            if len(typed)>1 or len(sites)>1:
                status='ambiguous_connection'
            elif typed:
                e=typed[0];cls=nodes[e['target']]
                analyzer=e.get('analyzer');fir=analyzer in FIR
                anonymous=cls.get('android_connection_anonymous') is True and not cls.get('jvm_descriptor') and not cls.get('kotlin_class_id')
                valid_identity = ((anonymous or cls.get('kotlin_class_shape')=='reference') and cls.get('analyzer')==analyzer and e.get('evidence')=='inferred' and n.get('android_dispatch_api_evidence')=='fir_qualified_name') if fir else (analyzer=='javac' and (anonymous or cls.get('jvm_identity_evidence')=='javac_exact') and e.get('evidence')=='resolved' and n.get('android_dispatch_api_evidence')=='jvm_signature')
                descriptor=class_descriptor(cls)
                if (not project or method.get('project_id')!=project or method.get('path')!=n.get('path')
                        or method.get('kind')!='method' or cls.get('project_id')!=project
                        or cls.get('kind')!='class' or not valid_identity
                        or (not descriptor and not anonymous) or (anonymous and cls.get('analyzer')!=analyzer) or len(sites)!=1 or sites[0].get('analyzer')!=analyzer
                        or type(e.get('offset')) is not int or e.get('offset')!=sites[0].get('offset')):
                    status='unverified_type'
                else:
                    groups=defaultdict(list)
                    invalid=False
                    if fir:
                        direct=Counter(c['id'] for c in children[cls['id']])
                        for cb in callbacks[k]:
                            child=nodes[cb['target']];name=cb.get('android_connection_callback_name')
                            if (op!='bindService' or name not in CALLBACKS or child.get('name')!=name
                                    or direct[child['id']]!=1 or child.get('kind')!='method'
                                    or child.get('analyzer')!=analyzer or child.get('project_id')!=project
                                    or child.get('path')!=cls.get('path') or cb.get('analyzer')!=analyzer
                                    or cb.get('evidence')!='inferred' or cb.get('offset')!=e['offset']):
                                invalid=True;break
                            groups[name].append(child)
                    elif op=='bindService':
                        for child in children[cls['id']]:
                            if (child.get('project_id')==project and child.get('path')==cls.get('path')
                                    and child.get('jvm_identity_evidence')=='javac_exact'
                                    and (name:=handler(child,CALLBACKS))):
                                groups[name].append(child)
                    if invalid:
                        status='unverified_type'
                    elif any(len(g)!=1 for g in groups.values()):
                        status='ambiguous_callback'
                    elif len(edges)+1+len(groups)>max_edges:
                        status='budget_exceeded'
                    else:
                        status=('type_candidate' if op=='unbindService' else
                                'callback_candidates' if groups else 'no_direct_callback')
                        count=len(groups)
                        if anonymous:
                            n['android_connection_anonymous']=True
                            n['android_connection_type_evidence']='fir_anonymous_initializer' if fir else 'javac_anonymous_initializer'
                        else:
                            n['android_connection_descriptor']=descriptor
                            n['android_connection_type_evidence']='fir_resolved_class_id' if fir else 'javac_exact_type'
                        if not fir and e.get('android_connection_slot') and e.get('android_connection_slot_kind') in {'field','parameter','local_variable'}:
                            n['android_connection_slot']=e['android_connection_slot']
                            n['android_connection_slot_kind']=e['android_connection_slot_kind']
                        def add(target,kind):
                            edges.append(dict(source=n['id'],target=target['id'],kind=kind,
                                evidence='inferred',analyzer='workspace_android_connection',
                                resolution='fir_typed_connection_candidate' if fir else 'javac_typed_connection_candidate',path=target.get('path'),line=target.get('line')))
                        add(cls,'interaction_android_connection')
                        if len(scopes[k])==1 and (key:=valid_scope(scopes[k][0],e,method,n,nodes,children)) is not None:
                            verified[n['id']]=(key,method['id'],cls['id'])
                            n['android_connection_slot']=key[2]
                            n['android_connection_slot_kind']='field'
                            n['android_connection_receiver_scope']='same_class_this'
                        for _,(cb,) in sorted(groups.items()):
                            add(cb,'interaction_android_connection_callback')
        n['android_connection_status']=status
        n['android_connection_callback_count']=count
        counts[status]+=1
    field_counts=attach_field_releases(nodes,edges,raw_scopes,verified,max_edges)
    return dict(graph,nodes=list(nodes.values()),edges=edges,android_binding_field_links=field_counts,
                android_connection_links=dict(sorted(counts.items())),
                limitations=[*graph.get('limitations',[]),
                    'Java/FIR compiler-clean final source ServiceConnection type or immutable anonymous initializer candidates and direct callbacks only; declaration slots are not runtime instances; no callback timing, API availability or lifetime proof',
                    'Cross-method field release candidates require unique observed bind/unbind sites and same enclosing this scope, not runtime instance, invocation order or balanced lifetime'])
