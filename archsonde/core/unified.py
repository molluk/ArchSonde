# SPDX-License-Identifier: GPL-3.0-only
"""Объединение структуры и Java/Kotlin-снимков с консервативной JVM-связкой."""
import hashlib
import json
from pathlib import Path
import re
from archsonde.core.workspace_links import link_language_calls
from archsonde.core.android_screen_links import attach_screen_links
from archsonde.core.android_screen_attributed import attach_attributed_screens

MAX_BYTES = 64 * 1024 * 1024
MAX_NODES = 50000
MAX_EDGES = 100000
SHA256 = re.compile(r'[0-9a-f]{64}\Z')
LANGUAGES = {'java_source': '.java', 'kotlin_source': '.kt'}


def fingerprint(graph):
    """Хеш канонического JSON, включая порядок узлов и рёбер."""
    return hashlib.sha256(json.dumps(graph, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode('ascii')).hexdigest()


def relative_path(value):
    """Принимаем только переносимый относительный путь из снимка; не открываем его."""
    if not isinstance(value, str) or not value or len(value) > 4096 or '\\' in value or ':' in value or any(ord(c) < 32 for c in value) or any(p in {'', '.', '..'} for p in value.split('/')):
        raise ValueError('Invalid relative file path')
    return value


def validate(graph, allowed):
    """Проверяем целостность ссылок и уникальность путей файлов."""
    if graph.get('schema_version') != 1 or graph.get('analysis') not in allowed:
        raise ValueError('Unsupported graph analysis')
    nodes, edges = graph['nodes'], graph['edges']
    if not isinstance(nodes, list) or not isinstance(edges, list) or len(nodes) > MAX_NODES or len(edges) > MAX_EDGES:
        raise ValueError('Graph size limit exceeded')
    index, files = {}, {}
    for n in nodes:
        key = n['id']
        if not isinstance(key, str) or not key or key in index or not isinstance(n['kind'], str):
            raise ValueError('Invalid or duplicate node')
        index[key] = n
        if n['kind'] == 'file':
            path = relative_path(n['path'])
            if path in files:
                raise ValueError('Duplicate file path')
            files[path] = key
    if index.get('project', {}).get('kind') != 'project' or not isinstance(index['project'].get('name'), str):
        raise ValueError('Missing project root')
    for e in edges:
        if e['source'] not in index or e['target'] not in index or not isinstance(e['kind'], str):
            raise ValueError('Invalid graph edge')
    return index, files


def merge_snapshots(structure, sources):
    """Общие файлы сопоставляем по пути, остальные идентичности изолируем по анализатору."""
    sources = list(sources)
    if not 1 <= len(sources) <= 2:
        raise ValueError('Expected one or two source graphs')
    structural, files = validate(structure, {'inventory', 'gradle_literals'})
    nodes = {key: dict(n, source_analysis=structure['analysis']) for key, n in structural.items()}
    edges = [dict(e, source_analysis=structure['analysis'], source_edge_index=i) for i,e in enumerate(structure['edges'])]
    contained = {e['target'] for e in edges if e['kind'] == 'contains'}
    diagnostics = [dict(d, source_analysis=structure['analysis']) for d in structure.get('diagnostics', [])]
    components = [dict(analysis=structure['analysis'], sha256=fingerprint(structure), nodes=len(nodes), edges=len(edges), complete=structure.get('complete'), limitations=structure.get('limitations', []), revision=structure.get('revision'))]
    counts = dict(path_matches=0, hash_matches=0, source_only_files=0, suppressed_root_edges=0)
    seen = set()
    for graph in sources:
        index, paths = validate(graph, LANGUAGES)
        analysis = graph['analysis']
        if analysis in seen or index['project']['name'] != structural['project']['name']:
            raise ValueError('Duplicate analyzer or different project name')
        seen.add(analysis)
        remap = {'project':'project'}
        for path, key in paths.items():
            if not path.endswith(LANGUAGES[analysis]):
                raise ValueError('Unexpected source file extension')
            src = index[key]
            digest = src.get('sha256')
            if digest is not None and (not isinstance(digest, str) or not SHA256.fullmatch(digest)):
                raise ValueError('Invalid source hash')
            if path in files:
                target = files[path]
                old = nodes[target].get('sha256')
                if old is not None and digest is not None and old != digest:
                    raise ValueError('Conflicting source file hash')
                verified = digest is not None and digest == old
                nodes[target].update(semantic_analysis=analysis, semantic_node_id=key,
                                     file_match='hash_match' if verified else 'relative_path_candidate')
                if digest is not None:
                    nodes[target]['semantic_sha256'] = digest
                counts['hash_matches' if verified else 'path_matches'] += 1
            else:
                target = 'semantic:'+analysis+':'+key
                if target in nodes:
                    raise ValueError('Merged node ID collision')
                nodes[target] = dict(src,id=target,source_analysis=analysis,source_node_id=key,file_match='source_only')
                diagnostics.append(dict(kind='source_file_missing_from_structure',path=path,source_analysis=analysis))
                counts['source_only_files'] += 1
            remap[key] = target
        for key,n in index.items():
            if key in remap:
                continue
            target = 'semantic:'+analysis+':'+key
            if target in nodes:
                raise ValueError('Merged node ID collision')
            nodes[target] = dict(n,id=target,source_analysis=analysis,source_node_id=key)
            remap[key] = target
        for i,e in enumerate(graph['edges']):
            a,b = remap[e['source']],remap[e['target']]
            # Сохраняем структурную иерархию: project -> module -> file.
            if a == 'project' and b in contained and e['kind'] == 'contains' and index[e['target']]['kind'] == 'file':
                counts['suppressed_root_edges'] += 1
                continue
            edges.append(dict(e,source=a,target=b,source_analysis=analysis,source_edge_index=i))
        diagnostics.extend(dict(d, source_analysis=analysis) for d in graph.get('diagnostics', []))
        components.append(dict(analysis=analysis,sha256=fingerprint(graph),nodes=len(index),edges=len(graph['edges']),complete=graph.get('complete'),compiler_clean=graph.get('compiler_clean'), limitations=graph.get('limitations', []), revision=graph.get('revision')))
        if len(nodes) > MAX_NODES or len(edges) > MAX_EDGES:
            raise ValueError('Merged graph size limit exceeded')
    result = dict(schema_version=1,analysis='unified_source',complete=False,nodes=list(nodes.values()),edges=edges,diagnostics=diagnostics,components=components,merge=counts,snapshot_verified=False,
                  limitations=['User-selected snapshots; identical project name and relative paths are not proof of same revision', 'Cross-language edges are inferred candidates from conservative exact JVM identities only', 'Module ownership follows structural candidates, not evaluated Gradle variants', 'Source-only files retain original containment; full source identity unverified'])
    result = attach_attributed_screens(attach_screen_links(link_language_calls(result)))
    if len(json.dumps(result,ensure_ascii=True,separators=(',', ':'))) > MAX_BYTES:
        raise ValueError('Merged graph output limit exceeded')
    return result


def merge_files(structure, sources):
    """Общий лимит чтения для всех явно выбранных JSON-файлов."""
    sources = list(sources)
    if not 1 <= len(sources) <= 2:
        raise ValueError('Expected one or two source graphs')
    remaining = MAX_BYTES
    graphs = []
    for path in (structure, *sources):
        with Path(path).open('rb') as stream:
            raw = stream.read(remaining + 1)
        remaining -= len(raw)
        if remaining < 0:
            raise ValueError('Merged graph input limit exceeded')
        graphs.append(json.loads(raw))
    return merge_snapshots(graphs[0], graphs[1:])
