# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from archsonde.gradle.collect_classpath import collect_classpath


class CollectClasspathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'settings.gradle').touch()
        self.gradle = self.root / 'gradle'
        self.gradle.touch(mode=0o700)
        self.output = self.root / 'snapshot.json'

    def collect(self, **kwargs):
        return collect_classpath(self.root, self.gradle, ':app', 'debugCompileClasspath', self.output, **kwargs)

    def fake(self, argv, **kw):
        self.assertFalse(kw['shell'])
        self.assertTrue(kw['check'])
        self.assertIn('--offline', argv)
        self.assertIn('--no-configuration-cache', argv)
        self.assertEqual(argv[-1], ':app:archsondeExportClasspath')
        self.assertEqual(kw['stdout'], subprocess.DEVNULL)
        self.assertEqual(kw['env']['ARCHSONDE_EXPORT_CONFIG'], 'debugCompileClasspath')
        init = Path(argv[argv.index('--init-script')+1]).read_text()
        self.assertIn('cfg.files', init)
        self.assertIn('cfg.incoming.artifacts.artifacts', init)
        self.assertIn('ModuleComponentIdentifier', init)
        self.assertIn('graph.allTasks', init)
        path = Path(kw['env']['ARCHSONDE_EXPORT_FILE'])
        path.write_text(json.dumps(dict(schema_version=2, module=':app', configuration='debugCompileClasspath',
                       entries=[dict(kind='jar', path=str(self.root/'demo.jar'),component=dict(kind='module',group='demo',name='lib',version='2'))])))

    @patch('archsonde.gradle.collect_classpath.subprocess.run')
    def test_requires_permission(self, run):
        with self.assertRaises(ValueError): self.collect()
        run.assert_not_called()
        self.assertFalse(self.output.exists())

    @patch('archsonde.gradle.collect_classpath.subprocess.run')
    def test_export_contract(self, run):
        run.side_effect = self.fake
        result = self.collect(trust_build=True)
        self.assertEqual(result['entry_count'], 1)
        self.assertTrue(result['offline'])
        self.assertEqual(json.loads(self.output.read_text())['module'], ':app')
        self.assertEqual(json.loads(self.output.read_text())['entries'][0]['component']['version'], '2')
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o600)

    @patch('archsonde.gradle.collect_classpath.subprocess.run')
    def test_no_overwrite_or_wrapper(self, run):
        self.output.write_text('original')
        with self.assertRaises(ValueError): self.collect(trust_build=True)
        self.assertEqual(self.output.read_text(), 'original')
        self.output.unlink()
        self.gradle = self.root/'gradlew'
        self.gradle.touch(mode=0o700)
        with self.assertRaises(ValueError): self.collect(trust_build=True)
        run.assert_not_called()

    @patch('archsonde.gradle.collect_classpath.subprocess.run')
    def test_failure_no_output(self, run):
        for exc in (subprocess.TimeoutExpired('gradle', 1), subprocess.CalledProcessError(1, 'gradle')):
            run.side_effect = exc
            with self.assertRaises(ValueError): self.collect(trust_build=True)
            self.assertFalse(self.output.exists())
        run.side_effect = None
        with self.assertRaises(ValueError): self.collect(trust_build=True)
        self.assertFalse(self.output.exists())

    @patch('archsonde.gradle.collect_classpath.subprocess.run')
    def test_wrong_manifest_no_output(self, run):
        def invalid(argv, **kw):
            Path(kw['env']['ARCHSONDE_EXPORT_FILE']).write_text('{"schema_version":1,"module":":wrong","configuration":"debugCompileClasspath","entries":[]}')
        run.side_effect = invalid
        with self.assertRaises(ValueError): self.collect(trust_build=True)
        self.assertFalse(self.output.exists())
