# SPDX-License-Identifier: GPL-3.0-only
"""Группировка реально обнаруженных запросов версий в статическом снимке Gradle."""
from collections import Counter, defaultdict

REQUEST_EDGES = {'declares_artifact', 'candidate_catalog_artifact'}


def attach_version_groups(graph):
    """Добавляем навигационные группы, не выдавая расхождение за конфликт сборки.

    Считаем только ссылки из скриптов, не неиспользованные записи каталога и
    не дублирующие модульные рёбра. Область — весь снимок, а не classpath.
    """
    nodes = {n['id']: n for n in graph['nodes']}
    if len(nodes) != len(graph['nodes']):
        raise ValueError('Duplicate graph node IDs')
    if any(n.get('kind') == 'gradle_artifact_family' for n in nodes.values()):
        return graph
    requests = Counter()
    for e in graph['edges']:
        if e.get('kind') not in REQUEST_EDGES:
            continue
        source, target = nodes.get(e['source']), nodes.get(e['target'])
        if not source or not target or source.get('kind') != 'file' or target.get('kind') != 'gradle_artifact':
            raise ValueError('Invalid Gradle artifact request edge')
        requests[target['id']] += 1
    families = defaultdict(list)
    for key in requests:
        n = nodes[key]
        group, name, version = (n.get(k) for k in ('artifact_group', 'artifact_name', 'requested_version'))
        if not all(isinstance(x, str) and x and ':' not in x for x in (group, name, version)):
            raise ValueError('Invalid Gradle artifact identity')
        families[group, name].append((version, key))
    count = 0
    for (group, name), entries in sorted(families.items()):
        versions = sorted({v for v, _ in entries})
        if len(versions) < 2:
            continue
        family_id = f'gradle_artifact_family:{group}:{name}'
        if family_id in nodes:
            raise ValueError('Duplicate Gradle artifact family ID')
        graph['nodes'].append(dict(id=family_id, kind='gradle_artifact_family', name=f'{group}:{name}',
                                   artifact_group=group, artifact_name=name, requested_version_count=len(versions),
                                   evidence='inferred', analyzer='gradle_version_requests'))
        graph['edges'].append(dict(source='project', target=family_id, kind='contains_artifact_family',
                                   evidence='inferred', analyzer='gradle_version_requests'))
        for _, key in sorted(entries):
            graph['edges'].append(dict(source=family_id, target=key, kind='requested_artifact_version',
                                       evidence='inferred', analyzer='gradle_version_requests',
                                       request_count=requests[key]))
        graph.setdefault('diagnostics', []).append(dict(kind='multiple_requested_versions', node_id=family_id,
            artifact_group=group, artifact_name=name, requested_versions=versions, scope='snapshot',
            resolution_verified=False))
        count += 1
    graph['artifact_version_group_count'] = count
    return graph
