# SPDX-License-Identifier: GPL-3.0-only
"""Проверка кандидата JVM-владельца по границам исходного снимка."""
from collections import defaultdict
from archsonde.jvm.kotlin_generic import CLASS_ID


def owner_index(nodes, edges):
    """Отбрасываем коллизии файловых классов и классов исходников.

    Несколько методов одного файла или класса не являются коллизией.
    Кандидаты не устанавливают фактическую JVM-идентичность.
    """
    parents = {e['target']: e['source'] for e in edges if e['kind'] == 'contains'}
    by_id = {n['id']: n for n in nodes}
    occupants = defaultdict(set)
    result = {}
    for n in nodes:
        if n['kind'] != 'class':
            continue
        key = n.get('kotlin_class_id')
        if isinstance(key, str) and CLASS_ID.fullmatch(key):
            occupants['L'+key.replace('.', '$')+';'].add(n['id'])
    for n in nodes:
        if n['kind'] != 'method':
            continue
        owner = n.get('kotlin_jvm_owner_hint')
        parent = by_id.get(parents.get(n['id']), {})
        if not owner or parent.get('kind') not in {'class', 'file'}:
            continue
        if parent['kind'] == 'class':
            key = parent.get('kotlin_class_id')
            if not isinstance(key, str) or not CLASS_ID.fullmatch(key) or owner != 'L'+key.replace('.', '$')+';':
                continue
        occupants[owner].add(parent['id'])
        result[n['id']] = owner
    return {key: owner for key, owner in result.items() if len(occupants[owner]) == 1}
