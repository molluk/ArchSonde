# SPDX-License-Identifier: GPL-3.0-only
"""Буквальные добавочные корни Gradle без исполнения DSL."""
from collections import defaultdict
from pathlib import PurePosixPath
import re

SET_NAME = re.compile(r'[A-Za-z][A-Za-z0-9_]{0,127}\Z')
SEGMENT = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_. -]{0,127}\Z')
IGNORED = {'build', 'target', 'dist', 'node_modules', 'venv', '__pycache__', 'archsonde-out'}
CONTROL = {'if', 'else', 'for', 'while', 'when', 'switch', 'try', 'catch', 'finally', 'do'}
MAX_ROOTS = 10000
MAX_LINKS = 100000


def _safe_path(value):
    parts = value.split('/')
    return (len(value) <= 512 and 0 < len(parts) <= 32 and
            all(SEGMENT.fullmatch(p) and p not in IGNORED for p in parts))


def _header(ts, parent):
    """Распознаём только точные заголовки ожидаемых блоков."""
    v = [t.value for t in ts]
    k = [t.kind for t in ts]
    if parent == () and v == ['android'] and k == ['identifier']:
        return ('android',)
    if parent in {(), ('android',)} and v == ['sourceSets'] and k == ['identifier']:
        return ('sourceSets',)
    if parent == ('sourceSets',):
        if len(ts) == 1 and k == ['identifier'] and SET_NAME.fullmatch(v[0]):
            return ('set', v[0])
        if len(ts) == 4 and k == ['identifier', 'symbol', 'string', 'symbol'] and v[0] in {'getByName', 'named'} and v[1] == '(' and v[3] == ')' and SET_NAME.fullmatch(v[2]):
            return ('set', v[2])
    if parent and parent[0] == 'set' and len(parent) == 2 and k == ['identifier'] and v[0] in {'java', 'kotlin'}:
        return (*parent, v[0])
    return None


def _statement(ts, scope):
    if not ts or not scope or scope[0] != 'set':
        return []
    if len(scope) == 3:
        kind, rest = scope[2], ts
    elif len(ts) >= 4 and ts[0].kind == 'identifier' and ts[0].value in {'java', 'kotlin'} and ts[1].kind == 'symbol' and ts[1].value == '.':
        kind, rest = ts[0].value, ts[2:]
    else:
        return []
    if not rest or rest[0].kind != 'identifier' or rest[0].value not in {'srcDir', 'srcDirs'}:
        return []
    method = rest[0].value
    args = rest[1:]
    if args and args[0].kind == 'symbol' and args[0].value == '(':
        if len(args) < 3 or args[-1].kind != 'symbol' or args[-1].value != ')':
            return []
        args = args[1:-1]
    if not args or len(args) % 2 != 1 or (method == 'srcDir' and len(args) != 1):
        return []
    if any((t.kind != 'string' or not _safe_path(t.value)) if i % 2 == 0 else (t.kind != 'symbol' or t.value != ',') for i, t in enumerate(args)):
        return []
    return [(scope[1], kind, t.value, ts[0].line) for t in args[::2]]


def custom_roots(ts):
    """Разбираем только прямые srcDir/srcDirs; присваивания не интерпретируем.

    При неоднозначном управлении или незакрытых блоках не создаём деклараций.
    """
    if any((t.kind == 'symbol' and t.value == '/') or (t.kind == 'identifier' and t.value in CONTROL) for t in ts):
        return []
    scopes = [()]
    statement = []
    parens = []
    result = []
    for t in ts:
        sym = t.value if t.kind == 'symbol' else None
        if sym in {'(', '['}:
            parens.append(sym)
        elif sym in {')', ']'}:
            if not parens or parens.pop() != {')': '(', ']': '['}[sym]:
                return []
        if parens:
            if sym in {'{', '}'}:
                return []
            if t.kind != 'newline':
                statement.append(t)
            continue
        if sym == '{':
            scopes.append(_header(statement, scopes[-1]))
            statement = []
        elif sym == '}' or sym == ';' or t.kind == 'newline':
            result.extend(_statement(statement, scopes[-1]))
            if len(result) > MAX_ROOTS:
                return []
            statement = []
            if sym == '}':
                if len(scopes) == 1:
                    return []
                scopes.pop()
        else:
            statement.append(t)
    return result if len(scopes) == 1 and not parens else []


