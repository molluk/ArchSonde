# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from archsonde.jvm.kotlin_runner import compile_k2_helper, run_k2_helper


@unittest.skipUnless(shutil.which('java') and shutil.which('javac'), 'JDK required')
class KotlinRunnerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='k2 runner ')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / 'work'
        self.work.mkdir()
        self.helper = self.root / 'Example.java'
        self.output = self.work / 'output.txt'
        self.java = shutil.which('java')

    def run_helper(self, code, **kwargs):
        self.helper.write_text(code, encoding='utf-8')
        run_k2_helper(self.java, [self.root], self.helper, ['with space'], self.work,
                      self.output, **kwargs)

    def test_real_compile_and_launch(self):
        with patch.dict(os.environ, {'JDK_JAVA_OPTIONS': '--invalid-option',
                                     'JDK_JAVAC_OPTIONS': '--invalid-option'}):
            self.run_helper('class Example { public static void main(String[] a) { System.out.print(a[0]); } }')
        self.assertEqual(self.output.read_text(), 'with space')
        self.assertTrue((self.work/'helper-classes/Example.class').is_file())
        self.assertEqual(list(self.root.glob('*.class')), [])

    def test_compiler_error_is_distinct(self):
        with self.assertRaisesRegex(ValueError, r'(?s)compilation failed.*MissingType'):
            self.run_helper('class Example { MissingType field; }')
        self.assertFalse(self.output.exists())

    def test_runtime_error_is_distinct_without_source_message(self):
        with self.assertRaisesRegex(ValueError, r'analysis failed.*IllegalStateException') as error:
            self.run_helper('class Example { public static void main(String[] a) { throw new IllegalStateException("private-message"); } }')
        self.assertNotIn('private-message', str(error.exception))

    def test_timeout_is_distinct(self):
        with patch('archsonde.jvm.kotlin_runner.subprocess.run', side_effect=subprocess.TimeoutExpired('javac', 1)):
            with self.assertRaisesRegex(ValueError, 'compilation timed out'):
                self.run_helper('class Example {}', compile_timeout=1)
        self.assertFalse(self.output.exists())

    def test_missing_javac_does_not_fallback(self):
        self.java = self.root/'java'
        self.java.touch()
        with patch('archsonde.jvm.kotlin_runner.subprocess.run') as run:
            with self.assertRaisesRegex(ValueError, 'selected JDK'):
                self.run_helper('class Example {}')
            run.assert_not_called()

    def test_compile_only_does_not_launch(self):
        self.helper.write_text('class Example { public static void main(String[] args) { throw new AssertionError(); } }', encoding='utf-8')
        compile_k2_helper(self.java,[self.root],self.helper)
        self.assertFalse(self.output.exists())
        self.assertFalse((self.work/'helper-classes').exists())
        self.assertEqual(list(self.root.glob('*.class')), [])

    def test_compile_only_reports_failure(self):
        self.helper.write_text('class Example { MissingType field; }', encoding='utf-8')
        with self.assertRaisesRegex(ValueError,r'(?s)compilation failed.*MissingType'):
            compile_k2_helper(self.java,[self.root],self.helper)
