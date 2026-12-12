# SPDX-License-Identifier: GPL-3.0-only
"""Общая подготовка явно выбранного classpath для Java и Kotlin."""
from archsonde.gradle.classpath import load_classpath
from .class_dirs import validate_class_dirs
from .libraries import stage_libraries


def prepare_classpath(root, work, class_dirs=(), libraries=(), *, manifest=None, manifest_root=None, allowed_roots=()):
    """Сохраняем порядок снимка и общие лимиты подготовки архивов.

    Не смешиваем ручные зависимости и снимок: их порядок был бы неоднозначен.
    Каталоги классов доверенные, архивы извлекаются без manifest Class-Path.
    """
    if manifest is None:
        if manifest_root is not None or allowed_roots:
            raise ValueError('Classpath roots require a manifest')
        dirs = validate_class_dirs(class_dirs)
        staged, records = stage_libraries(libraries, work)
        return [*dirs, *staged], len(dirs), records, None
    if class_dirs or libraries:
        raise ValueError('Classpath manifest cannot be mixed with manual class directories or libraries')
    module, config, digest, entries, paths = load_classpath(manifest, manifest_root or root, allowed_roots)
    if config != 'compileClasspath' and not config.endswith('CompileClasspath'):
        raise ValueError('Source analysis requires a compile classpath configuration')
    dirs = validate_class_dirs([p for kind, p in paths if kind == 'class_dir'])
    archives = [p for kind, p in paths if kind != 'class_dir']
    _, records, groups = stage_libraries(archives, work, grouped=True)
    expected = [e['sha256'] for e in entries if e['classpath_entry_kind'] != 'class_dir']
    if expected != [r['sha256'] for r in records]:
        raise ValueError('Classpath archive changed during staging')
    ordered = []
    staged = iter(groups)
    for kind, path in paths:
        ordered.extend([path] if kind == 'class_dir' else next(staged))
    meta = dict(module=module, configuration=config, sha256=digest, entry_count=len(entries),
                source_scope_verified=False)
    return ordered, len(dirs), records, meta
