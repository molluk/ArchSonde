# SPDX-License-Identifier: GPL-3.0-only
"""Атрибуция внешних JVM-методов по проверенным снимкам архивов."""
from collections import defaultdict
import re
from archsonde.gradle.resolution import _index, MAX_NODES, MAX_EDGES
from archsonde.gradle.resolution_links import digest

SHA = re.compile(r'[0-9a-f]{64}\Z')
OWNER = re.compile(r'L[^;\[.()\s]+;\Z')
MAX_ARCHIVES = 32
MAX_INPUT = 128 * 1024 * 1024
MAX_INDEX_NODES = 100000


def attribute_symbols(graph, source, archives):
    """Архивы: пары (ID элемента classpath, граф JVM). Связи только кандидаты."""
    analysis = graph.get('analysis')
    if analysis not in {'classpath_manifest', 'classpath_reconciliation', 'classpath_resolution'}:
        raise ValueError('Expected classpath graph')
    base = _index(graph, analysis)
    kind = source.get('analysis')
    if kind not in {'java_source', 'kotlin_source'}:
        raise ValueError('Expected Java or Kotlin source graph')
    sn = _index(source, kind)
    cps = [n for n in base.values() if n['kind'] == 'gradle_classpath']
    if len(cps) != 1 or sn.get('project', {}).get('kind') != 'project':
        raise ValueError('Expected classpath and source root')
    cp = cps[0]
    meta = source.get('classpath_snapshot') or {}
    if (cp.get('module_id'), cp.get('configuration'), cp.get('sha256')) != (
            'gradle:' + str(meta.get('module')), meta.get('configuration'), meta.get('sha256')) or not SHA.fullmatch(str(cp.get('sha256', ''))):
        raise ValueError('Source classpath snapshot differs')
    entries = {n['id']: n for n in base.values() if n['kind'] == 'classpath_entry'}
    archive_entries = {k: n for k, n in entries.items() if n.get('classpath_entry_kind') in {'jar', 'aar'}}
    ordered = sorted(archive_entries.values(), key=lambda n: n['classpath_index'])
    if [n.get('sha256') for n in ordered] != [n.get('sha256') for n in source.get('libraries', [])]:
        raise ValueError('Source archive hashes differ')
    owners, methods = defaultdict(set), defaultdict(set)
    seen, indexed, partial = set(), 0, False
    for key, binary in archives:
        if key in seen or key not in archive_entries or len(seen) >= MAX_ARCHIVES:
            raise ValueError('Invalid archive graph membership')
        entry = archive_entries[key]
        if not SHA.fullmatch(str(entry.get('sha256', ''))) or entry['sha256'] != binary.get('artifact_sha256'):
            raise ValueError('Archive hash differs')
        bn = _index(binary, 'jvm_binary')
        indexed += len(bn)
        if indexed > MAX_INDEX_NODES:
            raise ValueError('Archive symbol index budget exceeded')
        seen.add(key)
        partial |= any(d.get('kind') == 'class_skipped' for d in binary.get('diagnostics', []))
        for n in bn.values():
            if n['kind'] == 'class' and OWNER.fullmatch(str(n.get('jvm_descriptor', ''))):
                owners[n['jvm_descriptor']].add((key, n['id']))
        for e in binary['edges']:
            a, b = bn[e['source']], bn[e['target']]
            if e['kind'] == 'contains' and a['kind'] == 'class' and b['kind'] == 'method':
                methods[a.get('jvm_descriptor'), b.get('name'), b.get('signature')].add((key, a['id']))
    if seen != set(archive_entries):
        raise ValueError('Missing archive graph')
    remap = {k: 'source:' + kind + ':' + k for k in sn}
    if set(remap.values()) & set(base):
        raise ValueError('Source node collision')
    edges = [*graph['edges'], *(dict(e, source=remap[e['source']], target=remap[e['target']], source_analysis=kind) for e in source['edges'])]
    edges.append(dict(source=cp['id'], target=remap['project'], kind='candidate_classpath_source', evidence='inferred'))
    matched = ambiguous = unmatched = 0
    for n in sn.values():
        if n['kind'] != 'method_reference':
            continue
        owner, name, sig = (n.get(k) for k in ('jvm_descriptor', 'jvm_name', 'jvm_signature'))
        if not all(isinstance(v, str) and v for v in (owner, name, sig)) or not OWNER.fullmatch(owner):
            unmatched += 1
            continue
        candidates = owners.get(owner, ())
        if len(candidates) > 1:
            ambiguous += 1
        elif len(candidates) == 1 and methods.get((owner, name, sig)) == candidates:
            matched += 1
            key, _ = next(iter(candidates))
            edges.append(dict(source=remap[n['id']], target=key, kind='candidate_symbol_artifact',
                              evidence='inferred', analyzer='jvm_symbol_attribution', resolution='exact_declared_method'))
        else:
            unmatched += 1
    if len(base) + len(sn) > MAX_NODES or len(edges) > MAX_EDGES:
        raise ValueError('Attributed graph budget exceeded')
    return dict(graph, analysis='classpath_symbols', complete=False, snapshot_verified=False,
                nodes=[*graph['nodes'], *(dict(n, id=remap[k], source_analysis=kind, source_node_id=k) for k,n in sn.items())],
                edges=edges, diagnostics=[*graph.get('diagnostics', []), *source.get('diagnostics', [])],
                source_graph_sha256=digest(source), symbol_artifact_matches=matched,
                symbol_artifact_ambiguous=ambiguous, symbol_artifact_unmatched=unmatched,
                symbol_archive_scan_partial=partial,
                limitations=[*graph.get('limitations', []), *source.get('limitations', []),
                             'Exact declared method in scanned archives is a candidate, not compiler-selected provenance or runtime dispatch',
                             'Class directories, inherited methods, skipped classes and JDK classes are not attributed; revision unverified'])


def attribute_classpath(graph, source, manifest, root, allowed_roots=()):
    """Перепроверяем локальные архивы через существующий анализатор JVM."""
    from archsonde.gradle.classpath import load_classpath
    from archsonde.bytecode.jvm_binary import jvm_binary_graph
    module, config, fingerprint, records, paths = load_classpath(manifest, root, allowed_roots)
    cp = next(n for n in graph['nodes'] if n['kind'] == 'gradle_classpath')
    if (cp['module_id'], cp['configuration'], cp['sha256']) != ('gradle:' + module, config, fingerprint):
        raise ValueError('Classpath manifest differs')
    meta = source.get('classpath_snapshot') or {}
    if (meta.get('module'), meta.get('configuration'), meta.get('sha256')) != (module, config, fingerprint):
        raise ValueError('Source classpath snapshot differs')
    selected = [(f"{cp['id']}:entry:{i}", p, records[i]['sha256']) for i,(k,p) in enumerate(paths) if k in {'jar','aar'}]
    if len(selected) > MAX_ARCHIVES or sum(p.stat().st_size for _,p,_ in selected) > MAX_INPUT:
        raise ValueError('Archive attribution input budget exceeded')
    def scans():
        for key, path, expected in selected:
            binary = jvm_binary_graph(path)
            if binary.get('artifact_sha256') != expected:
                raise ValueError('Archive changed during attribution')
            yield key, binary
    return attribute_symbols(graph, source, scans())
