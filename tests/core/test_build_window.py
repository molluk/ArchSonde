# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from archsonde.gradle.build_window import prepare_selected, finish_selected, load_baseline
from tests.core import test_capture_build_evidence


class BuildWindowTests(unittest.TestCase):
    def fixture(self, root):
        return test_capture_build_evidence.CaptureBuildEvidenceTests().fixture(root)

    def test_old_and_renamed_apk_rejected_then_changed_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); s,meta,apk,data,rel=self.fixture(root)
            baseline=prepare_selected(root,s,meta,'app',[rel])
            with self.assertRaisesRegex(ValueError,'already existed'):
                finish_selected(root,s,meta,'app',[rel],baseline)
            new=apk.with_name('renamed.apk'); apk.rename(new)
            data['elements'][0]['outputFile']=new.name
            meta.write_text(json.dumps(data),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'already existed'):
                finish_selected(root,s,meta,'app',[rel],baseline)
            with zipfile.ZipFile(new,'a') as archive:
                archive.writestr('assets/test.txt',b'changed')
            result=finish_selected(root,s,meta,'app',[rel],baseline)
            self.assertNotIn(result['artifact_sha256'],baseline['old_apk_sha256'])

    def test_first_build_and_java_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); s,meta,apk,data,rel=self.fixture(root)
            java='app/src/main/java/X.java'; p=root/java
            p.parent.mkdir(parents=True); p.write_text('class X {}')
            s['source_scope']['selected_file_count']=2
            raw=apk.read_bytes(); apk.unlink(); meta.unlink(); meta.parent.rmdir()
            selected=[rel,java]
            baseline=prepare_selected(root,s,meta,'app',selected)
            self.assertEqual(baseline['old_apk_sha256'],[])
            meta.parent.mkdir(); apk.write_bytes(raw); meta.write_text(json.dumps(data))
            self.assertIn('artifact_sha256',finish_selected(root,s,meta,'app',selected,baseline))
            p.write_text('class X { int y; }')
            with self.assertRaisesRegex(ValueError,'sources differ'):
                finish_selected(root,s,meta,'app',selected,baseline)

    def test_scope_and_graph_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); s,meta,apk,data,rel=self.fixture(root)
            baseline=prepare_selected(root,s,meta,'app',[rel])
            for bad in (dict(baseline,variant='release'),dict(baseline,source_graph_sha256='a'*64),
                        dict(baseline,metadata_path='app/build/outputs/apk/release/output-metadata.json')):
                with self.assertRaisesRegex(ValueError,'scope or source graph'):
                    finish_selected(root,s,meta,'app',[rel],bad)

    def test_bad_baseline_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); s,meta,apk,data,rel=self.fixture(root)
            baseline=prepare_selected(root,s,meta,'app',[rel]); p=root/'baseline.json'
            p.write_text(json.dumps(baseline)); self.assertEqual(load_baseline(p),baseline)
            for bad in (dict(baseline,old_apk_sha256=['invalid']),dict(baseline,extra=True)):
                p.write_text(json.dumps(bad))
                with self.assertRaises(ValueError): load_baseline(p)
            p.write_text('{"kind":1,"kind":2}')
            with self.assertRaises(ValueError): load_baseline(p)

    def test_static_gradle_and_cli_window(self):
        from archsonde.cli.dispatch import main
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); s,meta,apk,data,rel=self.fixture(root)
            (root/'settings.gradle').write_text("include ':app'", encoding='utf-8')
            (root/'app/build.gradle').write_text('android { buildTypes { debug {} } }\n', encoding='utf-8')
            graph=root/'source.json'; graph.write_text(json.dumps(s), encoding='utf-8')
            baseline=root/'baseline.json'; evidence=root/'evidence.json'
            args=[str(root),str(graph),str(meta)]
            self.assertEqual(main(['graph','prepare-build-evidence',*args,'--output',str(baseline)]),0)
            capture=['graph','capture-build-evidence',*args,'--baseline',str(baseline),'--output',str(evidence)]
            self.assertNotEqual(main(capture),0)
            self.assertFalse(evidence.exists())
            with zipfile.ZipFile(apk,'a') as archive:
                archive.writestr('assets/changed.txt',b'new')
            self.assertEqual(main(capture),0)
            self.assertEqual(json.loads(evidence.read_text())['kind'],'archsonde_build_evidence')
            self.assertNotEqual(main(capture),0)
