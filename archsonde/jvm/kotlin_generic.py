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


def parameter_descriptor(name, bounds, resolve_bound):
    """Один ссылочный upper bound; составные/циклические bounds исключены."""
    if not bounds or name not in bounds:
        return None
    bound = bounds[name]
    if not isinstance(bound, str) or not bound or len(bound) > 4096:
        return None
    # Bare names can refer to another type variable, even if a default-package class exists.
    if '/' not in bound or not CLASS_ID.fullmatch(bound.removesuffix('?')):
        return None
    if bound.rstrip("?") in {"kotlin/Boolean", "kotlin/Byte", "kotlin/Char", "kotlin/Short",
                            "kotlin/Int", "kotlin/Long", "kotlin/Float", "kotlin/Double", "kotlin/Unit"}:
        return None
    descriptor = resolve_bound(bound)
    return descriptor if descriptor and descriptor.startswith("L") else None
