# SPDX-License-Identifier: GPL-3.0-only
"""Ограниченное сопоставление имён ProGuard/R8 без подмены JVM-идентичностей."""
from collections import defaultdict
import hashlib
import json
import re
from pathlib import Path

MAX_BYTES = 16 * 1024 * 1024
MAX_ROWS = 200000
MAX_ALIAS_TEXT = 8 * 1024 * 1024
NAME = r'[A-Za-z_$][A-Za-z0-9_$]*'
METHOD_NAME = r'[A-Za-z_$][A-Za-z0-9_$-]*'
CLASS = NAME + r'(?:\.' + NAME + r')*'
CLASS_ROW = re.compile(r'(' + CLASS + r') -> (' + CLASS + r'):\Z')
MEMBER = re.compile(r'(?:(\d+):(\d+):)?([^\s]+) ([^\s(]+)(?:\(([^()]*)\)(?::\d+(?::\d+)?)?)? -> (' + METHOD_NAME + r'|<init>|<clinit>)\Z')
PRIMITIVE = dict(zip(('boolean', 'byte', 'char', 'short', 'int', 'long', 'float', 'double', 'void'), 'ZBCSIJFDV'))


def descriptor(name):
    return 'L' + name.replace('.', '/') + ';'


def type_descriptor(value, forward, allow_void=False):
    """Переводим тип из mapping в JVM-дескриптор; неоднозначность не угадываем."""
    dimensions = 0
    while value.endswith('[]'):
        dimensions += 1
        value = value[:-2]
    if dimensions > 255 or (value == 'void' and (dimensions or not allow_void)):
        raise ValueError('Invalid mapping type')
    if value in PRIMITIVE:
        result = PRIMITIVE[value]
    elif re.fullmatch(CLASS, value):
        targets = forward.get(value, {value})
        if len(targets) != 1:
            raise ValueError('Ambiguous mapped type')
        result = descriptor(next(iter(targets)))
    else:
        raise ValueError('Unsupported mapping type')
    return '[' * dimensions + result


def parse_mapping(raw):
    """Читаем ограниченное подмножество формата, не выполняя полную реконструкцию стека."""
    if len(raw) > MAX_BYTES:
        raise ValueError('Mapping size limit exceeded')
    forward, reverse, groups = defaultdict(set), defaultdict(set), defaultdict(list)
    owner = None
    metadata_unsupported = False
    rows = 0
    for line in raw.decode('utf-8-sig').splitlines():
        text = line.strip()
        if not text:
            continue
        if len(line) > 8192:
            raise ValueError('Mapping line limit exceeded')
        if text.startswith('#'):
            if text[1:].lstrip().startswith('{'):
                # Расширения, влияющие на сигнатуры и inlining, требуют отдельной реализации.
                try:
                    meta = json.loads(text[1:].strip())
                    known = isinstance(meta, dict) and (meta.get('id') == 'sourceFile' or (meta.get('id') == 'com.android.tools.r8.mapping' and meta.get('version') in {'1.0','2.0','2.1','2.2'}))
                except ValueError:
                    known = False
                metadata_unsupported |= not known
            continue
        rows += 1
        if rows > MAX_ROWS:
            raise ValueError('Mapping row limit exceeded')
        if not line[0].isspace():
            match = CLASS_ROW.fullmatch(text)
            if not match:
                raise ValueError('Unsupported mapping class row')
            original, residual = match.groups()
            owner = original, residual
            forward[original].add(residual)
            reverse[residual].add(original)
        else:
            match = MEMBER.fullmatch(text)
            if not owner or not match:
                raise ValueError('Unsupported mapping member row')
            start, end, typ, name, args, residual_name = match.groups()
            groups[(*owner, 'method' if args is not None else 'field', residual_name)].append((typ, name, args, start is not None or bool(re.search(r'\):\d+', text))))
    if not forward:
        raise ValueError('No mapping classes')
    members, blocked = defaultdict(set), set()
    for (original, residual, kind, name), entries in groups.items():
        base = (descriptor(residual), kind, name)
        identities = {(typ, member, args) for typ, member, args, _ in entries}
        # Несколько исходных методов в диапазонах могут означать inline-кадры.
        if metadata_unsupported or any('.' in member for _,member,_ in identities) or (any(ranged for *_,ranged in entries) and len(identities) != 1):
            blocked.add(base)
            continue
        try:
            for typ, member, args in identities:
                if not re.fullmatch((METHOD_NAME if kind == 'method' else NAME) + r'|<init>|<clinit>', member):
                    raise ValueError('Unsupported member name')
                def signature(types):
                    ret = type_descriptor(typ, types, kind == 'method')
                    return ret if args is None else '(' + ''.join(type_descriptor(a.strip(), types) for a in args.split(',') if args) + ')' + ret
                residual_sig, original_sig = signature(forward), signature({})
                members[(*base, residual_sig)].add((member, original_sig))
        except ValueError:
            blocked.add(base)
    aliases = {descriptor(r): descriptor(next(iter(o))) for r,o in reverse.items() if len(o) == 1 and len(forward[next(iter(o))]) == 1}
    return aliases, members, blocked, metadata_unsupported


