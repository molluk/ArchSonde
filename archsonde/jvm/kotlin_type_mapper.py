# SPDX-License-Identifier: GPL-3.0-only
"""Ограниченная проекция отображаемых FIR-типов в кандидат JVM-сигнатуры."""

PRIMITIVES = {
    'Boolean': ('Z', 'java/lang/Boolean'), 'Byte': ('B', 'java/lang/Byte'),
    'Char': ('C', 'java/lang/Character'), 'Short': ('S', 'java/lang/Short'),
    'Int': ('I', 'java/lang/Integer'), 'Long': ('J', 'java/lang/Long'),
    'Float': ('F', 'java/lang/Float'), 'Double': ('D', 'java/lang/Double'),
}
REFERENCES = {
    'kotlin/Any': 'java/lang/Object', 'kotlin/String': 'java/lang/String',
    'kotlin/CharSequence': 'java/lang/CharSequence', 'kotlin/Number': 'java/lang/Number',
    'kotlin/Throwable': 'java/lang/Throwable', 'kotlin/Unit': 'kotlin/Unit',
}
COLLECTIONS = {
    'kotlin/collections/' + name: (owner, arity)
    for name, owner, arity in (
        ('Iterable', 'java/lang/Iterable', 1), ('Collection', 'java/util/Collection', 1),
        ('List', 'java/util/List', 1), ('Set', 'java/util/Set', 1),
        ('Map', 'java/util/Map', 2), ('Iterator', 'java/util/Iterator', 1),
        ('ListIterator', 'java/util/ListIterator', 1),
        ('MutableIterable', 'java/lang/Iterable', 1), ('MutableCollection', 'java/util/Collection', 1),
        ('MutableList', 'java/util/List', 1), ('MutableSet', 'java/util/Set', 1),
        ('MutableMap', 'java/util/Map', 2), ('MutableIterator', 'java/util/Iterator', 1),
        ('MutableListIterator', 'java/util/ListIterator', 1),
    )
}


def _arguments(text):
    """Разделение верхнего уровня; вложенность и размер ограничены."""
    depth, start, args = 0, 0, []
    for i, ch in enumerate(text):
        if ch == '<':
            depth += 1
            if depth > 16:
                return None
        elif ch == '>':
            depth -= 1
            if depth < 0:
                return None
        elif ch == ',' and depth == 0:
            args.append(text[start:i].strip())
            start = i+1
    args.append(text[start:].strip())
    return args if depth == 0 and all(args) else None


def type_descriptor(text, *, returns=False, boxed=False, _depth=0):
    """Только известные встроенные типы. None означает отсутствие кандидата."""
    if not isinstance(text, str) or not text or len(text) > 4096 or _depth > 16:
        return None
    nullable = text.endswith('?')
    name = text[:-1] if nullable else text
    if name.startswith('kotlin/'):
        short = name.removeprefix('kotlin/')
        if short in PRIMITIVES:
            primitive, wrapper = PRIMITIVES[short]
            return 'L'+wrapper+';' if nullable or boxed else primitive
        if short.endswith('Array') and short[:-5] in PRIMITIVES:
            return '['+PRIMITIVES[short[:-5]][0]
    if name in REFERENCES:
        if name == 'kotlin/Unit' and returns and not nullable and not boxed:
            return 'V'
        return 'L'+REFERENCES[name]+';'
    outer, sep, tail = name.partition('<')
    if not sep or not tail.endswith('>'):
        return None
    args = _arguments(tail[:-1])
    if args is None:
        return None
    if outer == 'kotlin/Array' and len(args) == 1:
        element = type_descriptor(args[0], boxed=True, _depth=_depth+1)
        return '['+element if element else None
    if outer in COLLECTIONS:
        owner, arity = COLLECTIONS[outer]
        # Только распознанные аргументы, без проекций и свободных type parameters.
        if len(args) == arity and all(type_descriptor(a, boxed=True, _depth=_depth+1) for a in args):
            return 'L'+owner+';'
    return None


def signature_candidate(meta):
    """Проекция формы функции, НЕ идентичность метода и НЕ основание для связи.

    Context parameters пока исключены. Для suspend учитывается Continuation,
    но имя, владелец, bridges и compiler lowering остаются неизвестными.
    """
    if (meta.get('kotlin_type_evidence') != 'fir_debug_rendering'
            or type(meta.get('kotlin_is_suspend')) is not bool
            or meta.get('kotlin_context_types') != []
            or 'kotlin_extension_receiver' not in meta):
        return None
    args = []
    receiver = meta['kotlin_extension_receiver']
    if receiver is not None:
        args.append(type_descriptor(receiver))
    parameters = meta.get('kotlin_value_parameters')
    if not isinstance(parameters, list) or len(parameters) > 255:
        return None
    for p in parameters:
        if not isinstance(p, dict) or type(p.get('vararg')) is not bool:
            return None
        d = type_descriptor(p.get('type'))
        if p['vararg'] and (not d or not d.startswith('[')):
            return None
        args.append(d)
    result = type_descriptor(meta.get('kotlin_return_type'), returns=True)
    if result is None or any(d is None for d in args):
        return None
    if meta['kotlin_is_suspend']:
        args.append('Lkotlin/coroutines/Continuation;')
        result = 'Ljava/lang/Object;'
    # Reserve a slot for an implicit instance receiver, since owner is unknown.
    if sum(2 if d in {'J', 'D'} else 1 for d in args) > 254:
        return None
    return '('+''.join(args)+')'+result
