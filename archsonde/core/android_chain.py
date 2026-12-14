# SPDX-License-Identifier: GPL-3.0-only
"""Связка семантического вызова, декларации Android и кандидатов lifecycle."""
from collections import Counter, defaultdict
from pathlib import PurePosixPath

MAX_EDGES = 100000
API_OWNERS = {
    'getLaunchIntentForPackage': 'android.content.pm.PackageManager',
    'getLeanbackLaunchIntentForPackage': 'android.content.pm.PackageManager',
    'setPackage': 'android.content.Intent',
    'setClassName': 'android.content.Intent',
    'ComponentName': 'android.content.ComponentName',
}
LIFECYCLE = {
    'onCreate': {'(Landroid/os/Bundle;)V', '(Landroid/os/Bundle;Landroid/os/PersistableBundle;)V'},
    'onNewIntent': {'(Landroid/content/Intent;)V'},
}


def android_api(node):
    """Только известный Android owner, а не совпадение короткого имени."""
    if node.get('kind') != 'method_reference':
        return None
    for api, owner in API_OWNERS.items():
        member = '<init>' if api == 'ComponentName' else api
        descriptor = 'L' + owner.replace('.', '/') + ';'
        if node.get('jvm_descriptor') == descriptor and node.get('jvm_name') == member:
            return api
        if not node.get('jvm_descriptor') and api != 'ComponentName' and node.get('name') == owner + '.' + member:
            # FIR unindexed_target: qualified callable ID, not JVM identity.
            return api
    return None


def class_descriptor(node):
    if node.get('jvm_descriptor'):
        return node['jvm_descriptor']
    if node.get('kotlin_class_shape') == 'reference':
        cid = node.get('kotlin_class_id', '')
        package, sep, name = cid.rpartition('/')
        if sep and name:
            return 'L' + package + '/' + name.replace('.', '$') + ';'
    return None


def lifecycle_name(node):
    name = node.get('name')
    if name not in LIFECYCLE or node.get('kotlin_is_suspend') or node.get('kotlin_extension_receiver') or node.get('kotlin_context_types'):
        return None
    if node.get('kotlin_jvm_name_annotation') not in (None, name):
        return None
    if (node.get('jvm_name') or node.get('jvm_name_candidate') or name) != name:
        return None
    signature = node.get('jvm_signature') or node.get('jvm_signature_candidate')
    return name if signature in LIFECYCLE[name] else None


