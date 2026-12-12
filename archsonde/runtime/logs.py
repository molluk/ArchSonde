# SPDX-License-Identifier: GPL-3.0-only
"""Локальный импорт журнала и осторожная привязка JVM-стека к графу."""
from collections import defaultdict
from pathlib import Path
import re

from archsonde.runtime.log_symbols import kotlin_stack_keys

MAX_BYTES = 8 * 1024 * 1024
MAX_LINES = 50000
MAX_ERRORS = 500
MAX_FRAMES = 64
THREAD = re.compile(r'^(?:\d{4}-)?\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\.\d+\s+(\d+)\s+(\d+)\s+([VDIWEFA])\s+([^:]{1,128}):\s?(.*)$')
FRAME = re.compile(r'^\s*at\s+([\w.$]+)\.([\w$<>]+)\(([\w.$-]+(?:\.[\w-]+)?(?::\d+)?|Unknown Source|Native Method)\)\s*$')
EXCEPTION = re.compile(r'^(?:(?:Caused by|Suppressed):\s*)?([\w.$]*(?:Exception|Error|Throwable))(?=[:\s]|$)')
ERROR = re.compile(r'^(?:ERROR\b|FATAL\b|\[ERROR\]|\[FATAL\])|\bFATAL EXCEPTION\b', re.I)
CONTINUATION = re.compile(r'^\s*(?:Caused by:|Suppressed:|\.\.\. \d+ more)')


def category(message, tag):
    """Категория — эвристика, а не заключение о первопричине."""
    text = (tag + ' ' + message).lower()
    if re.search(r'\b(?:http|okhttp|retrofit|socket\w*|ssl\w*|unknownhost\w*|network)\b', text):
        return 'network'
    if re.search(r'vlc|mediaplayer|exoplayer|mediacodec|\bplayer\b|playback', text):
        return 'player'
    if re.search(r'androidruntime|system_server|activitymanager|\banr\b|\bfatal exception\b', text):
        return 'system'
    return 'other'


