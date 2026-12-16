# SPDX-License-Identifier: GPL-3.0-only
"""Кандидаты исходных классов для одного импортированного экземпляра; без файлов и устройства."""
from collections import defaultdict
import hashlib
import json

from archsonde.core.android_screen_links import descriptor
from archsonde.core.source_location import relative_source
from archsonde.runtime.screen_snapshot import normalize_snapshot, query_snapshot, token

MAX_NODES = 100000
MAX_EDGES = 200000
MAX_PAGE = 10
ANALYSES = {'java_source', 'kotlin_source', 'unified_source', 'workspace'}


def query_runtime_source(graph, raw, instance, *, limit=10, offset=0, graph_sha256=None):
    """Только точное имя JVM; совпадение не подтверждает тип, сборку или происхождение APK."""
    if not token(instance):
        raise ValueError('Invalid runtime instance ID')
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE or type(offset) is not int or not 0 <= offset <= MAX_NODES:
        raise ValueError('Invalid runtime source pagination')
    observation = normalize_snapshot(raw)
    row = next((r for r in observation['instances'] if r['id'] == instance), None)
    if row is None:
        raise ValueError('Unknown runtime instance ID')
    if graph.get('schema_version') != 1 or len(graph['nodes']) > MAX_NODES or len(graph['edges']) > MAX_EDGES:
        raise ValueError('Unsupported runtime source graph')
    digest = graph_sha256 or hashlib.sha256(json.dumps(graph, sort_keys=True, ensure_ascii=True,
                                                       separators=(',', ':')).encode('ascii')).hexdigest()
    observation_hash = query_snapshot(raw, limit=1)['observation_sha256']
    base = dict(instance=dict(row), observation_sha256=observation_hash, graph_sha256=digest,
                complete=False, evidence='runtime_class_name_candidate',
                limitation='Imported class name only; runtime build, class loader and subtype unverified')
    if graph.get('analysis') not in ANALYSES:
        return dict(base, status='unsupported_graph', total=0, items=[], next_offset=None)
    visible = graph.get('view', {}).get('projects') if graph.get('projects') else None
    nodes = {n['id']: n for n in graph['nodes']}
    if len(nodes) != len(graph['nodes']):
        raise ValueError('Duplicate graph node ID')
    files, modules = defaultdict(list), defaultdict(set)
    for n in nodes.values():
        if n.get('kind') == 'file':
            files[(n.get('project_id'), n.get('path'))].append(n['id'])
    for e in graph['edges']:
        if e.get('kind') != 'contains':
            continue
        a, b = nodes.get(e['source']), nodes.get(e['target'])
        if a and b and a.get('kind') == 'module_candidate' and b.get('kind') == 'file' and a.get('project_id') == b.get('project_id'):
            modules[b['id']].add(a['id'])
    wanted = 'L' + row['class_name'].replace('.', '/') + ';'
    candidates = []
    for n in nodes.values():
        if n.get('kind') != 'class' or (visible is not None and n.get('project_id') not in visible) or descriptor(n) != wanted:
            continue
        try:
            path = relative_source(n.get('path'))
        except ValueError:
            continue
        if not path.lower().endswith(('.java', '.kt')):
            continue
        key = n['id']
        project = n.get('project_id')
        if not isinstance(key, str) or not 1 <= len(key) <= 4096 or (project is not None and (not isinstance(project, str) or len(project) > 128)):
            continue
        file_ids = files[(project, path)]
        file_id = file_ids[0] if len(file_ids) == 1 else None
        owners = modules[file_id] if file_id is not None else set()
        module = next(iter(owners)) if len(owners) == 1 else None
        if module is not None and (not isinstance(module, str) or len(module) > 4096):
            module = None
        line = n.get('line')
        jvm_evidence = n.get('jvm_identity_evidence')
        if descriptor({'jvm_descriptor': n.get('jvm_descriptor'), 'jvm_identity_evidence': jvm_evidence}) != wanted:
            jvm_evidence = 'fir_qualified_name'
        candidates.append(dict(node=key, project_id=project, path=path,
                               line=line if type(line) is int and line > 0 else None,
                               module_id=module, module_status='candidate' if module is not None else
                               'ambiguous' if len(owners) > 1 or len(file_ids) > 1 else 'unknown',
                               identity_evidence=jvm_evidence))
    candidates.sort(key=lambda n: n['node'])
    total = len(candidates)
    items = candidates[offset:offset+limit]
    # Ограничиваем и количество строк, и размер Unicode-выдачи MCP.
    while len(items) > 1 and len(json.dumps(items, ensure_ascii=True)) > 90000:
        items.pop()
    if len(json.dumps(items, ensure_ascii=True)) > 90000:
        raise ValueError('Runtime source row exceeds result budget')
    return dict(base, status='unique_candidate' if total == 1 else 'ambiguous_candidates' if total else 'unmatched',
                total=total, items=items, next_offset=offset+len(items) if offset+len(items) < total else None)
