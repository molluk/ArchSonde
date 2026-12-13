# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import tempfile
import unittest
from archsonde.core.build_evidence import load_build_evidence, validate_evidence
from archsonde.core.compare import compare
from archsonde.ui.report import render_comparison_html
from tests.core.test_kotlin_correlation import source, binary


class BuildEvidenceTests(unittest.TestCase):
    def fixture(self):
        s = dict(source(), schema_version=1, edges=[], source_scope=dict(module=':app', variant='debug'),
                 classpath_snapshot=dict(module=':app', configuration='debugCompileClasspath', sha256='c'*64))
        b, _ = binary()
        b.update(schema_version=1, artifact_sha256='b'*64, edges=[dict(source='c', target='m', kind='contains')])
        p = compare(s,b)['kotlin_binary_candidates']['provenance']
        claim = dict(schema_version=1, kind='archsonde_build_evidence', module=':app', variant='debug',
                     source_graph_sha256=p['source_graph_sha256'], artifact_sha256='b'*64, classpath_sha256='c'*64)
        return s,b,claim

    def test_both_directions_and_html(self):
        s,b,c = self.fixture()
        for left,right in ((s,b),(b,s)):
            report = compare(left,right,build_evidence=c)
            candidates = report['kotlin_binary_candidates']
            evidence = candidates['build_evidence']
            self.assertEqual(evidence['status'],'consistent_claim')
            self.assertEqual(set(evidence['checks'].values()),{'match'})
            self.assertFalse(evidence['attestation_verified'])
            self.assertFalse(candidates['build_verified'])
            self.assertEqual(candidates['counts']['candidate_match'],1)
            self.assertIn('build_evidence_consistent_claim', render_comparison_html(report,str,'en'))

    def test_conflicts_are_not_silently_promoted(self):
        s,b,c = self.fixture()
        for key,value in (('module',':other'),('variant','release'),('artifact_sha256','d'*64),
                          ('source_graph_sha256','e'*64),('classpath_sha256','f'*64)):
            with self.subTest(key=key):
                e = compare(s,b,build_evidence=dict(c,**{key:value}))['kotlin_binary_candidates']['build_evidence']
                self.assertEqual(e['status'],'conflict')
                self.assertEqual(e['checks'][key],'mismatch')
                self.assertFalse(e['source_build_verified'])

    def test_missing_observation_and_optional_classpath(self):
        s,b,c = self.fixture()
        del b['artifact_sha256']
        e = compare(s,b,build_evidence=c)['kotlin_binary_candidates']['build_evidence']
        self.assertEqual(e['status'],'insufficient')
        self.assertEqual(e['checks']['artifact_sha256'],'missing_observation')
        b['artifact_sha256']='b'*64
        del c['classpath_sha256']
        e = compare(s,b,build_evidence=c)['kotlin_binary_candidates']['build_evidence']
        self.assertEqual(e['status'],'consistent_claim')
        self.assertEqual(e['checks']['classpath_sha256'],'not_claimed')

    def test_incompatible_scope_classpath_not_evidence(self):
        s,b,c = self.fixture()
        s['classpath_snapshot']['configuration']='releaseCompileClasspath'
        c['source_graph_sha256']=compare(s,b)['kotlin_binary_candidates']['provenance']['source_graph_sha256']
        e=compare(s,b,build_evidence=c)['kotlin_binary_candidates']['build_evidence']
        self.assertEqual(e['status'],'insufficient')
        self.assertEqual(e['checks']['classpath_sha256'],'missing_observation')

    def test_invalid_schema_and_file(self):
        s,b,c=self.fixture()
        for invalid in (dict(c,schema_version=True),dict(c,extra=1),dict(c,artifact_sha256='X'*64),dict(c,module='../../app')):
            with self.assertRaises(ValueError): validate_evidence(invalid)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'claim.json'
            path.write_text(json.dumps(c),encoding='utf-8')
            self.assertEqual(load_build_evidence(path),c)
            path.write_text('{"kind":"one","kind":"two"}',encoding='utf-8')
            with self.assertRaises(ValueError): load_build_evidence(path)
            path.write_bytes(b' '*16385)
            with self.assertRaises(ValueError): load_build_evidence(path)
        with self.assertRaises(ValueError): compare(b,b,build_evidence=c)
