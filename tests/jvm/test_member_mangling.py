# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.jvm.kotlin_mangling import mangled_name_candidate, internal_member_base_candidate, ordinary_name_candidate

VALUES = {'demo/Id': ('Ldemo/Id;', 'kotlin/Int'), 'demo/Text': ('Ldemo/Text;', 'kotlin/String')}


def shape(name, types=(), result='demo/Id', scope='public_member_unannotated', receiver=None, suspend=False, **extra):
    meta = dict(name=name, kotlin_mangling_scope=scope, kotlin_type_evidence='fir_debug_rendering',
                kotlin_is_suspend=suspend, kotlin_context_types=[], kotlin_extension_receiver=receiver,
                kotlin_value_parameters=[dict(type=t, vararg=False) for t in types],
                kotlin_return_type=result, jvm_signature_candidate_evidence='fir_value_class_projection')
    meta.update(extra)
    return meta


class MemberManglingTests(unittest.TestCase):
    def test_member_return_and_parameters(self):
        cases = [
            (shape('direct', ('demo/Id',)), 'direct-ZtHG-uU'),
            (shape('nullable', ('demo/Id?',), result='demo/Id?'), 'nullable-7RZe-pc'),
            (shape('returnOnly'), 'returnOnly-kwL1ITc'),
            (shape('mixed', ('kotlin/Int','demo/Id'), result='demo/Text'), 'mixed-mDC_A90'),
            (shape('ext', ('demo/Text',), receiver='demo/Id'), 'ext-RuyIZ44'),
            (shape('suspended', ('demo/Id',), suspend=True), 'suspended-VgMy5ro'),
            (shape('suspendedReturn', suspend=True), 'suspendedReturn-g7eVkVg'),
        ]
        for meta, name in cases:
            with self.subTest(name=name):
                self.assertEqual(mangled_name_candidate(meta,values=VALUES),name)

    def test_internal_top_level(self):
        meta=shape('internalTop',('demo/Id',),scope='internal_top_level_unannotated')
        self.assertEqual(mangled_name_candidate(meta,values=VALUES),'internalTop-5zXfNuc')
        plain=shape('internalTopPlain',('kotlin/Int',),result='kotlin/Int',scope='internal_top_level_unannotated',
                    jvm_signature_candidate_evidence='fir_builtin_projection')
        self.assertEqual(mangled_name_candidate(plain,values=VALUES),'internalTopPlain')

    def test_internal_member_base_only(self):
        meta=shape('internalId',('demo/Id',),scope='internal_member_unannotated')
        self.assertIsNone(mangled_name_candidate(meta,values=VALUES))
        self.assertEqual(internal_member_base_candidate(meta,values=VALUES),'internalId-ZtHG-uU')
        plain=shape('internalPlain',('kotlin/Int',),result='kotlin/Int',scope='internal_member_unannotated',
                    jvm_signature_candidate_evidence='fir_builtin_projection')
        self.assertIsNone(mangled_name_candidate(plain,values=VALUES))
        self.assertEqual(internal_member_base_candidate(plain,values=VALUES),'internalPlain')

    def test_ineligible_and_generic_scope(self):
        for extra in ({'kotlin_mangling_scope':None}, {'kotlin_return_type':'demo/Unknown'},
                      {'kotlin_inherited_type_parameter_bounds':{'T':'kotlin/Any?'}},
                      {'kotlin_type_parameter_bounds':{'T':'kotlin/Any?'}}):
            self.assertIsNone(mangled_name_candidate(shape('direct',('demo/Id',),**extra),values=VALUES))
        self.assertIsNone(internal_member_base_candidate(shape('direct',('demo/Id',)),values=VALUES))

    def test_published_internal_member(self):
        meta=shape('published',('demo/Id',),scope='published_internal_member')
        self.assertEqual(mangled_name_candidate(meta,values=VALUES),'published-ZtHG-uU')
        self.assertIsNone(internal_member_base_candidate(meta,values=VALUES))
        plain=shape('plain',('kotlin/Int',),result='kotlin/Int',scope='published_internal_member',
                    jvm_signature_candidate_evidence='fir_builtin_projection')
        self.assertEqual(mangled_name_candidate(plain,values=VALUES),'plain')

    def test_published_top_level(self):
        meta=shape('publishedTop',('demo/Id',),scope='published_internal_top_level')
        self.assertEqual(mangled_name_candidate(meta,values=VALUES),'publishedTop-5zXfNuc')
        self.assertIsNone(internal_member_base_candidate(meta,values=VALUES))

    def test_ordinary_member_names(self):
        plain = shape('ordinary', ('kotlin/Int',), result='kotlin/Int',
                      jvm_signature_candidate_evidence='fir_builtin_projection')
        self.assertEqual(ordinary_name_candidate(plain, values=VALUES), 'ordinary')
        self.assertIsNone(ordinary_name_candidate(shape('returnOnly'), values=VALUES))
        self.assertIsNone(ordinary_name_candidate(dict(plain, kotlin_mangling_scope='internal_member_unannotated'), values=VALUES))
