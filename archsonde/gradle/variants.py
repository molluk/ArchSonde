# SPDX-License-Identifier: GPL-3.0-only
"""Статические декларации Android DSL и ограниченные кандидаты вариантов."""
from collections import defaultdict
from itertools import product
from math import prod
import re
from archsonde.gradle.variant_dependencies import attach_variant_dependencies

NAME = re.compile(r'[a-z][A-Za-z0-9_]{0,79}\Z')
MAX_VARIANTS = 256
MAX_GRAPH_VARIANTS = 4096
MAX_DECLARATIONS = 4096


def _strings(ts):
    """Список строк с запятыми, без вычисления выражений."""
    if not ts or len(ts) % 2 != 1:
        return None
    if any((t.kind != 'string' or not NAME.fullmatch(t.value)) if i % 2 == 0
           else (t.kind != 'symbol' or t.value != ',') for i, t in enumerate(ts)):
        return None
    return [t.value for t in ts[::2]]


def _name(ts):
    v = [t.value for t in ts]
    k = [t.kind for t in ts]
    if len(ts) == 1 and k == ['identifier'] and NAME.fullmatch(v[0]):
        return v[0]
    if (k == ['identifier', 'symbol', 'string', 'symbol'] and v[0] in {'create', 'getByName', 'named', 'maybeCreate'}
            and v[1] == '(' and v[3] == ')' and NAME.fullmatch(v[2])):
        return v[2]
    return None


def _dimension_args(ts):
    v = [t.value for t in ts]
    if v[:4] == ['flavorDimensions', '+', '=', 'listOf'] and v[4:5] == ['('] and v[-1:] == [')']:
        return _strings(ts[5:-1])
    if v[:2] == ['flavorDimensions', '('] and v[-1:] == [')']:
        return _strings(ts[2:-1])
    return _strings(ts[1:])


def parse_variants(ts):
    """Возвращаем декларации и причины отказа от декартова произведения.

    Не выводим неявные build types, не исполняем фильтры и плагины.
    """
    result = dict(types={}, dimensions={}, flavors={}, issues=[])
    stack = [()]
    statement, brackets = [], []
    issues = set()
    android_count = 0
    if any(t.kind == 'symbol' and t.value == '/' for t in ts):
        return result
    if any(t.kind == 'identifier' and t.value in {'variantFilter', 'androidComponents', 'beforeVariants'} for t in ts):
        issues.add('variant_filter_or_api')

    def add(section, name, line, dimension=None):
        if name in result[section]:
            issues.add('duplicate_declaration')
            return
        result[section][name] = dict(line=line, **({'dimension': dimension} if section == 'flavors' else {}))

    def flush(scope, stmt):
        if not stmt or not scope:
            return
        v = [t.value for t in stmt]
        if scope == ('android',) and v[0] == 'flavorDimensions' and stmt[0].kind == 'identifier':
            names = _dimension_args(stmt)
            if not names:
                issues.add('unsupported_dimensions')
            else:
                for name in names:
                    add('dimensions', name, stmt[0].line)
        elif scope in {('types',), ('flavors',)}:
            issues.add('unsupported_container_statement')
        elif scope[0] == 'flavor' and v[0] == 'dimension' and stmt[0].kind == 'identifier':
            args = stmt[2:] if v[1:2] == ['='] else stmt[1:]
            names = _strings(args)
            data = result['flavors'][scope[1]]
            if not names or len(names) != 1 or data['dimension'] is not None:
                issues.add('unsupported_flavor_dimension')
            else:
                data['dimension'] = names[0]

    for t in ts:
        sym = t.value if t.kind == 'symbol' else None
        if sym in {'(', '['}:
            brackets.append(sym)
        elif sym in {')', ']'}:
            if not brackets or brackets.pop() != {')': '(', ']': '['}[sym]:
                return dict(types={}, dimensions={}, flavors={}, issues=['malformed_script'])
        if brackets:
            if sym in {'{', '}'}:
                return dict(types={}, dimensions={}, flavors={}, issues=['unsupported_expression'])
            if t.kind != 'newline':
                statement.append(t)
            continue
        if sym == '{':
            scope = stack[-1]
            header = [x.value for x in statement]
            child = None
            if scope == () and header == ['android'] and statement[0].kind == 'identifier':
                child = ('android',)
                android_count += 1
            elif scope == ('android',) and header in (['buildTypes'], ['productFlavors']) and statement[0].kind == 'identifier':
                child = ('types' if header[0] == 'buildTypes' else 'flavors',)
            elif scope in {('types',), ('flavors',)}:
                name = _name(statement)
                if name and name not in {'all', 'configureEach', 'whenObjectAdded', 'matching', 'if', 'else', 'for', 'while', 'when', 'switch', 'try', 'catch', 'finally', 'do'}:
                    add(scope[0], name, statement[0].line)
                    child = ('flavor', name) if scope == ('flavors',) else ('type', name)
                else:
                    issues.add('unsupported_container_block')
            elif scope and scope[0] == 'flavor':
                if header and header[0] in {'if', 'else', 'for', 'when', 'while'}:
                    issues.add('dynamic_flavor')
            stack.append(child)
            statement = []
        elif sym in {'}', ';'} or t.kind == 'newline':
            flush(stack[-1], statement)
            statement = []
            if sym == '}':
                if len(stack) == 1:
                    return dict(types={}, dimensions={}, flavors={}, issues=['malformed_script'])
                stack.pop()
        else:
            statement.append(t)
        if sum(len(result[k]) for k in ('types', 'dimensions', 'flavors')) > MAX_DECLARATIONS:
            return dict(types={}, dimensions={}, flavors={}, issues=['declaration_budget'])
    if len(stack) != 1 or brackets:
        return dict(types={}, dimensions={}, flavors={}, issues=['malformed_script'])
    if android_count > 1:
        issues.add('multiple_android_blocks')
    result['issues'] = sorted(issues) if android_count else []
    return result


