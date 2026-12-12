# SPDX-License-Identifier: GPL-3.0-only
"""Ограниченный обход инструкций DEX по границам кодовых единиц (16 бит)."""
import struct

# Ширины стандартных инструкций Dalvik, не odex/quickened.
WIDTH = {}
for width, ranges in (
    (1, [(0x00,0x01),(0x04,0x04),(0x07,0x07),(0x0a,0x12),(0x1d,0x1e),(0x21,0x21),(0x27,0x28),(0x7b,0x8f),(0xb0,0xcf)]),
    (2, [(0x02,0x02),(0x05,0x05),(0x08,0x08),(0x13,0x13),(0x15,0x16),(0x19,0x1a),(0x1c,0x1c),(0x1f,0x20),(0x22,0x23),(0x29,0x29),(0x2d,0x3d),(0x44,0x6d),(0x90,0xaf),(0xd0,0xe2),(0xfe,0xff)]),
    (3, [(0x03,0x03),(0x06,0x06),(0x09,0x09),(0x14,0x14),(0x17,0x17),(0x1b,0x1b),(0x24,0x26),(0x2a,0x2c),(0x6e,0x72),(0x74,0x78),(0xfc,0xfd)]),
    (4, [(0xfa,0xfb)]), (5, [(0x18,0x18)]),
):
    for lo, hi in ranges:
        WIDTH.update(dict.fromkeys(range(lo, hi+1), width))

MAX_CODE_UNITS = 65536


def invocation_sites(data, version):
    """Возвращаем смещение, opcode, индекс метода/сайта; данные payload не являются кодом."""
    if len(data) % 2 or len(data)//2 > MAX_CODE_UNITS:
        raise ValueError('Invalid DEX code size')
    n = len(data)//2
    pos = 0
    def word(i):
        if not 0 <= i < n:
            raise ValueError('Truncated DEX instruction')
        return struct.unpack_from('<H', data, i*2)[0]
    while pos < n:
        unit = word(pos)
        op = unit & 255
        if op == 0 and unit != 0:
            if pos % 2:
                raise ValueError('Unaligned DEX payload')
            if unit == 0x0100:
                width = 4 + 2*word(pos+1)
            elif unit == 0x0200:
                width = 2 + 4*word(pos+1)
            elif unit == 0x0300:
                element = word(pos+1)
                if element not in (1,2,4,8):
                    raise ValueError('Invalid DEX array element width')
                count = word(pos+2) | (word(pos+3)<<16)
                width = 4 + (element*count+1)//2
            else:
                raise ValueError('Unknown DEX payload')
        else:
            width = WIDTH.get(op)
            if width is None or (op >= 0xfa and version < (39 if op >= 0xfe else 38)):
                raise ValueError('Unsupported DEX opcode')
        if pos+width > n:
            raise ValueError('Truncated DEX instruction')
        if 0x6e <= op <= 0x72 or 0x74 <= op <= 0x78 or 0xfa <= op <= 0xfd:
            # У polymorphic/custom индекс не означает точную реализацию метода.
            yield pos, op, word(pos+1)
        pos += width


def read_code(data, offset, remaining):
    """Читаем только массив insns из code_item; обработчики исключений не анализируем."""
    if offset < 112 or offset % 4 or offset+16 > len(data):
        raise ValueError('Invalid DEX code offset')
    units = struct.unpack_from('<I', data, offset+12)[0]
    if not 0 < units <= MAX_CODE_UNITS or units > remaining or offset+16+units*2 > len(data):
        raise ValueError('DEX code budget or bounds exceeded')
    return data[offset+16:offset+16+units*2], units
