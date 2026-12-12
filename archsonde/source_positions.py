# SPDX-License-Identifier: GPL-3.0-only
"""Отладочные позиции байткода: метаданные, не путь к локальному исходнику."""
from bisect import bisect_right
import struct


def position_lookup(rows):
    """Привязка к последней опубликованной позиции; конфликт не угадываем."""
    by_offset = {}
    for offset, line, file in rows:
        value = (line, file)
        if offset in by_offset and by_offset[offset] != value:
            by_offset[offset] = None
        else:
            by_offset[offset] = value
    offsets = sorted(by_offset)

    def lookup(offset):
        index = bisect_right(offsets, offset) - 1
        return by_offset[offsets[index]] if index >= 0 else None
    return lookup


def jvm_rows(raw, code_size):
    """Читаем LineNumberTable, не предполагая сортировку записей."""
    if len(raw) < 2 or len(raw) != 2 + 4 * int.from_bytes(raw[:2], 'big'):
        raise ValueError('Invalid line table size')
    rows = [(pc, line, None) for pc, line in struct.iter_unpack('>HH', raw[2:])]
    if any(pc >= code_size for pc, _, _ in rows):
        raise ValueError('Invalid line table offset')
    return rows


def dex_rows(data, offset, units, default_file, read_string, budget):
    """Читаем позиции debug_info_item, пропуская локальные переменные и параметры.

    Общий счётчик байтов уменьшается даже при ошибке, чтобы не повторять
    неограниченно разбор повреждённых данных.
    """
    if offset < 112 or offset >= len(data):
        raise ValueError('Invalid DEX debug offset')
    end = min(len(data), offset + 65536)

    def byte():
        nonlocal offset
        if offset >= end or budget[0] <= 0:
            raise ValueError('DEX debug budget or bounds exceeded')
        budget[0] -= 1
        value = data[offset]
        offset += 1
        return value

    def leb(signed=False):
        value = 0
        for shift in range(0, 35, 7):
            b = byte()
            value |= (b & 127) << shift
            if b < 128:
                if signed and b & 64:
                    value -= 1 << (shift + 7)
                if (-2**31 <= value < 2**31) if signed else (0 <= value < 2**32):
                    return value
                break
        raise ValueError('Invalid debug LEB128')

    line, count = leb(), leb()
    if count > 1024 or line > 0x7fffffff:
        raise ValueError('Invalid DEX debug header')
    for _ in range(count):
        leb()
    address, file = 0, default_file
    rows = []
    while True:
        op = byte()
        if op == 0:
            return rows
        if op == 1:
            address += leb()
        elif op == 2:
            line += leb(True)
        elif op in (3, 4, 5, 6):
            for _ in range({3:3, 4:4, 5:1, 6:1}[op]):
                leb()
        elif op == 9:
            index = leb()
            file = read_string(index - 1) if index else None
        elif op >= 10:
            address += (op - 10) // 15
            line += (op - 10) % 15 - 4
            if address < units:
                rows.append((address, line, file))
        if not 0 <= address <= units or not 0 <= line <= 0x7fffffff or len(rows) > 8192:
            raise ValueError('Invalid or oversized DEX debug positions')


def position_fields(position, evidence, fallback_file=None):
    """Не выдаём отсутствующую или неоднозначную позицию за известную строку."""
    if position is None or position[0] <= 0:
        return {}
    line, file = position
    result = dict(source_line=line, line_evidence=evidence)
    name = file if file is not None else fallback_file
    if name:
        result['source_file'] = name
    return result