def candidates(model):
    """Только комбинации явно найденных типов; порядок измерений из DSL."""
    if model['issues']:
        return [], 'unsupported_model'
    types, dimensions, flavors = (model[k] for k in ('types', 'dimensions', 'flavors'))
    if not types:
        return [], None
    groups = {d: [] for d in dimensions}
    for name, data in flavors.items():
        dim = data['dimension']
        if dim is None and len(groups) == 1:
            dim = next(iter(groups))
        if dim not in groups:
            return [], 'unknown_flavor_dimension'
        groups[dim].append(name)
    if any(not g for g in groups.values()):
        return [], 'empty_flavor_dimension'
    if len(types) * prod(len(g) for g in groups.values()) > MAX_VARIANTS:
        return [], 'variant_budget'
    def camel(parts):
        return parts[0] + ''.join(x[0].upper() + x[1:] for x in parts[1:])
    result = []
    for combo in product(*(sorted(g) for g in groups.values())):
        for build_type in sorted(types):
            name = camel((*combo, build_type))
            sets = dict.fromkeys(('main', *combo, *((camel(combo),) if len(combo) > 1 else ()), build_type, name))
            result.append((name, build_type, combo, tuple(sets)))
    if len({v[0] for v in result}) != len(result):
        return [], 'variant_name_collision'
    return result, None


def attach_variants(graph, models):
    """Сохраняем декларации и связи с существующими source sets того же модуля."""
    nodes = {n['id']: n for n in graph['nodes']}
    edges = graph['edges']
    diagnostics = graph['diagnostics']
    roots, policies = defaultdict(list), defaultdict(list)
    for n in nodes.values():
        scope = n.get('module_id'), n.get('source_set')
        if n.get('kind') == 'gradle_source_set' and n.get('source_root_status') != 'superseded_candidate':
            roots[scope].append(n['id'])
        elif n.get('kind') == 'gradle_source_root_policy':
            policies[scope].append(n['id'])
    count = 0
    dependency_scopes = []
    for owner, script, model in models:
        if owner not in nodes or 'file:' + script not in nodes:
            continue
        def add_node(kind, name, evidence, **extra):
            key = f'{kind}:{owner}:{name}'
            if key not in nodes:
                n = dict(id=key, kind=kind, name=name, module_id=owner, evidence=evidence,
                         analyzer='android_variant_literals', **extra)
                graph['nodes'].append(n)
                nodes[key] = n
            return key
        def edge(source, target, kind, evidence='inferred', **extra):
            edges.append(dict(source=source, target=target, kind=kind, evidence=evidence,
                              analyzer='android_variant_literals', path=script, **extra))
        keys = {}
        for section, kind in (('types','android_build_type'), ('dimensions','android_flavor_dimension'), ('flavors','android_product_flavor')):
            for name, data in model[section].items():
                extra = {'flavor_dimension': data['dimension']} if data.get('dimension') else {}
                key = add_node(kind, name, 'declared', path=script, line=data['line'], **extra)
                keys[section,name] = key
                edge('file:' + script, key, 'declares_' + kind, 'declared', line=data['line'])
                edge(owner, key, 'contains_' + kind)
        for name, data in model['flavors'].items():
            dim = data['dimension']
            if dim is None and len(model['dimensions']) == 1:
                dim = next(iter(model['dimensions']))
            if ('dimensions',dim) in keys:
                edge(keys['flavors',name], keys['dimensions',dim], 'candidate_flavor_dimension')
        variants, issue = candidates(model)
        if model['issues'] or issue:
            diagnostics.append(dict(kind='android_variants_partial', path=script, reasons=model['issues'] or [issue]))
        if count + len(variants) > MAX_GRAPH_VARIANTS:
            diagnostics.append(dict(kind='android_variant_budget_exceeded', path=script))
            continue
        for name, build_type, flavors, sets in variants:
            key = add_node('android_variant', name, 'inferred', build_type=build_type)
            dependency_scopes.append((key, script, sets))
            edge(owner, key, 'candidate_android_variant')
            edge(key, keys['types',build_type], 'variant_build_type')
            for flavor in flavors:
                edge(key, keys['flavors',flavor], 'variant_product_flavor')
            for source_set in sets:
                for sid in sorted(roots[owner,source_set]):
                    edge(key, sid, 'candidate_variant_source_set')
                for pid in sorted(policies[owner,source_set]):
                    edge(key, pid, 'candidate_variant_root_policy')
            count += 1
    graph['android_variant_candidate_count'] = count
    return attach_variant_dependencies(graph, dependency_scopes)
