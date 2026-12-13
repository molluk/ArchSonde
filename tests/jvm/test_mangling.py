# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.jvm.kotlin_mangling import mangled_name_candidate, ordinary_name_candidate

VALUES = {'demo/Id': ('Ldemo/Id;', 'kotlin/Int'),
          'demo/Text': ('Ldemo/Text;', 'kotlin/String'),
          'demo/Outer.Nested': ('Ldemo/Outer$Nested;', 'kotlin/Long')}


def shape(name='direct', types=('demo/Id',), receiver=None, suspend=False, **extra):
    meta = dict(name=name, kotlin_mangling_scope='public_top_level_unannotated',
                kotlin_type_evidence='fir_debug_rendering', kotlin_is_suspend=suspend,
                kotlin_context_types=[], kotlin_extension_receiver=receiver,
                kotlin_value_parameters=[dict(type=t, vararg=False) for t in types],
                jvm_signature_candidate_evidence='fir_value_class_projection')
    meta.update(extra)
    return meta


class ManglingTests(unittest.TestCase):
    def test_compiler_reference_names(self):
        cases = [
            (shape(), 'direct-5zXfNuc'),
            (shape('nullable', ('demo/Id?',)), 'nullable--w_2z5s'),
            (shape('mixed', ('kotlin/Int', 'demo/Id', 'demo/Text?')), 'mixed-5H1XQCU'),
            (shape('ext', ('demo/Text',), 'demo/Id'), 'ext-6rpSDK0'),
            (shape('suspended', suspend=True), 'suspended-aOq0Srw'),
            (shape('nested', ('demo/Outer.Nested',)), 'nested-11YT0sA'),
            (shape('mixedArray', ('kotlin/Array<demo/Id>', 'demo/Id')), 'mixedArray-F6UmI34'),
        ]
        for meta, expected in cases:
            with self.subTest(name=meta['name']):
                self.assertEqual(mangled_name_candidate(meta, values=VALUES), expected)

    def test_no_direct_value_parameter(self):
        for types in ((), ('kotlin/Array<demo/Id>',), ('kotlin/collections/List<demo/Id>',)):
            self.assertIsNone(mangled_name_candidate(shape(types=types), values=VALUES))

    def test_ineligible_scope_and_unknown_types(self):
        for extra in ({'kotlin_mangling_scope': None}, {'kotlin_type_parameter_bounds': {'T':'kotlin/Any?'}},
                      {'kotlin_context_types':['demo/Id']}, {'name':'bad-name'},
                      {'kotlin_value_parameters':[{'type':'demo/Id', 'vararg':True}]},
                      {'jvm_signature_candidate_evidence':'fir_builtin_projection'}):
            with self.subTest(extra=extra):
                self.assertIsNone(mangled_name_candidate(shape(**extra), values=VALUES))
        self.assertIsNone(mangled_name_candidate(shape(types=('demo/Id','demo/Unknown')), values=VALUES))
        self.assertIsNone(mangled_name_candidate(shape(types=('demo/Id','kotlin/Result<kotlin/Int>')), values=VALUES))

    def test_ordinary_public_names(self):
        for types in ((), ('kotlin/Int',), ('kotlin/Array<demo/Id>',), ('kotlin/collections/List<demo/Id>',)):
            meta = shape('ordinary', types)
            self.assertEqual(ordinary_name_candidate(meta, values=VALUES), 'ordinary')
        for meta in (shape(), shape(types=('demo/Unknown',)), shape(types=(), kotlin_mangling_scope=None),
                     shape(types=(), kotlin_type_parameter_bounds={'T':'kotlin/Any?'})):
            self.assertIsNone(ordinary_name_candidate(meta, values=VALUES))
