# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from archsonde.gradle.classpath import classpath_graph
from archsonde.jvm.attribution import attribute_symbols, attribute_classpath


def fixture(root):
    for name in ('a.jar','b.jar'):
        (root/name).write_bytes(name.encode())
    manifest=root/'cp.json'
    manifest.write_text(json.dumps(dict(schema_version=1,module=':app',configuration='debugCompileClasspath',
        entries=[dict(kind='jar',path=n) for n in ('a.jar','b.jar')])))
    cp=classpath_graph(manifest,root)
    entries=[n for n in cp['nodes'] if n['kind']=='classpath_entry']
    refs=[dict(id=n,kind='method_reference',jvm_descriptor=o,jvm_name='play',jvm_signature=s) for n,o,s in
          [('match','Ldemo/A;','(I)V'),('overload','Ldemo/A;','(J)V'),('missing','Ldemo/X;','()V'),('ambiguous','Ldemo/B;','()V')]]
    source=dict(schema_version=1,analysis='java_source',nodes=[dict(id='project',kind='project'),*refs],edges=[],
                classpath_snapshot=dict(module=':app',configuration='debugCompileClasspath',sha256=next(n['sha256'] for n in cp['nodes'] if n['kind']=='gradle_classpath')),
                libraries=[dict(sha256=n['sha256']) for n in entries])
    def binary(entry, classes):
        nodes=[];edges=[]
        for owner,sig in classes:
            nodes.extend([dict(id=owner,kind='class',jvm_descriptor=owner),dict(id=owner+'method',kind='method',name='play',signature=sig)])
            edges.append(dict(source=owner,target=owner+'method',kind='contains'))
        return dict(schema_version=1,analysis='jvm_binary',artifact_sha256=entry['sha256'],nodes=nodes,edges=edges)
    archives=[(entries[0]['id'],binary(entries[0],[('Ldemo/A;','(I)V'),('Ldemo/B;','()V')])),
              (entries[1]['id'],binary(entries[1],[('Ldemo/B;','()V')]))]
    return cp,source,archives,manifest


class AttributionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.cp,self.source,self.archives,self.manifest=fixture(self.root)

    def test_exact_method_and_duplicate_owner(self):
        g=attribute_symbols(self.cp,self.source,self.archives)
        self.assertEqual((g['symbol_artifact_matches'],g['symbol_artifact_ambiguous'],g['symbol_artifact_unmatched']),(1,1,2))
        edge=next(e for e in g['edges'] if e['kind']=='candidate_symbol_artifact')
        self.assertEqual(edge['source'],'source:java_source:match')
        self.assertEqual(edge['target'],self.archives[0][0])
        self.assertFalse(g['snapshot_verified']);self.assertEqual(g,attribute_symbols(self.cp,self.source,self.archives))
        ids={n['id'] for n in g['nodes']};self.assertTrue(all(e['source'] in ids and e['target'] in ids for e in g['edges']))

    def test_source_scope_and_hashes(self):
        self.source['classpath_snapshot']['configuration']='releaseCompileClasspath'
        with self.assertRaises(ValueError): attribute_symbols(self.cp,self.source,self.archives)
        self.source['classpath_snapshot']['configuration']='debugCompileClasspath'
        self.source['libraries'].reverse()
        with self.assertRaises(ValueError): attribute_symbols(self.cp,self.source,self.archives)

    def test_archive_identity_and_membership(self):
        with self.assertRaises(ValueError): attribute_symbols(self.cp,self.source,self.archives[:1])
        with self.assertRaises(ValueError): attribute_symbols(self.cp,self.source,[self.archives[0]]*2)
        self.archives[0][1]['artifact_sha256']='0'*64
        with self.assertRaises(ValueError): attribute_symbols(self.cp,self.source,self.archives)

    def test_partial_and_budget(self):
        self.archives[0][1]['diagnostics']=[dict(kind='class_skipped')]
        self.assertTrue(attribute_symbols(self.cp,self.source,self.archives)['symbol_archive_scan_partial'])
        with patch('archsonde.jvm.attribution.MAX_INDEX_NODES',1),self.assertRaises(ValueError):
            attribute_symbols(self.cp,self.source,self.archives)

    def test_kotlin_and_missing_identity(self):
        self.source['analysis']='kotlin_source';self.source['nodes'].append(dict(id='unknown',kind='method_reference'))
        g=attribute_symbols(self.cp,self.source,self.archives)
        self.assertEqual(g['symbol_artifact_unmatched'],3)
        self.assertTrue(any(e['source']=='source:kotlin_source:match' for e in g['edges']))
