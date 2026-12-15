# SPDX-License-Identifier: GPL-3.0-only
"""Приёмка только на явно выбранной локальной дистрибуции Kotlin 2.2.20."""
import os
from pathlib import Path
import tempfile
import unittest
from archsonde.jvm.kotlin import kotlin_graph


@unittest.skipUnless(os.getenv('ARCHSONDE_K2_HOME'), 'Explicit local Kotlin 2.2.20 required')
class K2PreviewAcceptanceTests(unittest.TestCase):
    def test_overloads_and_cross_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'A.kt').write_text('fun play(x: Int) {}\nfun play(x: Long) {}\n')
            (root/'B.kt').write_text('fun run() { play(1) }\n')
            graph=kotlin_graph(root,kotlin_home=os.environ['ARCHSONDE_K2_HOME'],k2_preview=True)
            self.assertEqual(graph['compiler_version'],'2.2.20')
            self.assertEqual(graph['compiler_frontend'],'k2_2_2_20_preview')
            self.assertTrue(graph['compiler_clean'],graph['diagnostics'])
            nodes={n['id']:n for n in graph['nodes']}
            call=next(e for e in graph['edges'] if e['kind']=='calls')
            self.assertEqual((nodes[call['target']]['path'],nodes[call['target']]['line']),('A.kt',1))
            overloads = [n for n in nodes.values() if n['kind'] == 'method' and n['name'] == 'play']
            self.assertEqual(len({n['id'] for n in overloads}), 2)
            self.assertEqual({n['kotlin_symbol_name'] for n in overloads}, {'play'})
            self.assertTrue(all(n['kotlin_symbol_evidence'] == 'fir_qualified_name' for n in overloads))
            self.assertFalse(any(n.get('jvm_identity_evidence') for n in overloads))
            self.assertFalse(list(root.rglob('*.class')))

    def test_partial_and_nested_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'A.kt').write_text('fun target() {}\nfun run() { target(); missing(); val f = { target() } }\n')
            graph=kotlin_graph(root,kotlin_home=os.environ['ARCHSONDE_K2_HOME'],k2_preview=True)
            self.assertFalse(graph['compiler_clean'])
            self.assertTrue(any(d.get('code') == 'UNRESOLVED_REFERENCE' and d.get('path') == 'A.kt'
                                and d.get('line') == 2 for d in graph['diagnostics']), graph['diagnostics'])
            self.assertEqual(sum(e['kind']=='candidate_call' for e in graph['edges']),1)
            self.assertEqual(sum(e['kind']=='unresolved_call' for e in graph['edges']),1)

    def test_java_source_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'demo').mkdir()
            (root/'demo/SDK.java').write_text(
                'package demo; public class SDK { public static void play() {} }',
                encoding='utf-8')
            (root/'App.kt').write_text('package demo\nfun run() { SDK.play() }\n', encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True)
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            nodes = {n['id']: n for n in graph['nodes']}
            calls = [e for e in graph['edges'] if e.get('resolution') == 'unindexed_target']
            self.assertTrue(any(nodes[e['target']]['name'] == 'demo.SDK.play' for e in calls))
            self.assertFalse(any(n.get('jvm_identity_evidence') for n in graph['nodes']))
            self.assertFalse(list(root.rglob('*.class')))

    def test_variant_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'settings.gradle').write_text("include ':app'", encoding='utf-8')
            (root/'app').mkdir()
            (root/'app/build.gradle').write_text('android { buildTypes { debug {}; release {} } }', encoding='utf-8')
            for rel, code in [
                ('app/src/main/kotlin/A.kt', 'fun run() { target() }'),
                ('app/src/debug/kotlin/B.kt', 'fun target() {}'),
                ('app/src/release/kotlin/B.kt', 'fun target() { missing() }'),
            ]:
                path = root/rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(code, encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True,
                                 source_module=':app', source_variant='debug')
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            self.assertEqual({n['path'] for n in graph['nodes'] if n['kind'] == 'file'},
                             {'app/src/main/kotlin/A.kt', 'app/src/debug/kotlin/B.kt'})
            nodes = {n['id']: n for n in graph['nodes']}
            call = next(e for e in graph['edges'] if e['kind'] == 'calls')
            self.assertEqual(nodes[call['target']]['path'], 'app/src/debug/kotlin/B.kt')
            self.assertFalse(list(root.rglob('*.class')))

    def test_fir_value_parameter_and_return_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/'A.kt'
            source.write_text('package demo\nclass Player {\n'
                              'fun play(x: Int): String? = null\n'
                              'fun play(x: Long): String = x.toString()\n'
                              'fun run() { play(1) }\n'
                              'fun words(vararg values: String): List<String> = values.toList()\n'
                              'fun zero() = 1\n}\n', encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True)
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            methods = [n for n in graph['nodes'] if n['kind'] == 'method']
            plays = sorted((n for n in methods if n['name'] == 'play'), key=lambda n: n['line'])
            self.assertEqual(len(plays), 2)
            self.assertTrue(plays[0]['kotlin_value_parameters'][0]['type'].endswith('Int'))
            self.assertTrue(plays[1]['kotlin_value_parameters'][0]['type'].endswith('Long'))
            self.assertTrue(plays[0]['kotlin_return_type'].endswith('String?'))
            self.assertTrue(plays[1]['kotlin_return_type'].endswith('String'))
            words = next(n for n in methods if n['name'] == 'words')
            self.assertTrue(words['kotlin_value_parameters'][0]['vararg'])
            self.assertIn('List', words['kotlin_return_type'])
            self.assertIn('String', words['kotlin_return_type'])
            zero = next(n for n in methods if n['name'] == 'zero')
            self.assertEqual(zero['kotlin_value_parameters'], [])
            self.assertTrue(zero['kotlin_return_type'].endswith('Int'))
            self.assertTrue(all(n['kotlin_type_evidence'] == 'fir_debug_rendering' for n in methods))
            self.assertFalse(any(n.get('jvm_identity_evidence') for n in methods))
            self.assertTrue(any(e['kind'] == 'calls' and e['target'] == plays[0]['id'] for e in graph['edges']))
            source.write_text(source.read_text(encoding='utf-8') + '\nfun bad(): MissingType = missing()\n', encoding='utf-8')
            partial = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True)
            self.assertFalse(partial['compiler_clean'])
            self.assertFalse(any('kotlin_return_type' in n or 'kotlin_value_parameters' in n for n in partial['nodes']))
            self.assertFalse(any('jvm_signature_candidate' in n for n in partial['nodes']))
            self.assertTrue(any(e['kind'] == 'candidate_call' for e in partial['edges']))
            self.assertFalse(list(root.rglob('*.class')))

    def test_fir_extension_and_suspend_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'A.kt').write_text(
                'package demo\nclass Player {\n'
                'fun String.play(x: Int): String = this + x\n'
                'suspend fun String?.load(): Int = this?.length ?: 0\n'
                'fun run(): String = "a".play(1)\n}\n'
                'fun Int.play(x: Int): Int = this + x\n'
                'suspend fun fetch(): String? = null\n', encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True)
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            methods = {n['kotlin_symbol_name']: n for n in graph['nodes'] if n['kind'] == 'method'}
            self.assertTrue(methods['demo.Player.play']['kotlin_extension_receiver'].endswith('String'))
            self.assertTrue(methods['demo.play']['kotlin_extension_receiver'].endswith('Int'))
            load = methods['demo.Player.load']
            self.assertTrue(load['kotlin_is_suspend'])
            self.assertTrue(load['kotlin_extension_receiver'].endswith('String?'))
            self.assertEqual(load['kotlin_value_parameters'], [])
            self.assertTrue(methods['demo.fetch']['kotlin_is_suspend'])
            self.assertIsNone(methods['demo.fetch']['kotlin_extension_receiver'])
            self.assertFalse(methods['demo.Player.run']['kotlin_is_suspend'])
            self.assertTrue(all(n['kotlin_context_types'] == [] for n in methods.values()))
            self.assertTrue(all(n['kotlin_context_kind'] == 'parameter' for n in methods.values()))
            self.assertTrue(any(e['kind'] == 'calls' and e['target'] == methods['demo.Player.play']['id']
                                for e in graph['edges']))
            self.assertEqual(methods['demo.Player.play']['jvm_signature_candidate'], '(Ljava/lang/String;I)Ljava/lang/String;')
            self.assertEqual(load['jvm_signature_candidate'], '(Ljava/lang/String;Lkotlin/coroutines/Continuation;)Ljava/lang/Object;')
            self.assertTrue(all(n['jvm_signature_candidate_evidence'] == 'fir_builtin_projection' for n in methods.values()))
            self.assertFalse(any('jvm_signature' in n or 'jvm_descriptor' in n for n in methods.values()))
            self.assertFalse(any('jvm_identity_evidence' in n for n in methods.values()))
            self.assertFalse(list(root.rglob('*.class')))

    def test_fir_source_class_signature_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Methods are read before declarations in the other file.
            (root/'A.kt').write_text(
                'package demo\nfun convert(x: Player, y: Outer.Nested?): Outer.Inner? = null\n'
                'fun arrays(x: Array<Outer.Nested>): List<Player> = emptyList()\n'
                'fun Api.ext(x: Singleton): Player? = null\n'
                'fun excluded(x: Id): Id = x\n'
                'fun generic(x: Generic<String>): Generic<String> = x\n'
                'fun <T> identity(x: T): T = x\n'
                'fun <T: Number> numeric(x: T): T = x\n'
                'fun <T: CharSequence> boundedArray(x: Array<T>): T? = null\n'
                'fun <T> multiple(x: T): T where T: CharSequence, T: Comparable<T> = x\n', encoding='utf-8')
            (root/'Z.kt').write_text(
                'package demo\nclass Player\nclass Outer { class Nested; inner class Inner }\n'
                'interface Api\nobject Singleton\n@JvmInline value class Id(val raw: Int)\n'
                'class Generic<T> { fun scoped(x: T): T = x }\n', encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True)
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            methods = {n['name']: n for n in graph['nodes'] if n['kind'] == 'method'}
            classes = {n['kotlin_class_id']: n for n in graph['nodes'] if n['kind'] == 'class'}
            self.assertEqual(classes['demo/Outer.Nested']['kotlin_class_shape'], 'reference')
            self.assertEqual(classes['demo/Id']['kotlin_class_shape'], 'value_class')
            self.assertEqual(classes['demo/Id']['kotlin_value_underlying_type'], 'kotlin/Int')
            self.assertEqual(classes['demo/Generic']['kotlin_class_shape'], 'generic_reference')
            self.assertEqual(classes['demo/Generic']['kotlin_type_parameter_count'], 1)
            expected = {
                'convert': '(Ldemo/Player;Ldemo/Outer$Nested;)Ldemo/Outer$Inner;',
                'arrays': '([Ldemo/Outer$Nested;)Ljava/util/List;',
                'ext': '(Ldemo/Api;Ldemo/Singleton;)Ldemo/Player;',
            }
            for name, signature in expected.items():
                self.assertEqual(methods[name]['jvm_signature_candidate'], signature)
                self.assertEqual(methods[name]['jvm_signature_candidate_evidence'], 'fir_source_class_projection')
            generic_expected = {
                'generic': '(Ldemo/Generic;)Ldemo/Generic;',
                'identity': '(Ljava/lang/Object;)Ljava/lang/Object;',
                'numeric': '(Ljava/lang/Number;)Ljava/lang/Number;',
                'boundedArray': '([Ljava/lang/CharSequence;)Ljava/lang/CharSequence;',
            }
            for name, signature in generic_expected.items():
                self.assertEqual(methods[name]['jvm_signature_candidate'], signature)
                self.assertEqual(methods[name]['jvm_signature_candidate_evidence'], 'fir_generic_erasure_projection')
            self.assertEqual(methods['identity']['kotlin_type_parameter_bounds'], {'T': 'kotlin/Any?'})
            self.assertEqual(methods['scoped']['jvm_signature_candidate'], '(Ljava/lang/Object;)Ljava/lang/Object;')
            self.assertEqual(methods['scoped']['kotlin_inherited_type_parameter_bounds'], {'T':'kotlin/Any?'})
            self.assertEqual(methods['multiple']['jvm_signature_candidate'], '(Ljava/lang/CharSequence;)Ljava/lang/CharSequence;')
            self.assertEqual(methods['excluded']['jvm_signature_candidate'], '(I)I')
            self.assertEqual(methods['excluded']['jvm_signature_candidate_evidence'], 'fir_value_class_projection')
            self.assertFalse(any('jvm_identity_evidence' in n for n in graph['nodes']))
            self.assertFalse(list(root.rglob('*.class')))

    def test_fir_class_scope_and_shadowing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'Fixture.kt').write_text(
                'package demo\nclass Box<T: Number>(val value: T) {\n'
                'fun copy(x: T): T = x\n'
                'fun <T: CharSequence> shadow(x: T): T = x\n'
                'fun <T: CharSequence> inferred(x: T) = value\n'
                'fun <T: CharSequence> concreteShadow(x: Int): Int = x\n'
                'fun <T: Number> equalBound(x: T): T = x\n'
                'fun concrete(x: Int): Int = x\n'
                'fun array(x: Array<T>): Array<T> = x\n'
                'fun <U> mixed(x: T, y: U): U = y\n}\n'
                'class AnyBox<T> { fun id(x: T): T = x }\n'
                'class Outer<T: Number> { inner class Inner { fun innerCopy(x: T): T = x } }\n',
                encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True)
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            methods = {n['name']: n for n in graph['nodes'] if n['kind'] == 'method'}
            classes = {n['name']: n for n in graph['nodes'] if n['kind'] == 'class'}
            self.assertEqual(classes['Box']['kotlin_class_type_parameter_bounds'], {'T':'kotlin/Number'})
            self.assertEqual(classes['AnyBox']['kotlin_class_type_parameter_bounds'], {'T':'kotlin/Any?'})
            expected = {
                'copy': '(Ljava/lang/Number;)Ljava/lang/Number;',
                'concreteShadow': '(I)I',
                'equalBound': '(Ljava/lang/Number;)Ljava/lang/Number;',
                'concrete': '(I)I',
                'array': '([Ljava/lang/Number;)[Ljava/lang/Number;',
                'mixed': '(Ljava/lang/Number;Ljava/lang/Object;)Ljava/lang/Object;',
                'id': '(Ljava/lang/Object;)Ljava/lang/Object;',
            }
            for name, signature in expected.items():
                self.assertEqual(methods[name]['jvm_signature_candidate'], signature)
                self.assertEqual(methods[name]['jvm_signature_candidate_evidence'], 'fir_generic_erasure_projection')
            self.assertEqual(methods['shadow']['kotlin_type_parameter_bounds'], {'T':'kotlin/CharSequence'})
            self.assertEqual(methods['shadow']['kotlin_inherited_type_parameter_bounds'], {})
            for name in ('shadow', 'inferred', 'innerCopy'):
                self.assertNotIn('jvm_signature_candidate', methods[name])
            self.assertFalse(any('jvm_identity_evidence' in n for n in graph['nodes']))
            self.assertFalse(list(root.rglob('*.class')))

    def test_fir_selected_generic_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'Fixture.kt').write_text(
                'package demo\ninterface A\ninterface B\nopen class Base\nclass Box<T>\n'
                'fun <T> first(x:T):T where T:A,T:B = x\n'
                'fun <T> classLast(x:T):T where T:A,T:Base = x\n'
                'fun <T> classFirst(x:T):T where T:Base,T:A = x\n'
                'fun <T:Comparable<T>> recursive(x:T):T = x\n'
                'fun <T:Box<T>> custom(x:T):T = x\n'
                'fun <T,U:T> chain(x:U):U = x\n'
                'fun <T:Number,U:T> chainNumber(x:U):U = x\n',
                encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True)
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            methods = {n['name']: n for n in graph['nodes'] if n['kind'] == 'method'}
            expected = {'first':'Ldemo/A;', 'classLast':'Ldemo/Base;', 'classFirst':'Ldemo/Base;',
                        'recursive':'Ljava/lang/Comparable;', 'custom':'Ldemo/Box;',
                        'chain':'Ljava/lang/Object;', 'chainNumber':'Ljava/lang/Number;'}
            for name, desc in expected.items():
                self.assertEqual(methods[name]['jvm_signature_candidate'], '('+desc+')'+desc)
                self.assertEqual(methods[name]['jvm_signature_candidate_evidence'], 'fir_generic_erasure_projection')
            self.assertFalse(any('jvm_identity_evidence' in n for n in graph['nodes']))
            self.assertFalse(list(root.rglob('*.class')))

    def test_fir_value_class_projection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'Fixture.kt').write_text(
                'package demo\n@JvmInline value class Id(val raw: Int)\n'
                '@JvmInline value class Text(val raw: String)\n'
                '@JvmInline value class Maybe(val raw: String?)\n'
                '@JvmInline value class NumberBox(val raw: Int?)\n'
                '@JvmInline value class Generic<T>(val raw: T)\n'
                'fun id(x: Id): Id = x\n'
                'fun nullableId(x: Id?): Id? = x\n'
                'fun text(x: Text): Text = x\n'
                'fun nullableText(x: Text?): Text? = x\n'
                'fun maybe(x: Maybe): Maybe = x\n'
                'fun nullableMaybe(x: Maybe?): Maybe? = x\n'
                'fun numberBox(x: NumberBox): NumberBox = x\n'
                'fun nullableNumberBox(x: NumberBox?): NumberBox? = x\n'
                'fun array(x: Array<Id>): Array<Id> = x\n'
                'fun list(x: List<Id>): List<Id> = x\n'
                'fun Id.ext(): Id = this\n'
                'suspend fun suspended(x: Id): Id = x\n'
                'fun unsupported(x: Generic<String>): Generic<String> = x\n',
                encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True)
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            methods = {n['name']: n for n in graph['nodes'] if n['kind'] == 'method'}
            expected = {'id':'I', 'nullableId':'Ldemo/Id;', 'text':'Ljava/lang/String;',
                        'nullableText':'Ljava/lang/String;', 'maybe':'Ljava/lang/String;',
                        'nullableMaybe':'Ldemo/Maybe;', 'numberBox':'Ljava/lang/Integer;',
                        'nullableNumberBox':'Ldemo/NumberBox;', 'array':'[Ldemo/Id;',
                        'list':'Ljava/util/List;', 'ext':'I'}
            for name, desc in expected.items():
                self.assertEqual(methods[name]['jvm_signature_candidate'], '('+desc+')'+desc)
                self.assertEqual(methods[name]['jvm_signature_candidate_evidence'], 'fir_value_class_projection')
            self.assertEqual(methods['suspended']['jvm_signature_candidate'],
                             '(ILkotlin/coroutines/Continuation;)Ljava/lang/Object;')
            self.assertNotIn('jvm_signature_candidate', methods['unsupported'])
            self.assertFalse(any('jvm_identity_evidence' in n or 'jvm_name' in n for n in methods.values()))
            self.assertFalse(list(root.rglob('*.class')))

    def test_fir_top_level_name_mangling(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'Fixture.kt').write_text(
                'package demo\n@JvmInline value class Id(val raw: Int)\n'
                '@JvmInline value class Text(val raw: String)\n'
                'class Outer { @JvmInline value class Nested(val raw: Long) }\n'
                'fun direct(x: Id): Id = x\n'
                'fun nullable(x: Id?): Id? = x\n'
                'fun mixed(x: Int, y: Id, z: Text?): Id = y\n'
                'fun Id.ext(z: Text): Id = this\n'
                'suspend fun suspended(x: Id): Id = x\n'
                'fun nested(x: Outer.Nested): Outer.Nested = x\n'
                'fun mixedArray(x: Array<Id>, y: Id): Id = y\n'
                'fun returnOnly(): Id = Id(1)\n'
                'fun arrayOnly(x: Array<Id>): Array<Id> = x\n'
                '@JvmName("customName") fun renamed(x: Id): Id = x\n'
                'internal fun internalName(x: Id): Id = x\n',
                encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True)
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            methods = {n['name']: n for n in graph['nodes'] if n['kind'] == 'method'}
            expected = {'direct':'direct-5zXfNuc', 'nullable':'nullable--w_2z5s',
                        'mixed':'mixed-5H1XQCU', 'ext':'ext-6rpSDK0',
                        'suspended':'suspended-aOq0Srw', 'nested':'nested-11YT0sA',
                        'mixedArray':'mixedArray-F6UmI34'}
            for name, mangled in expected.items():
                self.assertEqual(methods[name]['jvm_name_candidate'], mangled)
                self.assertEqual(methods[name]['jvm_name_candidate_evidence'], 'fir_top_level_value_mangling')
            self.assertEqual(methods['renamed']['jvm_name_candidate'], 'customName')
            self.assertEqual(methods['renamed']['jvm_name_candidate_evidence'], 'fir_explicit_jvm_name')
            self.assertEqual(methods['internalName']['jvm_name_candidate'], 'internalName-5zXfNuc')
            self.assertEqual(methods['internalName']['jvm_name_candidate_evidence'], 'fir_internal_top_level_name')
            for name in ('returnOnly','arrayOnly'):
                self.assertEqual(methods[name]['jvm_name_candidate'], name)
                self.assertEqual(methods[name]['jvm_name_candidate_evidence'], 'fir_ordinary_public_name')
            self.assertFalse(any('jvm_name' in n or 'jvm_identity_evidence' in n for n in methods.values()))
            self.assertFalse(list(root.rglob('*.class')))

    def test_fir_declared_jvm_owners(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'Fixture.kt').write_text(
                '@file:JvmName("MediaApi")\npackage demo\n'
                '@JvmInline value class Id(val raw: Int)\n'
                '@JvmName("playNative") fun play(x: Id): Id = x\n'
                'fun regular(x: Int) = x\n'
                'class Player { fun run(x: Int) = x; class Nested { fun go(x: Int) = x }; '
                'companion object { fun create() = Player(); @JvmStatic fun staticCreate() = Player() } }\n',
                encoding='utf-8')
            (root/'lower_case.kt').write_text('package demo\nfun lower() = 1\n',encoding='utf-8')
            (root/'Part.kt').write_text('@file:JvmName("Multi")\n@file:JvmMultifileClass\n'
                                       'package demo\nfun multi() = 1\n',encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True)
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            methods = {n['name']: n for n in graph['nodes'] if n['kind'] == 'method'}
            expected = {'play':'Ldemo/MediaApi;', 'regular':'Ldemo/MediaApi;',
                        'run':'Ldemo/Player;', 'go':'Ldemo/Player$Nested;',
                        'create':'Ldemo/Player$Companion;', 'lower':'Ldemo/Lower_caseKt;'}
            for name, owner in expected.items():
                self.assertEqual(methods[name]['jvm_owner_candidate'], owner)
                self.assertEqual(methods[name]['jvm_owner_candidate_evidence'], 'fir_declared_owner_projection')
            self.assertEqual(methods['play']['jvm_name_candidate'], 'playNative')
            self.assertEqual(methods['play']['jvm_signature_candidate'], '(I)I')
            for name in ('multi','staticCreate'):
                self.assertNotIn('jvm_owner_candidate', methods[name])
            self.assertFalse(any('jvm_identity_evidence' in n or 'jvm_name' in n for n in methods.values()))
            self.assertFalse(list(root.rglob('*.class')))

    def test_fir_member_and_internal_mangling(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'Fixture.kt').write_text(
                'package demo\n@JvmInline value class Id(val raw: Int)\n'
                '@JvmInline value class Text(val raw: String)\n'
                'class Player {\n'
                'fun direct(x: Id): Id = x\n'
                'fun nullable(x: Id?): Id? = x\n'
                'fun returnOnly(): Id = Id(1)\n'
                'fun mixed(x: Int, y: Id): Text = Text("x")\n'
                'fun Id.ext(x: Text): Id = this\n'
                'suspend fun suspended(x: Id): Id = x\n'
                'suspend fun suspendedReturn(): Id = Id(1)\n'
                'internal fun internalId(x: Id): Id = x\n'
                'internal fun internalPlain(x: Int): Int = x\n'
                '@PublishedApi internal fun published(x: Id): Id = x\n'
                'companion object { fun create(x: Id): Id = x }\n}\n'
                'object Singleton { fun singleton(x: Id): Id = x }\n'
                'interface Api { fun get(x: Id): Id }\n'
                'fun returnTop(): Id = Id(1)\n'
                'internal fun internalTop(x: Id): Id = x\n'
                'internal fun internalTopPlain(x: Int): Int = x\n'
                'internal class InternalClass { fun publicMethod(x: Id): Id = x; internal fun internalMethod(x: Int): Int = x }\n',
                encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True)
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            methods = {n['name']: n for n in graph['nodes'] if n['kind'] == 'method'}
            expected = {'direct':'direct-ZtHG-uU', 'nullable':'nullable-7RZe-pc',
                        'returnOnly':'returnOnly-kwL1ITc', 'mixed':'mixed-mDC_A90',
                        'ext':'ext-RuyIZ44', 'suspended':'suspended-VgMy5ro',
                        'suspendedReturn':'suspendedReturn-g7eVkVg', 'create':'create-ZtHG-uU',
                        'singleton':'singleton-ZtHG-uU', 'get':'get-ZtHG-uU',
                        'publicMethod':'publicMethod-ZtHG-uU'}
            for name, candidate in expected.items():
                self.assertEqual(methods[name]['jvm_name_candidate'], candidate)
                self.assertEqual(methods[name]['jvm_name_candidate_evidence'], 'fir_member_value_mangling')
            for name, candidate in {'internalTop':'internalTop-5zXfNuc','internalTopPlain':'internalTopPlain'}.items():
                self.assertEqual(methods[name]['jvm_name_candidate'], candidate)
                self.assertEqual(methods[name]['jvm_name_candidate_evidence'], 'fir_internal_top_level_name')
            for name, base in {'internalId':'internalId-ZtHG-uU','internalPlain':'internalPlain',
                               'internalMethod':'internalMethod'}.items():
                self.assertEqual(methods[name]['jvm_name_base_candidate'], base)
                self.assertEqual(methods[name]['jvm_name_base_candidate_evidence'],'fir_internal_member_base')
                self.assertTrue(methods[name]['kotlin_module_suffix_required'])
                self.assertNotIn('jvm_name_candidate', methods[name])
            self.assertEqual(methods['published']['jvm_name_candidate'], 'published-ZtHG-uU')
            self.assertEqual(methods['published']['jvm_name_candidate_evidence'], 'fir_published_api_name')
            self.assertNotIn('jvm_name_base_candidate', methods['published'])
            self.assertEqual(methods['returnTop']['jvm_name_candidate'], 'returnTop')
            self.assertEqual(methods['returnTop']['jvm_name_candidate_evidence'], 'fir_ordinary_public_name')
            self.assertNotIn('jvm_name_base_candidate', methods['returnTop'])
            self.assertFalse(any('jvm_name' in n or 'jvm_identity_evidence' in n for n in methods.values()))
            self.assertFalse(list(root.rglob('*.class')))

    def test_fir_literal_module_name_and_published_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'settings.gradle').write_text("include ':app'", encoding='utf-8')
            module = root/'app'
            source = module/'src/main/kotlin/Fixture.kt'
            source.parent.mkdir(parents=True)
            (module/'build.gradle').write_text(
                'android { buildTypes { debug {} } }\n'
                'kotlin { compilerOptions { moduleName.set("player_debug") } }\n',
                encoding='utf-8')
            source.write_text(
                'package demo\n@JvmInline value class Id(val raw: Int)\n'
                'class Player { internal fun play(x: Id): Id = x; '
                '@PublishedApi internal fun publishedPlain(x: Int): Int = x }\n'
                '@PublishedApi internal fun publishedTop(x: Id): Id = x\n',
                encoding='utf-8')
            graph = kotlin_graph(root, kotlin_home=os.environ['ARCHSONDE_K2_HOME'], k2_preview=True,
                                 source_module=':app', source_variant='debug')
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            methods = {n['name']: n for n in graph['nodes'] if n['kind'] == 'method'}
            hint = graph['source_scope']['kotlin_module_name_hint']
            self.assertEqual(hint['name'], 'player_debug')
            self.assertEqual(hint['path'], 'app/build.gradle')
            self.assertEqual(methods['play']['jvm_name_candidate'], 'play-ZtHG-uU$player_debug')
            self.assertEqual(methods['play']['jvm_name_candidate_evidence'], 'fir_internal_gradle_literal_module')
            self.assertFalse(methods['play']['kotlin_module_suffix_verified'])
            self.assertEqual(methods['publishedPlain']['jvm_name_candidate'], 'publishedPlain')
            self.assertEqual(methods['publishedTop']['jvm_name_candidate'], 'publishedTop-5zXfNuc')
            self.assertNotIn('kotlin_module_suffix_required', methods['publishedPlain'])
            self.assertFalse(any('jvm_identity_evidence' in n for n in methods.values()))
            self.assertFalse(list(root.rglob('*.class')))

    def test_real_k2_jar_correlation(self):
        """Компиляция только доверенного тестового примера, отдельно от анализа."""
        import shutil
        import subprocess
        from archsonde.jvm.kotlin_toolchain import require_k2
        from archsonde.bytecode.jvm_binary import jvm_binary_graph
        from archsonde.core.compare import compare

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            root = work/'sources'
            root.mkdir()
            source = root/'Fixture.kt'
            source.write_text(
                'package demo\n'
                '@JvmInline value class Id(val raw: Int)\n'
                'class Player {\n'
                'fun play(x: Int): Int = x\n'
                'fun play(x: Long): Long = x\n'
                'fun boxed(x: Id): Id = x\n'
                'internal fun hidden(x: Int): Int = x\n'
                '}\n'
                'fun regular(x: String): String = x\n'
                'fun returnOnly(): Id = Id(1)\n'
                '@JvmName("nativePlay") fun renamed(x: Id): Id = x\n',
                encoding='utf-8')
            home = os.environ['ARCHSONDE_K2_HOME']
            graph = kotlin_graph(root, kotlin_home=home, k2_preview=True)
            self.assertTrue(graph['compiler_clean'], graph['diagnostics'])
            self.assertFalse(list(root.rglob('*.class')))
            self.assertFalse(list(root.rglob('*.jar')))
            # Build a separate test artifact using the exact same pinned compiler.
            jars = require_k2(home)
            java = shutil.which('java')
            self.assertIsNotNone(java)
            artifact = work/'fixture.jar'
            stdlib = next(p for p in jars if p.name == 'kotlin-stdlib.jar')
            env = {k:v for k,v in os.environ.items()
                   if k not in {'JAVA_TOOL_OPTIONS', 'JDK_JAVA_OPTIONS', '_JAVA_OPTIONS', 'CLASSPATH'}}
            result = subprocess.run(
                [java, '-Xmx768m', '-cp', os.pathsep.join(map(str,jars)),
                 'org.jetbrains.kotlin.cli.jvm.K2JVMCompiler', '-kotlin-home', home,
                 '-language-version', '2.2', '-api-version', '2.2',
                 '-no-stdlib', '-no-reflect', '-classpath', str(stdlib),
                 '-module-name', 'fixture', '-d', str(artifact), str(source)],
                cwd=work, env=env, capture_output=True, text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stderr)
            binary = jvm_binary_graph(artifact)
            self.assertFalse(binary['diagnostics'], binary['diagnostics'])
            expected = {
                ('Ldemo/Player;', 'play', '(I)I'),
                ('Ldemo/Player;', 'play', '(J)J'),
                ('Ldemo/Player;', 'boxed-ZtHG-uU', '(I)I'),
                ('Ldemo/FixtureKt;', 'regular', '(Ljava/lang/String;)Ljava/lang/String;'),
                ('Ldemo/FixtureKt;', 'returnOnly', '()I'),
                ('Ldemo/FixtureKt;', 'nativePlay', '(I)I'),
            }
            for left, right in ((graph,binary),(binary,graph)):
                result = compare(left,right)
                candidates = result['kotlin_binary_candidates']
                self.assertEqual({tuple(row['identity'][1:]) for row in candidates['rows']
                                  if row['status']=='candidate_match'}, expected)
                self.assertEqual(candidates['counts'],
                                 dict(candidate_match=6, ambiguous=0, candidate_unmatched=0))
                self.assertEqual(result['counts']['matched'], 0)
                self.assertFalse(candidates['build_verified'])
                coverage = candidates['coverage']
                self.assertEqual(coverage['projected_methods'], 6)
                self.assertEqual(coverage['matched_methods'], 6)
                self.assertEqual(coverage['source_methods'], sum(n['kind']=='method' for n in graph['nodes']))
                self.assertEqual(coverage['source_methods'], 6 + coverage['unprojected_methods'])
                self.assertEqual(coverage['binary_declaration_skip_diagnostics'], 0)
                provenance = candidates['provenance']
                import hashlib
                self.assertEqual(provenance['binary_artifact_sha256'], hashlib.sha256(artifact.read_bytes()).hexdigest())
                self.assertEqual(provenance['kotlin_files']['hashed_count'], 1)
                self.assertIsNotNone(provenance['kotlin_files']['sha256'])
                self.assertEqual(provenance['dex_entries']['count'], 0)
                self.assertFalse(provenance['source_build_verified'])
            self.assertFalse(list(root.rglob('*.class')))

    def test_typed_service_connection(self):
        from tests.jvm.test_kotlin_connections import check_connection
        check_connection(self,kotlin_home=os.environ['ARCHSONDE_K2_HOME'],k2_preview=True)

    def test_anonymous_service_connection(self):
        from tests.jvm.test_kotlin_connections import check_connection, ANONYMOUS_SOURCE
        check_connection(self,source=ANONYMOUS_SOURCE,anonymous=True,kotlin_home=os.environ['ARCHSONDE_K2_HOME'],k2_preview=True)

    def test_cross_method_field_connection(self):
        from tests.jvm.test_kotlin_connections import check_connection, FIELD_SOURCE
        check_connection(self,source=FIELD_SOURCE,anonymous=True,field_pair=True,
                         kotlin_home=os.environ['ARCHSONDE_K2_HOME'],k2_preview=True)

    def test_binder_returns(self):
        from tests.jvm.test_kotlin_binder import check_binder
        check_binder(self,kotlin_home=os.environ['ARCHSONDE_K2_HOME'],k2_preview=True)

    def test_binder_client_calls(self):
        from tests.jvm.test_kotlin_binder_client import check_client
        check_client(self,kotlin_home=os.environ['ARCHSONDE_K2_HOME'],k2_preview=True)

    def test_binder_transactions(self):
        from tests.jvm.test_kotlin_binder_transaction import check_transactions
        check_transactions(self,kotlin_home=os.environ['ARCHSONDE_K2_HOME'],k2_preview=True)

    def test_binder_parcel_shapes(self):
        from tests.jvm.test_kotlin_binder_parcel import check_parcel
        check_parcel(self,kotlin_home=os.environ['ARCHSONDE_K2_HOME'],k2_preview=True)

    def test_binder_reply_shapes(self):
        from tests.jvm.test_kotlin_binder_reply import check_reply
        check_reply(self,kotlin_home=os.environ['ARCHSONDE_K2_HOME'],k2_preview=True)

    def test_android_screen_calls(self):
        from tests.jvm.test_kotlin_screens import KotlinScreenTests
        KotlinScreenTests.check_frontend(self,True,kotlin_home=os.environ['ARCHSONDE_K2_HOME'])

    def test_android_transaction_chains(self):
        from tests.jvm.test_kotlin_transaction_chains import check_chains
        check_chains(self,kotlin_home=os.environ['ARCHSONDE_K2_HOME'],k2=True)
