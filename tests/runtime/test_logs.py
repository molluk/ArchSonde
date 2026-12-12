# SPDX-License-Identifier: GPL-3.0-only
"""Регрессии импорта журнала, группировки и сопоставления без угадывания."""
from pathlib import Path
import tempfile
import unittest
from archsonde.runtime.logs import inspect_logs


def graph():
    return dict(schema_version=1, nodes=[dict(id='project',kind='project'),dict(id='c',kind='class',jvm_descriptor='Ldemo/Player;'),dict(id='a',kind='method',name='play'),dict(id='b',kind='method',name='run')],edges=[dict(source='project',target='c',kind='contains'),dict(source='c',target='a',kind='contains'),dict(source='c',target='b',kind='contains'),dict(source='b',target='a',kind='calls')])


class LogTests(unittest.TestCase):
    def inspect(self, text, g=None, messages=False):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'log.txt'
            path.write_text(text, encoding='utf-8')
            return inspect_logs(g or graph(), path, messages)

    def test_independent_errors(self):
        r = self.inspect('ERROR system_server failure\nERROR VLC player failure\nERROR HTTP request failed')
        self.assertEqual([e['category'] for e in r['errors']], ['system','player','network'])

    def test_stack_and_existing_edge(self):
        r = self.inspect('java.lang.IllegalStateException: secret\n at demo.Player.play(Player.java:12)\n at demo.Player.run(Player.java:23)')
        e = r['errors'][0]
        self.assertEqual(e['node_ids'], ['a','b'])
        self.assertEqual(e['ancestor_ids'], ['c','project'])
        self.assertEqual(e['edge_indices'], [3])
        self.assertNotIn('secret', str(r))

    def test_overloads_not_guessed(self):
        g = graph()
        g['nodes'].append(dict(id='overload',kind='method',name='play'))
        g['edges'].append(dict(source='c',target='overload',kind='contains'))
        e = self.inspect('ERROR VLC\n at demo.Player.play(Player.java:12)\n at demo.Player.run(Player.java:23)',g)['errors'][0]
        self.assertEqual(e['candidate_ids'], ['a','overload'])
        self.assertEqual(e['node_ids'], ['b'])
        self.assertEqual(e['edge_indices'], [])

    def test_no_false_simple_name(self):
        e = self.inspect('ERROR VLC\n at unrelated.Player.play(Player.java:12)')['errors'][0]
        self.assertEqual(e['node_ids'], [])
        self.assertEqual(e['candidate_ids'], [])

    def test_threadtime_interleaving(self):
        text = ('12-12 01:02:03.000 100 101 E AndroidRuntime: FATAL EXCEPTION: main\n'
                '12-12 01:02:03.001 200 201 E OkHttp: HTTP failure\n'
                '12-12 01:02:03.002 100 101 E AndroidRuntime: java.lang.IllegalStateException: private\n'
                '12-12 01:02:03.003 100 101 E AndroidRuntime: at demo.Player.play(Player.java:12)')
        e = self.inspect(text)['errors']
        self.assertEqual(len(e),2)
        self.assertEqual(e[0]['node_ids'], ['a'])
        self.assertEqual(e[1]['node_ids'], [])

    def test_message_opt_in_and_limit(self):
        self.assertIn('private', str(self.inspect('ERROR private', messages=True)))
        self.assertNotIn('private', str(self.inspect('ERROR private')))
        self.assertTrue(self.inspect('\n'.join(['ERROR test']*501))['truncated'])

    def test_bad_graph(self):
        g = graph()
        g['edges'][0]['target'] = 'missing'
        with self.assertRaises(ValueError):
            self.inspect('ERROR test',g)

    def test_kotlin_member_and_top_level_candidates(self):
        g = graph()
        g['nodes'][2].update(language='kotlin', jvm_descriptor='Ldemo/Player;',
                            jvm_name='play', jvm_signature='()V', jvm_identity_evidence='k1_conservative')
        g['nodes'][3].update(language='kotlin')
        g['nodes'].append(dict(id='top', kind='method', language='kotlin', name='start',
                               log_owner_candidate='demo.MainKt'))
        g['edges'].append(dict(source='project', target='top', kind='contains'))
        e = self.inspect('ERROR player\n at demo.Player.play(Player.kt:12)\n'
                         ' at demo.Player.run(Player.kt:20)\n at demo.MainKt.start(Main.kt:9)', g)['errors'][0]
        self.assertEqual(e['node_ids'], ['a'])
        self.assertEqual(e['candidate_ids'], ['b', 'top'])
        self.assertEqual(e['edge_indices'], [])
        self.assertEqual(e['frames'][1]['source_candidates'], ['b'])
        self.assertEqual(e['frames'][2]['source_candidates'], ['top'])

    def test_kotlin_candidate_never_disambiguates_exact_java(self):
        g = graph()
        g['nodes'].append(dict(id='k', kind='method', language='kotlin', name='play'))
        g['edges'].append(dict(source='c', target='k', kind='contains'))
        e = self.inspect('ERROR player\n at demo.Player.play(Player.kt:1)', g)['errors'][0]
        self.assertEqual(e['node_ids'], [])
        self.assertEqual(e['candidate_ids'], ['a', 'k'])
