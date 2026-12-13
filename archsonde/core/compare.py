# SPDX-License-Identifier: GPL-3.0-only
"""Сопоставление идентичностей, не доказательство эквивалентности реализации."""
from collections import defaultdict
import json
from pathlib import Path
import re
from archsonde.core.kotlin_correlation import correlate_k2
from archsonde.core.build_evidence import assess_build_evidence

MAX_BYTES = 64 * 1024 * 1024
MAX_NODES = 100000
MAX_EDGES = 200000
CLASS = re.compile(r'L[^;\[.()\s]+;\Z')
TYPE = r'\[*(?:[ZBSCIJFD]|L[^;\[.()\s]+;)'
SIGNATURE = re.compile(r'\((?:' + TYPE + r')*\)(?:V|' + TYPE + r')\Z')


def load_graph(path: Path) -> dict:
    with path.open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('Graph input budget exceeded')
    return json.loads(data)


def index(graph, shared_mode):
    if graph.get('schema_version') != 1 or not isinstance(graph.get('analysis'), str):
        raise ValueError('Unsupported graph schema')
    nodes, edges = graph['nodes'], graph['edges']
    if not isinstance(nodes, list) or not isinstance(edges, list) or len(nodes) > MAX_NODES or len(edges) > MAX_EDGES:
        raise ValueError('Graph size or shape invalid')
    by_id = {}
    for n in nodes:
        key = n['id']
        if not isinstance(key, str) or not key or key in by_id:
            raise ValueError('Invalid or duplicate node ID')
        by_id[key] = n
    parents = defaultdict(set)
    for e in edges:
        if e['source'] not in by_id or e['target'] not in by_id:
            raise ValueError('Dangling graph edge')
        if e['kind'] == 'contains' and by_id[e['source']].get('kind') == 'class':
            parents[e['target']].add(e['source'])
    groups, unknown = defaultdict(list), []
    binary = graph['analysis'] in {'android_binary', 'jvm_binary'}
    # Анализаторы исходников должны явно предоставлять JVM-идентичности.
    def descriptor(n):
        value = n.get('descriptor' if binary else 'jvm_descriptor')
        return value if isinstance(value, str) and CLASS.fullmatch(value) else None
    for n in nodes:
        kind = n.get('kind')
        key = None
        if kind == 'class' and descriptor(n):
            key = ('jvm_class', descriptor(n))
        elif kind == 'method':
            owners = parents[n['id']]
            owner = descriptor(by_id[next(iter(owners))]) if len(owners) == 1 else None
            sig = n.get('signature' if binary else 'jvm_signature')
            name = n.get('name' if binary else 'jvm_name')
            if owner and isinstance(name, str) and name and isinstance(sig, str) and len(sig) <= 4096 and SIGNATURE.fullmatch(sig):
                key = ('jvm_method', owner, name, sig)
        elif shared_mode and kind in {'file', 'directory', 'module_candidate', 'gradle_project_path', 'bundle_module_candidate', 'dex', 'archive_entry'}:
            key = ('structural', kind, n['id'])
        view = {k: n[k] for k in ('id', 'kind', 'name', 'path', 'evidence', 'descriptor', 'signature', 'jvm_descriptor', 'jvm_signature', 'jvm_name') if k in n}
        if key is None:
            unknown.append(view)
        else:
            groups[key].append(view)
    return groups, sorted(unknown, key=lambda n: n['id'])


def compare(left, right, *, build_evidence=None):
    """Не считаем отсутствие совпадения доказательством удаления кода."""
    same = left.get('analysis') == right.get('analysis')
    a, ua = index(left, same)
    b, ub = index(right, same)
    rows = []
    for key in sorted(a.keys() | b.keys()):
        l = sorted(a.get(key, []), key=lambda n: n['id'])
        r = sorted(b.get(key, []), key=lambda n: n['id'])
        owner_ambiguous = key[0] == 'jvm_method' and any(len(g.get(('jvm_class', key[1]), [])) > 1 for g in (a, b))
        status = 'ambiguous' if len(l) > 1 or len(r) > 1 or owner_ambiguous else 'matched' if l and r else 'left_only' if l else 'right_only'
        rows.append(dict(identity=list(key), status=status, left=l, right=r))
    def meta(g):
        return dict(analysis=g['analysis'], revision=g.get('revision'), complete=g.get('complete'), diagnostics_count=len(g.get('diagnostics', [])))
    counts = {s: sum(r['status'] == s for r in rows) for s in ('matched', 'ambiguous', 'left_only', 'right_only')}
    result = dict(schema_version=1, analysis='comparison', left=meta(left), right=meta(right), counts=counts, rows=rows,
                uncomparable=dict(left=ua, right=ub),
                limitations=['Exact identity only, not equivalent implementation or build correspondence',
                             'Only-left/right is not proof of removal/addition; coverage may differ',
                             'Exact section ignores mapping; separate Kotlin candidate section supports explicit aliases; no edge or runtime comparison'])
    candidates = correlate_k2(left, right, b, source_side='left')
    if candidates is None:
        candidates = correlate_k2(right, left, a, source_side='right')
    if build_evidence is not None:
        if candidates is None:
            raise ValueError('Build evidence requires a clean pinned K2 and JVM/Android comparison')
        source = left if candidates['source_side'] == 'left' else right
        candidates['build_evidence'] = assess_build_evidence(build_evidence, source, candidates['provenance'])
    if candidates is not None:
        result['kotlin_binary_candidates'] = candidates
    return result

