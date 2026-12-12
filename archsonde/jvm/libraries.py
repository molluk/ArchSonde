# SPDX-License-Identifier: GPL-3.0-only
"""Подготовка доверенных JAR/AAR для javac без загрузки кода библиотек."""
import hashlib
import io
from pathlib import Path
import re
import zipfile

MAX_ARCHIVE = 64 * 1024 * 1024
MAX_INPUT = 128 * 1024 * 1024
MAX_CLASSES = 50000
MAX_BYTES = 128 * 1024 * 1024
MAX_CLASS = 8 * 1024 * 1024
MAX_ENTRIES = 60000
MAX_JARS = 32
PART = re.compile(r'[A-Za-z0-9_$-]+\Z')
RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'{p}{i}' for p in ('COM', 'LPT') for i in range(1, 10))}


def read_entry(z, info, limit):
    """Ограничиваем заявленный и фактический объём распакованных данных."""
    if info.file_size > limit:
        raise ValueError('Library entry budget exceeded')
    with z.open(info) as stream:
        data = stream.read(limit + 1)
    if len(data) > limit or len(data) != info.file_size:
        raise ValueError('Invalid library entry size')
    return data


def entries(z):
    items = z.infolist()
    if len(items) > MAX_ENTRIES or len({i.filename for i in items}) != len(items):
        raise ValueError('Too many or duplicate library entries')
    return items


def class_path(name):
    """Разрешаем консервативное подмножество переносимых JVM-путей."""
    parts = name[:-6].split('/')
    if not parts or len(name) > 240 or any(not PART.fullmatch(p) or p.upper() in RESERVED for p in parts):
        raise ValueError('Unsupported or unsafe class path')
    return Path(*parts[:-1], parts[-1] + '.class')


def stage_libraries(paths, root, *, grouped=False):
    """Извлекаем только .class в собственные каталоги; manifest Class-Path игнорируется.

    Порядок каталогов соответствует аргументам. Не допускаем конфликтов между
    архивами. Внешние каталоги --class-dir не входят в эту проверку.
    """
    paths = list(paths or ())
    if len(paths) > MAX_JARS:
        raise ValueError('Too many library archives')
    dirs, records, seen, groups = [], [], set(), []
    compressed = expanded = jar_count = nested_bytes = 0

    def stage_jar(raw):
        nonlocal expanded, jar_count
        jar_count += 1
        if jar_count > MAX_JARS:
            raise ValueError('Too many nested libraries')
        dest = root / str(jar_count)
        dest.mkdir(parents=True)
        count = 0
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for info in entries(z):
                name = info.filename
                if not name.endswith('.class') or info.is_dir():
                    continue
                if name.startswith('META-INF/versions/'):
                    raise ValueError('Multi-release JAR classes are not supported')
                if name == 'module-info.class':
                    continue
                rel = class_path(name)
                key = rel.as_posix().casefold()
                if key in seen or len(seen) >= MAX_CLASSES:
                    raise ValueError('Duplicate class path or class count budget exceeded')
                data = read_entry(z, info, min(MAX_CLASS, MAX_BYTES - expanded))
                if not data.startswith(b'\xca\xfe\xba\xbe'):
                    raise ValueError('Invalid JVM class header')
                expanded += len(data)
                seen.add(key)
                target = dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                count += 1
        if count:
            dirs.append(dest)
        return count

    for path in paths:
        start = len(dirs)
        path = Path(path)
        kind = path.suffix.lower()
        if kind not in {'.jar', '.aar'} or not path.is_file():
            raise ValueError('Expected a local JAR or AAR file')
        with path.open('rb') as stream:
            raw = stream.read(min(MAX_ARCHIVE, MAX_INPUT - compressed) + 1)
        compressed += len(raw)
        if len(raw) > MAX_ARCHIVE or compressed > MAX_INPUT:
            raise ValueError('Library archive input budget exceeded')
        digest = hashlib.sha256(raw).hexdigest()
        if kind == '.jar':
            count = stage_jar(raw)
        else:
            count = 0
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                items = entries(z)
                jars = [i for i in items if i.filename == 'classes.jar' or re.fullmatch(r'libs/[^/\\]+\.jar', i.filename)]
                for info in sorted(jars, key=lambda i: (i.filename != 'classes.jar', i.filename)):
                    nested = read_entry(z, info, min(MAX_ARCHIVE, MAX_INPUT - nested_bytes))
                    nested_bytes += len(nested)
                    count += stage_jar(nested)
        if not count:
            raise ValueError('Library contains no supported JVM classes')
        records.append(dict(kind=kind[1:], sha256=digest, class_count=count))
        groups.append(dirs[start:])
    return (dirs, records, groups) if grouped else (dirs, records)
