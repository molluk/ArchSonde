# SPDX-License-Identifier: GPL-3.0-only
"""Сопоставление заявленных запросов и идентичностей из снимка classpath."""
from collections import defaultdict
import re

PART = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.+~-]{0,127}\Z')
MAX_NODES = 50000
MAX_EDGES = 100000
BUCKETS = {'CompileClasspath': {'api', 'implementation', 'compileOnly', 'compileOnlyApi'},
           'RuntimeClasspath': {'api', 'implementation', 'runtimeOnly'}}
PROVENANCE = ('path', 'line', 'configuration', 'variant_scope', 'dependency_bucket', 'catalog_path', 'catalog_alias', 'catalog_key', 'catalog_bundle')


def component_fields(item, schema):
    """Строгая схема v1/v2: неизвестные компоненты оставляем без идентичности."""
    if not isinstance(item, dict) or set(item) not in ({'path', 'kind'}, {'path', 'kind', 'component'}):
        raise ValueError('Invalid classpath entry')
    if item['kind'] not in ('jar', 'aar', 'class_dir'):
        raise ValueError('Invalid classpath entry kind')
    if 'component' not in item:
        return {}
    c = item['component']
    if schema != 2 or not isinstance(c, dict) or set(c) != {'kind', 'group', 'name', 'version'} or c['kind'] != 'module':
        raise ValueError('Invalid classpath component')
    if any(not isinstance(c[k], str) or not PART.fullmatch(c[k]) for k in ('group', 'name', 'version')):
        raise ValueError('Invalid classpath component identity')
    return {'resolved_group': c['group'], 'resolved_name': c['name'], 'resolved_version': c['version']}


def _index(graph, analysis):
    if graph.get('schema_version') != 1 or graph.get('analysis') != analysis:
        raise ValueError('Unexpected graph analysis')
    nodes, edges = graph['nodes'], graph['edges']
    if len(nodes) > MAX_NODES or len(edges) > MAX_EDGES:
        raise ValueError('Graph budget exceeded')
    index = {n['id']: n for n in nodes}
    if len(index) != len(nodes) or any(not isinstance(k, str) or not k for k in index):
        raise ValueError('Duplicate or invalid graph node')
    if any(e['source'] not in index or e['target'] not in index for e in edges):
        raise ValueError('Dangling graph edge')
    return index


def reconcile_classpath(structure, snapshot):
    """Сопоставляем только точный модуль и вариант, без доказательства одной ревизии."""
    nodes = _index(structure, 'gradle_literals')
    imported = _index(snapshot, 'classpath_manifest')
    cps = [n for n in imported.values() if n['kind'] == 'gradle_classpath']
    if len(cps) != 1:
        raise ValueError('Expected one classpath configuration')
    cp = cps[0]
    owner, config = cp['module_id'], cp['configuration']
    if nodes.get(owner, {}).get('kind') != 'gradle_project_path':
        raise ValueError('Classpath module absent from structure')
    entries = [n for n in imported.values() if n['kind'] == 'classpath_entry']
    added = [cp, *entries]
    if any(n['id'] in nodes for n in added):
        raise ValueError('Classpath node collision')
    owners = {e['target'] for e in structure['edges'] if e['source'] == owner and e['kind'] == 'maps_to_candidate' and nodes[e['target']]['kind'] == 'module_candidate'}
    scope = None
    buckets = set()
    if len(owners) == 1:
        module = next(iter(owners))
        for suffix, allowed in BUCKETS.items():
            if not config.endswith(suffix):
                continue
            name = config[:-len(suffix)]
            variants = {e['target'] for e in structure['edges'] if e['source'] == module and e['kind'] == 'candidate_android_variant' and nodes[e['target']].get('module_id') == module and nodes[e['target']].get('name') == name and nodes[e['target']]['kind'] == 'android_variant'}
            if len(variants) == 1:
                scope, buckets = next(iter(variants)), allowed
    edges = list(structure['edges'])
    edges.append(dict(source=owner, target=cp['id'], kind='reported_classpath', evidence='declared', analyzer='classpath_manifest'))
    entry_ids = {n['id'] for n in entries}
    edges.extend(e for e in snapshot['edges'] if e['source'] == cp['id'] and e['target'] in entry_ids and e['kind'] == 'reported_classpath_entry')
    by_family = defaultdict(list)
    for n in entries:
        identity = tuple(n.get(k) for k in ('resolved_group', 'resolved_name', 'resolved_version'))
        if all(isinstance(v, str) and PART.fullmatch(v) for v in identity):
            by_family[identity[:2]].append(n)
    matched, requested = set(), set()
    matched_entries = set()
    if scope is not None:
        edges.append(dict(source=scope, target=cp['id'], kind='candidate_variant_classpath', evidence='inferred', analyzer='classpath_reconciliation', configuration=config))
        for e in structure['edges']:
            if e['source'] != scope or e['kind'] != 'candidate_variant_dependency' or e.get('dependency_bucket') not in buckets:
                continue
            n = nodes[e['target']]
            if n['kind'] != 'gradle_artifact':
                continue
            requested.add(n['id'])
            candidates = by_family.get((n.get('artifact_group'), n.get('artifact_name')), ())
            versions = {a['resolved_version'] for a in candidates}
            for a in candidates:
                status = ('multiple_reported_versions' if len(versions) > 1 else
                          'same_version' if a['resolved_version'] == n.get('requested_version') else 'different_version')
                edges.append(dict(source=n['id'], target=a['id'], kind='candidate_resolved_artifact', evidence='inferred',
                                  analyzer='classpath_reconciliation', resolution=status,
                                  **{k: e[k] for k in PROVENANCE if k in e}))
                matched.add(n['id'])
                matched_entries.add(a['id'])
                if len(edges) > MAX_EDGES:
                    raise ValueError('Reconciled graph edge budget exceeded')
    if len(nodes) + len(added) > MAX_NODES or len(edges) > MAX_EDGES:
        raise ValueError('Reconciled graph budget exceeded')
    diagnostics = list(structure.get('diagnostics', []))
    if scope is None:
        diagnostics.append(dict(kind='classpath_variant_scope_unverified', configuration=config, module_id=owner))
    return dict(structure, analysis='classpath_reconciliation', complete=False, snapshot_verified=False,
                nodes=[*structure['nodes'], *added], edges=edges, diagnostics=diagnostics,
                classpath_entry_count=len(entries), classpath_match_count=len(matched),
                classpath_unmatched_request_count=len(requested - matched),
                classpath_unmatched_entry_count=len(entries) - len(matched_entries),
                limitations=[*structure.get('limitations', []), *snapshot.get('limitations', []),
                             'Matching is by reported module coordinates in a selected Android variant; not proof of direct resolution or identical revision',
                             'Unmatched entries and requests do not imply missing dependencies or transitivity'])
