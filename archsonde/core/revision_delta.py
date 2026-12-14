# SPDX-License-Identifier: GPL-3.0-only
"""Сравнение архитектурных снимков двух закреплённых ревизий, не тел методов."""
from collections import Counter, defaultdict
import hashlib
import json
import re

from archsonde.core.compare import CLASS, SIGNATURE, MAX_NODES, MAX_EDGES

MODES = {'inventory', 'gradle_literals', 'gradle_resolution', 'java_source', 'kotlin_source'}
SHA = re.compile(r'(?:[0-9a-f]{40}|[0-9a-f]{64})\Z')
STATUSES = ('before_only', 'after_only', 'changed', 'context')
EDGE_KEYS = ('kind', 'evidence', 'analyzer', 'configuration', 'variant_scope',
             'dependency_bucket', 'requested_group', 'requested_name',
             'requested_version', 'dependency_origin', 'resolution', 'catalog_alias',
             'catalog_bundle', 'plugin_apply')
STRUCTURAL = {'project', 'file', 'directory', 'module_candidate', 'gradle_project_path',
              'gradle_bundle'}
NODE_KEYS = ('kind', 'name', 'path', 'line', 'evidence', 'sha256')
MAX_OUTPUT = 32 * 1024 * 1024


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'))


def digest(value):
    return hashlib.sha256(canonical(value).encode('ascii')).hexdigest()


def valid_text(value):
    return isinstance(value, str) and 0 < len(value) <= 4096 and not any(ord(c) < 32 for c in value)


def values(node, *keys):
    result = tuple(node.get(k) for k in keys)
    return result if all(valid_text(v) for v in result) else None


def descriptor(node):
    d = node.get('jvm_descriptor')
    return d if valid_text(d) and CLASS.fullmatch(d) else None


def method_key(node, owner):
    name, sig = node.get('jvm_name'), node.get('jvm_signature')
    if owner and valid_text(name) and valid_text(sig) and SIGNATURE.fullmatch(sig):
        return ('jvm_method', owner, name, sig)
    return None


def identity(node, owners, nodes, graph):
    """Не используем позиционные ID Java/Kotlin и номера компонентов Gradle."""
    kind = node['kind']
    if kind == 'class':
        if graph['analysis'] == 'kotlin_source' and graph.get('compiler_clean') is True:
            if node.get('kotlin_symbol_evidence') == 'fir_qualified_name' and valid_text(node.get('kotlin_class_id')):
                if node.get('kotlin_class_shape') in {'reference', 'generic_reference', 'value_class'}:
                    return ('fir_class', node['kotlin_class_id'])
        d = descriptor(node)
        return ('jvm_class', d) if d else None
    if kind == 'method':
        if graph['analysis'] == 'kotlin_source' and graph.get('compiler_clean') is True:
            # Сигнатура FIR — кандидат идентичности в одном фронтенде, не JVM ABI.
            if (node.get('kotlin_symbol_evidence') == 'fir_qualified_name'
                    and node.get('kotlin_type_evidence') == 'fir_debug_rendering'
                    and valid_text(node.get('kotlin_symbol_name'))
                    and valid_text(node.get('kotlin_return_type'))
                    and type(node.get('kotlin_is_suspend')) is bool
                    and 'kotlin_extension_receiver' in node
                    and isinstance(node.get('kotlin_context_types'), list)
                    and isinstance(node.get('kotlin_value_parameters'), list)):
                shape = [node.get(k) for k in ('kotlin_return_type', 'kotlin_is_suspend',
                         'kotlin_extension_receiver', 'kotlin_context_kind', 'kotlin_context_types',
                         'kotlin_value_parameters', 'kotlin_type_parameter_bounds')]
                encoded = canonical(shape)
                if len(encoded) <= 4096:
                    return ('fir_method', node['kotlin_symbol_name'], encoded)
        parents = owners[node['id']]
        return method_key(node, descriptor(nodes[next(iter(parents))])) if len(parents) == 1 else None
    if kind == 'method_reference':
        key = method_key(node, descriptor(node))
        return ('external_method', *key[1:]) if key else None
    if kind in STRUCTURAL:
        return (kind, node['id'])
    fields = {'gradle_artifact': ('artifact_group', 'artifact_name', 'requested_version'),
              'gradle_plugin': ('plugin_id', 'requested_version'),
              'gradle_resolved_component': ('resolved_group', 'resolved_name', 'resolved_version'),
              'gradle_resolution': ('module_id', 'configuration')}.get(kind)
    if fields:
        parts = values(node, *fields)
        if parts:
            return (kind, *parts)
    return None


