# SPDX-License-Identifier: GPL-3.0-only
"""Явное чтение одного debug-наблюдения через ADB, без сбора и управления устройством."""
import re
import subprocess
from threading import Thread
from time import monotonic

from archsonde.integrations.adapters import tool
from archsonde.runtime.screen_import import MAX_BYTES, decode_observation

SERIAL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:\[\]-]{0,254}\Z')
PACKAGE = re.compile(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+\Z')
FILENAME = re.compile(r'archsonde-screen-[A-Za-z0-9_-]{1,64}\.json\Z')
FRAGMENT_FILENAME = re.compile(r'archsonde-fragment-[A-Za-z0-9_-]{1,64}\.asf\Z')
TIMEOUT = 20


def _read_bounded(argv, *, limit=MAX_BYTES, timeout=TIMEOUT):
    """Читаем не более limit+1 байт; один deadline на чтение и завершение процесса."""
    deadline = monotonic() + timeout
    process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, shell=False)
    result = []

    def read():
        try:
            result.append(process.stdout.read(limit + 1))
        except OSError as exc:
            result.append(exc)

    reader = Thread(target=read, daemon=True)
    reader.start()
    try:
        reader.join(max(0, deadline - monotonic()))
        if reader.is_alive():
            raise ValueError('ADB observation transfer timed out')
        if not result or isinstance(result[0], Exception):
            raise ValueError('ADB observation read failed')
        data = result[0]
        if len(data) > limit:
            raise ValueError('Observation file exceeds byte budget')
        try:
            status = process.wait(timeout=max(0, deadline - monotonic()))
        except subprocess.TimeoutExpired:
            raise ValueError('ADB observation transfer timed out') from None
        if status != 0:
            raise ValueError('ADB observation transfer failed (check device authorization, debug app and file)')
        return data
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        reader.join(1)
        # Не закрываем buffered pipe из другого потока, пока read удерживает его lock.
        if not reader.is_alive():
            process.stdout.close()


def pull_observation(serial, package, filename):
    """Разрешены только точное устройство, пакет и имя debug-файла в files/."""
    if not isinstance(serial, str) or not SERIAL.fullmatch(serial):
        raise ValueError('Select a valid explicit device serial')
    if not isinstance(package, str) or len(package) > 255 or not PACKAGE.fullmatch(package):
        raise ValueError('Invalid Android application package')
    if not isinstance(filename, str) or not FILENAME.fullmatch(filename):
        raise ValueError('Expected archsonde-screen-NAME.json in app private files')
    # ADB формирует удалённую команду: все переменные ограничены безопасным алфавитом.
    # run-as сам проверяет доступ к debuggable пакету; никаких su или fallback.
    data = _read_bounded([tool('adb'), '-s', serial, 'exec-out', 'run-as', package,
                          'cat', 'files/' + filename])
    raw = decode_observation(data)
    if raw['package'] != package:
        raise ValueError('Observation package does not match selected application')
    return raw


def pull_fragment(serial, package, filename):
    """Читаем один явно выбранный приватный пакет SDK, не запускаем сборщик."""
    from archsonde.runtime.fragment_transfer import MAX_TRANSFER, decode_transfer
    if not isinstance(serial, str) or not SERIAL.fullmatch(serial):
        raise ValueError('Select a valid explicit device serial')
    if not isinstance(package, str) or len(package) > 255 or not PACKAGE.fullmatch(package):
        raise ValueError('Invalid Android application package')
    if not isinstance(filename, str) or not FRAGMENT_FILENAME.fullmatch(filename):
        raise ValueError('Expected archsonde-fragment-NAME.asf in app private files')
    data = _read_bounded([tool('adb'), '-s', serial, 'exec-out', 'run-as', package,
                          'cat', 'files/' + filename], limit=MAX_TRANSFER, timeout=TIMEOUT)
    raw, store = decode_transfer(data)
    if raw['package'] != package:
        raise ValueError('Observation package does not match selected application')
    return raw, store, data


def export_fragment(serial, package, filename, output):
    from pathlib import Path
    from archsonde.runtime.fragment_transfer import write_transfer
    from archsonde.runtime.screen_image_bundle import metadata
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise FileExistsError('Fragment transfer destination already exists')
    _, store, data = pull_fragment(serial, package, filename)
    write_transfer(data, output)
    return metadata(store)
