# SPDX-License-Identifier: GPL-3.0-only
"""Границы инструкций, повреждённые данные и реальные классы javac."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from archsonde.bytecode.jvm_binary import invocation_sites, parse_class, jvm_binary_graph


class JvmTests(unittest.TestCase):
    def test_operand_not_opcode(self):
        self.assertEqual(list(invocation_sites(bytes([0x11,0xb8,0,0xb8,0,1,0xb1]))),[(3,0xb8,1)])

    def test_wide_and_switch(self):
        import struct
        code=bytes([0xc4,0x84,0,1,0xb8,0,0xaa,0])+struct.pack('>iiii',0,0,0,0)+bytes([0xb8,0,1])
        self.assertEqual(list(invocation_sites(code)),[(24,0xb8,1)])

    def test_invalid_code(self):
        for data in (b'\xb8\x00',b'\xc4\xff',b'\xaa',b'\xcb',b'\xba\x00\x01\x01\x00'):
            with self.subTest(data=data), self.assertRaises(ValueError): list(invocation_sites(data))

    def test_bad_class(self):
        for data in (b'\xca\xfe\xba\xbe',b'\xca\xfe\xba\xbe\x00\x00\x00\x41\x00\x02\xff'):
            with self.assertRaises(ValueError): parse_class(data)

    @unittest.skipUnless(shutil.which('javac'),'JDK required')
    def test_real_class_jar_aar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); src=root/'Demo.java'; out=root/'classes'; out.mkdir()
            src.write_text('package demo; public class Demo { int field; void play(int x) {} void play(long x) {} void run(){play(1); System.out.println("hello"); Runnable r=()->play(2);} }',encoding='utf-8')
            subprocess.run(['javac','-proc:none','-d',str(out),str(src)],check=True,timeout=30)
            cls=out/'demo/Demo.class'; jar=root/'demo.jar'; aar=root/'demo.aar'
            with zipfile.ZipFile(jar,'w') as z: z.write(cls,'demo/Demo.class')
            with zipfile.ZipFile(aar,'w') as z: z.write(jar,'classes.jar')
            for artifact in (cls,jar,aar):
                with self.subTest(artifact=artifact.suffix):
                    g=jvm_binary_graph(artifact); nodes={n['id']:n for n in g['nodes']}
                    self.assertEqual(g['artifact_sha256'],hashlib.sha256(artifact.read_bytes()).hexdigest())
                    self.assertFalse(g['diagnostics'])
                    self.assertTrue(any(n['kind']=='field' and n['name']=='field' for n in nodes.values()))
                    internal=[e for e in g['edges'] if e.get('resolution')=='bytecode_symbolic' and nodes[e['source']]['name']=='run']
                    self.assertEqual([nodes[e['target']]['signature'] for e in internal],['(I)V'])
                    self.assertTrue(any(e.get('resolution')=='invokedynamic' for e in g['edges']))
                    self.assertTrue(any(n['id']=='external:Ljava/io/PrintStream;->println(Ljava/lang/String;)V' for n in nodes.values()))
                    self.assertFalse(g['complete'])
            with self.assertRaises(ValueError): parse_class(cls.read_bytes()+b'junk')
