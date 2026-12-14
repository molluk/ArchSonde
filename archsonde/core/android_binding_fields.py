# SPDX-License-Identifier: GPL-3.0-only
"""Межметодные кандидаты bind/unbind по неизменяемому полю и общему this."""
from collections import Counter, defaultdict

FIELD_STATUSES = ('not_linked','no_scope','unverified_scope','unmatched_field',
                  'ambiguous_field','unverified_pair','same_method','type_mismatch',
                  'budget_exceeded','field_release_candidate')


def scope_key(edge, nodes):
    owner=nodes[edge['target']]
    path,slot=edge.get('path'),edge.get('android_connection_slot')
    if not isinstance(path,str) or not isinstance(slot,str) or not slot.startswith(path+'#'):
        return None
    offset=slot[len(path)+1:]
    if not offset.isascii() or not offset.isdecimal() or len(offset)>10 or str(int(offset))!=offset:
        return None
    if owner.get('kind')!='class' or not owner.get('project_id') or owner.get('path')!=path:
        return None
    return owner['project_id'],owner['id'],slot,edge.get('analyzer')


def valid_scope(edge, typed, method, dispatch, nodes, children):
    key=scope_key(edge,nodes)
    owner=nodes[edge['target']]
    analyzer=typed.get('analyzer')
    if (key is None or owner.get('project_id')!=dispatch.get('project_id')
            or owner.get('analyzer')!=analyzer or method.get('analyzer')!=analyzer
            or sum(c['id']==method['id'] for c in children[owner['id']])!=1
            or edge.get('source')!=method['id'] or edge.get('analyzer')!=analyzer
            or edge.get('evidence')!=typed.get('evidence') or edge.get('offset')!=typed.get('offset')
            or edge.get('line')!=typed.get('line') or edge.get('path')!=typed.get('path')
            or edge.get('android_connection_operation')!=dispatch.get('android_dispatch_operation')
            or dispatch.get('android_binding_receiver') not in {'','this'}):
        return None
    if analyzer=='javac' and (typed.get('android_connection_slot_kind')!='field'
                              or typed.get('android_connection_slot')!=key[2]):
        return None
    return key


def attach_field_releases(nodes, edges, raw_scopes, verified, max_edges):
    """Не доказывает один экземпляр, порядок, баланс или достижимость lifecycle."""
    raw, groups=defaultdict(list),defaultdict(list)
    for edge in raw_scopes:
        key=scope_key(edge,nodes)
        if key is not None:
            raw[key].append(edge)
    for dispatch_id,(key,method,target) in verified.items():
        groups[key].append((nodes[dispatch_id],method,target))
    for key,group in groups.items():
        sites=raw[key]
        operations=Counter(e.get('android_connection_operation') for e in sites)
        if any(operations[o]>1 for o in ('bindService','unbindService')) or len(group)>2:
            status='ambiguous_field'
        elif operations!={'bindService':1,'unbindService':1}:
            status='unmatched_field'
        elif len(group)!=2 or {n.get('android_dispatch_operation') for n,_,_ in group}!={'bindService','unbindService'}:
            status='unverified_pair'
        else:
            bind,release=sorted(group,key=lambda x:x[0]['android_dispatch_operation'])
            if bind[1]==release[1]:status='same_method'
            elif bind[2]!=release[2]:status='type_mismatch'
            elif len(edges)>=max_edges:status='budget_exceeded'
            else:
                status='field_release_candidate'
                n=release[0]
                edges.append(dict(source=bind[0]['id'],target=n['id'],kind='interaction_android_binding_field_release',
                                  evidence='inferred',analyzer='workspace_android_binding',path=n['path'],line=n['line'],
                                  resolution='same_final_field_this_receiver_candidate'))
        for n,_,_ in group:
            n['android_binding_field_status']=status
    return dict(sorted(Counter(n['android_binding_field_status'] for n in nodes.values()
                               if 'android_binding_field_status' in n).items()))
