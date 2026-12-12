# SPDX-License-Identifier: GPL-3.0-only
import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from archsonde.bytecode.native import elf_exports, jni_names, native_graph


def graph():
    nodes = [dict(id='project', kind='binary_artifact'), dict(id='class', kind='class', jvm_descriptor='Ldemo/Player;')]
    edges = []
    for key, name, sig, access in [('a','play','(I)V',256), ('b','play','(J)V',256), ('c','stop','()V',256), ('d','missing','()V',256), ('e','ordinary','()V',0)]:
        nodes.append(dict(id=key,kind='method',name=name,signature=sig,access=access))
        edges.append(dict(source='class',target=key,kind='contains'))
    return dict(schema_version=1,analysis='jvm_binary',nodes=nodes,edges=edges)


class NativeTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(jni_names('Lp/A_B$C;','f_é','([Ljava/lang/String;I)V'), ('Java_p_A_1B_00024C_f_1_000e9','Java_p_A_1B_00024C_f_1_000e9___3Ljava_lang_String_2I'))
        self.assertEqual(jni_names('Lx/A;','😀','()V')[0], 'Java_x_A__0d83d_0de00')
        for owner, name, sig in [('Lp/1A;','f','()V'),('Lp/A;','f','(V)V'),('Lp/A;','f','([)V')]:
            with self.assertRaises(ValueError): jni_names(owner,name,sig)

    def test_invalid_elf(self):
        for data in (b'',b'\x7fELF'+b'\0'*100,b'\x7fELF\x02\x01\x01'+b'\0'*100):
            with self.assertRaises(ValueError): elf_exports(data)

    @unittest.skipUnless(shutil.which('cc'), 'Local C compiler required')
    def test_real_elf_and_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); src=root/'fixture.c'; lib=root/'libfixture.so'
            src.write_text('void Java_demo_Player_play__I(void) {}\nvoid Java_demo_Player_play__J(void) {}\nvoid Java_demo_Player_stop(void) {}\nvoid JNI_OnLoad(void) {}\n__attribute__((visibility("hidden"))) void Java_demo_Player_missing(void) {}\nint Java_demo_Player_ordinary;\n')
            subprocess.run(['cc','-shared','-fPIC','-o',str(lib),str(src)],check=True,timeout=30)
            machine,bits,names=elf_exports(lib.read_bytes())
            self.assertIn(bits,(32,64)); self.assertGreater(machine,0)
            self.assertEqual(names,['JNI_OnLoad','Java_demo_Player_play__I','Java_demo_Player_play__J','Java_demo_Player_stop'])
            result=native_graph(graph(),[lib]); links=[e for e in result['edges'] if e['kind']=='candidate_jni_binding']
            self.assertEqual({(e['source'],e['resolution']) for e in links},{('a','jni_long_name'),('b','jni_long_name'),('c','jni_short_name')})
            self.assertEqual((result['native_method_count'],result['jni_candidate_count'],result['jni_unmatched_count']),(4,3,1))
            self.assertNotIn(tmp,str(result)); self.assertEqual(result,native_graph(graph(),[lib]))
            copy=root/'libcopy.so';copy.write_bytes(lib.read_bytes())
            self.assertEqual(native_graph(graph(),[lib,copy])['jni_ambiguous_count'],3)
            with self.assertRaises(ValueError): native_graph(graph(),[lib,lib])
            with patch('archsonde.bytecode.native.MAX_TOTAL',1),self.assertRaises(ValueError): native_graph(graph(),[lib])

    def test_overloaded_short_and_non_native(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib=Path(tmp)/'fixture.so';lib.touch()
            with patch('archsonde.bytecode.native.elf_exports',return_value=(62,64,['Java_demo_Player_play','Java_demo_Player_ordinary'])):
                g=native_graph(graph(),[lib])
                self.assertEqual((g['jni_candidate_count'],g['jni_ambiguous_count'],g['jni_unmatched_count']),(0,2,2))

    def test_graph_validation(self):
        g=graph();g['edges'].append(dict(source='absent',target='a',kind='contains'))
        with self.assertRaises(ValueError): native_graph(g,[])