def attach_custom_roots(graph, declarations):
    """Привязываем только уже инвентаризованные файлы того же модуля.

    Декларация подтверждена текстом; принадлежность файлов остаётся кандидатом.
    Не пересекаем границы модулей и не читаем дополнительные директории.
    """
    nodes = {n['id']: n for n in graph['nodes']}
    edges = graph['edges']
    owners = defaultdict(set)
    for e in edges:
        if e['kind'] == 'contains' and nodes[e['source']].get('kind') in {'module_candidate', 'module'} and nodes[e['target']].get('kind') == 'file':
            owners[e['target']].add(e['source'])
    # Индекс по префиксам строится только для реально запрошенных корней.
    groups = defaultdict(list)
    for owner, script, source_set, kind, relative, line in declarations:
        if owner not in nodes or 'file:' + script not in nodes or not _safe_path(relative):
            continue
        path = (PurePosixPath(script).parent / relative).as_posix()
        groups[owner, source_set, kind, path].append((script, line))
    if len(groups) > MAX_ROOTS:
        graph['diagnostics'].append(dict(kind='custom_source_root_budget_exceeded', count=len(groups)))
        groups = dict(sorted(groups.items())[:MAX_ROOTS])
    by_path = defaultdict(list)
    for key in groups:
        owner, _, kind, path = key
        by_path[owner, kind, path].append(key)
    matches = defaultdict(list)
    budget = MAX_LINKS
    for fid, node in sorted(nodes.items()):
        if node.get('kind') != 'file' or len(owners[fid]) != 1 or node.get('language') not in {'java', 'kotlin'}:
            continue
        owner = next(iter(owners[fid]))
        path = node.get('path', '')
        if not isinstance(path, str):
            continue
        for parent in PurePosixPath(path).parents:
            for key in by_path.get((owner, node['language'], parent.as_posix()), ()):
                if budget:
                    matches[key].append(fid)
                    budget -= 1
                else:
                    break
    if not budget:
        graph['diagnostics'].append(dict(kind='custom_source_link_budget_reached'))
    seen = {(e['source'], e['target'], e['kind']) for e in edges}
    declared_edges = {(e['source'], e['target'], e.get('path'), e.get('line')) for e in edges if e['kind'] == 'declares_source_root'}
    for (owner, source_set, kind, path), origins in sorted(groups.items()):
        sid = f'gradle_source_set:{owner}:{source_set}:{kind}:{path}'
        if sid not in nodes:
            n = dict(id=sid, kind='gradle_source_set', name=f'{source_set} · {kind}', source_set=source_set,
                     source_root_kind=kind, path=path, module_id=owner, evidence='inferred', analyzer='gradle_source_layout')
            nodes[sid] = n
            graph['nodes'].append(n)
        def connect(src, dst, relation, **extra):
            key = (src, dst, relation)
            if key not in seen:
                edges.append(dict(source=src, target=dst, kind=relation, analyzer='gradle_custom_roots', evidence='inferred', path=path, **extra))
                seen.add(key)
        connect(owner, sid, 'contains_source_set')
        for script, line in sorted(set(origins)):
            edge = dict(source='file:' + script, target=sid, kind='declares_source_root', analyzer='gradle_custom_roots', evidence='declared', path=script, line=line)
            identity = (edge['source'], edge['target'], script, line)
            if identity not in declared_edges:
                edges.append(edge)
                declared_edges.add(identity)
        for fid in matches[(owner, source_set, kind, path)]:
            connect(sid, fid, 'contains')
    graph['source_set_count'] = sum(n.get('kind') == 'gradle_source_set' for n in nodes.values())
    return graph
