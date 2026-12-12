# SPDX-License-Identifier: GPL-3.0-only
"""Отладочные позиции JVM и DEX, без предположений о соответствии исходников."""
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from archsonde.bytecode.binary import binary_graph
from archsonde.bytecode.jvm_binary import jvm_binary_graph
from archsonde.bytecode.source_positions import dex_rows, jvm_rows, position_lookup
from tests.bytecode.test_dex_graph import fixture


class SourcePositionTests(unittest.TestCase):
    def test_lookup_and_conflict(self):
        lookup = position_lookup([(8, 30, 'A.java'), (2, 10, 'A.java'), (2, 11, 'A.java'), (2, 10, 'A.java')])
        self.assertIsNone(lookup(1))
        self.assertIsNone(lookup(2))
        self.assertIsNone(lookup(7))
        self.assertEqual(lookup(8), (30, 'A.java'))

    def test_jvm_table_bounds(self):
        self.assertEqual(jvm_rows(struct.pack('>HHHHH', 2, 5, 20, 0, 10), 6), [(5, 20, None), (0, 10, None)])
        for raw in (b'', struct.pack('>HHH', 1, 6, 20), struct.pack('>H', 1)):
            with self.assertRaises(ValueError):
                jvm_rows(raw, 6)

    def test_dex_state_machine(self):
        # line_start=10, параметры=0; позиция 0:10, смена файла, PC+2,
        # line-1, специальный opcode публикует 2:9; локальная переменная пропускается.
        raw = bytes(112) + bytes([10, 0, 14, 9, 1, 1, 2, 2, 127, 3, 0, 0, 0, 14, 0])
        budget = [100]
        self.assertEqual(dex_rows(raw, 112, 5, 'A.java', lambda i: 'B.kt', budget), [(0, 10, 'A.java'), (2, 9, 'B.kt')])
        self.assertEqual(budget[0], 85)

    def test_invalid_dex_debug(self):
        for raw in (bytes([10, 0, 1, 100, 0]), bytes([10, 0, 14]), bytes([10, 0, 2, 0x80, 0x80, 0x80, 0x80, 0x80])):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                dex_rows(bytes(112) + raw, 112, 5, None, str, [100])
        with self.assertRaises(ValueError):
            dex_rows(bytes(112) + bytes([10, 0, 14, 0]), 112, 5, None, str, [2])

    def test_dex_graph_keeps_calls_on_bad_debug(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'app.dex'
            for debug in (bytes([40, 0, 14, 44, 0]), bytes([40, 0, 1, 100, 0])):
                raw = bytearray(fixture())
                # Синтетический DEX: code_item начинается по смещению 224.
                struct.pack_into('<I', raw, 232, len(raw))
                struct.pack_into('<I', raw, 208, 0)
                raw.extend(debug)
                struct.pack_into('<I', raw, 32, len(raw))
                path.write_bytes(raw)
                graph = binary_graph(path, True)
                calls = [e for e in graph['edges'] if e['kind'] == 'candidate_call']
                self.assertEqual(len(calls), 2)
                if debug[2] == 14:
                    self.assertEqual(calls[0]['source_line'], 40)
                    self.assertEqual(calls[0]['line_evidence'], 'dex_debug_info')
                    self.assertEqual(calls[0]['source_file'], 'Ldemo/App;')
                else:
                    self.assertNotIn('source_line', calls[0])
                    self.assertEqual(graph['call_analysis']['debug_skipped'], 1)

    @unittest.skipUnless(shutil.which('javac'), 'JDK required')
    def test_real_javac_with_and_without_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'Demo.java'
            src.write_text('class Demo {\n void target() {}\n void run() {\n  target();\n  target();\n }\n}\n', encoding='utf-8')
            for flag in ('-g', '-g:none'):
                subprocess.run(['javac', flag, '-proc:none', '-d', str(root), str(src)], check=True, timeout=30)
                graph = jvm_binary_graph(root / 'Demo.class')
                nodes = {n['id']: n for n in graph['nodes']}
                calls = [e for e in graph['edges'] if nodes[e['source']]['name'] == 'run' and nodes[e['target']]['name'] == 'target']
                self.assertEqual(len(calls), 2)
                if flag == '-g':
                    self.assertEqual([e['source_line'] for e in calls], [4, 5])
                    self.assertTrue(all(e['source_file'] == 'Demo.java' and e['line_evidence'] == 'jvm_line_table' for e in calls))
                else:
                    self.assertTrue(all('source_line' not in e for e in calls))
