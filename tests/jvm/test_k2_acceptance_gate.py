# SPDX-License-Identifier: GPL-3.0-only
import io
import unittest
from tests.jvm.k2_acceptance import MIN_TESTS, run_gate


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
