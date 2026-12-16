# SPDX-License-Identifier: GPL-3.0-only
"""Явный перенос PNG-вложений; не изменяет исходное наблюдение и не читает пути из JSON."""
import base64
from copy import deepcopy
import hashlib
import json
import os
import re
import stat
from pathlib import Path

from archsonde.runtime.screen_image import (MAX_ATTACHMENTS, MAX_BYTES, MAX_TOTAL,
    ScreenImage, ScreenImageSet, bind_image, validate_png)
from archsonde.runtime.screen_snapshot import normalize_snapshot, query_snapshot

MAX_BUNDLE = 4 * ((MAX_TOTAL + 2) // 3) + 1024 * 1024
DIGEST = re.compile(r'[0-9a-f]{64}\Z')


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate bundle key')
        result[key] = value
    return result


class ScreenImageMetadata:
    """Замороженная копия метаданных уже проверенного набора; без PNG, путей и I/O."""
    def __init__(self, raw, store):
        digest = query_snapshot(raw, limit=1)['observation_sha256']
        if store.digest != digest or store.capture_id != raw['capture_id']:
            raise ValueError('Image set does not match selected observation')
        self._ids = frozenset(row['id'] for row in normalize_snapshot(raw)['instances'])
        self._metadata = metadata(store)

    def query(self, instance=None):
        return _select_metadata(self._metadata, self._ids, instance)


def _select_metadata(data, ids, instance):
    if instance is not None and (not isinstance(instance, str) or instance not in ids):
        raise ValueError('Unknown runtime instance ID')
    result = deepcopy(data)
    if instance is not None:
        result['attachments'] = [row for row in result['attachments'] if row['instance_id'] == instance]
    return result


def metadata(store, instance=None):
    data = dict(schema_version=1, capture_id=store.capture_id, observation_sha256=store.digest,
                attachments=[image.metadata() for image in store.images()])
    return _select_metadata(data, store.ids, instance)


def save_bundle(store, path):
    """Создаём только новый файл; без скрытых записей и исходных метаданных PNG."""
    path = Path(path)
    with path.open('xb') as stream:
        try:
            head = dict(schema_version=1, capture_id=store.capture_id, observation_sha256=store.digest)
            stream.write(json.dumps(head, ensure_ascii=True).encode('ascii')[:-1] + b', "attachments":[')
            for i, image in enumerate(store.images()):
                entry = dict(image.metadata(), png_base64=base64.b64encode(image.png).decode('ascii'))
                stream.write(((',' if i else '') + json.dumps(entry, ensure_ascii=True)).encode('ascii'))
            stream.write(b']}\n')
            stream.flush()
        except BaseException:
            stream.close()
            path.unlink(missing_ok=True)
            raise
    return metadata(store)


def load_bundle(raw, path):
    """Проверяем весь набор до передачи вызывающему коду; старый набор не затрагиваем."""
    store = ScreenImageSet(raw)
    if not stat.S_ISREG(os.stat(path).st_mode):
        raise ValueError('Expected a regular bundle file')
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('Expected a regular bundle file')
        data = stream.read(MAX_BUNDLE + 1)
    if len(data) > MAX_BUNDLE:
        raise ValueError('Bundle byte budget exceeded')
    try:
        bundle = json.loads(data.decode('utf-8'), object_pairs_hook=unique)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError('Invalid bundle JSON') from exc
    if (not isinstance(bundle, dict) or set(bundle) != {'schema_version','capture_id','observation_sha256','attachments'}
            or type(bundle['schema_version']) is not int or bundle['schema_version'] != 1
            or bundle['capture_id'] != store.capture_id or bundle['observation_sha256'] != store.digest
            or not isinstance(bundle['attachments'], list) or len(bundle['attachments']) > MAX_ATTACHMENTS):
        raise ValueError('Invalid bundle or observation mismatch')
    fields = {'schema_version','capture_id','observation_sha256','instance_id','image_sha256',
              'display_sha256','width','height','evidence','verified','png_base64'}
    for entry in bundle['attachments']:
        if not isinstance(entry, dict) or set(entry) != fields:
            raise ValueError('Invalid attachment fields')
        key, encoded = entry['instance_id'], entry['png_base64']
        if (not isinstance(key, str) or key not in store.ids or store.get(key) is not None
                or not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_BYTES + 2) // 3)
                or not isinstance(entry['image_sha256'], str) or not DIGEST.fullmatch(entry['image_sha256'])
                or type(entry['schema_version']) is not int or type(entry['width']) is not int
                or type(entry['height']) is not int or entry['verified'] is not False):
            raise ValueError('Invalid attachment identity or budget')
        png = base64.b64decode(encoded, validate=True)
        width, height, clean = validate_png(png)
        if clean != png:
            raise ValueError('Expected sanitized display PNG')
        image = ScreenImage(store.digest, store.capture_id, key, entry['image_sha256'], width, height, clean, entry['evidence'])
        if image.metadata() != {k: v for k, v in entry.items() if k != 'png_base64'}:
            raise ValueError('Attachment metadata mismatch')
        store.put(image)
    return store


def pack_bundle(raw, entries, path):
    store = ScreenImageSet(raw)
    for entry in entries:
        instance, sep, image_path = entry.partition('=')
        if not sep or not image_path or store.get(instance) is not None:
            raise ValueError('Expected unique INSTANCE=PNG attachment')
        store.put(bind_image(raw, instance, image_path))
    return save_bundle(store, path)