def attach_android_chain(graph):
    """Кандидаты на исходных снимках; никакой привязки по соседним строкам."""
    nodes = {n['id']: dict(n) for n in graph['nodes']}
    edges = list(graph['edges'])
    children, calls, requests, classes = (defaultdict(list) for _ in range(4))
    counts = Counter()
    for e in edges:
        if e['kind'] == 'contains':
            children[e['source']].append(nodes[e['target']])
        if e['kind'] not in {'calls', 'candidate_call', 'unresolved_call'}:
            continue
        source, target = nodes[e['source']], nodes[e['target']]
        api = android_api(target)
        if (api and source.get('kind') == 'method' and source.get('project_id') == target.get('project_id')
                and source.get('path') == e.get('path') and type(e.get('line')) is int and e['line'] > 0):
            calls[(source.get('project_id'), e['path'], e['line'], api)].append(e)
    for n in nodes.values():
        if n.get('kind') == 'android_package_request':
            requests[(n.get('project_id'), n.get('path'), n.get('line'), n.get('android_api'))].append(n)
        elif n.get('kind') == 'class' and (descriptor := class_descriptor(n)):
            classes[(n.get('project_id'), descriptor)].append(n)

    def add(source, target, kind, **extra):
        if len(edges) >= MAX_EDGES:
            return False
        edges.append(dict(source=source['id'], target=target['id'], kind=kind,
                          evidence='inferred', analyzer='workspace_android_chain', **extra))
        return True

    for key, group in requests.items():
        matches = calls.get(key, [])
        status = 'unmatched_sender'
        if len(group) != 1 or len(matches) > 1:
            status = 'ambiguous_sender'
        elif len(matches) == 1:
            e = matches[0]
            status = 'sender_candidate' if add(nodes[e['source']], group[0], 'interaction_android_request',
                path=e['path'], line=e['line'], resolution='same_line_android_api',
                **{k:e[k] for k in ('offset', 'offset_unit') if k in e}) else 'budget_exceeded'
        for n in group:
            n['android_sender_status'] = status
            counts[status] += 1

    class_handlers = set()
    for manifest in nodes.values():
        if manifest.get('kind') != 'android_manifest' or manifest.get('source_set') != 'main' or not manifest.get('module_id'):
            continue
        path = manifest.get('path')
        if not isinstance(path, str) or not path.endswith('/AndroidManifest.xml'):
            continue
        base = PurePosixPath(path).parent.as_posix()
        declared_activities = defaultdict(list)
        for n in children[manifest['id']]:
            if n.get('android_component_type') == 'activity':
                declared_activities[n.get('android_component_class')].append(n)
        for component in children[manifest['id']]:
            if component.get('kind') != 'android_component' or component.get('android_component_type') not in {'activity','activity-alias'}:
                continue
            cls = component.get('android_component_class')
            if component['android_component_type'] == 'activity-alias':
                cls = component.get('android_alias_target', '')
                if cls.startswith('.') or (cls and '.' not in cls):
                    prefix = component.get('android_namespace') or component.get('android_manifest_package')
                    cls = prefix + '.' + cls.lstrip('.') if prefix else ''
                # An alias must target a declared activity in this same manifest.
                declared = declared_activities.get(cls, [])
                if len(declared) != 1:
                    cls = ''
            candidates = classes.get((component.get('project_id'), 'L'+cls.replace('.','/')+';'), []) if cls else []
            candidates = [n for n in candidates if isinstance(n.get('path'), str) and n['path'].startswith((base+'/java/', base+'/kotlin/'))]
            status = 'unmatched_class'
            if len(candidates) > 1:
                status = 'ambiguous_class'
            elif len(candidates) == 1:
                target = candidates[0]
                if add(component,target,'interaction_android_component',path=path,resolution='main_source_class_candidate'):
                    status = 'class_candidate'
                    handlers = defaultdict(list)
                    for method in children[target['id']]:
                        if method.get('kind') == 'method' and (name := lifecycle_name(method)):
                            signature = method.get('jvm_signature') or method.get('jvm_signature_candidate')
                            handlers[(name,signature)].append(method)
                    linked, ambiguous, budget_skipped = 0, 0, 0
                    for group in handlers.values():
                        if len(group) != 1:
                            ambiguous += 1
                            continue
                        method = group[0]
                        pair = (target['id'],method['id'])
                        if pair in class_handlers or add(target,method,'interaction_android_lifecycle',
                                path=method.get('path'),line=method.get('line'),resolution='declared_lifecycle_signature_candidate'):
                            class_handlers.add(pair)
                            linked += 1
                        else:
                            budget_skipped += 1
                    component['android_lifecycle_count'] = linked
                    component['android_lifecycle_ambiguous_count'] = ambiguous
                    component['android_lifecycle_status'] = ('budget_exceeded' if budget_skipped else 'partial_ambiguity' if ambiguous else
                        'lifecycle_candidates' if linked else 'no_direct_lifecycle_candidate')
                else:
                    status = 'budget_exceeded'
            component['android_class_status'] = status
            counts[status] += 1
    return dict(graph,nodes=list(nodes.values()),edges=edges,android_chain_links=dict(sorted(counts.items())),
                limitations=[*graph.get('limitations',[]),
                    'Android sender candidates require a unique same-line qualified API call; source revision agreement, argument flow and launch are unverified',
                    'Activity lifecycle candidates cover direct declarations in conventional main roots; inherited handlers, overrides, effective variants and runtime dispatch are unverified'])
