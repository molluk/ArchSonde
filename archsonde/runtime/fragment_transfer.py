# SPDX-License-Identifier: GPL-3.0-only
"""Версионированный перенос одного результата SDK; контрольная сумма не подпись."""
import hashlib
import hmac
import os
import stat
import struct
from pathlib import Path

from archsonde.runtime.screen_import import MAX_BYTES as MAX_OBSERVATION, decode_observation
from archsonde.runtime.screen_image import MAX_BYTES, SDK_IMAGE, ScreenImageSet, bind_image_bytes
from archsonde.runtime.screen_image_bundle import metadata, save_bundle
from archsonde.runtime.screen_snapshot import query_snapshot

MAGIC = b'ARCHSONDE-FRAGMENT-1\n'
HEADER = struct.Struct('>III')
MAX_TRANSFER = len(MAGIC) + HEADER.size + MAX_OBSERVATION + 128 + MAX_BYTES + 32
MAX_SDK_PIXELS = 2_073_600


def decode_transfer(data):
    """Проверяем границы, контрольную сумму, наблюдение, точный Fragment и PNG до принятия."""
    start = len(MAGIC) + HEADER.size
    if not start + 32 <= len(data) <= MAX_TRANSFER or not data.startswith(MAGIC):
        raise ValueError('Invalid Fragment transfer header or byte budget')
    obs_len, id_len, png_len = HEADER.unpack_from(data, len(MAGIC))
    if not (1 <= obs_len <= MAX_OBSERVATION and 1 <= id_len <= 128 and 1 <= png_len <= MAX_BYTES
            and start + obs_len + id_len + png_len + 32 == len(data)):
        raise ValueError('Invalid Fragment transfer lengths')
    if not hmac.compare_digest(hashlib.sha256(memoryview(data)[:-32]).digest(), data[-32:]):
        raise ValueError('Fragment transfer checksum mismatch')
    raw = decode_observation(data[start:start+obs_len])
    end_id = start + obs_len + id_len
    try:
        instance = data[start+obs_len:end_id].decode('ascii')
    except UnicodeError as exc:
        raise ValueError('Invalid Fragment instance ID') from exc
    selected = query_snapshot(raw, root=instance, limit=1)
    image = bind_image_bytes(selected, instance, data[end_id:-32], evidence=SDK_IMAGE)
    if image.width * image.height > MAX_SDK_PIXELS:
        raise ValueError('SDK Fragment image pixel budget exceeded')
    store = ScreenImageSet(raw)
    store.put(image)
    return raw, store


def load_transfer(path):
    """Читаем явно выбранный обычный файл с ограничением размера."""
    if not stat.S_ISREG(os.stat(path).st_mode):
        raise ValueError('Expected a regular Fragment transfer file')
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('Expected a regular Fragment transfer file')
        return decode_transfer(stream.read(MAX_TRANSFER + 1))


def write_transfer(data, path):
    """Явный экспорт исходного пакета в новый файл; не вызывается при RAM-импорте."""
    with Path(path).open('xb') as stream:
        stream.write(data)


def inspect_transfer(path, section='metadata', bundle_output=None):
    if section not in ('metadata', 'observation'):
        raise ValueError('Unknown transfer section')
    raw, store = load_transfer(path)
    if bundle_output is not None:
        save_bundle(store, bundle_output)
    return raw if section == 'observation' else metadata(store)
