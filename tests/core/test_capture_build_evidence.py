# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from archsonde.gradle.capture_build_evidence import capture_selected
from archsonde.core.compare import compare
from tests.core.test_kotlin_correlation import source, binary


class CaptureBuildEvidenceTests(unittest.TestCase):
    def fixture(self, root):
        rel = 'app/src/main/kotlin/Player.kt'
        path = root / rel
        path.parent.mkdir(parents=True)
        path.write_text('package demo\nclass Player', encoding='utf-8')
        s = dict(source(), schema_version=1, edges=[], source_scope=dict(module=':app', variant='debug', selected_file_count=1))
        s['nodes'].append(dict(id='file', kind='file', path=rel, sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
        out = root/'app/build/outputs/apk/debug'
        out.mkdir(parents=True)
        apk = out/'app-debug.apk'
        with zipfile.ZipFile(apk, 'w') as archive:
            archive.writestr('AndroidManifest.xml', b'fixture')
        meta = out/'output-metadata.json'
        data = dict(version=3, artifactType=dict(type='APK', kind='Directory'), variantName='debug', elementType='File',
                    elements=[dict(type='SINGLE', filters=[], outputFile=apk.name)])
        meta.write_text(json.dumps(data), encoding='utf-8')
        return s,meta,apk,data,rel

    def test_claim_consumed_by_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); s,meta,apk,data,rel=self.fixture(root)
            claim=capture_selected(root,s,meta,'app',[rel])
            self.assertEqual(claim['artifact_sha256'],hashlib.sha256(apk.read_bytes()).hexdigest())
            self.assertNotIn('classpath_sha256',claim)
            b,_=binary('android_binary')
            b.update(schema_version=1, artifact_sha256=claim['artifact_sha256'], edges=[dict(source='c',target='m',kind='contains')])
            e=compare(s,b,build_evidence=claim)['kotlin_binary_candidates']['build_evidence']
            self.assertEqual(e['status'],'consistent_claim')
            self.assertFalse(e['source_build_verified'])

    def test_changed_sources_and_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); s,meta,apk,data,rel=self.fixture(root)
            with self.assertRaises(ValueError): capture_selected(root,s,meta,'app',[])
            (root/rel).write_text('changed',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'source bytes'): capture_selected(root,s,meta,'app',[rel])

    def test_wrong_variant_module_and_splits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); s,meta,apk,data,rel=self.fixture(root)
            with self.assertRaises(ValueError): capture_selected(root,s,meta,'other',[rel])
            for change in (dict(variantName='release'),dict(version=2),dict(elements=data['elements']*2),
                           dict(elements=[dict(type='SINGLE',filters=[],outputFile='../app.apk')])):
                meta.write_text(json.dumps(dict(data,**change)),encoding='utf-8')
                with self.assertRaises(ValueError): capture_selected(root,s,meta,'app',[rel])

    def test_invalid_metadata_and_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); s,meta,apk,data,rel=self.fixture(root)
            with patch('archsonde.gradle.capture_build_evidence.MAX_METADATA', 1):
                with self.assertRaises(ValueError): capture_selected(root,s,meta,'app',[rel])
            meta.write_text('{"version":3,"version":3}',encoding='utf-8')
            with self.assertRaises(ValueError): capture_selected(root,s,meta,'app',[rel])
            meta.write_text(json.dumps(data),encoding='utf-8')
            with zipfile.ZipFile(apk,'w') as archive:
                archive.writestr('unrelated',b'x')
            with self.assertRaises(ValueError): capture_selected(root,s,meta,'app',[rel])

    def test_symlink_output_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); s,meta,apk,data,rel=self.fixture(root)
            target=root/'other.apk'; apk.rename(target)
            try: apk.symlink_to(target)
            except (OSError,NotImplementedError): self.skipTest('Symlinks unavailable')
            with self.assertRaisesRegex(ValueError,'link'): capture_selected(root,s,meta,'app',[rel])

    def test_static_gradle_module_and_cli_capture(self):
        from archsonde.gradle.capture_build_evidence import capture_build_evidence
        from archsonde.cli.dispatch import main
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); s,meta,apk,data,rel=self.fixture(root)
            (root/'settings.gradle').write_text("include ':app'", encoding='utf-8')
            (root/'app/build.gradle').write_text('android { buildTypes { debug {} } }\n', encoding='utf-8')
            graph_file=root/'source.json'
            graph_file.write_text(json.dumps(s), encoding='utf-8')
            output=root/'build-evidence.json'
            expected=capture_build_evidence(root,s,meta)
            self.assertEqual(expected['artifact_sha256'],hashlib.sha256(apk.read_bytes()).hexdigest())
            self.assertEqual(main(['graph','capture-build-evidence',str(root),str(graph_file),str(meta),
                                   '--output',str(output)]),0)
            self.assertEqual(json.loads(output.read_text(encoding='utf-8')),expected)
            self.assertNotEqual(main(['graph','capture-build-evidence',str(root),str(graph_file),str(meta),
                                      '--output',str(output)]),0)
            self.assertEqual(json.loads(output.read_text(encoding='utf-8')),expected)
