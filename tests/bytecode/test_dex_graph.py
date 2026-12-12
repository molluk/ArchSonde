# SPDX-License-Identifier: GPL-3.0-only
"""Синтетические DEX-таблицы и code_item; не устанавливаемые APK."""
import hashlib
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from archsonde.bytecode.binary import binary_graph
from tests.bytecode.test_dex_calls import code


def uleb(n):
    data = bytearray()
    while n >= 128:
        data.append((n & 127)|128); n >>= 7
    data.append(n)
    return data


def fixture(owner=0, units=None, version=35):
    strings = [b'Ldemo/App;',b'Ldemo/SDK;',b'Ljava/lang/Object;',b'V',b'run',b'play',b'other']
    s,t,p,m,c = 112,140,156,168,192
    b = bytearray(224)
    b[:8] = b'dex\n%03d\0'%version
    def put(off,*values): struct.pack_into('<'+'I'*len(values),b,off,*values)
    put(36,112,0x12345678)
    put(56,7,s,4,t,1,p,0,0,3,m,1,c)
    put(t,0,1,2,3); put(p,3,3,0)
    for i,(cls,name) in enumerate(((0,4),(1,5),(2,6))):
        struct.pack_into('<HHI',b,m+8*i,cls,0,name)
    if units is None:
        units = (0x13,0x71,0x71,1,0,0x71,2,0,0x0e) if owner==0 else (0x0e,)
    off=len(b)
    b.extend(struct.pack('<HHHHII',1,0,0,0,0,len(units))+code(*units))
    data_off=len(b)
    b.extend(bytes([0,0,1,0,owner,9])+uleb(off))
    put(c,owner,1,2,0,0xffffffff,0,data_off,0)
    for i,value in enumerate(strings):
        put(s+i*4,len(b)); b.extend(uleb(len(value))+value+b'\0')
    put(32,len(b))
    return bytes(b)


class DexGraphTests(unittest.TestCase):
    def test_multidex_symbol_and_external(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'app.apk'; a,b=fixture(),fixture(1)
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('classes.dex',a); z.writestr('classes2.dex',b)
            g=binary_graph(p,True)
            self.assertFalse(g['diagnostics'])
            nodes={n['id']:n for n in g['nodes']}
            edge=next(e for e in g['edges'] if e.get('resolution')=='bytecode_symbolic')
            self.assertEqual((nodes[edge['source']]['name'],nodes[edge['target']]['name'],edge['offset'],edge['dex_offset']),('run','play',2,244))
            self.assertEqual(nodes['dex:classes.dex']['sha256'],hashlib.sha256(a).hexdigest())
            self.assertEqual(g['call_analysis']['external'],1)
            self.assertEqual(g['call_analysis']['scanned_methods'],2)
            self.assertFalse(any(e['kind']=='calls' for e in binary_graph(p)['edges']))

    def test_duplicate_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'app.apk'
            with zipfile.ZipFile(p,'w') as z:
                for name,owner in (('classes.dex',0),('classes2.dex',1),('classes3.dex',1)):
                    z.writestr(name,fixture(owner))
            g=binary_graph(p,True)
            self.assertEqual(g['call_analysis']['ambiguous'],1)
            self.assertEqual(g['call_analysis']['symbolic'],0)

    def test_bad_method_no_partial_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'a.dex'; p.write_bytes(fixture(units=(0x71,1,0,0xe3)))
            g=binary_graph(p,True)
            self.assertEqual(g['diagnostics'][0]['kind'],'code_skipped')
            self.assertTrue(any(n['name']=='run' for n in g['nodes']))
            self.assertFalse(any(e['kind'] in ('calls','candidate_call') for e in g['edges']))

    def test_dynamic_and_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'a.dex'; p.write_bytes(fixture(units=(0xfc,1,0,0x0e),version=38))
            g=binary_graph(p,True)
            self.assertEqual(g['call_analysis']['dynamic'],1)
            self.assertTrue(any(e['kind']=='unresolved_call' and e['resolution']=='invoke_custom' for e in g['edges']))
            with patch('archsonde.bytecode.binary.MAX_CODE_TOTAL',1):
                g=binary_graph(p,True)
                self.assertEqual(g['call_analysis']['skipped_methods'],1)
