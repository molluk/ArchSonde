# SPDX-License-Identifier: GPL-3.0-only
"""Кандидаты обработчиков провайдера для конкретной операции ContentResolver."""
from collections import Counter, defaultdict
from pathlib import PurePosixPath
from archsonde.core.android_chain import class_descriptor

URI = 'Landroid/net/Uri;'
STR = 'Ljava/lang/String;'
ARR = '[' + STR
BUNDLE = 'Landroid/os/Bundle;'
CANCEL = 'Landroid/os/CancellationSignal;'
VALUES = 'Landroid/content/ContentValues;'
CURSOR = 'Landroid/database/Cursor;'
SIGNATURES = {
    'query': {f'({URI}{ARR}{STR}{ARR}{STR}){CURSOR}',
              f'({URI}{ARR}{STR}{ARR}{STR}{CANCEL}){CURSOR}',
              f'({URI}{ARR}{BUNDLE}{CANCEL}){CURSOR}'},
    'insert': {f'({URI}{VALUES}){URI}', f'({URI}{VALUES}{BUNDLE}){URI}'},
    'bulkInsert': {f'({URI}[{VALUES})I'},
    'update': {f'({URI}{VALUES}{STR}{ARR})I', f'({URI}{VALUES}{BUNDLE})I'},
    'delete': {f'({URI}{STR}{ARR})I', f'({URI}{BUNDLE})I'},
    'getType': {f'({URI}){STR}'},
    'call': {f'({STR}{STR}{BUNDLE}){BUNDLE}', f'({STR}{STR}{STR}{BUNDLE}){BUNDLE}'},
}


def handler_signature(node, api):
    if node.get('kind') != 'method' or node.get('name') != api:
        return None
    if (node.get('kotlin_is_suspend') or node.get('kotlin_extension_receiver')
            or node.get('kotlin_context_types') or node.get('kotlin_jvm_name_annotation') not in (None, api)):
        return None
    if (node.get('jvm_name') or node.get('jvm_name_candidate') or api) != api:
        return None
    sig = node.get('jvm_signature') or node.get('jvm_signature_candidate')
    return sig if sig in SIGNATURES.get(api, ()) else None


def attach_provider_handlers(graph, max_edges=100000):
    """Привязка только к прямым декларациям main-класса; без смешивания операций."""
    nodes = {n['id']: dict(n) for n in graph['nodes']}
    edges = list(graph['edges'])
    parents, children, classes, targets = (defaultdict(list) for _ in range(4))
    for e in edges:
        if e['kind'] == 'contains':
            children[e['source']].append(nodes[e['target']])
            parents[e['target']].append(nodes[e['source']])
        elif e['kind'] == 'interaction_android_content_provider' and e.get('analyzer') == 'workspace_android_provider':
            targets[e['source']].append(nodes[e['target']])
    for n in nodes.values():
        if n.get('kind') == 'class' and (desc := class_descriptor(n)):
            classes[(n.get('project_id'), desc)].append(n)
    class_cache, handler_cache = {}, {}
    counts = Counter()

    def provider_class(component):
        if component['id'] in class_cache:
            return class_cache[component['id']]
        manifests = [n for n in parents[component['id']] if n.get('kind') == 'android_manifest'
                     and n.get('source_set') == 'main' and n.get('module_id')
                     and n.get('project_id') == component.get('project_id')]
        status, target = 'unmatched_class', None
        if len(manifests) > 1:
            status = 'ambiguous_class'
        elif len(manifests) == 1:
            path, cls = manifests[0].get('path'), component.get('android_component_class')
            if isinstance(path, str) and path.endswith('/AndroidManifest.xml') and isinstance(cls, str) and cls:
                base = PurePosixPath(path).parent.as_posix()
                matches = [n for n in classes.get((component.get('project_id'), 'L'+cls.replace('.', '/')+';'), ())
                           if isinstance(n.get('path'), str) and n['path'].startswith((base+'/java/', base+'/kotlin/'))]
                if len(matches) > 1:
                    status = 'ambiguous_class'
                elif len(matches) == 1:
                    status, target = 'class_candidate', matches[0]
        class_cache[component['id']] = (status, target)
        return status, target

    for request in nodes.values():
        if request.get('kind') != 'android_provider_request':
            continue
        status, count = 'unverified_provider', 0
        matches = targets.get(request['id'], ())
        api = request.get('android_api')
        if request.get('android_provider_link_status') == 'provider_candidate' and len(matches) == 1:
            component = matches[0]
            if (component.get('kind') == 'android_component' and component.get('android_component_type') == 'provider'
                    and component.get('project_id') and component.get('project_id') != request.get('project_id')):
                if api not in SIGNATURES:
                    status = 'unsupported_operation'
                else:
                    status, target = provider_class(component)
                    if target is not None:
                        key = (target['id'], api)
                        if key not in handler_cache:
                            groups = defaultdict(list)
                            for method in children[target['id']]:
                                if (method.get('project_id') == component.get('project_id') and method.get('path') == target.get('path')
                                        and (sig := handler_signature(method, api))):
                                    groups[sig].append(method)
                            handler_cache[key] = groups
                        groups = handler_cache[key]
                        if not groups:
                            status = 'no_direct_handler'
                        elif any(len(g) != 1 for g in groups.values()):
                            status = 'ambiguous_handler'
                        elif len(edges) + len(groups) > max_edges:
                            status = 'budget_exceeded'
                        else:
                            status, count = 'handler_candidates', len(groups)
                            for sig, (method,) in sorted(groups.items()):
                                edges.append(dict(source=request['id'], target=method['id'], kind='interaction_android_provider_handler',
                                                  evidence='inferred', analyzer='workspace_android_provider_handlers',
                                                  resolution='direct_provider_signature_candidate', path=method.get('path'), line=method.get('line')))
        request['android_provider_handler_status'] = status
        request['android_provider_handler_count'] = count
        counts[status] += 1
    return dict(graph, nodes=list(nodes.values()), edges=edges, android_provider_handlers=dict(sorted(counts.items())),
                limitations=[*graph.get('limitations', []),
                             'Provider handler candidates use direct main-source method signatures for one operation; inheritance, overrides, overload selection, default delegation, file operations, access and runtime unverified'])
