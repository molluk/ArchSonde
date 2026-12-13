# SPDX-License-Identifier: GPL-3.0-only
import platform
from pathlib import Path
import shutil
import tempfile
import subprocess
import unittest
import zipfile
from unittest.mock import patch
from archsonde.bytecode.android_native import package_libraries, package_digest
from archsonde.bytecode.native import native_graph
from tests.bytecode.test_native import graph


def fixture(path, items):
    g = graph()
    g['analysis'] = 'android_binary'
    with zipfile.ZipFile(path, 'w') as archive:
        for name, data in items:
            archive.writestr(name, data)
            g['nodes'].append(dict(id='entry:'+name, kind='archive_entry', path=name, size=len(data)))
    return g


class AndroidNativeTests(unittest.TestCase):
    def test_abi_selection_and_aab_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'app.aab'
            g = fixture(p, [('base/lib/x86_64/liba.so',b'a'),('feature/lib/x86_64/libb.so',b'b'),('base/lib/arm64-v8a/liba.so',b'c')])
            self.assertEqual(list(package_libraries(p,'x86_64',g)), [('base/lib/x86_64/liba.so',b'a','entry:base/lib/x86_64/liba.so'),('feature/lib/x86_64/libb.so',b'b','entry:feature/lib/x86_64/libb.so')])
            with self.assertRaises(ValueError): list(package_libraries(p,'x86',g))
            self.assertEqual(len(package_digest(p)),64)

    def test_missing_entry_and_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'app.apk';g=fixture(p,[('lib/x86_64/liba.so',b'ab')])
            with patch('archsonde.bytecode.android_native.MAX_FILE',1),self.assertRaises(ValueError): list(package_libraries(p,'x86_64',g))
            g['nodes'].pop()
            with self.assertRaises(ValueError): list(package_libraries(p,'x86_64',g))

    def test_unsafe_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'app.apk';g=fixture(p,[('lib/x86_64/liba.so',b'a'),('../bad',b'x')])
            with self.assertRaises(ValueError): list(package_libraries(p,'x86_64',g))

    @unittest.skipUnless(shutil.which('cc') and platform.machine()=='x86_64','x86_64 C compiler required')
    def test_real_elf_inside_apk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);c=root/'fixture.c';so=root/'libfixture.so';p=root/'app.apk'
            c.write_text('void Java_demo_Player_play__I(void) {}')
            subprocess.run(['cc','-shared','-fPIC','-o',str(so),str(c)],check=True,timeout=30)
            name='lib/x86_64/libfixture.so';g=fixture(p,[(name,so.read_bytes()),('lib/arm64-v8a/libfixture.so',so.read_bytes())])
            result=native_graph(g,packaged=package_libraries(p,'x86_64',g),abi='x86_64')
            self.assertEqual(result['jni_candidate_count'],1)
            self.assertTrue(any(e['source']=='entry:'+name and e['kind']=='contains' for e in result['edges']))
            self.assertEqual(result['native_library_count'],1)
            with self.assertRaises(ValueError): native_graph(g,packaged=package_libraries(p,'arm64-v8a',g),abi='arm64-v8a')

    def test_reject_changed_package_graph_before_native_analysis(self):
        from archsonde.bytecode.android_native import android_jni_graph
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'app.apk'
            fixture(p, [('lib/x86_64/liba.so', b'a')])
            with patch('archsonde.bytecode.binary.binary_graph', return_value={'artifact_sha256':'0'*64}), \
                    patch('archsonde.bytecode.android_native.native_graph') as native:
                with self.assertRaisesRegex(ValueError, 'changed during analysis'):
                    android_jni_graph(p, 'x86_64')
                native.assert_not_called()
