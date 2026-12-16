# SPDX-License-Identifier: GPL-3.0-only
"""Контракт импортированного наблюдения Activity/Fragment, не сборщик данных."""
from collections import defaultdict, deque
import hashlib
import json
import re

MAX_INSTANCES = 4096
MAX_DEPTH = 128
TOKEN = re.compile(r'[A-Za-z0-9_.:$-]{1,128}\Z')
CLASS = re.compile(r'[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*\Z')


def token(value):
    return isinstance(value, str) and TOKEN.fullmatch(value) is not None


def normalize_snapshot(raw):
    """Проверяем целостность леса; порядок списка не означает z-order."""
    fields = {'schema_version', 'capture_id', 'package', 'pid', 'captured_at_ms', 'instances'}
    if not isinstance(raw, dict) or set(raw) != fields or type(raw['schema_version']) is not int or raw['schema_version'] != 1:
        raise ValueError('Invalid screen observation schema')
    if (not token(raw['capture_id']) or not isinstance(raw['package'], str)
            or len(raw['package']) > 255 or not CLASS.fullmatch(raw['package'])
            or type(raw['pid']) is not int or not 0 < raw['pid'] <= 2**31-1
            or type(raw['captured_at_ms']) is not int or not 0 <= raw['captured_at_ms'] <= 2**63-1):
        raise ValueError('Invalid observation identity')
    rows = raw['instances']
    if not isinstance(rows, list) or len(rows) > MAX_INSTANCES:
        raise ValueError('Invalid instance budget')
    index = {}
    children = defaultdict(list)
    roots = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'id', 'kind', 'class_name', 'parent_id'}:
            raise ValueError('Invalid instance fields')
        key, kind, cls, parent = (row[k] for k in ('id', 'kind', 'class_name', 'parent_id'))
        if (not token(key) or key in index or kind not in ('activity', 'fragment')
                or not isinstance(cls, str) or len(cls) > 512 or not CLASS.fullmatch(cls)
                or (kind == 'activity' and parent is not None)
                or (kind == 'fragment' and not token(parent))):
            raise ValueError('Invalid or duplicate instance')
        index[key] = dict(row)
        if parent is None:
            roots.append(key)
        else:
            children[parent].append(key)
    if any(parent not in index for parent in children):
        raise ValueError('Unknown parent instance')
    # Итеративно, без рекурсии и без объединения экземпляров одного класса.
    queue = deque((key, 0) for key in sorted(roots))
    ordered = []
    while queue:
        key, depth = queue.popleft()
        if depth > MAX_DEPTH:
            raise ValueError('Screen depth budget exceeded')
        ordered.append(dict(index[key], depth=depth))
        queue.extend((child, depth+1) for child in sorted(children[key]))
    if len(ordered) != len(index):
        raise ValueError('Cyclic or disconnected screen instances')
    return {**{k: raw[k] for k in fields-{'instances'}}, 'instances': ordered,
            'roots': sorted(roots), 'evidence': 'imported_runtime_observation',
            'complete': False}


def query_snapshot(raw, *, root=None, limit=100, offset=0):
    """Срез одной ветви наблюдения; абсолютная глубина сохраняется."""
    if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or not 0 <= offset <= MAX_INSTANCES:
        raise ValueError('Invalid screen observation pagination')
    snapshot = normalize_snapshot(raw)
    # Хеш нормализованного наблюдения не зависит от порядка входных экземпляров.
    digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True, ensure_ascii=True,
                                       separators=(',', ':')).encode('ascii')).hexdigest()
    rows = snapshot.pop('instances')
    if root is not None:
        if not token(root) or root not in {row['id'] for row in rows}:
            raise ValueError('Unknown runtime screen root')
        selected = {root}
        branch = []
        for row in rows:
            if row['id'] == root or row['parent_id'] in selected:
                branch.append(row)
                selected.add(row['id'])
        rows = branch
    return {**snapshot, 'observation_sha256': digest, 'root': root, 'total': len(rows),
            'items': rows[offset:offset+limit],
            'next_offset': offset+limit if offset+limit < len(rows) else None}
