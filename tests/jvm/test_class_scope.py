# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.jvm.kotlin_generic import class_parameter_bounds, scoped_methods


def klass(key, count=0, bounds=None, shape='generic_reference'):
    n = dict(id=key, kind='class', kotlin_class_shape=shape, kotlin_type_parameter_count=count)
    if bounds is not None:
        n['kotlin_class_type_parameter_bounds'] = bounds
    return n


def method(key, bounds=None):
    n = dict(id=key, kind='method')
    if bounds is not None:
        n['kotlin_type_parameter_bounds'] = bounds
    return n


def scopes(nodes, pairs):
    edges = [dict(source=a, target=b, kind='contains') for a, b in pairs]
    return {n['id']: (effective, inherited) for n, effective, inherited in scoped_methods(nodes, edges)}


class ClassScopeTests(unittest.TestCase):
    def test_class_parameter_record(self):
        base = ['class','id','Box','A.kt','1','file:A.kt','','demo.Box','demo/Box','generic_reference','2']
        self.assertIsNone(class_parameter_bounds(base))
        self.assertEqual(class_parameter_bounds(base+['kotlin/Number','type_parameter:T','','type_parameter:U']),
                         {'T':'kotlin/Number','U':''})
        for tail in (['kotlin/Number','type_parameter:T'],
                     ['kotlin/Number','type_parameter:T','','type_parameter:T'],
                     ['kotlin/Number','value','','type_parameter:U'],
                     ['bad\n','type_parameter:T','','type_parameter:U']):
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                class_parameter_bounds(base+tail)

    def test_shadowing_and_mixed_scope(self):
        cls = klass('box', 2, {'T':'kotlin/Number','U':'kotlin/Any?'})
        shadow = method('shadow', {'T':'kotlin/CharSequence'})
        result = scopes([cls,method('copy'),shadow,method('mixed',{'V':'kotlin/String'})],
                        [('box','copy'),('box','shadow'),('box','mixed')])
        self.assertEqual(result['copy'][0]['kotlin_type_parameter_bounds'], cls['kotlin_class_type_parameter_bounds'])
        self.assertEqual(result['shadow'][0]['kotlin_type_parameter_bounds'], {'T':'','U':'kotlin/Any?'})
        self.assertEqual(result['mixed'][0]['kotlin_type_parameter_bounds'], {'T':'kotlin/Number','U':'kotlin/Any?','V':'kotlin/String'})
        self.assertEqual(shadow['kotlin_type_parameter_bounds'], {'T':'kotlin/CharSequence'})

    def test_legacy_and_nested_excluded(self):
        nodes = [klass('old',1),method('old_method'),klass('box',1,{'T':'kotlin/Number'}),
                 method('copy'),klass('nested',0,shape='reference'),method('nested_method'),
                 klass('value',0,shape='unsupported'),method('value_method'),method('top')]
        result = scopes(nodes,[('old','old_method'),('box','copy'),('box','nested'),('nested','nested_method'),('value','value_method')])
        self.assertEqual(set(result), {'copy','top'})
        self.assertIsNone(result['top'][1])

    def test_unknown_bound_shadows_class(self):
        result = scopes([klass('box',1,{'T':'kotlin/Number'}),method('shadow',{'T':''})], [('box','shadow')])
        self.assertEqual(result['shadow'][0]['kotlin_type_parameter_bounds'], {'T':''})

    def test_same_erasure_bound_is_preserved(self):
        result = scopes([klass('box',1,{'T':'kotlin/Number'}),
                         method('shadow',{'T':'kotlin/Number'})], [('box','shadow')])
        self.assertEqual(result['shadow'][0]['kotlin_type_parameter_bounds'], {'T':'kotlin/Number'})
