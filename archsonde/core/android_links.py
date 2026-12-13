# SPDX-License-Identifier: GPL-3.0-only
"""Консервативные кандидаты Android-маршрутизации в объединённом снимке."""
from collections import Counter, defaultdict
import re

MAX_EDGES = 100000
PACKAGE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\Z')
MAIN = 'android.intent.action.MAIN'
INFO = 'android.intent.category.INFO'
LAUNCHER = 'android.intent.category.LAUNCHER'
LEANBACK = 'android.intent.category.LEANBACK_LAUNCHER'
APIS = {'getLaunchIntentForPackage', 'getLeanbackLaunchIntentForPackage',
        'setPackage', 'setClassName', 'ComponentName'}


def link_android_requests(graph):
    """Сопоставляем по base applicationId, никогда не по namespace или package XML."""
    nodes = {n['id']: dict(n) for n in graph['nodes']}
    edges = list(graph['edges'])
    children = defaultdict(list)
    for e in edges:
        if e['kind'] == 'contains':
            children[e['source']].append(nodes[e['target']])
    manifests = defaultdict(list)
    for n in nodes.values():
        pkg = n.get('android_application_id')
        if (n.get('kind') == 'android_manifest' and n.get('source_set') == 'main'
                and n.get('module_id') and isinstance(pkg, str) and PACKAGE.fullmatch(pkg)):
            manifests[pkg].append(n)

    def categories(component):
        result = set()
        for filt in children[component['id']]:
            if filt.get('kind') != 'android_intent_filter':
                continue
            items = children[filt['id']]
            if any(x.get('kind') == 'android_filter_data' for x in items):
                continue
            if not any(x.get('kind') == 'android_filter_actions' and x.get('android_name') == MAIN for x in items):
                continue
            result.update(x.get('android_name') for x in items if x.get('kind') == 'android_filter_categories')
        return result

    # Индексируем компоненты один раз: тысячи запросов не должны повторять обход фильтров.
    component_index = {}
    for matches in manifests.values():
        for manifest in matches:
            classes, launches = defaultdict(list), defaultdict(list)
            for component in children[manifest['id']]:
                if component.get('kind') != 'android_component':
                    continue
                cls = component.get('android_component_class')
                if cls:
                    classes[cls].append(component)
                if component.get('android_component_type') in {'activity', 'activity-alias'}:
                    for cat in categories(component):
                        launches[cat].append(component)
            component_index[manifest['id']] = (classes, launches)
    counts = Counter()
    for request in nodes.values():
        if request.get('kind') != 'android_package_request':
            continue
        pkg, api = request.get('android_target_package'), request.get('android_api')
        if not isinstance(pkg, str) or not PACKAGE.fullmatch(pkg) or api not in APIS:
            status, matches = 'unsupported', []
        else:
            matches = manifests.get(pkg, [])
            if not matches:
                status = 'unmatched_package'
            elif len(matches) != 1:
                status = 'ambiguous_package'
            elif matches[0].get('project_id') == request.get('project_id'):
                status = 'same_project'
            else:
                status = 'package_candidate'
        target = matches[0] if status == 'package_candidate' else None
        if target is not None and api != 'setPackage':
            classes, launches = component_index[target['id']]
            if api in {'setClassName', 'ComponentName'}:
                # Переданная строка класса должна быть точной.
                candidates = classes.get(request.get('android_target_component'), [])
            elif api == 'getLeanbackLaunchIntentForPackage':
                candidates = launches.get(LEANBACK, [])
            else:
                candidates = launches.get(INFO, []) or launches.get(LAUNCHER, [])
            if not candidates:
                status, target = 'unmatched_component', None
            elif len(candidates) != 1:
                status, target = 'ambiguous_component', None
            else:
                candidate = candidates[0]
                if candidate.get('android_exported') == 'false' or candidate.get('android_enabled') == 'false':
                    status, target = 'blocked_declaration', None
                elif candidate.get('android_exported') != 'true' or candidate.get('android_enabled', 'true') != 'true':
                    status, target = 'access_unverified', None
                else:
                    status, target = 'component_candidate', candidate
        if target is not None:
            if len(edges) >= MAX_EDGES:
                status, target = 'budget_exceeded', None
            else:
                edges.append(dict(source=request['id'], target=target['id'], kind='interaction_android_package',
                                  evidence='inferred', analyzer='workspace_android_literals',
                                  resolution=status, contract=pkg, path=request.get('path'), line=request.get('line')))
        request['android_link_status'] = status
        request['android_package_match_count'] = len(matches)
        counts[status] += 1
    return dict(graph, nodes=list(nodes.values()), edges=edges, android_package_links=dict(sorted(counts.items())),
                limitations=[*graph.get('limitations', []),
                             'Android package links are lexical candidates against unmerged main manifests and base applicationId; variants, permissions and dispatch unverified'])
