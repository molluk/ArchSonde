# SPDX-License-Identifier: GPL-3.0-only
"""JNI-анализ выбранного ABI внутри APK/AAB без извлечения файлов."""
import hashlib
from pathlib import Path
import re
import zipfile
from .native import ABI, MAX_FILE, MAX_TOTAL, MAX_LIBS, native_graph
from .artifact_snapshot import MAX_PACKAGE

MAX_ENTRIES = 20000
PART = re.compile(r'[A-Za-z0-9_.+-]{1,255}\Z')


def package_digest(path):
    digest = hashlib.sha256()
    total = 0
    with path.open('rb') as stream:
        while block := stream.read(1024 * 1024):
            total += len(block)
            if total > MAX_PACKAGE:
                raise ValueError('Android package budget exceeded')
            digest.update(block)
    return digest.hexdigest()


def package_libraries(path, abi, graph):
    """Сохраняем точное имя ZIP-элемента; не извлекаем и не загружаем ELF."""
    if abi not in ABI or path.suffix.lower() not in {'.apk', '.aab'}:
        raise ValueError('Expected APK/AAB and supported ABI')
    nodes = {n['id']: n for n in graph['nodes']}
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) > MAX_ENTRIES:
            raise ValueError('Package entry budget exceeded')
        selected, seen = [], set()
        for info in entries:
            if info.is_dir():
                continue
            name = info.filename
            parts = name.split('/')
            if name in seen or any(p in {'', '.', '..'} for p in parts) or '\\' in name or ':' in name or any(ord(c) < 32 for c in name):
                raise ValueError('Unsafe or duplicate package entry')
            seen.add(name)
            tail = parts if path.suffix.lower() == '.apk' else parts[1:] if len(parts) == 4 and PART.fullmatch(parts[0]) else []
            if len(tail) == 3 and tail[:2] == ['lib', abi] and tail[2].endswith('.so'):
                if not PART.fullmatch(tail[2]):
                    raise ValueError('Unsupported native library filename')
                entry = nodes.get('entry:' + name, {})
                if entry.get('kind') != 'archive_entry' or entry.get('path') != name or entry.get('size') != info.file_size:
                    raise ValueError('Native entry differs from package graph')
                selected.append(info)
        if not 1 <= len(selected) <= MAX_LIBS or sum(i.file_size for i in selected) > MAX_TOTAL or any(i.file_size > MAX_FILE for i in selected):
            raise ValueError('No selected ABI libraries or native package budget exceeded')
        for info in sorted(selected, key=lambda i: i.filename):
            with archive.open(info) as stream:
                data = stream.read(MAX_FILE + 1)
            if len(data) != info.file_size:
                raise ValueError('Native entry size mismatch')
            yield info.filename, data, 'entry:' + info.filename


def android_jni_graph(path, abi, include_calls=False):
    """Граф DEX и ELF строится из одного явно выбранного пакета."""
    from .binary import binary_graph
    path = Path(path).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in {'.apk', '.aab'} or abi not in ABI:
        raise ValueError('Expected APK/AAB and supported ABI')
    before = package_digest(path)
    graph = binary_graph(path, include_calls)
    if graph['artifact_sha256'] != before:
        raise ValueError('Android package changed during analysis')
    result = native_graph(graph, packaged=package_libraries(path, abi, graph), abi=abi)
    if package_digest(path) != before:
        raise ValueError('Android package changed during analysis')
    result.update(analysis='android_jni', artifact_sha256=before, native_abi=abi)
    return result
