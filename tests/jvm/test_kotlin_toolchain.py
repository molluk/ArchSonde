# SPDX-License-Identifier: GPL-3.0-only
"""Синтетические дистрибуции: выбор адаптера без запуска JVM."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from archsonde.jvm.kotlin_toolchain import K1_JARS, inspect_distribution, require_k1


class KotlinToolchainTests(unittest.TestCase):
    def fixture(self, root, version, jars=K1_JARS):
        (root / 'build.txt').write_text(version, encoding='ascii')
        (root / 'lib').mkdir()
        for name in jars:
            (root / 'lib' / name).touch()
        return root

    def test_ready_k1_and_explicit_home(self):
        with tempfile.TemporaryDirectory() as tmp, patch('archsonde.jvm.kotlin_toolchain.shutil.which') as which:
            root = self.fixture(Path(tmp), '1.9.0-release-358')
            result = inspect_distribution(root)
            self.assertEqual((result['status'], result['adapter'], result['family']), ('ready', 'kotlin_k1', 'k1'))
            self.assertFalse(result['verified'])
            self.assertEqual(result['experimental_adapters'], ['kotlin_fir_1_9_experimental'])
            self.assertEqual(require_k1(root), [root / 'lib' / name for name in K1_JARS])
            which.assert_not_called()

    def test_k2_is_not_k1_even_if_jars_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.fixture(Path(tmp), '2.2.20')
            result = inspect_distribution(root)
            self.assertEqual((result['status'], result['family'], result['adapter']), ('invalid_distribution', 'k2', None))
            self.assertEqual(result['experimental_adapters'], [])
            with self.assertRaisesRegex(ValueError, '2.2.20'):
                require_k1(root)

    def test_unsupported_k1_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.fixture(Path(tmp), '1.9.24')
            self.assertEqual(inspect_distribution(root)['status'], 'unsupported_version')

    def test_missing_jars(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.fixture(Path(tmp), '1.9.0', K1_JARS[:-1])
            report = inspect_distribution(root)
            self.assertEqual(report['status'], 'invalid_distribution')
            self.assertEqual(report['missing_jars'], [K1_JARS[-1]])

    def test_invalid_marker_and_missing_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(inspect_distribution(root)['status'], 'invalid_distribution')
            for data in (b'1.9.0\x00', b'x' * 257, b'\xff'):
                (root / 'build.txt').write_bytes(data)
                self.assertEqual(inspect_distribution(root)['status'], 'invalid_distribution')
            self.assertEqual(inspect_distribution(root / 'missing')['status'], 'invalid_distribution')

    def test_path_detection_and_absent_executable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.fixture(Path(tmp), '1.9.0')
            (root / 'bin').mkdir()
            exe = root / 'bin' / 'kotlinc'
            exe.touch()
            with patch('archsonde.jvm.kotlin_toolchain.shutil.which', return_value=str(exe)):
                self.assertEqual(inspect_distribution()['home'], str(root))
            with patch('archsonde.jvm.kotlin_toolchain.shutil.which', return_value=None):
                self.assertEqual(inspect_distribution()['status'], 'missing')

    def test_nonregular_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'build.txt').mkdir()
            self.assertEqual(inspect_distribution(root)['status'], 'invalid_distribution')

    def test_path_resolution_failure(self):
        with patch('archsonde.jvm.kotlin_toolchain.Path.resolve', side_effect=RuntimeError('loop')):
            self.assertEqual(inspect_distribution(executable='/loop')['status'], 'invalid_distribution')

    def test_k2_preview_distribution(self):
        from tests.jvm.test_k2_preflight import fixture
        from archsonde.jvm.kotlin_toolchain import require_k2
        from archsonde.jvm.kotlin_k2 import ADAPTER, JARS
        with tempfile.TemporaryDirectory() as tmp:
            root = fixture(Path(tmp))
            (root/'build.txt').write_text('2.2.20-release-100')
            report = inspect_distribution(root)
            self.assertEqual((report['status'], report['adapter'], report['experimental_adapters']),
                             ('preview_available', None, [ADAPTER]))
            self.assertFalse(report['verified'])
            self.assertEqual(report['adapter_maturity'], 'stable_pinned')
            self.assertEqual(report['acceptance_baseline'], 'dfc1eb37fdf243ccea647d817a8b3922403d08f5')
            self.assertEqual(require_k2(root), [root/'lib'/name for name in JARS])
            with self.assertRaises(ValueError): require_k1(root)
            (root/'build.txt').write_text('2.2.21')
            self.assertEqual(inspect_distribution(root)['status'],'unsupported_version')
            self.assertNotIn('adapter_maturity', inspect_distribution(root))
            with self.assertRaises(ValueError): require_k2(root)
