# SPDX-License-Identifier: GPL-3.0-only
"""Кандидаты обработчиков started/bound Service для конкретной отправки Intent."""
from collections import Counter, defaultdict
from pathlib import PurePosixPath
from archsonde.core.android_chain import class_descriptor
from archsonde.core.android_flow import SERVICE_OPERATIONS
from archsonde.core.android_binding import service_binding_handlers

START_HANDLERS = {'onCreate':'()V','onStartCommand':'(Landroid/content/Intent;II)I'}
STOP_HANDLERS = {'onDestroy':'()V'}
FIR_BINDER_ANALYZERS = {'kotlin_fir_1_9_experimental','kotlin_k2_2_2_20_preview'}
ON_BIND_SIGNATURE = '(Landroid/content/Intent;)Landroid/os/IBinder;'


def fir_binder_handler(node):
    return (node.get('kind')=='method' and node.get('name')=='onBind'
            and node.get('analyzer') in FIR_BINDER_ANALYZERS
            and node.get('kotlin_symbol_evidence')=='fir_qualified_name'
            and node.get('android_binder_handler_evidence')=='fir_direct_service_override'
            and not node.get('jvm_identity_evidence'))


def handler(node, signatures):
    name = node.get('name')
    if (node.get('kind') != 'method' or name not in signatures
            or node.get('kotlin_is_suspend') or node.get('kotlin_extension_receiver')
            or node.get('kotlin_context_types') or node.get('kotlin_jvm_name_annotation') not in (None,name)
            or (node.get('jvm_name') or node.get('jvm_name_candidate') or name) != name):
        return None
    sig = node.get('jvm_signature') or node.get('jvm_signature_candidate')
    if name=='onBind' and signatures[name]==ON_BIND_SIGNATURE and sig is None and fir_binder_handler(node):
        return name
    return name if sig == signatures[name] else None


def attach_service_handlers(graph, max_edges=100000):
    """Только явный setClassName, один main Service, прямые декларации; не runtime."""
    nodes = {n['id']:dict(n) for n in graph['nodes']}
    edges = list(graph['edges'])
    inc, out, classes = (defaultdict(list) for _ in range(3))
    for e in edges:
        inc[e['target']].append(e)
        out[e['source']].append(e)
    for n in nodes.values():
        if n.get('kind')=='class' and (desc:=class_descriptor(n)):
            classes[(n.get('project_id'),desc)].append(n)
    counts = Counter()
    cache = {}

    def match_class(component):
        if component['id'] in cache:
            return cache[component['id']]
        project=component.get('project_id')
        parents=[nodes[e['source']] for e in inc[component['id']] if e['kind']=='contains'
                 and nodes[e['source']].get('kind')=='android_manifest'
                 and nodes[e['source']].get('source_set')=='main'
                 and nodes[e['source']].get('module_id')
                 and nodes[e['source']].get('project_id')==project]
        status,target='unmatched_class',None
        if len(parents)>1:
            status='ambiguous_class'
        elif len(parents)==1:
            path,cls=parents[0].get('path'),component.get('android_component_class')
            if isinstance(path,str) and path.endswith('/AndroidManifest.xml') and isinstance(cls,str) and cls:
                base=PurePosixPath(path).parent.as_posix()
                matches=[n for n in classes.get((project,'L'+cls.replace('.','/')+';'),())
                         if isinstance(n.get('path'),str) and n['path'].startswith((base+'/java/',base+'/kotlin/'))]
                if len(matches)>1:status='ambiguous_class'
                elif len(matches)==1:status,target='class_candidate',matches[0]
        cache[component['id']]=(status,target)
        return status,target

    def resolve(d):
        if d.get('android_flow_status')!='dispatch_candidate' or d.get('android_flow_step_status')!='linked_steps':
            return 'unverified_dispatch',None,None
        if d.get('android_flow_origin')!='Intent' or not d.get('android_target_component'):
            return 'unsupported_route',None,None
        routes=[nodes[e['target']] for e in out[d['id']] if e['kind']=='interaction_android_flow_step'
                and e.get('android_flow_role')=='route']
        if len(routes)!=1:return 'unresolved_service',None,None
        request=routes[0]
        if (request.get('kind')!='android_package_request' or request.get('android_api')!='setClassName'
                or request.get('project_id')!=d.get('project_id') or request.get('path')!=d.get('path')
                or request.get('android_target_package')!=d.get('android_target_package')
                or request.get('android_target_component')!=d.get('android_target_component')
                or request.get('android_link_status')!='component_candidate'):
            return 'unresolved_service',None,None
        targets=[nodes[e['target']] for e in out[request['id']] if e['kind']=='interaction_android_package'
                 and e.get('analyzer')=='workspace_android_literals']
        if len(targets)!=1:return 'unresolved_service',None,None
        component=targets[0]
        if (component.get('kind')!='android_component' or component.get('android_component_type')!='service'
                or not component.get('project_id') or component.get('project_id')==d.get('project_id')):
            return 'wrong_component_type',None,None
        status,target=match_class(component)
        return status,component,target

    for d in nodes.values():
        op=d.get('android_dispatch_operation')
        if d.get('kind')!='android_intent_dispatch' or op not in SERVICE_OPERATIONS:
            continue
        status,component,target=resolve(d)
        count=0
        if target is not None:
            groups=defaultdict(list)
            signatures=(service_binding_handlers(d) if op=='bindService' else
                        STOP_HANDLERS if op=='stopService' else START_HANDLERS)
            for e in out[target['id']]:
                if e['kind']!='contains':continue
                method=nodes[e['target']]
                if (method.get('project_id')==target.get('project_id') and method.get('path')==target.get('path')
                        and (name:=handler(method,signatures))):
                    groups[name].append(method)
            if not groups:status='no_direct_handler'
            elif any(len(g)!=1 for g in groups.values()):status='ambiguous_handler'
            elif len(edges)+len(groups)>max_edges:status='budget_exceeded'
            else:
                status,count='handler_candidates',len(groups)
                for name,(method,) in sorted(groups.items()):
                    edges.append(dict(source=d['id'],target=method['id'],kind='interaction_android_service_handler',
                                      evidence='inferred',analyzer='workspace_android_service',
                                      resolution='direct_service_signature_candidate',path=method.get('path'),line=method.get('line')))
        d['android_service_status']=status
        d['android_service_handler_count']=count
        counts[status]+=1
    return dict(graph,nodes=list(nodes.values()),edges=edges,android_service_handlers=dict(sorted(counts.items())),
                limitations=[*graph.get('limitations',[]),
                             'Started Service handler candidates: explicit main component, direct signatures only; inheritance, permissions, foreground restrictions and actual lifecycle unverified'])
