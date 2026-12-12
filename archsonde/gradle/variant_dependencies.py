# SPDX-License-Identifier: GPL-3.0-only
"""Кандидаты зависимостей Android-варианта по буквальным конфигурациям."""
from collections import defaultdict

BUCKETS = ('implementation', 'api', 'compileOnly', 'runtimeOnly', 'compileOnlyApi')
REQUESTS = {'declares_dependency': 'gradle_project_path', 'declares_artifact': 'gradle_artifact',
            'candidate_catalog_artifact': 'gradle_artifact', 'candidate_catalog_bundle': 'gradle_bundle'}
PROVENANCE = ('path', 'line', 'configuration', 'catalog_path', 'catalog_alias', 'catalog_key', 'catalog_bundle')
MAX_VARIANT_DEPENDENCIES = 100000


def configuration_scopes(scopes):
    """Точное соответствие имён, без тестовых конфигураций и процессоров."""
    result = {b: ('main', b) for b in BUCKETS}
    for scope in scopes:
        if scope in {'main', 'test', 'androidTest', 'testFixtures'} or any(
            scope.startswith(p) and len(scope) > len(p) and scope[len(p)].isupper()
            for p in ('test', 'androidTest', 'testFixtures')
        ):
            continue
        for b in BUCKETS:
            result[scope + b[0].upper() + b[1:]] = (scope, b)
    return result


def attach_variant_dependencies(graph, variants):
    """Связываем только запросы из скрипта данного модуля, не resolved classpath.

    variants: (ID кандидата, путь скрипта, имена применимых областей).
    Сохраняем исходную конфигурацию и происхождение каждой декларации.
    """
    nodes = {n['id']: n for n in graph['nodes']}
    edges = graph['edges']
    requests = defaultdict(list)
    seen = set()
    for e in edges:
        if e['kind'] == 'candidate_variant_dependency':
            seen.add((e['source'], e['target'], *(e.get(k) for k in PROVENANCE)))
        elif e['kind'] in REQUESTS and nodes.get(e['target'], {}).get('kind') == REQUESTS[e['kind']]:
            path, config = e.get('path'), e.get('configuration')
            if isinstance(path, str) and isinstance(config, str) and e['source'] == 'file:' + path:
                requests[path, config].append(e)
    count = len(seen)
    for vid, script, scopes in variants:
        if nodes.get(vid, {}).get('kind') != 'android_variant':
            continue
        configs = configuration_scopes(scopes)
        pending = []
        local = set()
        for config, (scope, bucket) in configs.items():
            for e in requests.get((script, config), ()):
                identity = (vid, e['target'], *(e.get(k) for k in PROVENANCE))
                if identity in seen or identity in local:
                    continue
                local.add(identity)
                pending.append(dict(source=vid, target=e['target'], kind='candidate_variant_dependency',
                                    evidence='inferred', analyzer='android_variant_dependencies',
                                    variant_scope=scope, dependency_bucket=bucket,
                                    **{k: e[k] for k in PROVENANCE if k in e}))
                if count + len(pending) > MAX_VARIANT_DEPENDENCIES:
                    break
            if count + len(pending) > MAX_VARIANT_DEPENDENCIES:
                break
        if count + len(pending) > MAX_VARIANT_DEPENDENCIES:
            diagnostic = dict(kind='android_variant_dependency_budget_exceeded', path=script)
            if diagnostic not in graph['diagnostics']:
                graph['diagnostics'].append(diagnostic)
            continue
        edges.extend(pending)
        seen.update(local)
        count += len(pending)
    graph['android_variant_dependency_count'] = count
    return graph
