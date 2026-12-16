# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.android_bundle_shape import bundle_fields, compare_shapes, valid_shape_op, MAX_BUNDLE_OP_CHARS


class NestedBundleShapeTests(unittest.TestCase):
    def test_decode(self):
        self.assertEqual(bundle_fields('bundle[a:bundle[id:long;name:string];z:int]'),
                         {'a':{'id':'long','name':'string'},'z':'int'})
        self.assertEqual(bundle_fields('bundle[a:bundle[]]'),{'a':{}})
        self.assertIsNone(bundle_fields('bundle'))
        self.assertEqual(bundle_fields('bundle[]'),{})

    def test_direction(self):
        writer='bundle[a:bundle[id:long;name:string];z:int]'
        reader='bundle[a:bundle[id:long]]'
        self.assertEqual(compare_shapes(writer,reader),'matching_sequence')
        self.assertEqual(compare_shapes(reader,writer),'sequence_mismatch')
        self.assertEqual(compare_shapes(writer,'bundle[a:bundle[id:int]]'),'sequence_mismatch')
        self.assertEqual(compare_shapes(writer,'bundle[a:bundle[missing:int]]'),'sequence_mismatch')
        self.assertEqual(compare_shapes(writer,'bundle[a:string]'),'sequence_mismatch')
        self.assertEqual(compare_shapes(writer,'bundle[a:bundle[]]'),'matching_sequence')
        self.assertEqual(compare_shapes(writer,'bundle'),'partial_evidence')
        self.assertEqual(compare_shapes('bundle',reader),'partial_evidence')
        self.assertEqual(compare_shapes('bundle','bundle'),'matching_sequence')
        self.assertEqual(compare_shapes('int,'+writer,'int,'+reader),'matching_sequence')

    def test_invalid(self):
        for op in ('bundle[a:bundle[b:bundle[]]]','bundle[a:bundle[b:int;b:long]]',
                   'bundle[a:bundle[z:int;a:int]]','bundle[a:bundle[b:int];a:int]',
                   'bundle[a:bundle]', 'bundle[a:bundle[b:int]', 'bundle[a:bundle[b:int]]x',
                   'bundle[a:bundle[b:int];]', 'bundle[a:bundle[b:int;]]','bundle[a:bundle[,]]',
                   'bundle[a:bundle[b:parcelable]]','bundle[a:bundle[bad key:int]]'):
            with self.subTest(op=op):
                with self.assertRaises(ValueError):bundle_fields(op)
                self.assertFalse(valid_shape_op(op,{'bundle'}))

    def test_budget(self):
        keys=';'.join(('k'+str(i)).ljust(64,'x')+':boolean_array' for i in range(7))
        op='bundle['+'a'*64+':bundle['+keys+']]'
        self.assertLessEqual(len(op),MAX_BUNDLE_OP_CHARS)
        self.assertTrue(valid_shape_op(op,{'bundle'}))
        self.assertFalse(valid_shape_op(op[:-1]+';z:int]',{'bundle'}))
        self.assertFalse(valid_shape_op('bundle['+'a'*65+':int]',{'bundle'}))

    def test_flat_compatibility(self):
        self.assertEqual(bundle_fields('bundle[id:long;name:string]'),{'id':'long','name':'string'})
        self.assertEqual(compare_shapes('bundle[id:long;name:string]','bundle[id:long]'),'matching_sequence')
        self.assertEqual(compare_shapes('bundle[]','bundle[id:int]'),'sequence_mismatch')


    def test_typed_object_is_nominal_evidence_only(self):
        op='typed_object[Ldemo/Item;]'
        self.assertTrue(valid_shape_op(op,{'typed_object'}))
        self.assertFalse(valid_shape_op(op,{'bundle'}))
        self.assertFalse(valid_shape_op('typed_object',{'typed_object'}))
        self.assertEqual(compare_shapes(op,op),'partial_evidence')
        self.assertEqual(compare_shapes('int,'+op,'int,'+op),'partial_evidence')
        self.assertEqual(compare_shapes(op,'typed_object[Ldemo/Other;]'),'sequence_mismatch')
        self.assertEqual(compare_shapes(op,'bundle'),'sequence_mismatch')
        self.assertEqual(compare_shapes(op+',long',op+',int'),'sequence_mismatch')

    def test_typed_object_descriptor_validation(self):
        self.assertTrue(valid_shape_op('typed_object[Ldemo/Outer$Inner;]',{'typed_object'}))
        for op in ('typed_object[demo.Item]','typed_object[Ljava/lang/String;]x',
                   'typed_object[[Ldemo/Item;]','typed_object[Ldemo//Item;]',
                   'typed_object[Ldemo/Item<T>;]','typed_object[L'+'x'*254+';]'):
            with self.subTest(op=op):
                self.assertFalse(valid_shape_op(op,{'typed_object'}))
