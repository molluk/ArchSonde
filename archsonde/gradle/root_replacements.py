# SPDX-License-Identifier: GPL-3.0-only
"""Буквальная замена корней: физическая инвентаризация остаётся неизменной."""
from collections import defaultdict
from pathlib import PurePosixPath

from .custom_roots import CONTROL, MAX_ROOTS, _header, _safe_path, _statement


def _literal_list(ts):
    """Только Groovy-список или Kotlin listOf, включая пустой список."""
    values = [t.value for t in ts]
    if values[:1] == ['['] and values[-1:] == [']']:
        args = ts[1:-1]
    elif values[:2] == ['listOf', '('] and values[-1:] == [')'] and ts[0].kind == 'identifier':
        args = ts[2:-1]
    else:
        return None
    if not args:
        return ()
    if len(args) % 2 != 1 or any(
        (t.kind != 'string' or not _safe_path(t.value)) if i % 2 == 0
        else (t.kind != 'symbol' or t.value != ',') for i, t in enumerate(args)
    ):
        return None
    return tuple(t.value for t in args[::2])


def _operation(scope, ts):
    if not ts or not scope or scope[0] != 'set':
        return None, False
    if len(scope) == 3:
        kind, rest = scope[2], ts
    elif len(ts) >= 2 and ts[0].kind == 'identifier' and ts[0].value in {'java', 'kotlin'}:
        if ts[1].kind != 'symbol' or ts[1].value != '.':
            return None, True
        kind, rest = ts[0].value, ts[2:]
    else:
        return None, False
    v = [t.value for t in rest]
    if v[:2] == ['setSrcDirs', '('] and v[-1:] == [')']:
        paths = _literal_list(rest[2:-1])
    elif v[:2] == ['srcDirs', '=']:
        paths = _literal_list(rest[2:])
    else:
        added = _statement(ts, scope)
        if added:
            return (scope[1], kind, 'add', tuple(r[2] for r in added), ts[0].line), False
        return None, True
    if paths is None:
        return None, True
    return (scope[1], kind, 'replace', paths, ts[0].line), False


def parse_root_replacements(ts):
    """Не выводим итоговую замену при неизвестном управлении или DSL.

    Порядок операций важен; неизвестные выражения не принимаются за пустой список.
    """
    if not any(t.kind == 'identifier' and t.value in {'srcDirs', 'setSrcDirs'} for t in ts):
        return [], None
    # Не выдаём обычные добавочные вызовы за замену.
    has_replacement = any(t.kind == 'identifier' and (t.value == 'setSrcDirs' or (
        t.value == 'srcDirs' and i + 1 < len(ts) and ts[i + 1].value == '=')) for i, t in enumerate(ts))
    if not has_replacement:
        return [], None
    if any((t.kind == 'symbol' and t.value == '/') or (t.kind == 'identifier' and t.value in CONTROL) for t in ts):
        return [], 'ambiguous_script'
    scopes, brackets, stmt, operations = [()], [], [], []
    containers = set()
    known_source_sets = 0
    for t in ts:
        sym = t.value if t.kind == 'symbol' else None
        if sym in {'(', '['}:
            brackets.append(sym)
        elif sym in {')', ']'}:
            if not brackets or brackets.pop() != {')': '(', ']': '['}[sym]:
                return [], 'malformed_script'
        if brackets:
            if sym in {'{', '}'}:
                return [], 'unsupported_expression'
            if t.kind != 'newline':
                stmt.append(t)
            continue
        if sym == '{':
            parent = scopes[-1]
            child = _header(stmt, parent)
            if child == ('sourceSets',):
                containers.add(parent)
                known_source_sets += 1
            if parent == ('sourceSets',) and (child is None or child[1] in {'all', 'configureEach', 'matching', 'whenObjectAdded'}):
                return [], 'unsupported_source_set_block'
            if parent and parent[0] == 'set' and child is None:
                return [], 'unsupported_source_set_block'
            scopes.append(child)
            stmt = []
        elif sym in {'}', ';'} or t.kind == 'newline':
            if scopes[-1] == ('sourceSets',) and stmt:
                return [], 'unsupported_source_set_statement'
            op, unknown = _operation(scopes[-1], stmt)
            if unknown:
                return [], 'unsupported_root_operation'
            if op:
                operations.append(op)
                if len(operations) > MAX_ROOTS:
                    return [], 'root_operation_budget'
            stmt = []
            if sym == '}':
                if len(scopes) == 1:
                    return [], 'malformed_script'
                scopes.pop()
        else:
            stmt.append(t)
    if len(scopes) != 1 or brackets:
        return [], 'malformed_script'
    if len(containers) != 1 or known_source_sets != sum(t.kind == 'identifier' and t.value == 'sourceSets' for t in ts):
        return [], 'source_set_scope_unverified'
    # Непосредственно распознанные замены должны покрывать все упоминания setSrcDirs/присваивания srcDirs.
    expected = sum(t.kind == 'identifier' and (t.value == 'setSrcDirs' or (
        t.value == 'srcDirs' and i + 1 < len(ts) and ts[i + 1].value == '=')) for i, t in enumerate(ts))
    if sum(op[2] == 'replace' for op in operations) != expected:
        return [], 'source_set_scope_unverified'
    return operations, None


