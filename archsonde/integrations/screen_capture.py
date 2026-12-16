# SPDX-License-Identifier: GPL-3.0-only
"""Один штатный снимок дисплея ADB по явному запросу оператора."""
from pathlib import Path

from archsonde.integrations.adapters import tool
from archsonde.integrations.screen_transfer import SERIAL, TIMEOUT, _read_bounded
from archsonde.runtime.screen_image import DISPLAY_IMAGE, MAX_BYTES, ScreenImageSet, bind_image_bytes
from archsonde.runtime.screen_image_bundle import save_bundle
from archsonde.runtime.screen_snapshot import query_snapshot


def capture_display(raw, instance, serial):
    """Привязка оператором к Activity, не подтверждение пакета, окна или времени наблюдения."""
    if not isinstance(serial, str) or not SERIAL.fullmatch(serial):
        raise ValueError('Select a valid explicit device serial')
    if not isinstance(instance, str):
        raise ValueError('Select a runtime Activity instance')
    selected = query_snapshot(raw, root=instance, limit=1)
    if selected['items'][0]['kind'] != 'activity':
        raise ValueError('Display capture requires an Activity instance, not a Fragment')
    try:
        data = _read_bounded([tool('adb'), '-s', serial, 'exec-out', 'screencap', '-p'],
                             limit=MAX_BYTES, timeout=TIMEOUT)
    except ValueError as exc:
        raise ValueError('ADB display capture failed or exceeded byte/time budget') from exc
    return bind_image_bytes(selected, instance, data, evidence=DISPLAY_IMAGE)


def capture_bundle(raw, instance, serial, output):
    """CLI: новый локальный набор, без перезаписи и временных файлов устройства."""
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise FileExistsError('Screenshot bundle destination already exists')
    store = ScreenImageSet(raw)
    store.put(capture_display(raw, instance, serial))
    return save_bundle(store, output)
