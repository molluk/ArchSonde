# SPDX-License-Identifier: GPL-3.0-only
"""Проверка конкретного релиза K2 без запуска или установки компилятора."""
import os
from pathlib import Path
import re
import zipfile

VERSION = '2.2.20'
ADAPTER = 'kotlin_k2_2_2_20_preview'
JARS = ('kotlin-compiler.jar', 'kotlin-stdlib.jar', 'kotlin-reflect.jar',
        'kotlin-script-runtime.jar', 'kotlinx-coroutines-core-jvm.jar', 'annotations-13.0.jar')
OPTIONAL = ('trove4j.jar', 'kotlin-daemon.jar')
MARKER = 'META-INF/compiler.version'


def supported_version(version):
    """Только стабильный закреплённый релиз, не RC/Beta или соседний патч."""
    return isinstance(version, str) and bool(re.fullmatch(r'2\.2\.20(?:-release-[0-9]+)?', version))


def _jar_path(root, name):
    path = root / 'lib' / name
    if not path.is_file() or os.pathsep in str(path) or any(ord(c) < 32 for c in str(path)):
        return None
    return path


def inspect_k2(root):
    """Проверяем версию внутри compiler.jar, а не только внешний build.txt.

    Остальные библиотеки пока проверяются на наличие; это не подтверждение
    ABI или работоспособности адаптера. Плагины проекта не подключаются.
    """
    root = Path(root)
    missing = [name for name in JARS if _jar_path(root, name) is None]
    if missing:
        return dict(status='invalid_distribution', missing_jars=missing, experimental_adapters=[])
    try:
        with zipfile.ZipFile(root / 'lib' / JARS[0]) as jar:
            matches = [i for i in jar.infolist() if i.filename == MARKER]
            if len(matches) != 1 or matches[0].file_size > 256:
                raise ValueError('Invalid compiler version marker')
            with jar.open(matches[0]) as stream:
                raw = stream.read(257)
            if len(raw) > 256 or raw.decode('ascii').strip() != VERSION:
                raise ValueError('Compiler version differs from distribution marker')
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, NotImplementedError):
        return dict(status='invalid_distribution', missing_jars=[], experimental_adapters=[])
    return dict(status='preview_available', missing_jars=[], experimental_adapters=[ADAPTER])


def preview_jars(report):
    """Явный выбор: не используем K1 или произвольный K2 как запасной вариант."""
    if report.get('status') != 'preview_available' or report.get('experimental_adapters') != [ADAPTER]:
        raise ValueError(f"Kotlin {report.get('version')}: K2 preview requires a trusted Kotlin {VERSION} distribution")
    root = Path(report['home'])
    jars = [_jar_path(root, name) for name in JARS]
    if any(p is None for p in jars):
        raise ValueError('K2 distribution changed after preflight')
    return jars + [p for name in OPTIONAL if (p := _jar_path(root, name)) is not None]
