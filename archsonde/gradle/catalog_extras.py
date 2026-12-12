# SPDX-License-Identifier: GPL-3.0-only
"""Дополнительные секции каталога: наборы библиотек и запросы плагинов."""
import re
import tomllib
from collections import defaultdict

ALIAS = re.compile(r'[A-Za-z][A-Za-z0-9]*(?:[._-][A-Za-z][A-Za-z0-9]*)*\Z')
PLUGIN = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,249}\Z')
VERSION = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\Z')
MAX_ENTRIES = 10000
MAX_MEMBERS = 256
MAX_TOTAL_MEMBERS = 20000


def _index(section, namespace, convert):
    """Не выбираем произвольный alias при коллизии или неоднозначном префиксе."""
    grouped = defaultdict(list)
    skipped = 0
    for alias, value in section.items():
        if len(alias) > 250 or not ALIAS.fullmatch(alias):
            skipped += 1
            continue
        parts = re.split(r'[._-]', alias)
        if len(parts) > 30 or any(p in {'class', 'extensions', 'convention'} for p in parts):
            skipped += 1
            continue
        grouped['libs.' + namespace + '.' + '.'.join(parts)].append((alias, value))
    prefixes = set()
    for accessor in grouped:
        parts = accessor.split('.')
        prefixes.update('.'.join(parts[:i]) for i in range(3, len(parts)))
    result = {}
    for accessor, entries in sorted(grouped.items()):
        if len(entries) != 1 or accessor in prefixes:
            skipped += len(entries)
            continue
        alias, value = entries[0]
        converted = convert(value)
        if converted is None:
            skipped += 1
        else:
            result[accessor] = (alias, converted)
    return result, skipped


def parse_extras(text, libraries):
    """Набор принимается целиком или отклоняется; версия плагина только запрошенная."""
    if len(text) > 1024 * 1024:
        raise ValueError('Catalog size limit exceeded')
    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError):
        raise ValueError('Invalid version catalog') from None
    bundles, plugins, versions = (data.get(k, {}) for k in ('bundles', 'plugins', 'versions'))
    if any(not isinstance(s, dict) or len(s) > MAX_ENTRIES for s in (bundles, plugins, versions)):
        raise ValueError('Invalid additional catalog sections')
    by_key = {alias: (accessor, coordinate) for accessor, (alias, coordinate) in libraries.items()}
    remaining = MAX_TOTAL_MEMBERS

    def bundle(value):
        nonlocal remaining
        if not isinstance(value, list) or not 0 < len(value) <= min(MAX_MEMBERS, remaining):
            return None
        if any(not isinstance(k, str) or k not in by_key for k in value) or len(set(value)) != len(value):
            return None
        remaining -= len(value)
        return tuple((key, *by_key[key]) for key in value)

    def plugin(value):
        if isinstance(value, str):
            if value.count(':') != 1:
                return None
            plugin_id, version = value.split(':')
        elif isinstance(value, dict) and set(value) == {'id', 'version'}:
            plugin_id, version = value['id'], value['version']
            if isinstance(version, dict) and set(version) == {'ref'} and isinstance(version['ref'], str):
                version = versions.get(version['ref'])
        else:
            return None
        if not isinstance(plugin_id, str) or not PLUGIN.fullmatch(plugin_id) or '..' in plugin_id or plugin_id.endswith('.'):
            return None
        if not isinstance(version, str) or not VERSION.fullmatch(version) or version.lower().startswith('latest.'):
            return None
        return plugin_id, version

    b, b_skipped = _index(bundles, 'bundles', bundle)
    p, p_skipped = _index(plugins, 'plugins', plugin)
    return b, p, dict(unsupported_bundles=b_skipped, unsupported_plugins=p_skipped)
