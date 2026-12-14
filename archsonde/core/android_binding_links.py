# SPDX-License-Identifier: GPL-3.0-only
"""Консервативная корреляция соседних bind/unbind; без доказательства identity."""
from collections import Counter, defaultdict

BINDING_STATUSES = ('not_linked','unverified_dispatch','no_adjacent_bind',
                    'ambiguous_bind','unverified_bind','budget_exceeded','release_candidate')


def attach_binding_releases(graph, max_edges=100000):
    """Связь bind -> unbind только для уникальной пары в одном методе и файле."""
    nodes={n['id']:dict(n) for n in graph['nodes']}
    edges=list(graph['edges'])
    senders, bindings, releases = (defaultdict(list) for _ in range(3))
    for e in edges:
        if e['kind']=='interaction_android_dispatch':
            senders[e['target']].append(e['source'])
    def key(n,line):
        return n.get('project_id'),n.get('path'),line
    def verified(n):
        ids=senders[n['id']]
        if (n.get('android_flow_status')!='dispatch_candidate'
                or n.get('android_flow_step_status')!='linked_steps'
                or n.get('android_dispatch_api_evidence') not in {'jvm_signature','fir_qualified_name'}
                or len(ids)!=1):
            return None
        method=nodes[ids[0]]
        if (method.get('kind')!='method' or not n.get('project_id')
                or method.get('project_id')!=n['project_id'] or method.get('path')!=n.get('path')):
            return None
        return method['id']
    for n in nodes.values():
        if n.get('kind')!='android_intent_dispatch':
            continue
        op=n.get('android_dispatch_operation')
        if op=='bindService':
            bindings[key(n,n.get('line'))].append(n)
        elif op=='unbindService':
            releases[key(n,n.get('android_binding_previous_line'))].append(n)
    counts=Counter()
    for k,group in releases.items():
        for n in group:
            prior=n.get('android_binding_previous_line')
            method=verified(n)
            if method is None:
                status='unverified_dispatch'
            elif type(prior) is not int or prior<=0 or type(n.get('line')) is not int or prior>n['line']:
                status='no_adjacent_bind'
            else:
                matches=bindings[k]
                if len(matches)>1 or len(group)>1:
                    status='ambiguous_bind'
                elif not matches:
                    status='no_adjacent_bind'
                else:
                    bind=matches[0]
                    if (verified(bind)!=method or bind.get('id')==n['id']
                            or not n.get('android_binding_connection')
                            or bind.get('android_binding_connection')!=n.get('android_binding_connection')
                            or 'android_binding_receiver' not in n
                            or bind.get('android_binding_receiver')!=n.get('android_binding_receiver')):
                        status='unverified_bind'
                    elif len(edges)>=max_edges:
                        status='budget_exceeded'
                    else:
                        status='release_candidate'
                        edges.append(dict(source=bind['id'],target=n['id'],
                            kind='interaction_android_binding_release',evidence='inferred',
                            analyzer='workspace_android_binding',path=n['path'],line=n['line'],
                            resolution='adjacent_same_method_expression_candidate'))
            n['android_binding_status']=status
            counts[status]+=1
    return dict(graph,nodes=list(nodes.values()),edges=edges,
                android_binding_releases=dict(sorted(counts.items())),
                limitations=[*graph.get('limitations',[]),
                    'Adjacent bind/unbind expression candidates do not establish receiver or connection identity, successful binding, balance, callback delivery or lifetime'])
