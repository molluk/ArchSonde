# SPDX-License-Identifier: GPL-3.0-only
"""Локальные PNG-вложения к экземплярам одного наблюдения, без автоматического сбора."""
from dataclasses import dataclass
import hashlib
import os
import stat
import struct
import zlib

from archsonde.runtime.screen_snapshot import normalize_snapshot, query_snapshot

MAX_BYTES = 16 * 1024 * 1024
MAX_PIXELS = 8 * 1024 * 1024
MAX_SIDE = 4096
MAX_ATTACHMENTS = 64
MAX_TOTAL = 64 * 1024 * 1024
LOCAL_IMAGE = 'operator_attached_image'
DISPLAY_IMAGE = 'operator_attached_adb_display'
SDK_IMAGE = 'imported_sdk_fragment_view'
SIGNATURE = b'\x89PNG\r\n\x1a\n'


def chunk(kind, data):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))


def validate_png(data):
    """Ограниченный профиль PNG: RGB/RGBA 8 бит, без interlace и анимации.

    Проверяем размер распаковки, CRC и фильтры; отбрасываем все метаданные.
    Выходной PNG содержит только IHDR/IDAT/IEND, чтобы не передавать декодеру профили и текст.
    """
    if len(data) > MAX_BYTES or not data.startswith(SIGNATURE):
        raise ValueError('Invalid PNG or byte budget exceeded')
    pos, header, ended = len(SIGNATURE), None, False
    parts = []
    idat_closed = False
    for _ in range(4096):
        if pos + 12 > len(data):
            break
        size, kind = struct.unpack_from('>I4s', data, pos)
        end = pos + 12 + size
        if end > len(data) or not all(65 <= c <= 90 or 97 <= c <= 122 for c in kind) or kind[2] & 32:
            raise ValueError('Invalid PNG chunk')
        payload = data[pos+8:end-4]
        if zlib.crc32(kind + payload) != struct.unpack_from('>I', data, end-4)[0]:
            raise ValueError('Invalid PNG CRC')
        pos = end
        if header is None:
            if kind != b'IHDR' or size != 13:
                raise ValueError('Missing PNG header')
            width, height, depth, color, compression, filtering, interlace = struct.unpack('>IIBBBBB', payload)
            if not (1 <= width <= MAX_SIDE and 1 <= height <= MAX_SIDE and width*height <= MAX_PIXELS
                    and depth == 8 and color in (2, 6) and compression == filtering == interlace == 0):
                raise ValueError('Unsupported PNG format or pixel budget exceeded')
            header = payload
        elif kind == b'IDAT':
            if idat_closed:
                raise ValueError('Nonconsecutive PNG image data')
            parts.append(payload)
        elif kind == b'IEND':
            if size or not parts or pos != len(data):
                raise ValueError('Invalid PNG end')
            ended = True
            break
        else:
            if not kind[0] & 32 or kind in (b'acTL', b'fcTL', b'fdAT', b'tRNS'):
                raise ValueError('Unsupported PNG chunk')
            if parts:
                idat_closed = True
    if not ended:
        raise ValueError('Incomplete PNG or chunk budget exceeded')
    compressed = b''.join(parts)
    stride = width * (3 if color == 2 else 4) + 1
    expected = stride * height
    decoder = zlib.decompressobj()
    try:
        pixels = decoder.decompress(compressed, expected + 1)
    except zlib.error as exc:
        raise ValueError('Invalid PNG image data') from exc
    if len(pixels) != expected or not decoder.eof or decoder.unconsumed_tail or decoder.unused_data:
        raise ValueError('Invalid PNG decompressed size')
    if any(pixels[i] > 4 for i in range(0, expected, stride)):
        raise ValueError('Invalid PNG row filter')
    clean = SIGNATURE + chunk(b'IHDR', header) + chunk(b'IDAT', compressed) + chunk(b'IEND', b'')
    return width, height, clean


def read_png(path):
    if not stat.S_ISREG(os.stat(path).st_mode):
        raise ValueError('Expected a regular PNG file')
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('Expected a regular PNG file')
        data = stream.read(MAX_BYTES + 1)
    return data


@dataclass(frozen=True)
class ScreenImage:
    observation_sha256: str
    capture_id: str
    instance_id: str
    image_sha256: str
    width: int
    height: int
    png: bytes
    evidence: str = LOCAL_IMAGE

    def metadata(self):
        return dict(schema_version=1, observation_sha256=self.observation_sha256, capture_id=self.capture_id,
                    instance_id=self.instance_id, image_sha256=self.image_sha256,
                    display_sha256=hashlib.sha256(self.png).hexdigest(), width=self.width, height=self.height,
                    evidence=self.evidence, verified=False)


def bind_image(raw, instance, path):
    """ID проверяется до чтения явно указанного файла. Хеш исходного файла сохраняется отдельно."""
    selected = query_snapshot(raw, root=instance, limit=1) if instance is not None else None
    if selected is None:
        raise ValueError('Select a runtime instance')
    return bind_image_bytes(selected, instance, read_png(path))


def bind_image_bytes(selected, instance, data, *, evidence=LOCAL_IMAGE):
    """Валидированный срез наблюдения + PNG; без вывода о фактической видимости."""
    if not selected['items'] or selected['items'][0]['id'] != instance:
        raise ValueError('Image instance does not match observation')
    if not valid_evidence(evidence, selected['items'][0]['kind']):
        raise ValueError('Invalid image evidence or instance kind')
    width, height, clean = validate_png(data)
    return ScreenImage(selected['observation_sha256'], selected['capture_id'], instance,
                       hashlib.sha256(data).hexdigest(), width, height, clean, evidence)


def valid_evidence(evidence, kind):
    return (evidence == LOCAL_IMAGE or (evidence == DISPLAY_IMAGE and kind == 'activity')
            or (evidence == SDK_IMAGE and kind == 'fragment'))


class ScreenImageSet:
    """Вложения RAM-сессии; замена атомарна относительно лимитов и не меняет наблюдение."""
    def __init__(self, raw):
        self.digest = query_snapshot(raw, limit=1)['observation_sha256']
        self.capture_id = raw['capture_id']
        rows = normalize_snapshot(raw)['instances']
        self.ids = frozenset(row['id'] for row in rows)
        self.activity_ids = frozenset(row['id'] for row in rows if row['kind'] == 'activity')
        self._items = {}

    def get(self, instance):
        return self._items.get(instance)

    def put(self, image):
        if image.observation_sha256 != self.digest or image.capture_id != self.capture_id or image.instance_id not in self.ids:
            raise ValueError('Image does not match the selected observation')
        kind = 'activity' if image.instance_id in self.activity_ids else 'fragment'
        if not valid_evidence(image.evidence, kind) or (image.evidence == SDK_IMAGE and image.width * image.height > 2_073_600):
            raise ValueError('Invalid image evidence or instance kind')
        old = self.get(image.instance_id)
        size = sum(len(item.png) for item in self._items.values()) - (len(old.png) if old else 0) + len(image.png)
        if len(self._items) + (old is None) > MAX_ATTACHMENTS or size > MAX_TOTAL:
            raise ValueError('Screen image session budget exceeded')
        self._items[image.instance_id] = image

    def remove(self, instance):
        self._items.pop(instance, None)

    def images(self):
        """Неизменяемый упорядоченный список вложений для явного экспорта."""
        return tuple(self._items[key] for key in sorted(self._items))
