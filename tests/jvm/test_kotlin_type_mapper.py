# SPDX-License-Identifier: GPL-3.0-only
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from archsonde.jvm.kotlin_type_mapper import type_descriptor, signature_candidate


def shape(result='kotlin/Unit', params=(), receiver=None, suspend=False, contexts=()):
    return dict(kotlin_type_evidence='fir_debug_rendering', kotlin_return_type=result,
                kotlin_value_parameters=[dict(type=p, vararg=v) for p, v in params],
                kotlin_extension_receiver=receiver, kotlin_is_suspend=suspend,
                kotlin_context_types=list(contexts))


class TypeMapperTests(unittest.TestCase):
    def test_primitives_and_boxing(self):
        for name, d, wrapper in [('Int','I','Integer'), ('Long','J','Long'), ('Boolean','Z','Boolean'),
                                 ('Byte','B','Byte'), ('Char','C','Character'), ('Short','S','Short'),
                                 ('Float','F','Float'), ('Double','D','Double')]:
            with self.subTest(name=name):
                self.assertEqual(type_descriptor('kotlin/'+name), d)
                self.assertEqual(type_descriptor('kotlin/'+name+'?'), 'Ljava/lang/'+wrapper+';')
                self.assertEqual(type_descriptor('kotlin/'+name, boxed=True), 'Ljava/lang/'+wrapper+';')
                self.assertEqual(type_descriptor('kotlin/'+name+'Array?'), '['+d)

    def test_unit_and_reference(self):
        self.assertEqual(type_descriptor('kotlin/Unit', returns=True), 'V')
        self.assertEqual(type_descriptor('kotlin/Unit'), 'Lkotlin/Unit;')
        self.assertEqual(type_descriptor('kotlin/Unit?', returns=True), 'Lkotlin/Unit;')
        self.assertEqual(type_descriptor('kotlin/String?'), 'Ljava/lang/String;')
        self.assertEqual(type_descriptor('kotlin/Any'), 'Ljava/lang/Object;')

    def test_arrays_and_collections(self):
        for typ, expected in [('kotlin/Array<kotlin/Int>', '[Ljava/lang/Integer;'),
                              ('kotlin/Array<kotlin/IntArray>', '[[I'),
                              ('kotlin/Array<kotlin/Array<kotlin/String?>>?', '[[Ljava/lang/String;'),
                              ('kotlin/collections/List<kotlin/String>', 'Ljava/util/List;'),
                              ('kotlin/collections/MutableMap<kotlin/String, kotlin/Int?>', 'Ljava/util/Map;')]:
            with self.subTest(typ=typ): self.assertEqual(type_descriptor(typ), expected)

    def test_unsupported_types(self):
        for typ in ('T','demo/Value','kotlin/UInt','kotlin/Nothing','kotlin/String!',
                    'kotlin/Array<*>','kotlin/Array<out kotlin/Int>', 'kotlin/collections/List<demo/Value>',
                    'kotlin/collections/Map<kotlin/Int>', 'kotlin/Array<kotlin/Int,>',
                    'kotlin/Array<kotlin/Int>>','kotlin/Int??','kotlin/Int\n',
                    'kotlin/Array<'*20+'kotlin/Int'+'>'*20):
            with self.subTest(typ=typ): self.assertIsNone(type_descriptor(typ))

    def test_function_shape(self):
        self.assertEqual(signature_candidate(shape('kotlin/String?', [('kotlin/Int',False)], 'kotlin/String')), '(Ljava/lang/String;I)Ljava/lang/String;')
        self.assertEqual(signature_candidate(shape(params=[('kotlin/IntArray',True)])), '([I)V')
        self.assertEqual(signature_candidate(shape('kotlin/Int', [('kotlin/Long',False)], suspend=True)), '(JLkotlin/coroutines/Continuation;)Ljava/lang/Object;')
        self.assertEqual(signature_candidate(shape()), '()V')

    def test_unknown_shape_and_limits(self):
        meta = shape(); del meta['kotlin_is_suspend']
        self.assertIsNone(signature_candidate(meta))
        self.assertIsNone(signature_candidate(shape(contexts=['kotlin/String'])))
        self.assertIsNone(signature_candidate(shape(params=[('kotlin/Int',True)])))
        self.assertIsNone(signature_candidate(shape('demo/Value')))
        self.assertIsNone(signature_candidate(shape(params=[('kotlin/Long',False)]*128)))
        self.assertIsNotNone(signature_candidate(shape(params=[('kotlin/Long',False)]*127)))

    @unittest.skipUnless(shutil.which('kotlinc') and shutil.which('javap'), 'Kotlin and JDK required')
    def test_actual_bytecode_descriptors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root/'Fixture.kt'; classes = root/'classes'
            source.write_text('''package demo
fun primitive(x: Int, y: Long): Boolean = true
fun boxed(x: Int?): Long? = null
fun arrays(x: Array<Int>, y: IntArray): Array<IntArray> = emptyArray()
fun list(x: List<String>): Map<String, Int> = emptyMap()
fun String.ext(x: Int): String? = null
suspend fun suspended(x: Long): Int = 1
fun variable(vararg x: Int) {}
fun unit(x: Unit): Unit {}
''', encoding='utf-8')
            subprocess.run(['kotlinc',str(source),'-d',str(classes)], check=True, capture_output=True, timeout=60)
            output = subprocess.run(['javap','-s','-classpath',str(classes),'demo.FixtureKt'], check=True, capture_output=True, text=True, timeout=20).stdout
            actual = {}
            method = None
            for line in output.splitlines():
                if '(' in line and 'descriptor:' not in line:
                    method = line.split('(',1)[0].split()[-1]
                elif 'descriptor:' in line and method:
                    actual[method] = line.split('descriptor:',1)[1].strip()
                    method = None
            cases = {
                'primitive': shape('kotlin/Boolean',[('kotlin/Int',False),('kotlin/Long',False)]),
                'boxed': shape('kotlin/Long?',[('kotlin/Int?',False)]),
                'arrays': shape('kotlin/Array<kotlin/IntArray>',[('kotlin/Array<kotlin/Int>',False),('kotlin/IntArray',False)]),
                'list': shape('kotlin/collections/Map<kotlin/String, kotlin/Int>',[('kotlin/collections/List<kotlin/String>',False)]),
                'ext': shape('kotlin/String?',[('kotlin/Int',False)],receiver='kotlin/String'),
                'suspended': shape('kotlin/Int',[('kotlin/Long',False)],suspend=True),
                'variable': shape(params=[('kotlin/IntArray',True)]),
                'unit': shape(params=[('kotlin/Unit',False)]),
            }
            for name, meta in cases.items():
                with self.subTest(name=name): self.assertEqual(signature_candidate(meta), actual[name])


