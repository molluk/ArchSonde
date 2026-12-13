# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.jvm.kotlin_value import value_class_index
from archsonde.jvm.kotlin_type_mapper import signature_candidate, type_descriptor


def node(key, underlying, shape='value_class', arity=0):
    return dict(kind='class', kotlin_class_id=key, kotlin_symbol_name=key.replace('/', '.'),
                kotlin_symbol_evidence='fir_qualified_name', kotlin_class_shape=shape,
                kotlin_type_parameter_count=arity, kotlin_value_underlying_type=underlying)


class ValueClassTests(unittest.TestCase):
    def setUp(self):
        self.values = value_class_index([node('demo/Id','kotlin/Int'), node('demo/Text','kotlin/String'),
            node('demo/Maybe','kotlin/String?'), node('demo/NumberBox','kotlin/Int?')])

    def test_index(self):
        nodes = [node('demo/Outer.Nested','kotlin/Int'), node('demo/Id','kotlin/Int'),
                 node('demo/Id','kotlin/Int',shape='unsupported'), node('demo/Generic','T',arity=1),
                 node('kotlin/Bad','kotlin/Int'), node('demo/Bad','')]
        self.assertEqual(value_class_index(nodes), {'demo/Outer.Nested':('Ldemo/Outer$Nested;', 'kotlin/Int')})

    def test_boxing(self):
        for typ, expected in [('demo/Id','I'), ('demo/Id?','Ldemo/Id;'),
                              ('demo/Text','Ljava/lang/String;'), ('demo/Text?','Ljava/lang/String;'),
                              ('demo/Maybe','Ljava/lang/String;'), ('demo/Maybe?','Ldemo/Maybe;'),
                              ('demo/NumberBox','Ljava/lang/Integer;'), ('demo/NumberBox?','Ldemo/NumberBox;')]:
            with self.subTest(typ=typ):
                self.assertEqual(type_descriptor(typ,values=self.values),expected)
                self.assertEqual(type_descriptor(typ,values=self.values,returns=True),expected)

    def test_generic_positions_and_bounds(self):
        self.assertEqual(type_descriptor('kotlin/Array<demo/Id>',values=self.values),'[Ldemo/Id;')
        self.assertEqual(type_descriptor('kotlin/collections/List<demo/Id>',values=self.values),'Ljava/util/List;')
        self.assertIsNone(type_descriptor('T',bounds={'T':'demo/Id'},values=self.values))
        self.assertIsNone(type_descriptor('demo/Id'))

    def test_unsupported_underlying(self):
        for t in ('demo/Id','T','kotlin/Unit','kotlin/UInt','kotlin/Array<kotlin/String>'):
            with self.subTest(t=t):
                values=value_class_index([node('demo/Other',t)])
                self.assertIsNone(type_descriptor('demo/Other',values=values))
                self.assertIsNone(type_descriptor('demo/Other?',values=values))

    def test_signature_candidate(self):
        meta=dict(kotlin_type_evidence='fir_debug_rendering', kotlin_context_types=[],
                  kotlin_extension_receiver='demo/Id', kotlin_value_parameters=[],
                  kotlin_return_type='demo/Id', kotlin_is_suspend=False)
        self.assertEqual(signature_candidate(meta,values=self.values),'(I)I')
        meta['kotlin_is_suspend']=True
        self.assertEqual(signature_candidate(meta,values=self.values),'(ILkotlin/coroutines/Continuation;)Ljava/lang/Object;')
