# SPDX-License-Identifier: GPL-3.0-only
"""Импорт сведений AGP после сборки; Gradle не запускается."""
import hashlib
import json
from pathlib import Path
import re
import zipfile
from archsonde.core.build_evidence import validate_evidence, _unique
from archsonde.core.correlation_provenance import _digest
from archsonde.bytecode.artifact_snapshot import archive_snapshot

MAX_METADATA = 1024 * 1024
MAX_SOURCE = 1024 * 1024
MAX_SOURCES = 1500
MAX_TOTAL = 16 * 1024 * 1024
APK_NAME = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.+-]{0,239}\.apk\Z')


def _local(root, path):
    """Только обычные пути внутри корня, без перехода через ссылки."""
    path = Path(path).absolute()
    if not path.is_relative_to(root) or '..' in path.parts:
        raise ValueError('Build evidence path outside selected directory')
    for part in (path, *path.parents):
        if part == root:
            break
        if part.is_symlink() or getattr(part, 'is_junction', lambda: False)():
            raise ValueError('Build evidence path contains a link')
    if not path.resolve(strict=True).is_relative_to(root) or not path.is_file():
        raise ValueError('Expected local build evidence file')
    return path


def _read(path, limit):
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Build evidence input budget exceeded')
    return data


def _apk_name(raw, variant):
    data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
    if (not isinstance(data, dict) or type(data.get('version')) is not int or data['version'] != 3
            or data.get('artifactType') != {'type': 'APK', 'kind': 'Directory'}
            or data.get('variantName') != variant or data.get('elementType') != 'File'):
        raise ValueError('Unsupported AGP APK metadata or variant mismatch')
    elements = data.get('elements')
    if not isinstance(elements, list) or len(elements) != 1 or not isinstance(elements[0], dict):
        raise ValueError('Exactly one APK output required; splits are not supported')
    item = elements[0]
    name = item.get('outputFile')
    if (item.get('type') != 'SINGLE' or item.get('filters') != []
            or not isinstance(name, str) or not APK_NAME.fullmatch(name)):
        raise ValueError('Unsupported APK output or filename')
    return name


def _source_hashes(root, source, selected):
    if len(selected) > MAX_SOURCES or len(set(selected)) != len(selected):
        raise ValueError('Invalid selected source set')
    expected = {p for p in selected if p.endswith('.kt')}
    files = [n for n in source['nodes'] if n.get('kind') == 'file']
    paths = [n.get('path') for n in files]
    if (not expected or not all(isinstance(p, str) for p in paths)
            or set(paths) != expected or len(paths) != len(expected)):
        raise ValueError('Kotlin source set differs from graph')
    total = 0
    for node in files:
        data = _read(_local(root, root / node['path']), min(MAX_SOURCE, MAX_TOTAL - total))
        total += len(data)
        if hashlib.sha256(data).hexdigest() != node.get('sha256'):
            raise ValueError('Kotlin source bytes differ from graph')


def _claim(source, selected):
    scope = source.get('source_scope')
    if (source.get('schema_version') != 1 or source.get('analysis') != 'kotlin_source'
            or source.get('compiler_version') != '2.2.20'
            or source.get('compiler_frontend') != 'k2_2_2_20_preview'
            or source.get('compiler_clean') is not True or source.get('diagnostics')
            or not isinstance(scope, dict) or scope.get('selected_file_count') != len(selected)):
        raise ValueError('Expected clean scoped K2 source graph')
    return validate_evidence(dict(schema_version=1, kind='archsonde_build_evidence',
                                  module=scope.get('module'), variant=scope.get('variant'),
                                  source_graph_sha256=_digest(source), artifact_sha256='0'*64))


def capture_selected(root, source, metadata, module_path, selected):
    """Сверка текущих .kt и AGP metadata; не наблюдение времени компиляции."""
    root = Path(root).resolve(strict=True)
    claim = _claim(source, selected)
    base = root / module_path / 'build' / 'outputs' / 'apk'
    metadata = _local(root, metadata)
    if not metadata.is_relative_to(base) or metadata.name != 'output-metadata.json':
        raise ValueError('Expected metadata inside selected module build/outputs/apk')
    raw = _read(metadata, MAX_METADATA)
    apk = _local(root, metadata.parent / _apk_name(raw, claim['variant']))
    _source_hashes(root, source, selected)
    with archive_snapshot(apk) as (snapshot, digest), zipfile.ZipFile(snapshot) as archive:
        if sum(i.filename == 'AndroidManifest.xml' and not i.is_dir() for i in archive.infolist()) != 1:
            raise ValueError('Expected APK manifest entry')
    if raw != _read(metadata, MAX_METADATA):
        raise ValueError('AGP metadata changed during capture')
    _source_hashes(root, source, selected)
    claim['artifact_sha256'] = digest
    # No classpath claim: no independent observation of compile-time classpath.
    return claim


def select_build_scope(root, source):
    """Выбираем физический модуль штатным статическим анализатором Gradle."""
    from archsonde.gradle import gradle_graph
    from archsonde.jvm.source_scope import select_variant, _relative
    root = Path(root).resolve(strict=True)
    scope = source.get('source_scope')
    if not isinstance(scope, dict):
        raise ValueError('Expected scoped source graph')
    structure = gradle_graph(root)
    selected, _ = select_variant(structure, scope.get('module'), scope.get('variant'))
    owner = 'gradle:' + scope['module']
    nodes = {n['id']: n for n in structure['nodes']}
    module_ids = {e['target'] for e in structure['edges'] if e['source'] == owner
                  and e['kind'] == 'maps_to_candidate' and nodes[e['target']]['kind'] == 'module_candidate'}
    if len(module_ids) != 1:
        raise ValueError('Ambiguous Gradle module')
    module_path = _relative(nodes[next(iter(module_ids))]['path'], allow_root=True)
    return root, module_path, selected


def capture_build_evidence(root, source, metadata):
    root, module_path, selected = select_build_scope(root, source)
    return capture_selected(root, source, metadata, module_path, selected)
