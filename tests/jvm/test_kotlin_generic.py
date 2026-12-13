# SPDX-License-Identifier: GPL-3.0-only
import unittest
import base64
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from archsonde.jvm.kotlin_protocol import helper_records, fir_type_metadata
from archsonde.jvm.kotlin_generic import generic_class_index, parse_type_parameter_tag
from archsonde.jvm.kotlin_type_mapper import signature_candidate, type_descriptor


def node(key, arity=1, shape='generic_reference'):
    return dict(kind='class', kotlin_symbol_name=key.replace('/', '.'),
                kotlin_symbol_evidence='fir_qualified_name', kotlin_class_id=key,
                kotlin_class_shape=shape, kotlin_type_parameter_count=arity)


def shape(result, param, bounds=None):
    return dict(kotlin_type_evidence='fir_debug_rendering', kotlin_return_type=result,
                kotlin_value_parameters=[dict(type=param,vararg=False)],
                kotlin_extension_receiver=None, kotlin_is_suspend=False, kotlin_context_types=[],
                kotlin_type_parameter_bounds=bounds or {})


class GenericTests(unittest.TestCase):
    def test_index_and_ambiguity(self):
        index = generic_class_index([node('demo/Box'), node('demo/Outer.Nested'),
            node('demo/Id',shape='unsupported'), node('demo/Duplicate'), node('demo/Duplicate',shape='reference'),
            node('demo/Invalid',arity=0), node('demo/Bad',arity=True), node('java/Bad')])
        self.assertEqual(index, {'demo/Box':('Ldemo/Box;',1), 'demo/Outer.Nested':('Ldemo/Outer$Nested;',1)})

    def test_generic_class_arguments(self):
        index = generic_class_index([node('demo/Box')])
        for typ, expected in [('demo/Box<kotlin/Int>','Ldemo/Box;'), ('demo/Box<*>?','Ldemo/Box;'),
                              ('kotlin/Array<demo/Box<kotlin/String>>','[Ldemo/Box;')]:
            self.assertEqual(type_descriptor(typ,generic_classes=index), expected)
        for typ in ('demo/Box','demo/Box<T>','demo/Box<demo/Unknown>','demo/Box<kotlin/Int,kotlin/Long>'):
            self.assertIsNone(type_descriptor(typ,generic_classes=index))

    def test_single_bound(self):
        for bound, desc in [('kotlin/Any?','Ljava/lang/Object;'), ('kotlin/Number','Ljava/lang/Number;'),
                            ('kotlin/CharSequence','Ljava/lang/CharSequence;')]:
            meta = shape('T?','T',{'T':bound})
            self.assertIsNone(signature_candidate(meta))
            self.assertEqual(signature_candidate(meta,use_bounds=True),'('+desc+')'+desc)
        self.assertEqual(signature_candidate(shape('T?','kotlin/Array<T>',{'T':'kotlin/CharSequence'}),use_bounds=True),
                         '([Ljava/lang/CharSequence;)Ljava/lang/CharSequence;')

    def test_reject_unsupported_bound(self):
        for bound in ('kotlin/Int','kotlin/Int?','kotlin/Unit','kotlin/Array<kotlin/Int>', 'T','U','demo/Unknown'):
            self.assertIsNone(signature_candidate(shape('T','T',{'T':bound,'U':'kotlin/Any?'}),use_bounds=True))

    def test_type_parameter_tag(self):
        self.assertEqual(parse_type_parameter_tag('type_parameter:T'),'T')
        self.assertIsNone(parse_type_parameter_tag('value'))
        for tag in ('type_parameter:', 'type_parameter:T!','type_parameter:'+'a'*256):
            with self.assertRaises(ValueError): parse_type_parameter_tag(tag)

    def test_generic_protocol(self):
        def parse(*records):
            lines = ['\t'.join(base64.b64encode(v.encode()).decode() for v in row) + '\n'
                     for row in records]
            return list(helper_records(lines, '2.2.20', fir=True))
        clean = ('coverage','clean','2.2.20')
        klass = ('class','kt:A.kt:0','Box','A.kt','1','file:A.kt','','demo.Box','demo/Box','generic_reference')
        self.assertEqual(parse(clean, (*klass,'1'))[-1][-1], '1')
        for count in ('0','256','01','-1',''):
            with self.assertRaises(ValueError): parse(clean, (*klass,count))
        with self.assertRaises(ValueError): parse(clean, klass)
        method = ('method','kt:A.kt:2','run','A.kt','1','file:A.kt','','','','','demo.run',
                  'T','regular','function_kind')
        row = (*method,'kotlin/Any?','type_parameter:T','','type_parameter:U','T','value')
        self.assertEqual(fir_type_metadata(parse(clean,row)[-1],'2.2.20')['kotlin_type_parameter_bounds'],
                         {'T':'kotlin/Any?','U':''})
        for extra in (('T','value','kotlin/Any?','type_parameter:T'),
                      ('kotlin/Any?','type_parameter:T','kotlin/Number','type_parameter:T'),
                      ('x\ny','type_parameter:T'), ('','type_parameter:')):
            with self.assertRaises(ValueError): parse(clean,(*method,*extra))
        with self.assertRaises(ValueError): parse(('coverage','partial','2.2.20'),row)

    @unittest.skipUnless(shutil.which('kotlinc') and shutil.which('java') and shutil.which('javap'),
                         'Local Kotlin and JDK required')
    def test_fir_erasure_against_bytecode(self):
        home = Path(shutil.which('kotlinc')).resolve().parent.parent
        marker = home/'build.txt'
        if not marker.is_file() or not marker.read_text().strip().startswith('1.9.0'):
            self.skipTest('Pinned Kotlin 1.9.0 required')
        jars = [home/'lib'/name for name in ('kotlin-compiler.jar','kotlin-stdlib.jar','kotlin-reflect.jar',
                                            'trove4j.jar','annotations-13.0.jar','kotlin-script-runtime.jar')]
        if not all(p.is_file() for p in jars): self.skipTest('Pinned compiler jars required')
        helper = Path(__file__).resolve().parents[2]/'archsonde/jvm/KotlinFirGraph.java'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); snapshot = root/'snapshot'; snapshot.mkdir(); source = snapshot/'Fixture.kt'
            source.write_text('''package demo
class Box<T>
class Outer<T> { class Nested<T>; inner class Inner<T> }
interface Api<T>
@JvmInline value class Id<T>(val raw: T)
fun concrete(x: Box<String>): Box<Int> = Box()
fun nested(x: Outer.Nested<String>): Api<Int>? = null
fun <T> identity(x:T):T = x
fun <T: Number> numeric(x:T):T = x
fun <T: CharSequence> arr(x:Array<T>):T? = null
fun <T: Int> boxed(x:T):T = x
fun <T> generic(x:Box<T>):Box<T> = x
fun <T: CharSequence> bounded(x: T): Box<T> = Box()
fun <T> star(x: Box<*>): Box<*> = x
''', encoding='utf-8')
            files = root/'files.txt'; files.write_text('Fixture.kt\n')
            cp = root/'cp.txt'; cp.write_text(str(jars[1])+'\n')
            java = root/'java.txt'; java.touch()
            output = subprocess.run(['java','-Xmx512m','--class-path',os.pathsep.join(map(str,jars)),
                str(helper),str(snapshot),str(files),str(cp),str(java)], cwd=root, check=True,
                capture_output=True,text=True,timeout=120).stdout
            rows = list(helper_records(output.splitlines(),'1.9.0',fir=True))
            self.assertEqual(rows[0], ['coverage','clean','1.9.0'])
            index = generic_class_index([node(r[8],int(r[10]),r[9]) for r in rows if r[0]=='class' and len(r)>=11])
            self.assertNotIn('demo/Id',index); self.assertNotIn('demo/Outer.Inner',index)
            self.assertFalse(list(snapshot.rglob('*.class')))
            classes = root/'classes'
            subprocess.run(['kotlinc',str(source),'-d',str(classes)],check=True,capture_output=True,timeout=60)
            bytecode = subprocess.run(['javap','-s','-classpath',str(classes),'demo.FixtureKt'],check=True,
                                      capture_output=True,text=True,timeout=20).stdout
            actual = {}; method = None
            for line in bytecode.splitlines():
                if '(' in line and 'descriptor:' not in line: method = line.split('(',1)[0].split()[-1]
                elif 'descriptor:' in line and method:
                    actual[method] = line.split('descriptor:',1)[1].strip(); method = None
            checked = set()
            for r in rows:
                if r[0] != 'method' or len(r) < 12: continue
                with self.subTest(method=r[2]):
                    candidate = signature_candidate(fir_type_metadata(r,'1.9.0'),generic_classes=index,use_bounds=True)
                    if r[2] == 'boxed':
                        self.assertIsNone(candidate)
                    else:
                        self.assertEqual(candidate,actual[r[2]]); checked.add(r[2])
            self.assertEqual(checked,{'concrete','nested','identity','numeric','arr','generic','bounded','star'})
