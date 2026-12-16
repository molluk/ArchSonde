# SPDX-License-Identifier: GPL-3.0-only
import io
import unittest

from scripts.qa_gate import run_gate


class PythonGateTests(unittest.TestCase):
    def run_case(self, method):
        case = type('Fixture', (unittest.TestCase,), {'test_case': method})
        return run_gate(unittest.TestSuite([case('test_case')]), io.StringIO())

    def test_pass(self):
        result = self.run_case(lambda self: None)
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual((result['discovered'], result['executed']), (1, 1))

    def test_empty(self):
        self.assertEqual(run_gate(unittest.TestSuite(), io.StringIO())['status'], 'INCOMPLETE')

    def test_skip(self):
        result = self.run_case(lambda self: self.skipTest('optional'))
        self.assertEqual(result['status'], 'INCOMPLETE')
        self.assertEqual(result['skipped'], 1)

    def test_failure(self):
        result = self.run_case(lambda self: self.fail('fixture'))
        self.assertEqual(result['status'], 'FAIL')
        self.assertEqual(result['failures'], 1)

    def test_error(self):
        def error(self):
            raise RuntimeError('fixture')
        result = self.run_case(error)
        self.assertEqual(result['status'], 'FAIL')
        self.assertEqual(result['errors'], 1)

    def test_expected_failure(self):
        result = self.run_case(unittest.expectedFailure(lambda self: self.fail('fixture')))
        self.assertEqual(result['status'], 'INCOMPLETE')
        self.assertEqual(result['expected_failures'], 1)

    def test_unexpected_success(self):
        result = self.run_case(unittest.expectedFailure(lambda self: None))
        self.assertEqual(result['status'], 'FAIL')
        self.assertEqual(result['unexpected_successes'], 1)

    def test_class_skip(self):
        @unittest.skip('optional class')
        class Fixture(unittest.TestCase):
            def test_case(self):
                pass
        result = run_gate(unittest.TestLoader().loadTestsFromTestCase(Fixture), io.StringIO())
        self.assertEqual(result['status'], 'INCOMPLETE')