def prepare(graph):
    """Проверяем бюджет, уникальность ID и целостность ссылок до сравнения."""
    if graph.get('schema_version') != 1 or graph.get('analysis') not in MODES:
        raise ValueError('Unsupported revision graph analysis')
    raw_nodes, edges = graph['nodes'], graph['edges']
    if not isinstance(raw_nodes, list) or not isinstance(edges, list) or len(raw_nodes) > MAX_NODES or len(edges) > MAX_EDGES:
        raise ValueError('Revision graph input budget exceeded')
    nodes, owners = {}, defaultdict(set)
    for n in raw_nodes:
        if not isinstance(n, dict) or not valid_text(n.get('id')) or not valid_text(n.get('kind')) or n['id'] in nodes:
            raise ValueError('Invalid revision graph node')
        nodes[n['id']] = n
    for e in edges:
        if (not isinstance(e, dict) or e.get('source') not in nodes or e.get('target') not in nodes
                or not valid_text(e.get('kind'))):
            raise ValueError('Invalid revision graph edge')
        if e['kind'] == 'contains' and nodes[e['source']]['kind'] == 'class':
            owners[e['target']].add(e['source'])
    groups, unknown = defaultdict(list), 0
    for n in raw_nodes:
        key = identity(n, owners, nodes, graph)
        if key:
            groups[key].append(n)
        else:
            unknown += 1
    # Дубликат владельца делает JVM-метод неоднозначным даже при уникальной сигнатуре.
    ambiguous = {k for k, group in groups.items() if len(group) != 1}
    ambiguous.update(k for k in groups if k[0] == 'jvm_method' and ('jvm_class', k[1]) in ambiguous)
    return groups, ambiguous, unknown, owners, nodes


def scope(graph):
    selected = graph.get('source_scope') or {}
    if not isinstance(selected, dict):
        raise ValueError('Invalid source scope')
    return {k: selected.get(k) for k in ('module', 'variant')}


