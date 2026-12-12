# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch
from archsonde.integrations.remote import endpoint, remote_tree

SHA = 'a' * 40
TREE = 'b' * 40
BLOB = 'c' * 40


class RemoteTests(unittest.TestCase):
    def test_endpoint(self):
        self.assertEqual(endpoint('https://git.example/group/sub/project.git', 'gitlab')[0],
                         'https://git.example/api/v4/projects/group%2Fsub%2Fproject')
        for url in ('http://git.example/a/b', 'https://token@github.com/a/b', 'https://github.com/a/b?token=x'):
            with self.assertRaises(ValueError):
                endpoint(url, 'github')

    @patch('archsonde.integrations.remote.request_json')
    def test_github(self, request):
        request.side_effect = [dict(sha=SHA, commit=dict(tree=dict(sha=TREE))),
                               dict(truncated=False, tree=[dict(path='app', type='tree', sha=TREE),
                                                           dict(path='app/A.kt', type='blob', sha=BLOB)])]
        g = remote_tree('https://github.com/o/r', 'github', 'main')
        self.assertEqual(g['revision'], SHA)
        self.assertTrue(g['complete'])
        self.assertEqual(g['edges'][1]['source'], 'remote:app')
        self.assertIn(TREE, request.call_args_list[1].args[0])
        self.assertEqual(request.call_count, 2)

    @patch('archsonde.integrations.remote.request_json')
    def test_gitlab(self, request):
        request.side_effect = [dict(id=SHA), [dict(path='src', type='tree', id=TREE)]]
        g = remote_tree('https://git.example/group/project', 'gitlab', 'dev')
        self.assertTrue(g['complete'])
        self.assertIn('ref=' + SHA, request.call_args_list[1].args[0])

    @patch('archsonde.integrations.remote.request_json')
    def test_truncated(self, request):
        request.side_effect = [dict(sha=SHA, commit=dict(tree=dict(sha=TREE))),
                               dict(truncated=True, tree=[dict(path='missing/A.kt', type='blob', sha=BLOB)])]
        g = remote_tree('https://github.com/o/r', 'github', 'main')
        self.assertFalse(g['complete'])
        self.assertEqual(g['edges'][0]['evidence'], 'inferred')
