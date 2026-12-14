# SPDX-License-Identifier: GPL-3.0-only
import unittest

from archsonde.core.revision_delta import compare_revisions

A, B = 'a' * 40, 'b' * 40


def graph(nodes, edges, analysis='java_source', **extra):
    return dict(schema_version=1, analysis=analysis, nodes=nodes, edges=edges, **extra)


def cls(i='c'):
    return dict(id=i, name='C', kind='class', jvm_descriptor='Lp/C;')


def method(i, name):
    return dict(id=i, name=name, kind='method', jvm_name=name, jvm_signature='()V')


def edge(a, b, kind='contains', **extra):
    return dict(source=a, target=b, kind=kind, **extra)


class RevisionDeltaTests(unittest.TestCase):
    def test_offset_shift_is_not_architecture_change(self):
        a = graph([cls(), method('m1','run')], [edge('c','m1')])
        b = graph([cls('c2'), dict(method('m2','run'),line=70)], [edge('c2','m2',line=70)])
        result = compare_revisions(a,b,A,B)
        self.assertEqual(result['nodes'], [])
        self.assertEqual(result['edges'], [])
        self.assertEqual(result['delta_node_counts']['context'], 2)

    def test_added_method_and_changed_call_count(self):
        a = graph([cls(),method('m','run'),method('n','load')],
                  [edge('c','m'),edge('c','n'),edge('m','n','calls',evidence='resolved',line=3)])
        b = graph([cls(),method('m','run'),method('n','load'),method('z','save')],
                  a['edges'] + [edge('c','z'),edge('m','n','calls',evidence='resolved',line=7),edge('n','z','calls')])
        d = compare_revisions(a,b,A,B)
        self.assertEqual(d['delta_node_counts']['after_only'],1)
        changed = next(e for e in d['edges'] if e['delta_status']=='changed')
        self.assertEqual((changed['delta_before_count'],changed['delta_after_count']), (1,2))
        self.assertTrue(all(e['source'] in {n['id'] for n in d['nodes']} and e['target'] in {n['id'] for n in d['nodes']} for e in d['edges']))

    def test_duplicate_owner_blocks_method_identity(self):
        a = graph([cls(),cls('duplicate'),method('m','run')],[edge('c','m')])
        b = graph([cls(),method('m','run')],[edge('c','m')])
        d = compare_revisions(a,b,A,B)
        self.assertEqual(d['delta_ambiguous_identities'],2)
        self.assertFalse(d['nodes'])
        self.assertEqual(d['delta_before_skipped_edges'],1)

    def test_gradle_artifact_coordinates_and_version(self):
        def g(version):
            return graph([dict(id='p',kind='gradle_project_path'),dict(id='unstable',kind='gradle_artifact',artifact_group='g',artifact_name='lib',requested_version=version)], [edge('p','unstable','depends_on',configuration='implementation')], 'gradle_literals')
        d = compare_revisions(g('1'),g('2'),A,B)
        self.assertEqual(d['delta_node_counts']['before_only'],1)
        self.assertEqual(d['delta_node_counts']['after_only'],1)
        self.assertEqual(len(d['edges']),2)

    def test_fir_overloads_and_receivers(self):
        def m(i, typ):
            return dict(id=i,kind='method',name='run',kotlin_symbol_evidence='fir_qualified_name',
                        kotlin_type_evidence='fir_debug_rendering',kotlin_symbol_name='p.run',
                        kotlin_return_type='kotlin.Unit',kotlin_is_suspend=False,
                        kotlin_extension_receiver=typ,kotlin_context_types=[],kotlin_value_parameters=[])
        def g(nodes):
            return graph(nodes, [], 'kotlin_source', compiler_clean=True, compiler_frontend='k2',compiler_version='2.2.20')
        d = compare_revisions(g([m('x','A'),m('y','B')]),g([m('shifted','A'),m('z','C')]),A,B)
        self.assertEqual(d['delta_node_counts']['context'],1)
        self.assertEqual(d['delta_node_counts']['before_only'],1)
        self.assertEqual(d['delta_node_counts']['after_only'],1)

    def test_incomplete_and_conflicts(self):
        a = graph([],[],revision=A)
        b = graph([],[])
        self.assertFalse(compare_revisions(a,b,A,B)['delta_revision_verified'])
        with self.assertRaises(ValueError):
            compare_revisions(a,b,B,A)
        with self.assertRaises(ValueError):
            compare_revisions(a,dict(b,analysis='gradle_literals'),A,B)
        with self.assertRaises(ValueError):
            compare_revisions(a,dict(b,source_scope={'module':':app'}),A,B)
        with self.assertRaises(ValueError):
            compare_revisions(a,graph([], [edge('missing','missing')]),A,B)

    def test_unresolved_edges_are_not_changed_calls(self):
        a = graph([cls(),method('m','run'),dict(id='u',kind='method_reference',name='unknown')],
                  [edge('c','m'),edge('m','u','unresolved_call')])
        b = graph([cls(),method('m','run')],[edge('c','m')])
        d = compare_revisions(a,b,A,B)
        self.assertFalse(d['edges'])
        self.assertEqual(d['delta_before_unknown'],1)
        self.assertEqual(d['delta_before_skipped_edges'],1)

    def test_resolved_components_ignore_report_order(self):
        def g(i):
            return graph([dict(id='root',kind='gradle_resolution',module_id='gradle::app',configuration='runtime'),
                          dict(id=i,kind='gradle_resolved_component',resolved_group='g',resolved_name='n',resolved_version='1')],
                         [edge('root',i,'reported_dependency')],'gradle_resolution')
        self.assertFalse(compare_revisions(g('1'),g('2'),A,B)['edges'])
