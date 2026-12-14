# SPDX-License-Identifier: GPL-3.0-only
"""Server-side Binder return candidates; never equate cross-process IBinder with local class."""
from collections import Counter, defaultdict
from archsonde.core.android_service import handler, fir_binder_handler
from archsonde.core.android_chain import class_descriptor

BINDER_STATUSES = ('not_linked','unverified_service','no_return_evidence','ambiguous_return',
                   'unverified_return','null_return','budget_exceeded','binder_class_candidate')
ON_BIND = {'onBind':'(Landroid/content/Intent;)Landroid/os/IBinder;'}


def attach_binder_returns(graph, max_edges=100000):
    nodes={n['id']:dict(n) for n in graph['nodes']}
    edges=list(graph['edges'])
    handlers,returns=defaultdict(list),defaultdict(list)
    for e in edges:
        if e['kind']=='interaction_android_service_handler' and handler(nodes[e['target']],ON_BIND):
            handlers[e['source']].append(e)
        elif e['kind']=='android_binder_return_type':
            returns[e['source']].append(e)
    counts=Counter()
    for n in nodes.values():
        if n.get('kind')!='android_intent_dispatch' or n.get('android_dispatch_operation')!='bindService':
            continue
        status='unverified_service'
        hs=handlers[n['id']]
        if (n.get('android_service_status')=='handler_candidates' and len(hs)==1
                and hs[0].get('analyzer')=='workspace_android_service' and hs[0].get('evidence')=='inferred'):
            method=nodes[hs[0]['target']]
            project=method.get('project_id')
            rs=returns[method['id']]
            value=method.get('android_binder_return_evidence')
            analyzer=method.get('analyzer')
            fir=fir_binder_handler(method)
            valid_method=fir or (analyzer=='javac' and method.get('jvm_identity_evidence')=='javac_exact')
            if not value and not rs:status='no_return_evidence'
            elif len(rs)>1:status='ambiguous_return'
            elif (not project or project==n.get('project_id') or not valid_method or not method.get('path')
                    or type(method.get('android_binder_return_line')) is not int
                    or method['android_binder_return_line']<=0):status='unverified_return'
            elif value=='null_literal' and not rs:
                status='null_return'
                n['android_binder_return_evidence']=value
            elif value not in {'direct_new','final_field_new'} or len(rs)!=1:status='unverified_return'
            else:
                e=rs[0];cls=nodes[e['target']]
                descriptor=class_descriptor(cls)
                valid_class=(cls.get('kotlin_class_shape')=='reference' and not cls.get('jvm_identity_evidence') and not cls.get('jvm_descriptor')) if fir else (cls.get('jvm_identity_evidence')=='javac_exact' and bool(cls.get('jvm_descriptor')))
                if (e.get('analyzer')!=analyzer or e.get('evidence')!=('inferred' if fir else 'resolved')
                        or e.get('android_binder_return_evidence')!=value or e.get('path')!=method['path']
                        or e.get('line')!=method['android_binder_return_line']
                        or type(e.get('offset')) is not int or e['offset']<0
                        or cls.get('kind')!='class' or cls.get('project_id')!=project
                        or cls.get('analyzer')!=analyzer or not valid_class or not descriptor):status='unverified_return'
                elif len(edges)>=max_edges:status='budget_exceeded'
                else:
                    status='binder_class_candidate'
                    n['android_binder_descriptor']=descriptor
                    n['android_binder_type_evidence']='fir_class_id_projection' if fir else 'javac_exact'
                    n['android_binder_return_evidence']=value
                    edges.append(dict(source=n['id'],target=cls['id'],kind='interaction_android_binder_return',
                                      evidence='inferred',analyzer='workspace_android_binder',path=cls.get('path'),
                                      line=cls.get('line'),resolution='fir_service_binder_return_candidate' if fir else 'direct_service_binder_return_candidate'))
        n['android_binder_status']=status
        counts[status]+=1
    return dict(graph,nodes=list(nodes.values()),edges=edges,android_binder_returns=dict(sorted(counts.items())),
                limitations=[*graph.get('limitations',[]),'Java/FIR onBind direct single return candidates only; FIR direct Service and Binder subclasses, projected ClassId not exact JVM ABI; cross-process Binder proxy, actual return, callback delivery and transaction dispatch unverified'])
