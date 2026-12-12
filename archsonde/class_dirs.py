# SPDX-License-Identifier: GPL-3.0-only
"""Явно выбранные каталоги скомпилированных JVM-классов для анализа Java."""
from pathlib import Path


def validate_class_dirs(paths):
    """Не ищем зависимости автоматически и не добавляем JAR с manifest Class-Path."""
    paths = list(paths or ())
    if len(paths) > 32:
        raise ValueError('At most 32 class directories are allowed')
    result = []
    for path in paths:
        p = Path(path).resolve(strict=True)
        if not p.is_dir() or any(ord(c) < 32 for c in str(p)):
            raise ValueError('Expected a compiled class directory')
        if p not in result:
            result.append(p)
    return result
