# SPDX-License-Identifier: GPL-3.0-only
"""Импорт выбранного локального снимка classpath без запуска Gradle."""
import hashlib
import json
from pathlib import Path
import re
import stat

from .resolution import component_fields

MAX_MANIFEST = 1024 * 1024
MAX_ENTRIES = 4096
MAX_ARCHIVE_BYTES = 1024 * 1024 * 1024
MODULE = re.compile(r'(?::|(?::[A-Za-z0-9_.-]+)+)\Z')
CONFIG = re.compile(r'[A-Za-z][A-Za-z0-9_]{0,127}\Z')


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate classpath manifest key')
        result[key] = value
    return result


def _path(value):
    if not isinstance(value, str) or not value or len(value) > 4096 or any(ord(c) < 32 for c in value):
        raise ValueError('Invalid classpath path')
    path = Path(value)
    if '..' in path.parts:
        raise ValueError('Parent-relative classpath paths are not supported')
    return path


def load_classpath(manifest, root, extra_roots=()):
    """Проверяем путь каждого элемента в явно разрешённых каталогах.

    Возвращаем локальные пути отдельно от экспортируемого графа. Сохраняем
    порядок снимка; не считаем его доказательством результата Gradle.
    """
    extra_roots = list(extra_roots or ())
    if len(extra_roots) > 15:
        raise ValueError('Too many allowed classpath roots')
    roots = [Path(p).resolve(strict=True) for p in (root, *extra_roots)]
    if any(not p.is_dir() for p in roots):
        raise ValueError('Expected allowed classpath directory')
    manifest = Path(manifest)
    if not manifest.is_file():
        raise ValueError('Expected local classpath manifest file')
    with manifest.open('rb') as stream:
        raw = stream.read(MAX_MANIFEST + 1)
    if len(raw) > MAX_MANIFEST:
        raise ValueError('Classpath manifest exceeds size limit')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=_object)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError('Invalid classpath manifest') from exc
    if not isinstance(data, dict) or set(data) != {'schema_version', 'module', 'configuration', 'entries'} or type(data['schema_version']) is not int or data['schema_version'] not in (1, 2):
        raise ValueError('Unsupported classpath manifest schema')
    module, config, items = (data[k] for k in ('module', 'configuration', 'entries'))
    if not isinstance(module, str) or len(module) > 512 or not MODULE.fullmatch(module) or not isinstance(config, str) or not CONFIG.fullmatch(config):
        raise ValueError('Invalid module or configuration')
    if not isinstance(items, list) or len(items) > MAX_ENTRIES:
        raise ValueError('Invalid classpath entries or entry budget exceeded')
    records, paths, seen = [], [], set()
    remaining = MAX_ARCHIVE_BYTES
    for item in items:
        component = component_fields(item, data['schema_version'])
        kind = item['kind']
        path = _path(item['path'])
        candidate = path if path.is_absolute() else roots[0] / path
        if not any(candidate.is_relative_to(r) for r in roots):
            raise ValueError('Classpath entry outside allowed roots')
        resolved = candidate.resolve(strict=True)
        if not any(resolved.is_relative_to(r) for r in roots):
            raise ValueError('Classpath entry resolves outside allowed roots')
        if resolved in seen:
            raise ValueError('Duplicate classpath entry')
        seen.add(resolved)
        mode = resolved.stat().st_mode
        record = dict(classpath_entry_kind=kind, name=resolved.name, classpath_index=len(records), **component)
        if kind == 'class_dir':
            if not stat.S_ISDIR(mode):
                raise ValueError('Expected compiled class directory')
        else:
            if not stat.S_ISREG(mode) or resolved.suffix.lower() != '.' + kind:
                raise ValueError('Expected local JAR/AAR file')
            digest = hashlib.sha256()
            with resolved.open('rb') as stream:
                while chunk := stream.read(min(1024 * 1024, remaining + 1)):
                    remaining -= len(chunk)
                    if remaining < 0:
                        raise ValueError('Classpath archive byte budget exceeded')
                    digest.update(chunk)
            record['sha256'] = digest.hexdigest()
        records.append(record)
        paths.append((kind, resolved))
    return module, config, hashlib.sha256(raw).hexdigest(), records, paths


def classpath_graph(manifest, root, extra_roots=()):
    """Граф импортированных заявлений и локально проверенных элементов."""
    module, config, digest, records, _ = load_classpath(manifest, root, extra_roots)
    analyzer = 'classpath_manifest'
    owner = 'gradle:' + module
    cp = f'gradle_classpath:{module}:{config}'
    nodes = [dict(id='project', kind='project', name='Classpath snapshot', evidence='declared'),
             dict(id=owner, kind='gradle_project_path', name=module, evidence='declared', analyzer=analyzer),
             dict(id=cp, kind='gradle_classpath', name=config, evidence='declared', analyzer=analyzer,
                  module_id=owner, configuration=config, sha256=digest)]
    edges = [dict(source='project', target=owner, kind='contains', evidence='declared', analyzer=analyzer),
             dict(source=owner, target=cp, kind='declares_classpath', evidence='declared', analyzer=analyzer)]
    for record in records:
        key = f'{cp}:entry:{record["classpath_index"]}'
        nodes.append(dict(id=key, kind='classpath_entry', evidence='observed', analyzer=analyzer, **record))
        edges.append(dict(source=cp, target=key, kind='reported_classpath_entry', evidence='declared', analyzer=analyzer,
                          classpath_index=record['classpath_index'], configuration=config))
    return dict(schema_version=1, analysis=analyzer, complete=False, nodes=nodes, edges=edges, diagnostics=[],
                classpath_entry_count=len(records), limitations=['Imported manifest membership is not independently verified Gradle resolution',
                'Archive bytes hashed; class directories only checked for existence; no class scanning or execution',
                'Component coordinates, when present, are reported by the manifest, not verified against repository metadata',
                'Local absolute paths are omitted; no automatic dependency downloads'])
