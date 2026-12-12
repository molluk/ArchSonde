# SPDX-License-Identifier: GPL-3.0-only
"""Статическое чтение стандартного каталога Gradle; без запуска сборки."""
import re
import tomllib
from collections import defaultdict

from archsonde.gradle.artifacts import fixed_coordinate

CATALOG_PATH = 'gradle/libs.versions.toml'
MAX_ALIASES = 10000
ALIAS = re.compile(r'[A-Za-z][A-Za-z0-9]*(?:[._-][A-Za-z][A-Za-z0-9]*)*\Z')


def _accessor(alias):
    """Нормализация разделителей; неподдерживаемые идентификаторы не угадываем."""
    if not isinstance(alias, str) or len(alias) > 250 or not ALIAS.fullmatch(alias):
        return None
    parts = re.split(r'[._-]', alias)
    if len(parts) > 31 or any(p in {'class', 'extensions', 'convention'} for p in parts) or parts[0] in {'versions', 'plugins', 'bundles'}:
        return None
    return 'libs.' + '.'.join(parts)


def _coordinate(value, versions):
    if isinstance(value, str):
        return value if fixed_coordinate(value) else None
    if not isinstance(value, dict):
        return None
    if set(value) == {'module', 'version'} and isinstance(value['module'], str):
        module = value['module']
        if module.count(':') != 1:
            return None
    elif set(value) == {'group', 'name', 'version'} and all(isinstance(value[k], str) and ':' not in value[k] for k in ('group', 'name')):
        module = value['group'] + ':' + value['name']
    else:
        return None
    version = value['version']
    if isinstance(version, dict) and set(version) == {'ref'} and isinstance(version['ref'], str):
        version = versions.get(version['ref'])
    if not isinstance(version, str):
        return None
    result = module + ':' + version
    return result if fixed_coordinate(result) else None


def parse_catalog(text):
    """Индексируем простые библиотеки; коллизии и префиксы не разрешаем догадкой.

    Возвращаем accessor -> (исходный alias, GAV) и агрегированную диагностику.
    TOML-парсер не даёт позицию объявления; номера строк не изобретаем.
    """
    if len(text) > 1024 * 1024:
        raise ValueError('Catalog size limit exceeded')
    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError):
        raise ValueError('Invalid version catalog') from None
    libraries = data.get('libraries', {})
    versions = data.get('versions', {})
    if not isinstance(libraries, dict) or not isinstance(versions, dict):
        raise ValueError('Invalid catalog sections')
    if len(libraries) > MAX_ALIASES or len(versions) > MAX_ALIASES:
        raise ValueError('Catalog alias limit exceeded')
    grouped = defaultdict(list)
    skipped = 0
    for alias, value in libraries.items():
        accessor = _accessor(alias)
        if accessor is None:
            skipped += 1
            continue
        grouped[accessor].append((alias, _coordinate(value, versions)))
    prefixes = set()
    for accessor in grouped:
        parts = accessor.split('.')
        prefixes.update('.'.join(parts[:i]) for i in range(2, len(parts)))
    result = {}
    ambiguous = 0
    for accessor, entries in sorted(grouped.items()):
        if len(entries) != 1 or accessor in prefixes:
            ambiguous += 1
        elif entries[0][1] is None:
            skipped += 1
        else:
            result[accessor] = entries[0]
    return result, dict(unsupported_aliases=skipped, ambiguous_accessors=ambiguous)
