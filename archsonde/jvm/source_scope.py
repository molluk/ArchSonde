# SPDX-License-Identifier: GPL-3.0-only
"""Выбор исходников по статическому кандидату Android-варианта."""
from collections import defaultdict
from pathlib import Path, PurePosixPath
import os
import re

MODULE = re.compile(r'(?::|(?::[A-Za-z0-9_.-]+)+)\Z')
VARIANT = re.compile(r'[a-z][A-Za-z0-9_]{0,511}\Z')
MAX_SELECTED = 1500


def _relative(value, *, allow_root=False):
    if allow_root and value == '.':
        return PurePosixPath('.')
    if (not isinstance(value, str) or not value or len(value) > 4096
            or '\\' in value or ':' in value or any(ord(c) < 32 for c in value)
            or any(p in {'', '.', '..'} for p in value.split('/'))):
        raise ValueError('Invalid source scope path')
    return PurePosixPath(value)


def select_variant(graph, module, variant):
    """Только физические файлы выбранного модуля под связанными корнями.

    Java-каталоги могут содержать Kotlin; вложенные модули не включаем.
    Не подменяем одинаковые классы по приоритету source sets.
    """
    if not isinstance(module, str) or not MODULE.fullmatch(module) or not isinstance(variant, str) or not VARIANT.fullmatch(variant):
        raise ValueError('Expected Gradle module path and Android variant name')
    if graph.get('analysis') != 'gradle_literals' or graph.get('schema_version') != 1:
        raise ValueError('Expected static Gradle graph')
    nodes = {n['id']: n for n in graph['nodes']}
    edges = graph['edges']
    if len(nodes) != len(graph['nodes']) or any(e['source'] not in nodes or e['target'] not in nodes for e in edges):
        raise ValueError('Invalid source scope graph')
    owner = 'gradle:' + module
    physical = {e['target'] for e in edges if e['source'] == owner and e['kind'] == 'maps_to_candidate'
                and nodes[e['target']]['kind'] == 'module_candidate'}
    if len(physical) != 1 or nodes.get(owner, {}).get('kind') != 'gradle_project_path':
        raise ValueError('Gradle module mapping is missing or ambiguous')
    mid = next(iter(physical))
    module_path = _relative(nodes[mid]['path'], allow_root=True)
    choices = {e['target'] for e in edges if e['source'] == mid and e['kind'] == 'candidate_android_variant'
               and nodes[e['target']].get('kind') == 'android_variant'
               and nodes[e['target']].get('module_id') == mid and nodes[e['target']].get('name') == variant}
    if len(choices) != 1:
        raise ValueError('Android variant candidate is missing or ambiguous')
    vid = next(iter(choices))
    script_paths = {(module_path / n).as_posix() for n in ('build.gradle', 'build.gradle.kts')}
    global_issues = {'walk_error', 'source_set_budget_exceeded', 'custom_source_link_budget_reached'}
    local_issues = {'source_root_replacement_partial', 'source_root_replacement_incomplete', 'custom_source_root_budget_exceeded', 'script_skipped'}
    if any(d.get('kind') in global_issues or (d.get('kind') in local_issues and d.get('path') in script_paths)
           for d in graph.get('diagnostics', [])):
        raise ValueError('Source scope is incomplete; inspect Gradle diagnostics')
    roots = set()
    for e in edges:
        if e['source'] != vid or e['kind'] != 'candidate_variant_source_set':
            continue
        n = nodes[e['target']]
        if n.get('kind') != 'gradle_source_set' or n.get('module_id') != mid or n.get('source_root_status') == 'superseded_candidate' or n.get('source_root_kind') not in {'java', 'kotlin'}:
            raise ValueError('Invalid variant source root')
        path = _relative(n['path'])
        if not path.is_relative_to(module_path):
            raise ValueError('Variant source root outside module')
        roots.add(path)
    owners = defaultdict(set)
    for e in edges:
        if e['kind'] == 'contains' and nodes[e['source']]['kind'] == 'module_candidate' and nodes[e['target']]['kind'] == 'file':
            owners[e['target']].add(e['source'])
    selected = set()
    for fid, ids in owners.items():
        if ids != {mid}:
            continue
        n = nodes[fid]
        path = _relative(n['path'])
        if path.suffix in {'.java', '.kt'} and path.is_relative_to(module_path) and any(p in roots for p in path.parents):
            selected.add(path.as_posix())
            if len(selected) > MAX_SELECTED:
                raise ValueError('Variant source file budget exceeded')
    scope = dict(module=module, variant=variant, source_root_count=len(roots),
                 selected_file_count=len(selected), source_scope_verified=False)
    hint = nodes[owner].get('kotlin_module_name_hint')
    if isinstance(hint, dict) and hint.get('path') in script_paths:
        scope['kotlin_module_name_hint'] = dict(hint)
    return tuple(sorted(selected)), scope


def prepare_source_scope(root, module=None, variant=None):
    """Перестраиваем граф локально, не используем устаревший внешний список файлов."""
    if module is None and variant is None:
        return None, None
    if module is None or variant is None:
        raise ValueError('Source module and variant must be specified together')
    from archsonde.gradle import gradle_graph
    return select_variant(gradle_graph(root), module, variant)


def source_walk(root, selected):
    """Обычный обход или ровно выбранные файлы; не следуем ссылкам в предках."""
    if selected is None:
        yield from os.walk(root, followlinks=False)
        return
    groups = defaultdict(list)
    for rel in selected:
        path = root / _relative(rel)
        for part in (path, *path.parents):
            if part == root:
                break
            if part.is_symlink() or getattr(part, 'is_junction', lambda: False)():
                raise ValueError('Selected source path became a link')
        if not path.is_file() or not path.resolve(strict=True).is_relative_to(root):
            raise ValueError('Selected source file disappeared or escaped root')
        groups[path.parent].append(path.name)
    for parent, names in sorted(groups.items()):
        yield str(parent), [], sorted(names)


def check_classpath_scope(scope, classpath):
    """Не допускаем снимок другого модуля или другой конфигурации."""
    if scope is not None and classpath is not None and (scope['module'] != classpath['module']
            or scope['variant'] + 'CompileClasspath' != classpath['configuration']):
        raise ValueError('Classpath snapshot does not match selected source variant')
