# SPDX-License-Identifier: GPL-3.0-only
import io
import unittest
from tests.jvm.k2_acceptance import MIN_TESTS, main, run_gate
from unittest.mock import patch
from pathlib import Path
import tempfile
from contextlib import redirect_stderr


class GateTests(unittest.TestCase):
    def run_suite(self, actions):
        output = io.StringIO()
        suite = unittest.TestSuite(unittest.FunctionTestCase(action) for action in actions)
        return run_gate(suite, output), output.getvalue()

    def test_full_success(self):
        code, output = self.run_suite([lambda: None] * MIN_TESTS)
        self.assertEqual(code, 0)
        self.assertIn('K2 acceptance: PASS', output)

    def test_empty_and_incomplete(self):
        for count in (0, MIN_TESTS-1):
            code, output = self.run_suite([lambda: None] * count)
            self.assertEqual(code, 1)
            self.assertIn('K2 acceptance: FAIL', output)

    def test_skip_and_error(self):
        def skip():
            raise unittest.SkipTest('no compiler')
        def error():
            raise RuntimeError('failed')
        for action in (skip, error):
            code, output = self.run_suite([lambda: None] * (MIN_TESTS-1) + [action])
            self.assertEqual(code, 1)
            self.assertIn('K2 acceptance: FAIL', output)

    def test_assertion_failure(self):
        def fail():
            self.fail('fixture failed')
        code, output = self.run_suite([lambda: None] * (MIN_TESTS-1) + [fail])
        self.assertEqual(code, 1)
        self.assertIn('failures=1', output)

    def test_preflight_compile_failure_stops_suite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            java=root/'java';java.touch();(root/'javac').touch()
            output=io.StringIO()
            with patch('archsonde.jvm.kotlin_toolchain.require_k2', return_value=[]), \
                    patch('tests.jvm.k2_acceptance.shutil.which', return_value=str(java)), \
                    patch('archsonde.jvm.kotlin_runner.compile_k2_helper', side_effect=ValueError('test error')) as compile_helper, \
                    patch('tests.jvm.k2_acceptance.run_gate') as gate, redirect_stderr(output):
                self.assertEqual(main([str(root)]),2)
                compile_helper.assert_called_once()
                gate.assert_not_called()
            self.assertIn('K2 helper compilation: FAIL',output.getvalue())

    def test_compile_only_is_not_acceptance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            java=root/'java';java.touch();(root/'javac').touch()
            output=io.StringIO()
            with patch('archsonde.jvm.kotlin_toolchain.require_k2', return_value=[]), \
                    patch('tests.jvm.k2_acceptance.shutil.which', return_value=str(java)), \
                    patch('archsonde.jvm.kotlin_runner.compile_k2_helper') as compile_helper, \
                    patch('tests.jvm.k2_acceptance.run_gate') as gate, redirect_stderr(output):
                self.assertEqual(main([str(root),'--compile-only']),0)
                compile_helper.assert_called_once()
                gate.assert_not_called()
            self.assertIn('K2 acceptance: NOT RUN',output.getvalue())
