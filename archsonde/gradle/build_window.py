# SPDX-License-Identifier: GPL-3.0-only
"""Два наблюдения вокруг внешней сборки; не аттестация выполнения Gradle."""
import hashlib
from itertools import islice
import json
from pathlib import Path
from archsonde.bytecode.artifact_snapshot import archive_snapshot, MAX_PACKAGE
from archsonde.core.build_evidence import _unique
from archsonde.core.correlation_provenance import _digest, _valid_hash
from .capture_build_evidence import (_claim, _source_hashes, _local, _read,
    MAX_SOURCE, MAX_TOTAL, capture_selected, select_build_scope)

MAX_BASELINE = 16 * 1024
MAX_OUTPUTS = 16
MAX_DIRECTORY_ENTRIES = 256


def _metadata_path(root, module_path, metadata):
    path = Path(metadata).absolute()
    base = root / module_path / 'build' / 'outputs' / 'apk'
    if (not path.is_relative_to(base) or '..' in path.parts
            or path.name != 'output-metadata.json'):
        raise ValueError('Expected metadata inside selected module build/outputs/apk')
    for part in (path, *path.parents):
        if part == root:
            break
        if part.is_symlink() or getattr(part, 'is_junction', lambda: False)():
            raise ValueError('Build evidence path contains a link')
        if part != path and part.exists() and not part.is_dir():
            raise ValueError('Expected output directory')
    return path


def _selected_digest(root, source, selected):
    _source_hashes(root, source, selected)
    kotlin_hashes = {n['path']: n.get('sha256') for n in source['nodes'] if n.get('kind') == 'file'}
    total = 0
    records = []
    for rel in sorted(selected):
        data = _read(_local(root, root / rel), min(MAX_SOURCE, MAX_TOTAL-total))
        total += len(data)
        digest = hashlib.sha256(data).hexdigest()
        if rel.endswith('.kt') and digest != kotlin_hashes.get(rel):
            raise ValueError('Kotlin source bytes differ from graph')
        records.append((rel, digest))
    return _digest(records)


def _old_outputs(root, directory):
    if not directory.exists():
        return []
    entries = list(islice(directory.iterdir(), MAX_DIRECTORY_ENTRIES+1))
    if len(entries) > MAX_DIRECTORY_ENTRIES:
        raise ValueError('APK directory entry budget exceeded')
    paths = sorted(p for p in entries if p.suffix.lower() == '.apk')
    if len(paths) > MAX_OUTPUTS:
        raise ValueError('APK baseline count budget exceeded')
    remaining = MAX_PACKAGE
    hashes = []
    for path in paths:
        path = _local(root, path)
        if path.stat().st_size > remaining:
            raise ValueError('APK baseline byte budget exceeded')
        with archive_snapshot(path) as (snapshot, digest):
            remaining -= snapshot.seek(0, 2)
            if remaining < 0:
                raise ValueError('APK baseline byte budget exceeded')
        hashes.append(digest)
    return sorted(set(hashes))


def prepare_selected(root, source, metadata, module_path, selected):
    root = Path(root).resolve(strict=True)
    claim = _claim(source, selected)
    path = _metadata_path(root, module_path, metadata)
    initial = _selected_digest(root, source, selected)
    old = _old_outputs(root, path.parent)
    if initial != _selected_digest(root, source, selected):
        raise ValueError('Selected sources changed during baseline capture')
    return dict(schema_version=1, kind='archsonde_build_baseline',
                source_graph_sha256=claim['source_graph_sha256'], module=claim['module'],
                variant=claim['variant'], metadata_path=path.relative_to(root).as_posix(),
                selected_sources_sha256=initial, old_apk_sha256=old)


def _validate(baseline):
    keys = {'schema_version','kind','source_graph_sha256','module','variant','metadata_path',
            'selected_sources_sha256','old_apk_sha256'}
    if (not isinstance(baseline, dict) or set(baseline) != keys
            or type(baseline['schema_version']) is not int or baseline['schema_version'] != 1
            or baseline['kind'] != 'archsonde_build_baseline'
            or not _valid_hash(baseline['source_graph_sha256'])
            or not _valid_hash(baseline['selected_sources_sha256'])):
        raise ValueError('Invalid build baseline')
    old = baseline['old_apk_sha256']
    if (not isinstance(old, list) or len(old) > MAX_OUTPUTS or not all(_valid_hash(v) for v in old)
            or old != sorted(set(old))):
        raise ValueError('Invalid APK baseline hashes')
    return baseline


def load_baseline(path):
    return _validate(json.loads(_read(Path(path), MAX_BASELINE).decode('utf-8'), object_pairs_hook=_unique))


def finish_selected(root, source, metadata, module_path, selected, baseline):
    baseline = _validate(baseline)
    root = Path(root).resolve(strict=True)
    path = _metadata_path(root, module_path, metadata)
    claim = _claim(source, selected)
    expected = dict(source_graph_sha256=claim['source_graph_sha256'], module=claim['module'],
                    variant=claim['variant'], metadata_path=path.relative_to(root).as_posix())
    if any(baseline[k] != v for k,v in expected.items()):
        raise ValueError('Build baseline scope or source graph differs')
    if _selected_digest(root, source, selected) != baseline['selected_sources_sha256']:
        raise ValueError('Selected sources differ from build baseline')
    claim = capture_selected(root, source, path, module_path, selected)
    if _selected_digest(root, source, selected) != baseline['selected_sources_sha256']:
        raise ValueError('Selected sources differ from build baseline')
    if claim['artifact_sha256'] in baseline['old_apk_sha256']:
        raise ValueError('APK bytes already existed before build window')
    return claim


def prepare_build_baseline(root, source, metadata):
    root, module_path, selected = select_build_scope(root, source)
    return prepare_selected(root, source, metadata, module_path, selected)


def finish_build_window(root, source, metadata, baseline):
    root, module_path, selected = select_build_scope(root, source)
    return finish_selected(root, source, metadata, module_path, selected, baseline)
