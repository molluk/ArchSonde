# SPDX-License-Identifier: GPL-3.0-only
import tempfile
from pathlib import Path
import unittest
import zipfile
from archsonde.jvm.kotlin_k2 import ADAPTER, JARS, inspect_k2, preview_jars, supported_version


def fixture(root, internal='2.2.20'):
    (root/'lib').mkdir()
    for name in JARS[1:]:
        (root/'lib'/name).touch()
    with zipfile.ZipFile(root/'lib'/JARS[0], 'w') as jar:
        jar.writestr('META-INF/compiler.version', internal)
    return root


class K2PreflightTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_exact_release_only(self):
        self.assertTrue(supported_version('2.2.20'))
        self.assertTrue(supported_version('2.2.20-release-100'))
        for version in ('2.2.21', '2.3.0', '2.2.20-RC', '2.2.20-release-rc', '1.9.0', None):
            self.assertFalse(supported_version(version))

    def test_candidate_not_ready_and_fixed_jars(self):
        fixture(self.root)
        report = inspect_k2(self.root)
        self.assertEqual(report, dict(status='preview_available', missing_jars=[], experimental_adapters=[ADAPTER]))
        (self.root/'lib'/'trove4j.jar').touch()
        (self.root/'lib'/'some-compiler-plugin.jar').touch()
        self.assertEqual(preview_jars(dict(report,home=str(self.root))),
                         [self.root/'lib'/name for name in (*JARS,'trove4j.jar')])

    def test_mismatched_compiler_marker(self):
        fixture(self.root, '2.2.21')
        report = inspect_k2(self.root)
        self.assertEqual(report['status'], 'invalid_distribution')
        with self.assertRaises(ValueError): preview_jars(dict(report,home=str(self.root)))

    def test_missing_and_changed_jar(self):
        fixture(self.root)
        report = inspect_k2(self.root)
        (self.root/'lib'/JARS[-1]).unlink()
        self.assertEqual(inspect_k2(self.root)['missing_jars'], [JARS[-1]])
        with self.assertRaises(ValueError): preview_jars(dict(report,home=str(self.root)))

    def test_malformed_compiler_jar(self):
        fixture(self.root)
        (self.root/'lib'/JARS[0]).write_bytes(b'not a jar')
        self.assertEqual(inspect_k2(self.root)['status'], 'invalid_distribution')

    def test_large_marker(self):
        fixture(self.root, 'x'*257)
        self.assertEqual(inspect_k2(self.root)['status'], 'invalid_distribution')
