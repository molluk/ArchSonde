# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from archsonde.integrations.git_blame import file_blame, parse_incremental, origin_path
from archsonde.ui.git_blame import render_blame


class BlameTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'repo';self.root.mkdir();self.git('init','-q','-b','main')
        self.git('config','user.name','First');self.git('config','user.email','private@example.test')
        self.path='old [1] Я.kt';self.write(self.path,b'one\ntwo\nthree\nfour\nfive\n');self.commit('base')
        self.base=self.git('rev-parse','HEAD');self.git('mv','--',self.path,'new.kt');self.commit('rename')
        self.git('config','user.name','Second');self.write('new.kt',b'<script>\ntwo\nthree\nFOUR\nfive');self.commit('edit')
        self.head=self.git('rev-parse','HEAD')

    def git(self,*args):
        env={**os.environ,'GIT_AUTHOR_DATE':'2024-02-03T04:05:06+05:30','GIT_COMMITTER_DATE':'2024-02-03T05:06:07+05:30'}
        return subprocess.run(['git','-C',str(self.root),*args],env=env,text=True,capture_output=True,check=True).stdout.strip()

    def write(self,path,raw):
        (self.root/path).write_bytes(raw)

    def commit(self,message):
        self.git('add','-A');self.git('commit','-qm',message)

    def blame(self,**kwargs):
        return file_blame(self.root,'new.kt',**kwargs)

    def test_ranges_and_origin(self):
        g=self.blame();self.assertTrue(g['complete']);self.assertEqual(g['git_blame_total_lines'],5)
        self.assertEqual([(n['git_blame_start'],n['git_blame_end'],n['git_commit']) for n in g['nodes']],[(1,1,self.head),(2,3,self.base),(4,5,self.head)])
        n=g['nodes'][1];self.assertEqual(n['git_blame_origin_path'],self.path);self.assertEqual(n['git_blame_origin_line'],2);self.assertTrue(n['git_blame_boundary']);self.assertEqual(n['git_author'],'First');self.assertEqual(n['git_author_date'],'2024-02-03T04:05:06+05:30')

    def test_metadata_default(self):
        g=self.blame();self.assertFalse(g['git_blame_content']);self.assertNotIn('private@example.test',str(g));self.assertNotIn('<script>',str(g));self.assertTrue(all('git_blame_lines' not in n for n in g['nodes']))

    def test_content_html(self):
        g=self.blame(include_content=True);self.assertEqual([s for n in g['nodes'] for s in n['git_blame_lines']],['<script>','two','three','FOUR','five']);html=render_blame(g);self.assertIn('&lt;script&gt;',html);self.assertNotIn('<script>',html);self.assertIn('default-src',html);self.assertIn(self.path,html)

    def test_pinned_read_only(self):
        self.write('new.kt',b'local change');g=self.blame(ref='main');self.assertEqual(g['revision'],self.head);self.assertEqual(g['git_blame_total_lines'],5);self.assertEqual((self.root/'new.kt').read_bytes(),b'local change');self.assertEqual(self.git('rev-parse','HEAD'),self.head)

    def test_old_revision(self):
        g=file_blame(self.root,self.path,self.base);self.assertEqual(len(g['nodes']),1);self.assertEqual(g['nodes'][0]['git_blame_count'],5);self.assertEqual(g['nodes'][0]['git_commit'],self.base)

    def test_empty_and_binary(self):
        self.write('empty.kt',b'');self.write('bin',b'\0\xff');self.commit('extra');self.assertEqual(file_blame(self.root,'empty.kt')['nodes'],[])
        with self.assertRaises(ValueError):file_blame(self.root,'bin')

    def test_shallow(self):
        target=Path(self.tmp.name)/'shallow';subprocess.run(['git','clone','-q','--depth=1',self.root.as_uri(),str(target)],check=True)
        g=file_blame(target,'new.kt');self.assertFalse(g['complete']);self.assertTrue(g['git_blame_shallow']);self.assertTrue(all(n['git_blame_boundary'] for n in g['nodes']))

    def test_invalid_and_budget(self):
        for path in ('../x','missing','/tmp/x'):
            with self.assertRaises(ValueError):file_blame(self.root,path)
        with self.assertRaises(ValueError):self.blame(ref='--all')
        with patch('archsonde.integrations.git_diff.MAX_LINES',1):
            with self.assertRaises(ValueError):self.blame()

    def test_quoted_path(self):
        self.assertEqual(origin_path(b'"a\\t\\042.kt"'),'a\t".kt')
        with self.assertRaises(ValueError):origin_path(b'"a\\q"')

    def test_incomplete_coverage(self):
        with self.assertRaises(ValueError):parse_incremental(b'',1)
        with self.assertRaises(ValueError):parse_incremental(b'a'*40+b' 1 1 1\nfilename a\n',1)

    def test_ignore_revisions_config(self):
        ignored=self.root/'ignore-revs';ignored.write_text(self.head+'\n',encoding='utf-8');self.git('config','blame.ignoreRevsFile',str(ignored))
        self.assertEqual(self.blame()['nodes'][0]['git_commit'],self.head)

    def test_invalid_html_range(self):
        g=self.blame();g['nodes'][0]['git_blame_start']=2
        with self.assertRaises(ValueError):render_blame(g)