def attach_root_replacements(graph, models):
    """Помечаем корни как кандидаты; не удаляем файлы и историю деклараций.

    Модели: (ID модуля, скрипт, упорядоченные операции). Все пути уже должны
    присутствовать в графе после attach_custom_roots.
    """
    nodes = {n['id']: n for n in graph['nodes']}
    edges = graph['edges']
    roots = defaultdict(list)
    for n in nodes.values():
        if n.get('kind') == 'gradle_source_set':
            roots[n.get('module_id'), n.get('source_set'), n.get('source_root_kind')].append(n)
    seen = {(e['source'], e['target'], e['kind'], e.get('line')) for e in edges}
    for owner, script, operations in models:
        if owner not in nodes or 'file:' + script not in nodes:
            continue
        groups = defaultdict(list)
        for source_set, kind, mode, paths, line in operations:
            groups[source_set, kind].append((mode, paths, line))
        for (source_set, kind), ops in sorted(groups.items()):
            active, replacements = set(), []
            for mode, paths, line in ops:
                full = {(PurePosixPath(script).parent / p).as_posix() for p in paths}
                if mode == 'replace':
                    active = full
                    replacements.append(line)
                elif replacements:
                    active.update(full)
            if not replacements:
                continue
            candidates = roots[owner, source_set, kind]
            if not active.issubset({n.get('path') for n in candidates}):
                graph['diagnostics'].append(dict(kind='source_root_replacement_incomplete', path=script, source_set=source_set, source_root_kind=kind))
                continue
            pid = f'gradle_source_root_policy:{owner}:{source_set}:{kind}'
            if pid not in nodes:
                policy = dict(id=pid, kind='gradle_source_root_policy', name=f'{source_set} · {kind} · replace',
                              module_id=owner, source_set=source_set, source_root_kind=kind, path=script,
                              evidence='inferred', analyzer='gradle_root_replacements')
                nodes[pid] = policy
                graph['nodes'].append(policy)
            def link(src, dst, relation, evidence='inferred', line=None):
                identity = (src, dst, relation, line)
                if identity in seen:
                    return
                edge = dict(source=src, target=dst, kind=relation, evidence=evidence,
                            analyzer='gradle_root_replacements', path=script)
                if line is not None:
                    edge['line'] = line
                edges.append(edge)
                seen.add(identity)
            link(owner, pid, 'contains_source_root_policy')
            for line in replacements:
                link('file:' + script, pid, 'declares_root_replacement', 'declared', line)
            for n in candidates:
                effective = n.get('path') in active
                n['source_root_status'] = 'replacement_candidate' if effective else 'superseded_candidate'
                link(pid, n['id'], 'candidate_effective_root' if effective else 'candidate_superseded_root')
    graph['source_root_replacement_count'] = sum(n.get('kind') == 'gradle_source_root_policy' for n in nodes.values())
    return graph