def inspect_logs(graph, path: Path, include_messages=False):
    """Связываем только полное имя класса и метода; не угадываем перегрузки или сборку."""
    if graph.get('schema_version') != 1:
        raise ValueError('Unsupported graph schema')
    nodes = {n['id']: n for n in graph['nodes']}
    edges = graph['edges']
    if len(nodes) != len(graph['nodes']) or len(nodes) > 100000 or len(edges) > 200000:
        raise ValueError('Invalid or oversized graph')
    parents = defaultdict(set)
    calls = defaultdict(list)
    for i, e in enumerate(edges):
        a, b = e['source'], e['target']
        if a not in nodes or b not in nodes:
            raise ValueError('Dangling graph edge')
        if e['kind'] == 'contains':
            parents[b].add(a)
        if e['kind'] in {'calls', 'candidate_call', 'observed_call'}:
            calls[a, b].append(i)
    classes, methods = defaultdict(list), defaultdict(list)
    class_names = {}
    mapped_classes, mapped_methods = defaultdict(set), defaultdict(set)
    original_classes = {}
    source_methods = defaultdict(set)
    for n in nodes.values():
        d = n.get('jvm_descriptor', n.get('descriptor'))
        if n['kind'] == 'class' and isinstance(d, str) and d.startswith('L') and d.endswith(';'):
            name = d[1:-1].replace('/', '.')
            classes[name].append(n['id'])
            class_names[n['id']] = name
            original = n.get('original_descriptor')
            if n.get('mapping_evidence') == 'unverified_mapping_candidate' and isinstance(original, str) and original.startswith('L') and original.endswith(';'):
                original_classes[n['id']] = original[1:-1].replace('/', '.')
                mapped_classes[original_classes[n['id']]].add(n['id'])
    for n in nodes.values():
        if n['kind'] == 'method':
            owners = {class_names[p] for p in parents[n['id']] if p in class_names}
            if n.get('language') == 'kotlin' or n.get('analyzer') == 'kotlin_k1':
                exact, uncertain = kotlin_stack_keys(n, owners)
                for key in exact:
                    methods[key].append(n['id'])
                for key in uncertain:
                    source_methods[key].add(n['id'])
            else:
                for owner in owners:
                    methods[owner, n.get('jvm_name', n.get('name'))].append(n['id'])
            for parent in parents[n['id']]:
                if parent in original_classes and n.get('mapping_evidence') == 'unverified_mapping_candidate' and isinstance(n.get('original_name'), str):
                    mapped_methods[original_classes[parent], n['original_name']].add(n['id'])
    with path.open('rb') as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Log size limit exceeded')
    lines = raw.decode('utf-8-sig', errors='replace').splitlines()
    if len(lines) > MAX_LINES:
        raise ValueError('Log line limit exceeded')
    errors, active, plain = [], {}, None
    truncated = False
    for number, line in enumerate(lines, 1):
        if len(line) > 8192:
            truncated = True
            active.clear()
            plain = None
            continue
        match = THREAD.match(line)
        if match:
            pid, tid, level, tag, msg = match.groups()
            key = (pid, tid, tag)
            previous = active.get(key)
        else:
            level, tag, msg, key, previous = '', '', line.strip(), None, plain
        frame = FRAME.fullmatch(msg)
        exception = EXCEPTION.match(msg)
        continuation = bool(frame or CONTINUATION.match(msg))
        # Заголовок исключения после FATAL EXCEPTION принадлежит той же записи.
        if previous and previous.get('await_exception') and (exception or msg.startswith('Process:')):
            continuation = True
        if match and level not in {'E', 'F'}:
            active.pop(key, None)
            continue
        if not continuation and (level in {'E', 'F'} or exception or ERROR.search(msg)):
            if len(errors) >= MAX_ERRORS:
                truncated = True
                break
            previous = dict(id=f'error:{len(errors)+1}', line=number, category=category(msg, tag),
                            exception=exception.group(1) if exception else None,
                            frames=[], excerpts=[], await_exception='FATAL EXCEPTION' in msg)
            errors.append(previous)
            if key is None:
                plain = previous
            else:
                active[key] = previous
                plain = None
        elif not continuation:
            if key is None:
                plain = None
            continue
        if previous is None:
            continue
        if CONTINUATION.match(msg):
            previous['segment'] = previous.get('segment', 0) + 1
        if exception:
            previous['exception'] = exception.group(1)
            previous['await_exception'] = False
        if frame:
            if len(previous['frames']) < MAX_FRAMES:
                cls, method, location = frame.groups()
                previous['frames'].append(dict(line=number, class_name=cls, method=method, location=location, segment=previous.get('segment', 0)))
            else:
                truncated = True
        if len(previous['excerpts']) < MAX_FRAMES + 8:
            # По умолчанию не экспортируем произвольные сообщения и аргументы.
            safe = ('at ' + frame.group(1) + '.' + frame.group(2) + '(' + frame.group(3) + ')' if frame else
                    exception.group(1) if exception else '[message omitted]')
            previous['excerpts'].append(dict(line=number, text=msg[:2048] if include_messages else safe))
    for error in errors:
        error.pop('await_exception', None)
        error.pop('segment', None)
        direct, ambiguous, links = set(), set(), set()
        previous, segment = None, None
        for f in error['frames']:
            if f['segment'] != segment:
                previous, segment = None, f['segment']
            key = (f['class_name'], f['method'])
            raw_candidates = set(methods.get(key, []))
            aliases = mapped_methods.get(key, set()) - raw_candidates
            source_aliases = source_methods.get(key, set()) - raw_candidates
            candidates = sorted(raw_candidates | aliases | source_aliases)
            f['candidates'] = candidates[:100]
            if aliases:
                f['mapping_candidates'] = sorted(aliases)[:100]
            if source_aliases:
                f['source_candidates'] = sorted(source_aliases)[:100]
            if len(candidates) == 1 and not aliases and not source_aliases:
                current = candidates[0]
                direct.add(current)
                if previous:
                    links.update(calls[current, previous][:100])
                previous = current
            else:
                previous = None
                if candidates:
                    ambiguous.update(candidates[:100])
                else:
                    # Если метода нет, класс остаётся кандидатом, а не точной целью.
                    class_candidates = sorted(set(classes.get(f['class_name'], [])) | mapped_classes.get(f['class_name'], set()))
                    ambiguous.update(class_candidates[:100])
                    if len(class_candidates) > 100:
                        truncated = True
            if len(candidates) > 100:
                truncated = True
        ancestors = set()
        pending = list(direct | ambiguous)
        while pending:
            for parent in parents[pending.pop()]:
                if parent not in ancestors:
                    if len(ancestors) >= 2000:
                        truncated = True
                        continue
                    ancestors.add(parent)
                    pending.append(parent)
        error.update(node_ids=sorted(direct), candidate_ids=sorted(ambiguous - direct),
                     ancestor_ids=sorted(ancestors - direct - ambiguous), edge_indices=sorted(links),
                     evidence='unverified_build_symbol_match')
    return dict(schema_version=1, analysis='log_inspection', errors=errors, truncated=truncated,
                total_lines=len(lines), includes_messages=include_messages,
                limitations=['No verified build identity or causal proof; categories are heuristic',
                             'Only JVM stack frames and basic error headers; mapping and uncertain Kotlin source aliases are candidates, no native or full R8 retrace',
                             'Default excerpts omit messages; symbols may still be sensitive'])
