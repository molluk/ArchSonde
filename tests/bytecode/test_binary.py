# SPDX-License-Identifier: GPL-3.0-only
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from archsonde.bytecode.binary import binary_graph


def fixture():
    # Minimal synthetic DEX table fixture; not an installable/verifiable DEX.
    b = bytearray(220)
    b[:8] = b'dex\n035\0'
    def put(off, *values):
        struct.pack_into('<' + 'I' * len(values), b, off, *values)
    put(36, 112, 0x12345678)
    put(56, 4, 112, 3, 128, 1, 140, 0, 0, 1, 152, 1, 160)
    put(128, 0, 1, 2)
    put(140, 2, 2, 0)
    struct.pack_into('<HHI', b, 152, 0, 0, 3)
    put(160, 0, 1, 1, 0, 0xffffffff, 0, 192, 0)
    b[192:199] = bytes([0, 0, 1, 0, 0, 1, 0])
    del b[199:]
    for i, s in enumerate((b'Lexample/Player;', b'Ljava/lang/Object;', b'V', b'play')):
        put(112 + i * 4, len(b))
        b.extend(bytes([len(s)]) + s + b'\0')
    put(32, len(b))
    return bytes(b)


class BinaryTests(unittest.TestCase):
    def test_dex(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'classes.dex'
            p.write_bytes(fixture())
            g = binary_graph(p)
            self.assertTrue(any(n['kind'] == 'method' and n['name'] == 'play' and n['signature'] == '()V' for n in g['nodes']))
            self.assertTrue(any(e['kind'] == 'inherits' for e in g['edges']))
            self.assertFalse(g['diagnostics'])

    def test_aab(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'app.aab'
            with zipfile.ZipFile(p, 'w') as z:
                z.writestr('base/dex/classes.dex', fixture())
                z.writestr('feature/manifest/AndroidManifest.xml', b'opaque')
            g = binary_graph(p)
            self.assertIn('bundle:feature', {n['id'] for n in g['nodes']})
            self.assertTrue(any(n['kind'] == 'method' for n in g['nodes']))

    def test_invalid_dex(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'app.apk'
            with zipfile.ZipFile(p, 'w') as z:
                z.writestr('classes.dex', b'bad')
            self.assertEqual(binary_graph(p)['diagnostics'][0]['kind'], 'dex_skipped')

    def test_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'app.apk'
            with zipfile.ZipFile(p, 'w') as z:
                z.writestr('../evil.dex', b'bad')
            with self.assertRaises(ValueError):
                binary_graph(p)
