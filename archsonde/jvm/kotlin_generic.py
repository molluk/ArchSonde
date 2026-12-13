# SPDX-License-Identifier: GPL-3.0-only
"""Консервативное стирание параметров типов, только для кандидатов сигнатур."""
import re
from collections import Counter

CLASS_ID = re.compile(r'(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*\Z')
PARAMETER_NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]*\Z')


def generic_class_index(nodes):
    """Только уникальные ClassId с известной арностью; старые записи не доказывают её."""
    records = []
    for node in nodes:
        if node.get('kind') != 'class' or node.get('kotlin_symbol_evidence') != 'fir_qualified_name':
            continue
        key = node.get('kotlin_class_id')
        if not isinstance(key, str) or not CLASS_ID.fullmatch(key) or key.startswith(('kotlin/', 'java/')):
            continue
        if node.get('kotlin_symbol_name') != key.replace('/', '.'):
            continue
        records.append((key, node.get('kotlin_class_shape'), node.get('kotlin_type_parameter_count')))
    counts = Counter(key for key, _, _ in records)
    return {key: ('L' + key.replace('.', '$') + ';', arity) for key, shape, arity in records
            if counts[key] == 1 and shape == 'generic_reference' and type(arity) is int and 1 <= arity <= 255}


def parse_type_parameter_tag(tag):
    if not tag.startswith('type_parameter:'):
        return None
    name = tag.removeprefix('type_parameter:')
    if not PARAMETER_NAME.fullmatch(name) or len(name) > 255:
        raise ValueError('Invalid FIR type parameter name')
    return name


def generic_descriptor(outer, args, generic_classes, resolve_argument):
    """Арность проверяется; неизвестные типы аргументов не угадываем."""
    if not generic_classes or outer not in generic_classes:
        return None
    descriptor, arity = generic_classes[outer]
    if len(args) != arity or not all(arg == "*" or resolve_argument(arg) for arg in args):
        return None
    return descriptor


def parameter_descriptor(name, bounds, resolve_bound, resolve_generic_bound=None):
    """Выбранное FIR ссылочное ограничение; без угадывания неизвестных типов."""
    if not bounds or name not in bounds:
        return None
    bound = bounds[name]
    if not isinstance(bound, str) or not bound or len(bound) > 4096:
        return None
    if '<' in bound:
        return resolve_generic_bound(bound) if resolve_generic_bound else None
    # Bare names can refer to another type variable, even if a default-package class exists.
    if '/' not in bound or not CLASS_ID.fullmatch(bound.removesuffix('?')):
        return None
    if bound.rstrip("?") in {"kotlin/Boolean", "kotlin/Byte", "kotlin/Char", "kotlin/Short",
                            "kotlin/Int", "kotlin/Long", "kotlin/Float", "kotlin/Double", "kotlin/Unit"}:
        return None
    descriptor = resolve_bound(bound)
    return descriptor if descriptor and descriptor.startswith("L") else None

def class_parameter_bounds(values):
    """Полный набор параметров класса либо неизвестная область (старый протокол)."""
    if len(values) <= 11:
        return None
    arity = int(values[10])
    if values[9] != 'generic_reference' or len(values) != 11 + 2 * arity or not 1 <= arity <= 255:
        raise ValueError('Invalid FIR class parameter scope')
    bounds = {}
    for value, tag in zip(values[11::2], values[12::2]):
        name = parse_type_parameter_tag(tag)
        if (name is None or name in bounds or len(value) > 4096
                or any(ord(c) < 32 or ord(c) == 127 for c in value)):
            raise ValueError('Invalid FIR class parameter bound')
        bounds[name] = value
    return bounds


def scoped_methods(nodes, edges):
    """Прямые методы generic-класса получают его scope.
    Одноимённые параметры неразличимы в debug rendering; при конфликте
    ограничений блокируем только проекции, использующие это имя.

    Вложенные классы под generic/unsupported владельцем пока исключены:
    без семантического подтверждения нельзя переносить параметры внешнего класса.
    """
    parents = {e['target']: e['source'] for e in edges if e['kind'] == 'contains'}
    scopes, blocked = {}, set()
    for node in nodes:
        key = node['id']
        parent = parents.get(key)
        kind = node['kind']
        if kind == 'class':
            if parent in blocked or parent in scopes or node.get('kotlin_class_shape') in {'unsupported', 'value_class'}:
                blocked.add(key)
                continue
            if node.get('kotlin_type_parameter_count', 0) > 0:
                bounds = node.get('kotlin_class_type_parameter_bounds')
                if (node.get('kotlin_class_shape') != 'generic_reference'
                        or not isinstance(bounds, dict)
                        or len(bounds) != node['kotlin_type_parameter_count']):
                    blocked.add(key)
                else:
                    scopes[key] = bounds
        elif kind == 'method' and parent not in blocked:
            local = node.get('kotlin_type_parameter_bounds', {})
            if not isinstance(local, dict):
                continue
            if parent in scopes:
                inherited = scopes[parent]
                effective = {**inherited, **local}
                for name in inherited.keys() & local.keys():
                    if inherited[name] != local[name]:
                        effective[name] = ''
                yield node, dict(node, kotlin_type_parameter_bounds=effective), inherited
            else:
                yield node, node, None
