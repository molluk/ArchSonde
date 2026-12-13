# SPDX-License-Identifier: GPL-3.0-only
import hashlib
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

    def test_full_artifact_hash_all_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = fixture()
            for suffix, entry in (('dex', None), ('apk', 'classes.dex'), ('aab', 'base/dex/classes.dex')):
                with self.subTest(suffix=suffix):
                    p = root / ('app.' + suffix)
                    if entry is None:
                        p.write_bytes(data)
                    else:
                        with zipfile.ZipFile(p, 'w') as archive:
                            archive.writestr(entry, data)
                    graph = binary_graph(p)
                    self.assertEqual(graph['artifact_sha256'], hashlib.sha256(p.read_bytes()).hexdigest())
                    self.assertEqual([n['sha256'] for n in graph['nodes'] if n['kind'] == 'dex'],
                                     [hashlib.sha256(data).hexdigest()])
                    self.assertFalse(graph['diagnostics'])

    def test_asset_change_preserves_dex_hash_but_changes_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'app.apk'
            def write(asset):
                with zipfile.ZipFile(p, 'w') as archive:
                    archive.writestr('classes.dex', fixture())
                    archive.writestr('assets/example.txt', asset)
                return binary_graph(p)
            before, after = write(b'one'), write(b'two')
            self.assertEqual(before['nodes'], after['nodes'])
            self.assertNotEqual(before['artifact_sha256'], after['artifact_sha256'])
            from archsonde.core.compare import compare
            source = dict(schema_version=1, analysis='kotlin_source', compiler_clean=True,
                          compiler_version='2.2.20', compiler_frontend='k2_2_2_20_preview',
                          diagnostics=[], edges=[], nodes=[dict(id='method', kind='method', name='play',
                          kotlin_type_evidence='fir_debug_rendering', jvm_owner_candidate='Lexample/Player;',
                          jvm_owner_candidate_evidence='fir_declared_owner_projection', jvm_name_candidate='play',
                          jvm_name_candidate_evidence='fir_ordinary_public_name', jvm_signature_candidate='()V',
                          jvm_signature_candidate_evidence='fir_builtin_projection')])
            reports = [compare(source, graph)['kotlin_binary_candidates'] for graph in (before, after)]
            for report, graph in zip(reports, (before, after)):
                self.assertEqual(report['counts']['candidate_match'], 1)
                self.assertEqual(report['provenance']['binary_artifact_sha256'], graph['artifact_sha256'])
                self.assertFalse(report['build_verified'])
            self.assertEqual(reports[0]['provenance']['dex_entries'], reports[1]['provenance']['dex_entries'])
            self.assertNotEqual(reports[0]['provenance']['binary_graph_sha256'], reports[1]['provenance']['binary_graph_sha256'])
