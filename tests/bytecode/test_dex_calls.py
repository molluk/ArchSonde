# SPDX-License-Identifier: GPL-3.0-only
"""Проверки границ Dalvik-инструкций и синтетических code_item."""
import struct
import unittest
from archsonde.bytecode.dex_calls import invocation_sites, read_code


def code(*units):
    return struct.pack('<'+'H'*len(units), *units)


class DexCallTests(unittest.TestCase):
    def test_operands_are_not_calls(self):
        # const/16 с операндом 0x71, затем настоящий invoke-static.
        self.assertEqual(list(invocation_sites(code(0x13,0x71,0x71,5,0,0x0e),35)),[(2,0x71,5)])

    def test_payloads(self):
        for payload in ((0x100,1,0,0,0x71,0), (0x200,1,0x71,0,0,0), (0x300,2,1,0,0x71)):
            data=code(*payload,0x77,3,0)
            self.assertEqual(list(invocation_sites(data,35)),[(len(payload),0x77,3)])

    def test_modern_calls_and_version(self):
        data=code(0xfa,1,0,2,0xfc,3,0)
        self.assertEqual(list(invocation_sites(data,38)),[(0,0xfa,1),(4,0xfc,3)])
        with self.assertRaises(ValueError): list(invocation_sites(data,35))
        with self.assertRaises(ValueError): list(invocation_sites(code(0xfe,1),38))

    def test_invalid(self):
        for data in (code(0x71,1),code(0x100,5),code(0,0x100,0,0,0),code(0xe3),code(0x300,3,1,0,0)):
            with self.subTest(data=data), self.assertRaises(ValueError): list(invocation_sites(data,40))

    def test_code_bounds(self):
        data=bytearray(134); struct.pack_into('<I',data,124,3); data[128:]=code(0x71,0,0)
        self.assertEqual(read_code(bytes(data),112,3),(code(0x71,0,0),3))
        for off,budget in ((113,3),(112,2),(116,3)):
            with self.assertRaises(ValueError): read_code(data,off,budget)