class SourceClassMapperTests(unittest.TestCase):
    @staticmethod
    def node(class_id, shape='reference', **extra):
        return dict(kind='class', kotlin_symbol_name=class_id.replace('/', '.'),
                    kotlin_symbol_evidence='fir_qualified_name', kotlin_class_id=class_id,
                    kotlin_class_shape=shape, **extra)

    def test_source_class_index(self):
        from archsonde.jvm.kotlin_type_mapper import source_class_index
        nodes = [self.node('demo/Player'), self.node('demo/Outer.Nested'), self.node('demo/Outer.Inner'),
                 self.node('Root'), self.node('demo/Id', 'unsupported'), self.node('demo/Generic', 'unsupported'),
                 self.node('demo/Weird$Nested'), self.node('demo/Duplicate'), self.node('demo/Duplicate', 'unsupported'),
                 self.node('kotlin/Unsafe'), dict(self.node('demo/Wrong'), kotlin_symbol_name='wrong')]
        index = source_class_index(nodes)
        self.assertEqual(index, {'demo/Player':'Ldemo/Player;', 'demo/Outer.Nested':'Ldemo/Outer$Nested;',
                                 'demo/Outer.Inner':'Ldemo/Outer$Inner;', 'Root':'LRoot;'})
        self.assertEqual(type_descriptor('demo/Outer.Nested?', classes=index), 'Ldemo/Outer$Nested;')
        self.assertIsNone(type_descriptor('demo/Unknown', classes=index))
        self.assertIsNone(type_descriptor('demo/Id', classes=index))
        self.assertIsNone(type_descriptor('demo/Generic<kotlin/String>', classes=index))

    def test_class_signatures(self):
        from archsonde.jvm.kotlin_type_mapper import source_class_index
        index = source_class_index([self.node('demo/Player'), self.node('demo/Outer.Nested')])
        self.assertEqual(signature_candidate(shape('demo/Player?', [('demo/Outer.Nested',False)]), classes=index),
                         '(Ldemo/Outer$Nested;)Ldemo/Player;')
        self.assertEqual(signature_candidate(shape('kotlin/collections/List<demo/Player>',
                         [('kotlin/Array<demo/Outer.Nested>',False)]), classes=index),
                         '([Ldemo/Outer$Nested;)Ljava/util/List;')
        self.assertIsNone(signature_candidate(shape('demo/Player')))
        self.assertIsNone(signature_candidate(shape('demo/Other', [('demo/Player',False)]), classes=index))
