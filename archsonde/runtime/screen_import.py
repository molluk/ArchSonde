# SPDX-License-Identifier: GPL-3.0-only
"""Ограниченный локальный импорт снимка, без обращения к устройству."""
import json
import os
import stat

from archsonde.runtime.screen_snapshot import normalize_snapshot, query_snapshot

MAX_BYTES = 4 * 1024 * 1024


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def load_observation(path):
    """Читаем только явно выбранный обычный файл с ограничением размера."""
    if not stat.S_ISREG(os.stat(path).st_mode):
        raise ValueError('Expected a regular observation file')
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('Expected a regular observation file')
        data = stream.read(MAX_BYTES + 1)
    return decode_observation(data)


def decode_observation(data):
    """Одинаковая проверка байтов локального файла и явного переноса ADB."""
    if len(data) > MAX_BYTES:
        raise ValueError('Observation file exceeds byte budget')
    try:
        raw = json.loads(data.decode('utf-8'), object_pairs_hook=_unique)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError('Invalid observation JSON') from exc
    normalize_snapshot(raw)
    return raw


def inspect_observation(path, **options):
    return query_snapshot(load_observation(path), **options)
