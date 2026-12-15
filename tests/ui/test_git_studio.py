# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the same requests as the Qt tab against a local disposable Git repo."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from archsonde.core.graph import scan
from archsonde.ui.git_studio import analyze_git
from archsonde.ui.memory_studio import render_snapshot


class GitStudioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'repo with spaces'
        self.root.mkdir()
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Studio Test')
        self.git('config', 'user.email', 'studio@example.test')
        self.file = 'Main screen.kt'
        (self.root / self.file).write_text('class Old\n', encoding='utf-8')
        self.git('add', '--', self.file)
        self.git('commit', '-qm', 'first')
        self.before = self.git('rev-parse', 'HEAD').strip()
        self.left = Path(tmp.name) / 'left.json'
        self.left.write_text(json.dumps(dict(scan(self.root), revision=self.before)), encoding='utf-8')
        (self.root / self.file).write_text('class New\n', encoding='utf-8')
        (self.root / 'Other.kt').write_text('class Other\n', encoding='utf-8')
        self.git('add', '--', self.file, 'Other.kt')
        self.git('commit', '-qm', 'second')
        self.after = self.git('rev-parse', 'HEAD').strip()
        self.right = Path(tmp.name) / 'right.json'
        self.right.write_text(json.dumps(dict(scan(self.root), revision=self.after)), encoding='utf-8')

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.root), *args], check=True,
                              capture_output=True, text=True).stdout

    def test_real_git_requests_and_renderers(self):
        requests = [
            ('history', dict(file=self.file, ref='HEAD', scope='revision', limit=200), 'git_file_history'),
            ('history', dict(file=self.file, ref='HEAD', scope='branches', limit=200), 'git_file_history'),
            ('history', dict(file=self.file, ref='HEAD', scope='renames', limit=200), 'git_file_history'),
            ('commit', dict(ref='HEAD', parent=0, limit=500), 'git_commit_files'),
            ('diff', dict(file=self.file, before=self.before, after=self.after, old_path='', context=3), 'git_file_diff'),
            ('blame', dict(file=self.file, ref='HEAD'), 'git_file_blame'),
            ('revision', dict(before=self.before, after=self.after, left=str(self.left), right=str(self.right)), 'revision_delta'),
        ]
        for mode, options, analysis in requests:
            with self.subTest(mode=mode, options=options):
                graph = analyze_git(self.root, mode, options)
                self.assertEqual(graph['analysis'], analysis)
                self.assertTrue(graph['nodes'])
                if mode == 'diff':
                    self.assertTrue(graph['git_diff_content'])
                if mode == 'blame':
                    self.assertTrue(graph['git_blame_content'])
                data, nodes, edges, complete = render_snapshot(graph, str, 'en')
                self.assertIn(b'<!doctype html>', data.lower())
                self.assertEqual(nodes, len(graph['nodes']))
        self.assertEqual(self.git('rev-parse', 'HEAD').strip(), self.after)
        self.assertEqual(self.git('status', '--porcelain'), '')

    def test_invalid_requests(self):
        with self.assertRaises(ValueError):
            analyze_git(self.root, 'history', dict(file=self.file))
        with self.assertRaises(ValueError):
            analyze_git(self.root, 'history', dict(file=self.file, ref='HEAD', scope='bad', limit=1))
        with self.assertRaises(ValueError):
            analyze_git('', 'blame', dict(file=self.file, ref='HEAD'))
        with self.assertRaises(ValueError):
            analyze_git(self.root, 'diff', dict(file='../outside', before=self.before, after=self.after,
                                               old_path='', context=3))
        with self.assertRaises(ValueError):
            analyze_git(self.root, 'revision', dict(before=self.after, after=self.before,
                                                    left=str(self.left), right=str(self.right)))
