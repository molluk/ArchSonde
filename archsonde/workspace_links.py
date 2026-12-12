# SPDX-License-Identifier: GPL-3.0-only
"""Сопоставление внешних JVM-вызовов с объявлениями подключённых проектов."""
from collections import defaultdict

MAX_EDGES = 100000


def link_calls(graph):
    """Только прямые объявленные зависимости и точные JVM-идентичности.

    Исходные рёбра остаются на месте. Совпадение сигнатуры не доказывает,
    что библиотека собрана именно из подключённого снимка исходников.
    """
    nodes = {n['id']: n for n in graph['nodes']}
    dependencies = defaultdict(set)
    owners = defaultdict(set)
    classes = defaultdict(set)
    methods = defaultdict(set)
    for e in graph['edges']:
        a, b = nodes[e['source']], nodes[e['target']]
        if e['kind'] == 'project_depends_on':
            dependencies[a['project_id']].add(b['project_id'])
        elif e['kind'] == 'contains' and a.get('kind') == 'class' and b.get('kind') == 'method':
            if a.get('project_id') == b.get('project_id'):
                owners[b['id']].add(a['id'])
    def descriptor(n):
        return n.get('jvm_descriptor') or n.get('descriptor')
    for n in nodes.values():
        if n.get('kind') == 'class' and descriptor(n):
            classes[(n['project_id'], descriptor(n))].add(n['id'])
        if n.get('kind') != 'method' or len(owners[n['id']]) != 1:
            continue
        owner = nodes[next(iter(owners[n['id']]))]
        desc = descriptor(owner)
        name = n.get('jvm_name') or n.get('name')
        sig = n.get('jvm_signature') or n.get('signature')
        if all(isinstance(x, str) and x for x in (desc, name, sig)) and name not in {'<init>', '<clinit>'}:
            methods[(n['project_id'], desc + '->' + name + sig)].add(n['id'])
    edges, added = [], []
    counts = dict(matched=0, ambiguous=0, unmatched=0, budget_exceeded=0)
    for original in graph['edges']:
        e = dict(original)
        edges.append(e)
        a, b = nodes[e['source']], nodes[e['target']]
        if e.get('resolution') not in {'resolved_external', 'inferred_external'} or e['kind'] not in {'calls', 'candidate_call'}:
            continue
        if a.get('kind') != 'method' or b.get('kind') != 'method_reference' or a['project_id'] != b['project_id']:
            continue
        ref = b.get('source_node_id', '') if b.get('source_analysis') == 'java_source' else b.get('original_id', '')
        if not ref.startswith('external:') or '->' not in ref:
            continue
        identity = ref.removeprefix('external:')
        desc, _ = identity.split('->', 1)
        deps = dependencies[a['project_id']]
        class_ids = set().union(*(classes[(p, desc)] for p in deps))
        targets = set().union(*(methods[(p, identity)] for p in deps))
        # Даже одна найденная перегрузка не снимает неоднозначность владельца.
        if len(class_ids) > 1 or len(targets) > 1:
            status = 'ambiguous'
        elif len(targets) != 1 or len(class_ids) != 1:
            status = 'unmatched'
        elif len(graph['edges']) + len(added) >= MAX_EDGES:
            status = 'budget_exceeded'
        else:
            status = 'matched'
            added.append(dict(e, target=next(iter(targets)), kind='candidate_call', evidence='inferred',
                              analyzer='workspace_jvm', resolution='cross_project_identity',
                              external_reference=e['target'], original_resolution=e['resolution']))
        counts[status] += 1
        e['link_status'] = status
    return dict(graph, edges=edges+added, cross_project_links=counts,
                limitations=[*graph.get('limitations', []),
                             'Cross-project JVM identity candidates; build and runtime correspondence unverified',
                             'Only direct declared project dependencies are considered'])