def compare_revisions(left, right, before, after):
    """Сравниваем кратность связей; сдвиг строки сам по себе не является изменением."""
    if not all(isinstance(s, str) and SHA.fullmatch(s) for s in (before, after)):
        raise ValueError('Expected pinned Git commit identities')
    if left.get('analysis') != right.get('analysis'):
        raise ValueError('Revision comparison requires the same analysis')
    if scope(left) != scope(right) or any(left.get(k) != right.get(k) for k in ('compiler_frontend', 'compiler_version')):
        raise ValueError('Revision comparison requires matching scope and frontend')
    if any(g.get('revision') not in (None, rev) for g, rev in ((left, before), (right, after))):
        raise ValueError('Snapshot revision conflicts with selected commit')
    a, aa, au, ao, an = prepare(left)
    b, ba, bu, bo, bn = prepare(right)
    if left['analysis'] == 'gradle_resolution':
        if {k for k in a if k[0] == 'gradle_resolution'} != {k for k in b if k[0] == 'gradle_resolution'}:
            raise ValueError('Resolution module/configuration mismatch')
    ambiguous = aa | ba
    # Не сопоставляем метод ни с одной стороны, если его объявляющий класс неоднозначен.
    for groups, owners, nodes, graph in ((a, ao, an, left), (b, bo, bn, right)):
        for key, entries in groups.items():
            if key[0] not in {'jvm_method', 'fir_method'}:
                continue
            if any(identity(nodes[p], owners, nodes, graph) in ambiguous
                   for n in entries for p in owners[n['id']]):
                ambiguous.add(key)
    valid = sorted((a.keys() | b.keys()) - ambiguous)
    maps = [{}, {}]
    records = {}
    counts = Counter()
    for key in valid:
        old, new = (a.get(key) or [None])[0], (b.get(key) or [None])[0]
        rid = 'delta:' + digest(key)
        n = new or old
        status = 'before_only' if new is None else 'after_only' if old is None else 'context'
        # Хеш файла и перенос объявления видимы; тело отдельного метода не сравнивается.
        if old is not None and new is not None and n['kind'] not in {'project', 'method_reference'}:
            if (old.get('path') != new.get('path') or
                    (old.get('sha256') and new.get('sha256') and old['sha256'] != new['sha256'])):
                status = 'changed'
        counts[status] += 1
        item = {k: n[k] for k in NODE_KEYS if k in n and type(n[k]) in (str, int, bool)}
        item.update(id=rid, name=n['name'] if valid_text(n.get('name')) else n['id'],
                    delta_identity=canonical(key), delta_status=status)
        for i, (side, entry) in enumerate((('before', old), ('after', new))):
            if entry is not None:
                maps[i][entry['id']] = rid
                for k in ('id', 'path', 'line'):
                    if k in entry and type(entry[k]) in (str, int):
                        item['delta_' + side + '_' + k] = entry[k]
        records[rid] = item

    def relations(graph, mapping):
        result, skipped = Counter(), 0
        for edge in graph['edges']:
            src, dst = mapping.get(edge['source']), mapping.get(edge['target'])
            # Нельзя превращать неполную привязку вызова в удалённую связь.
            if src is None or dst is None or edge['kind'] in {'observed_call', 'unresolved_call'}:
                skipped += 1
                continue
            meta = {k: edge[k] for k in EDGE_KEYS if k in edge and type(edge[k]) in (str, int, bool)}
            result[(src, dst, canonical(meta))] += 1
        return result, skipped

    x, xu = relations(left, maps[0])
    y, yu = relations(right, maps[1])
    edges, used, edge_counts = [], set(), Counter()
    for key in sorted(x.keys() | y.keys()):
        p, q = x[key], y[key]
        if p == q:
            continue
        src, dst, meta = key
        status = 'before_only' if not q else 'after_only' if not p else 'changed'
        edge_counts[status] += 1
        used.update((src, dst))
        edges.append(dict(json.loads(meta), source=src, target=dst, delta_status=status,
                          delta_before_count=p, delta_after_count=q))
    nodes = [n for rid, n in records.items() if n['delta_status'] != 'context' or rid in used]
    if len(nodes) > 50000 or len(edges) > 100000:
        raise ValueError('Revision delta output graph budget exceeded')
    result = dict(schema_version=1, analysis='revision_delta', complete=False, revision=after,
                  delta_before=before, delta_after=after, delta_analysis=left['analysis'],
                  delta_before_sha256=digest(left), delta_after_sha256=digest(right),
                  delta_revision_verified=False, delta_before_complete=left.get('complete') is True,
                  delta_after_complete=right.get('complete') is True,
                  delta_before_clean=left.get('compiler_clean') is True,
                  delta_after_clean=right.get('compiler_clean') is True,
                  delta_scope=scope(left),
                  delta_node_counts={s: counts[s] for s in STATUSES},
                  delta_edge_counts={s: edge_counts[s] for s in STATUSES if s != 'context'},
                  delta_before_unknown=au, delta_after_unknown=bu,
                  delta_ambiguous_identities=len(ambiguous), delta_before_skipped_edges=xu,
                  delta_after_skipped_edges=yu, nodes=nodes, edges=edges,
                  limitations=['User-selected snapshots; commit identity is not snapshot attestation',
                               'Before/after-only is not proof of code deletion/addition; coverage may differ',
                               'FIR signatures are same-frontend candidates, not JVM ABI',
                               'Only comparable direct relationships and their multiplicity; no runtime or body equivalence'])
    if len(canonical(result)) > MAX_OUTPUT:
        raise ValueError('Revision delta output byte budget exceeded')
    return result
