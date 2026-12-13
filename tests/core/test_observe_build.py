# SPDX-License-Identifier: GPL-3.0-only
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from archsonde.gradle.observe_build import observe_build, validate_events
from archsonde.gradle.build_window import prepare_selected, finish_selected
from archsonde.core.build_evidence import validate_evidence
from archsonde.core.compare import compare
from tests.core import test_capture_build_evidence
from tests.core.test_kotlin_correlation import binary


def event(task, **extra):
    return dict(task=task, executed=True, didWork=True, skipped=False, upToDate=False, failed=False) | extra


def encoded(events):
    return '\n'.join(map(json.dumps, events)).encode()


class ObserveBuildTests(unittest.TestCase):
    def test_task_state_validation(self):
        tasks=(':app:compileDebugKotlin', ':app:packageDebug')
        events=[event(t) for t in tasks]
        validate_events(encoded(events),tasks)
        for bad in (events[:1], events[::-1], events*2, [event(tasks[0],skipped=True),events[1]],
                    [event(tasks[0],didWork=1),events[1]], [events[0],event(tasks[1],failed=True)]):
            with self.assertRaises(ValueError): validate_events(encoded(bad),tasks)

    def test_trust_required(self):
        with patch('archsonde.gradle.observe_build.subprocess.run') as run:
            with self.assertRaisesRegex(ValueError,'trust-build'):
                observe_build('missing',{},'missing','missing','missing')
            run.assert_not_called()

    def test_managed_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); s,meta,apk,data,rel=test_capture_build_evidence.CaptureBuildEvidenceTests().fixture(root)
            (root/'settings.gradle').write_text('')
            gradle=root/'gradle'; gradle.write_text('fixture'); gradle.chmod(0o755)
            output=root/'evidence.json'
            def prepare(*args): return prepare_selected(root,s,meta,'app',[rel])
            def finish(*args): return finish_selected(root,s,meta,'app',[rel],args[-1])
            def run(argv, **kwargs):
                self.assertEqual(argv[-1],':app:assembleDebug')
                self.assertIn('--offline',argv)
                self.assertIn('--no-configuration-cache',argv)
                self.assertFalse(kwargs['shell'])
                env=kwargs['env']
                Path(env['ARCHSONDE_OBSERVATION_FILE']).write_bytes(encoded([event(env['ARCHSONDE_COMPILE_TASK']),event(env['ARCHSONDE_PACKAGE_TASK'])]))
                with zipfile.ZipFile(apk,'a') as archive: archive.writestr('assets/new',b'new')
            with patch('archsonde.gradle.observe_build.prepare_build_baseline',side_effect=prepare), \
                 patch('archsonde.gradle.observe_build.finish_build_window',side_effect=finish), \
                 patch('archsonde.gradle.observe_build.subprocess.run',side_effect=run):
                claim=observe_build(root,s,meta,gradle,output,trust_build=True)
            self.assertEqual(claim['gradle_observation']['compile_task'],':app:compileDebugKotlin')
            b,_=binary('android_binary'); b.update(schema_version=1,artifact_sha256=claim['artifact_sha256'],edges=[])
            from archsonde.ui.report import render_comparison_html
            report=compare(s,b,build_evidence=claim)
            html=render_comparison_html(report,str,'en')
            self.assertIn('report_gradle_observation',html)
            self.assertIn(':app:packageDebug',html)
            e=report['kotlin_binary_candidates']['build_evidence']
            self.assertEqual(e['status'],'consistent_claim'); self.assertFalse(e['attestation_verified'])
            with self.assertRaises(ValueError): validate_evidence(dict(claim,gradle_observation=dict(claim['gradle_observation'],package_task=':other:packageDebug')))
            self.assertFalse(output.exists())

    def test_failed_build_does_not_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'settings.gradle').write_text(''); gradle=root/'gradle'; gradle.touch(); gradle.chmod(0o755)
            baseline=dict(module=':app',variant='debug')
            with patch('archsonde.gradle.observe_build.prepare_build_baseline',return_value=baseline), \
                 patch('archsonde.gradle.observe_build.finish_build_window') as finish, \
                 patch('archsonde.gradle.observe_build.subprocess.run',side_effect=subprocess.CalledProcessError(1,['gradle'])):
                with self.assertRaisesRegex(ValueError,'build failed'):
                    observe_build(root,{},root/'metadata',gradle,root/'out.json',trust_build=True)
                finish.assert_not_called()

    @unittest.skipUnless(os.environ.get('ARCHSONDE_TEST_GRADLE'), 'Set ARCHSONDE_TEST_GRADLE to installed Gradle executable')
    def test_real_gradle_observer_api(self):
        """Real Gradle callbacks on a trusted synthetic task graph; not AGP acceptance."""
        from archsonde.gradle.observe_build import INIT
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'settings.gradle').write_text("rootProject.name = 'archsonde-observer-fixture'\n")
            (root/'build.gradle').write_text(
                "tasks.register('compileDebugKotlin') { doLast { println('fixture compile') } }\n"
                "tasks.register('packageDebug') { dependsOn 'compileDebugKotlin'; doLast { println('fixture package') } }\n"
                "tasks.register('assembleDebug') { dependsOn 'packageDebug' }\n")
            init=root/'observer.gradle'; init.write_text(INIT,encoding='utf-8')
            events=root/'events.jsonl'
            tasks=(':compileDebugKotlin',':packageDebug')
            env={**os.environ,'ARCHSONDE_COMPILE_TASK':tasks[0],'ARCHSONDE_PACKAGE_TASK':tasks[1],
                 'ARCHSONDE_OBSERVATION_FILE':str(events)}
            executable=Path(os.environ['ARCHSONDE_TEST_GRADLE']).resolve(strict=True)
            result=subprocess.run([str(executable),'--offline','--no-daemon','--no-configuration-cache',
                                   '--no-build-cache','--console=plain','--project-dir',str(root),
                                   '--init-script',str(init),':assembleDebug'],cwd=root,env=env,
                                  capture_output=True,text=True,timeout=180)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            validate_events(events.read_bytes(),tasks)
