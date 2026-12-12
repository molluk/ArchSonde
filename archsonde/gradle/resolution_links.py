# SPDX-License-Identifier: GPL-3.0-only
"""Связи компонентов Gradle с артефактами выбранного classpath."""
from collections import defaultdict
import hashlib
import json

from .resolution import PART, MAX_NODES, MAX_EDGES, _index

STATS = ('resolved_component_count', 'direct_dependency_count', 'transitive_dependency_count',
         'dependency_constraint_count', 'unresolved_dependency_count')


def identity(node):
    values = tuple(node.get(k) for k in ('resolved_group', 'resolved_name', 'resolved_version'))
    return values if all(isinstance(v, str) and PART.fullmatch(v) for v in values) else None


def digest(graph):
    return hashlib.sha256(json.dumps(graph, sort_keys=True, ensure_ascii=True,
                                     separators=(',', ':')).encode('ascii')).hexdigest()


def link_resolution(classpath, resolution):
    """Соединяем независимые снимки по точной тройке GAV и области конфигурации.

    Не угадываем компонент по имени файла и не утверждаем совпадение ревизий.
    Несколько архивов компонента допустимы; неоднозначный компонент не выбираем.
    """
    analysis = classpath.get('analysis')
    if analysis not in {'classpath_manifest', 'classpath_reconciliation'}:
        raise ValueError('Expected imported or reconciled classpath graph')
    nodes = _index(classpath, analysis)
    incoming = _index(resolution, 'gradle_resolution')
    cps = [n for n in nodes.values() if n['kind'] == 'gradle_classpath']
    roots = [n for n in incoming.values() if n['kind'] == 'gradle_resolution']
    if len(cps) != 1 or len(roots) != 1:
        raise ValueError('Expected one classpath and one resolution configuration')
    cp, rr = cps[0], roots[0]
    if (cp['module_id'], cp['configuration']) != (rr['module_id'], rr['configuration']):
        raise ValueError('Resolution module or configuration differs from classpath')
    entries = {n['id']: n for n in nodes.values() if n['kind'] == 'classpath_entry'}
    members = {e['target'] for e in classpath['edges'] if e['source'] == cp['id'] and e['kind'] == 'reported_classpath_entry'}
    if members != set(entries):
        raise ValueError('Invalid classpath membership')
    if incoming.get('project', {}).get('kind') != 'project':
        raise ValueError('Missing resolution project root')
    remap = {k: 'resolution:' + k for k in incoming if k != 'project'}
    if set(remap.values()) & set(nodes):
        raise ValueError('Resolution node collision')
    added = []
    by_identity = defaultdict(list)
    for key, node in incoming.items():
        if key == 'project':
            continue
        if node['kind'] not in {'gradle_resolution', 'gradle_resolved_component', 'gradle_unresolved_dependency'}:
            raise ValueError('Unexpected resolution node kind')
        added.append(dict(node, id=remap[key], source_analysis='gradle_resolution', source_node_id=key))
        coord = identity(node)
        if node['kind'] == 'gradle_resolved_component' and coord is not None:
            by_identity[coord].append(remap[key])
    edges = list(classpath['edges'])
    for e in resolution['edges']:
        if e['source'] == 'project' and e['target'] == rr['id'] and e['kind'] == 'contains':
            continue
        if e['source'] not in remap or e['target'] not in remap or e['kind'] not in {'reported_dependency', 'reported_constraint'}:
            raise ValueError('Unexpected resolution edge')
        edges.append(dict(e, source=remap[e['source']], target=remap[e['target']], source_analysis='gradle_resolution'))
    edges.append(dict(source=cp['id'], target=remap[rr['id']], kind='candidate_classpath_resolution',
                      evidence='inferred', analyzer='resolution_links', configuration=cp['configuration']))
    matched = ambiguous = unmatched = 0
    for key, entry in entries.items():
        candidates = by_identity.get(identity(entry), ())
        if len(candidates) == 1:
            matched += 1
            edges.append(dict(source=candidates[0], target=key, kind='candidate_component_artifact',
                              evidence='inferred', analyzer='resolution_links', configuration=cp['configuration']))
        elif candidates:
            ambiguous += 1
        else:
            unmatched += 1
    if len(nodes) + len(added) > MAX_NODES or len(edges) > MAX_EDGES:
        raise ValueError('Linked resolution graph budget exceeded')
    return dict(classpath, analysis='classpath_resolution', complete=False, snapshot_verified=False,
                nodes=[*classpath['nodes'], *added], edges=edges,
                diagnostics=[*classpath.get('diagnostics', []), *resolution.get('diagnostics', [])],
                resolution_graph_sha256=digest(resolution), classpath_graph_sha256=digest(classpath),
                resolution_artifact_matches=matched, resolution_artifact_ambiguous=ambiguous,
                resolution_artifact_unmatched=unmatched,
                limitations=[*classpath.get('limitations', []), *resolution.get('limitations', []),
                             'Independent snapshots matched by exact module/configuration and reported GAV; revision not verified',
                             'An unmatched artifact or component does not imply a missing dependency'],
                **{k: resolution[k] for k in STATS if k in resolution})
