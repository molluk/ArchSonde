# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.jvm.kotlin_type_mapper import signature_candidate, type_descriptor


class BoundErasureTests(unittest.TestCase):
    def test_recursive_reference_bounds(self):
        generics = {'demo/Box': ('Ldemo/Box;', 1)}
        for bound, expected in (
            ('kotlin/Comparable<T>', 'Ljava/lang/Comparable;'),
            ('demo/Box<T>', 'Ldemo/Box;'),
            ('kotlin/collections/List<T>', 'Ljava/util/List;'),
            ('demo/Box<demo/Box<T>>', 'Ldemo/Box;'),
        ):
            with self.subTest(bound=bound):
                self.assertEqual(type_descriptor('T', bounds={'T': bound}, generic_classes=generics), expected)
                self.assertEqual(type_descriptor('kotlin/Array<T>', bounds={'T':bound}, generic_classes=generics), '['+expected)

    def test_unknown_and_malformed_bounds(self):
        generics = {'demo/Box': ('Ldemo/Box;', 1)}
        for bound in ('T', 'U', '', 'kotlin/Int', 'kotlin/Array<T>',
                      'demo/Unknown<T>', 'demo/Box<T,U>', 'demo/Box<>',
                      'demo/Box<T>>', 'demo/Box<demo/Box<T>'):
            with self.subTest(bound=bound):
                self.assertIsNone(type_descriptor('T', bounds={'T':bound}, generic_classes=generics))

    def test_selected_bound_signature(self):
        meta = dict(kotlin_type_evidence='fir_debug_rendering', kotlin_is_suspend=False,
                    kotlin_context_types=[], kotlin_extension_receiver=None,
                    kotlin_value_parameters=[dict(type='T',vararg=False)],
                    kotlin_return_type='T?', kotlin_type_parameter_bounds={'T':'kotlin/Comparable<T>'})
        self.assertIsNone(signature_candidate(meta))
        self.assertEqual(signature_candidate(meta,use_bounds=True), '(Ljava/lang/Comparable;)Ljava/lang/Comparable;')
