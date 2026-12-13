# SPDX-License-Identifier: GPL-3.0-only
"""Ограниченный снимок архива для хеширования и разбора одних и тех же байтов."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import stat
import tempfile

MAX_PACKAGE = 512 * 1024 * 1024
CHUNK = 1024 * 1024


def _state(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@contextmanager
def archive_snapshot(path):
    """Копируем исходный архив без распаковки; ZIP читает только копию.

    Проверка метаданных обнаруживает обычные параллельные изменения файла.
    Хеш удостоверяет байты снимка, но не происхождение сборки или подпись APK.
    """
    path = Path(path)
    digest = hashlib.sha256()
    total = 0
    with path.open('rb') as source, tempfile.TemporaryFile(mode='w+b') as snapshot:
        before = os.fstat(source.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_PACKAGE:
            raise ValueError('Archive size or file type not supported')
        while block := source.read(min(CHUNK, MAX_PACKAGE - total + 1)):
            total += len(block)
            if total > MAX_PACKAGE:
                raise ValueError('Archive size budget exceeded')
            snapshot.write(block)
            digest.update(block)
        if total != before.st_size or _state(before) != _state(os.fstat(source.fileno())):
            raise ValueError('Android archive changed while copying')
        snapshot.seek(0)
        yield snapshot, digest.hexdigest()
