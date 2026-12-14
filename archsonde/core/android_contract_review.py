# SPDX-License-Identifier: GPL-3.0-only
"""Route-scoped comparison of recorded Intent extras; never runtime proof."""
from collections import Counter, deque

SIMPLE_TYPES = frozenset({'string','boolean','byte','short','char','int','long',
                          'float','double','string[]','int[]','long[]'})
METHOD_CALLS = frozenset({'calls','candidate_call'})
MAX_METHODS = 5000
MAX_EDGES = 10000
MAX_ROWS = 5000


def review_dispatch(nodes, outgoing, incoming, dispatch_id, *, max_methods=MAX_METHODS,
                    max_edges=MAX_EDGES, max_rows=MAX_ROWS):
    """One dispatch, one explicitly linked component, direct lifecycle entry candidates.

    Traverse only same-project method calls; no other dispatch or structural edges.
    Missing observations and lexical type differences are review leads, not defects.
    """
    dispatch = nodes.get(dispatch_id)
    if not dispatch or dispatch.get('kind') != 'android_intent_dispatch':
        raise ValueError('Unknown Intent dispatch')
    result = dict(dispatch=dispatch_id, status='unverified_dispatch', component=None,
                  entries=[], recorded_writes=0, recorded_removals=0,
                  visited_methods=0, examined_edges=0, truncated=False,
                  counts={}, items=[], limitation='Static route candidates only; receiver Intent identity, required/default semantics, dispatch, variants and runtime are unverified. Missing observations do not prove missing extras.')
    if dispatch.get('android_dispatch_operation','startActivity') != 'startActivity':
        result['status']='unsupported_dispatch_operation';return result
    if dispatch.get('android_flow_status') != 'dispatch_candidate' or dispatch.get('android_flow_step_status') != 'linked_steps':
        return result
    senders = [e['source'] for e in incoming.get(dispatch_id, ()) if e['kind']=='interaction_android_dispatch']
    if len(senders)!=1 or nodes[senders[0]].get('kind')!='method':
        return result
    sender = senders[0]
    project = dispatch.get('project_id')
    if not project or nodes[sender].get('project_id')!=project:
        return result
    steps = [e for e in outgoing.get(dispatch_id, ()) if e['kind']=='interaction_android_flow_step']
    if (len(steps)!=dispatch.get('android_flow_step_count') or len(steps)>64
            or any(type(e.get('android_flow_order')) is not int for e in steps)
            or sorted(e['android_flow_order'] for e in steps)!=list(range(1,len(steps)+1))
            or len({e['target'] for e in steps})!=len(steps)):
        result['status']='unverified_steps';return result
    writes, removed, routes = {}, {}, []
    for step in sorted(steps,key=lambda e:e['android_flow_order']):
        field=nodes[step['target']];role=step.get('android_flow_role')
        if field.get('project_id')!=project or field.get('path')!=dispatch.get('path'):
            result['status']='unverified_steps';return result
        kind='interaction_android_request' if role=='route' else 'interaction_android_intent_field'
        if [e['source'] for e in incoming.get(field['id'],()) if e['kind']==kind]!=[sender]:
            result['status']='unverified_steps';return result
        if role=='route':
            if field.get('kind')!='android_package_request' or field.get('android_target_package')!=dispatch.get('android_target_package'):
                result['status']='unverified_steps';return result
            routes.append(field);continue
        if field.get('kind')!='android_intent_field' or field.get('android_intent_status')!='api_candidate' or field.get('android_intent_operation')!=role:
            result['status']='unverified_steps';return result
        key=field.get('android_intent_key')
        if not isinstance(key,str) or not key:
            result['status']='unverified_steps';return result
        if role=='write':
            writes[key]=field;removed.pop(key,None)
        elif role=='remove':
            writes.pop(key,None);removed[key]=field
        elif role not in {'action','category'}:
            result['status']='unverified_steps';return result
    result.update(recorded_writes=len(writes),recorded_removals=len(removed))
    result['status']='unresolved_receiver'
    if len(routes)!=1 or routes[0].get('android_link_status')!='component_candidate':
        return result
    targets=[e['target'] for e in outgoing.get(routes[0]['id'],()) if e['kind']=='interaction_android_package']
    if len(targets)!=1:return result
    component=nodes[targets[0]];receiver=component.get('project_id')
    if (not receiver or receiver==project or component.get('kind')!='android_component'
            or component.get('android_component_type') not in {'activity','activity-alias'}):return result
    result['component']=component['id']
    if component.get('android_class_status')!='class_candidate' or component.get('android_lifecycle_status')!='lifecycle_candidates':
        result['status']='unresolved_lifecycle';return result
    classes=[e['target'] for e in outgoing.get(component['id'],()) if e['kind']=='interaction_android_component']
    if len(classes)!=1 or nodes[classes[0]].get('kind')!='class' or nodes[classes[0]].get('project_id')!=receiver:
        result['status']='unresolved_lifecycle';return result
    entries=[e['target'] for e in outgoing.get(classes[0],()) if e['kind']=='interaction_android_lifecycle']
    if (not entries or len(entries)!=component.get('android_lifecycle_count') or len(set(entries))!=len(entries)
            or any(nodes[n].get('kind')!='method' or nodes[n].get('project_id')!=receiver for n in entries)):
        result['status']='unresolved_lifecycle';return result
    result['entries']=entries
    visited=set(entries);queue=deque(entries);read_keys=set();items=result['items'];counts=Counter()
    if len(visited)>max_methods:
        result.update(status='partial',truncated=True);return result
    def add(row):
        if len(items)>=max_rows:
            result['truncated']=True;return False
        items.append(row);counts[row['status']]+=1;return True
    while queue and not result['truncated']:
        method=queue.popleft()
        for e in outgoing.get(method,()):
            if result['examined_edges']>=max_edges:
                result['truncated']=True;break
            result['examined_edges']+=1
            target=nodes[e['target']]
            if target.get('project_id')!=receiver:continue
            if e['kind'] in METHOD_CALLS and target.get('kind')=='method' and target['id'] not in visited:
                if len(visited)>=max_methods:result['truncated']=True;break
                visited.add(target['id']);queue.append(target['id'])
            elif (e['kind']=='interaction_android_intent_field' and target.get('kind')=='android_intent_field'
                    and target.get('android_intent_operation')=='read' and target.get('android_intent_status')=='api_candidate'
                    and [x['source'] for x in incoming.get(target['id'],()) if x['kind']=='interaction_android_intent_field']==[method]):
                key=target.get('android_intent_key')
                if not isinstance(key,str) or not key:continue
                read_keys.add(key);write=writes.get(key);read_type=target.get('android_intent_type','unknown')
                write_type=write.get('android_intent_type','unknown') if write else 'unknown'
                if key in removed:status='removed_before_dispatch'
                elif write is None:status='read_not_written_in_sequence'
                elif read_type=='presence':status='presence_check'
                elif write_type not in SIMPLE_TYPES or read_type not in SIMPLE_TYPES:status='type_unknown'
                else:status='type_candidate_match' if write_type==read_type else 'type_candidate_mismatch'
                if not add(dict(status=status,key=key,writer=write['id'] if write else None,
                                remover=removed[key]['id'] if key in removed else None,reader=target['id'],
                                receiver_method=method,write_type=write_type,read_type=read_type)):
                    break
    if not result['truncated']:
        for key,write in writes.items():
            if key not in read_keys and not add(dict(status='write_not_read_in_reachable_methods',key=key,
                    writer=write['id'],write_type=write.get('android_intent_type','unknown'))):break
    result.update(status='partial' if result['truncated'] else 'review_candidates',
                  visited_methods=len(visited),counts=dict(sorted(counts.items())))
    return result
