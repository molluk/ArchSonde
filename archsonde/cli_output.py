# SPDX-License-Identifier: GPL-3.0-only
"""Единая запись UTF-8 результатов независимо от кодировки оболочки."""
import json
import sys


def emit_result(value, path=None, *, html=False):
    """Без --output сохраняем прежний stdout; новый файл не затирает существующий."""
    if html:
        data = value.encode('utf-8')
    else:
        data = (json.dumps(value, ensure_ascii=True, indent=2) + '\n').encode('utf-8')
    if path is not None:
        # Не создаём скрыто каталоги и не перезаписываем пользовательские файлы.
        with path.open('xb') as stream:
            stream.write(data)
    elif html:
        sys.stdout.buffer.write(data)
    else:
        sys.stdout.write(data.decode('ascii'))
