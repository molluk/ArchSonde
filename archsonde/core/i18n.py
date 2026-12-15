# SPDX-License-Identifier: GPL-3.0-only
"""Загрузка словарей и независимый от интерфейса выбор резервного языка."""
import json
import os
from pathlib import Path
import re
import tempfile

MAX_BYTES = 512 * 1024
MAX_KEYS = 5000
CODE = re.compile(r'[a-z]{2,3}(?:-[a-z0-9]{2,8}){0,3}\Z')
# Studio also uses exact Android XML attribute names (pathPrefix, mimeType).
# Keep the initial lowercase letter, ASCII alphabet, and length restriction.
KEY = re.compile(r'[a-z][A-Za-z0-9_.]{0,127}\Z')


def unique(pairs):
    """Не допускаем неоднозначности при повторении ключей JSON."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def read_json(path):
    with path.open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('Locale file too large')
    return json.loads(data.decode('utf-8'), object_pairs_hook=unique)


def validate(data, code):
    """Формат общий для Android и desktop; пустая строка считается отсутствующей."""
    if not CODE.fullmatch(code) or not isinstance(data, dict) or set(data) != {'locale', 'name', 'strings'} or data['locale'] != code:
        raise ValueError('Invalid locale metadata')
    name, strings = data['name'], data['strings']
    if not isinstance(name, str) or not name.strip() or len(name) > 128 or not isinstance(strings, dict) or len(strings) > MAX_KEYS:
        raise ValueError('Invalid locale catalog')
    if any(not KEY.fullmatch(k) or not isinstance(v, str) or len(v) > 16384 for k, v in strings.items()):
        raise ValueError('Invalid locale entry')
    return data


class Catalog:
    """Перечитывает словари при создании; сторонние файлы не меняют встроенные EN/RU."""
    def __init__(self, builtin, external=None):
        self.catalogs, self.diagnostics = {}, []
        for folder, protected in ((Path(builtin), False), (Path(external) if external else None, True)):
            if folder is None or not folder.is_dir():
                continue
            for path in sorted(folder.glob('*.json')):
                code = path.stem
                if protected and code in {'en', 'ru'}:
                    self.diagnostics.append({'file': path.name, 'reason': 'reserved_locale'})
                    continue
                try:
                    if path.is_symlink():
                        raise ValueError('Symlink not allowed')
                    self.catalogs[code] = validate(read_json(path), code)
                except (OSError, ValueError, RecursionError):
                    self.diagnostics.append({'file': path.name, 'reason': 'invalid_locale'})
        missing = sorted({'en', 'ru'} - self.catalogs.keys())
        if missing:
            raise ValueError('Built-in locale missing or invalid: ' + ', '.join(code + '.json' for code in missing))

    def text(self, key, language='en', fallback='en'):
        """Выбранный язык -> резервный -> EN -> неизменяемый ключ."""
        for code in dict.fromkeys((language, fallback, 'en')):
            value = self.catalogs.get(code, {}).get('strings', {}).get(key)
            if value is not None and value.strip():
                return value
        return key

    def languages(self):
        return [{'locale': k, 'name': v['name']} for k, v in sorted(self.catalogs.items())]


def config_dir():
    return Path(os.environ.get('ARCHSONDE_CONFIG_DIR') or Path.home() / '.archsonde')


def read_preferences(path):
    """Повреждённые настройки не мешают старту приложения."""
    try:
        data = read_json(path)
        if not isinstance(data, dict):
            raise ValueError('Invalid preferences')
        return {k: v for k, v in data.items() if k in {'language', 'fallback'} and isinstance(v, str) and CODE.fullmatch(v)}
    except (OSError, ValueError, RecursionError):
        return {}


def save_preferences(path, language, fallback):
    """Атомарная запись только двух несекретных параметров."""
    if not CODE.fullmatch(language) or not CODE.fullmatch(fallback):
        raise ValueError('Invalid locale preference')
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.locale-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump({'language': language, 'fallback': fallback}, stream)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