def annotate_mapping(graph, path):
    """Возвращаем новый граф, хешируем входы; правильность пары сборка/mapping не доказана."""
    if graph.get('schema_version') != 1 or graph.get('analysis') not in {'android_binary','jvm_binary'} or 'mapping' in graph:
        raise ValueError('Expected an unmapped binary graph')
    nodes, edges = graph['nodes'], graph['edges']
    if len(nodes) > 100000 or len(edges) > 200000:
        raise ValueError('Graph size limit exceeded')
    if any({'original_descriptor', 'original_name', 'original_signature', 'mapping_evidence'} & n.keys() for n in nodes):
        raise ValueError('Expected binary nodes without existing mapping aliases')
    by_id = {n['id']: n for n in nodes}
    if len(by_id) != len(nodes):
        raise ValueError('Duplicate graph node')
    with Path(path).open('rb') as stream:
        raw = stream.read(MAX_BYTES + 1)
    aliases, members, blocked, unsupported = parse_mapping(raw)
    owners, classes = defaultdict(set), defaultdict(set)
    for n in nodes:
        if n['kind'] == 'class':
            classes[n.get('descriptor')].add(n['id'])
    for e in edges:
        if e['source'] not in by_id or e['target'] not in by_id:
            raise ValueError('Dangling graph edge')
        if e['kind'] == 'contains' and by_id[e['source']]['kind'] == 'class':
            owners[e['target']].add(e['source'])
    result, budget = [], MAX_ALIAS_TEXT
    counts = dict(classes=0, methods=0, fields=0, ambiguous_or_unsupported=0)
    for n in nodes:
        item, extra = dict(n), {}
        kind = n['kind']
        if kind == 'class':
            desc = n.get('descriptor')
            if desc in aliases and len(classes[desc]) == 1:
                extra = dict(original_descriptor=aliases[desc], original_name=aliases[desc][1:-1].replace('/', '.'))
        elif kind in {'method','field'} and len(owners[n['id']]) == 1:
            desc = by_id[next(iter(owners[n['id']]))].get('descriptor')
            base = (desc, kind, n.get('name'))
            matches = members.get((*base, n.get('signature')), set())
            if desc in aliases and len(classes[desc]) == 1 and base not in blocked and len(matches) == 1:
                name, sig = next(iter(matches))
                extra = dict(original_name=name, original_signature=sig)
            elif base in blocked or len(matches) > 1 or (matches and (desc not in aliases or len(classes[desc]) != 1)):
                counts['ambiguous_or_unsupported'] += 1
        if extra:
            budget -= sum(len(v) for v in extra.values())
            if budget < 0:
                raise ValueError('Mapping alias text budget exceeded')
            item.update(extra, mapping_evidence='unverified_mapping_candidate')
            counts[{'class':'classes','method':'methods','field':'fields'}[kind]] += 1
        result.append(item)
    fingerprint = hashlib.sha256(json.dumps(graph, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode('ascii')).hexdigest()
    return dict(graph, nodes=result, mapping=dict(sha256=hashlib.sha256(raw).hexdigest(), graph_sha256=fingerprint, build_verified=False, unsupported_metadata=unsupported, **counts),
                limitations=[*graph.get('limitations', []), 'Mapping aliases are candidates, not verified build correspondence; no full Retrace or original line reconstruction'])
