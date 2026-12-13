# SPDX-License-Identifier: GPL-3.0-only
"""Ограниченная JVM-проекция однополевых value classes исходного снимка."""
from collections import Counter
from archsonde.jvm.kotlin_generic import CLASS_ID


def value_class_index(nodes):
    records = []
    for node in nodes:
        key = node.get('kotlin_class_id')
        if (node.get('kind') != 'class' or node.get('kotlin_symbol_evidence') != 'fir_qualified_name'
                or not isinstance(key, str) or not CLASS_ID.fullmatch(key)
                or key.startswith(('kotlin/', 'java/'))
                or node.get('kotlin_symbol_name') != key.replace('/', '.')):
            continue
        records.append((key, node))
    counts = Counter(key for key, _ in records)
    return {key: ('L'+key.replace('.', '$')+';', node['kotlin_value_underlying_type'])
            for key, node in records if counts[key] == 1
            and node.get('kotlin_class_shape') == 'value_class'
            and node.get('kotlin_type_parameter_count') == 0
            and isinstance(node.get('kotlin_value_underlying_type'), str)
            and 0 < len(node['kotlin_value_underlying_type']) <= 4096}


def value_descriptor(entry, *, nullable, boxed, resolve_underlying):
    wrapper, underlying = entry
    # Initial subset: builtin primitive/reference underlying types only.
    if not underlying.startswith('kotlin/') or '<' in underlying or underlying.rstrip('?') == 'kotlin/Unit':
        return None
    raw = resolve_underlying(underlying)
    if raw is None or raw == 'V':
        return None
    if boxed or (nullable and (underlying.endswith('?') or len(raw) == 1)):
        return wrapper
    return raw
