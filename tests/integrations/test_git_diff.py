# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from archsonde.integrations.git_diff import file_diff, parse_patch
from archsonde.ui.git_diff import render_diff


class DiffTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.git('init','-q','-b','main')
        self.git('config','user.name','Tester');self.git('config','user.email','test@example.test')
        self.path='src [1].kt';self.write(self.path,b'one\nold\nlast');self.commit('before')
        self.before=self.git('rev-parse','HEAD')
        self.write(self.path,b'one\n<script>\nlast\n');self.commit('after')
        self.after=self.git('rev-parse','HEAD')

    def git(self,*args):
        return subprocess.run(['git','-C',str(self.root),*args],check=True,text=True,capture_output=True).stdout.strip()

    def write(self,path,raw):
        (self.root/path).write_bytes(raw)

    def commit(self,message):
        self.git('add','-A');self.git('commit','-qm',message)

    def diff(self,**kw):
        return file_diff(self.root,self.path,self.before,self.after,**kw)

    def test_metadata_default(self):
        g=self.diff();self.assertEqual((g['git_diff_added'],g['git_diff_deleted']),(2,2));self.assertFalse(g['git_diff_content']);self.assertNotIn('git_diff_rows',g['nodes'][0]);self.assertNotIn('<script>',str(g))

    def test_rows_and_html(self):
        g=self.diff(include_content=True);rows=g['nodes'][0]['git_diff_rows'];self.assertEqual([r['kind'] for r in rows],['context','delete','delete','add','add']);self.assertEqual(rows[3]['new_line'],2);self.assertTrue(rows[2]['no_newline']);page=render_diff(g);self.assertIn('&lt;script&gt;',page);self.assertNotIn('<script>',page);self.assertIn('default-src',page)

    def test_zero_context(self):
        g=self.diff(context=0,include_content=True);self.assertFalse(any(r['kind']=='context' for h in g['nodes'] for r in h['git_diff_rows']))

    def test_read_only_and_pinned(self):
        self.write(self.path,b'working tree')
        g=file_diff(self.root,self.path,'HEAD~1','main');self.assertEqual((g['git_diff_before'],g['git_diff_after']),(self.before,self.after));self.assertEqual((self.root/self.path).read_bytes(),b'working tree');self.assertEqual(self.git('rev-parse','HEAD'),self.after)

    def test_added_deleted(self):
        self.write('new.kt',b'new\nlast');self.commit('add')
        g=file_diff(self.root,'new.kt',self.after,'HEAD',include_content=True);self.assertEqual(g['git_diff_status'],'added');self.assertEqual(g['git_diff_added'],2);self.assertTrue(g['nodes'][0]['git_diff_rows'][-1]['no_newline'])
        self.git('rm','--','new.kt');self.commit('delete');g=file_diff(self.root,'new.kt','HEAD~1','HEAD');self.assertEqual((g['git_diff_status'],g['git_diff_deleted']),('deleted',2))

    def test_explicit_rename(self):
        self.git('mv','--',self.path,'new.kt');self.commit('rename');g=file_diff(self.root,'new.kt',self.after,'HEAD',old_path=self.path);self.assertEqual(g['git_diff_status'],'changed');self.assertEqual(g['git_diff_added'],0);self.assertEqual(g['git_diff_old_path'],self.path)

    def test_binary(self):
        self.write(self.path,b'\x00\xff');self.commit('binary');g=file_diff(self.root,self.path,self.after,'HEAD',include_content=True);self.assertFalse(g['git_diff_text']);self.assertFalse(g['git_diff_content']);self.assertIsNone(g['git_diff_added']);self.assertEqual(g['nodes'],[])

    def test_empty_and_unchanged(self):
        g=file_diff(self.root,self.path,self.after,self.after);self.assertEqual(g['git_diff_status'],'unchanged');self.assertEqual(g['nodes'],[])
        self.write('empty.kt',b'');self.commit('empty');g=file_diff(self.root,'empty.kt',self.after,'HEAD');self.assertEqual(g['git_diff_status'],'added');self.assertEqual(g['git_diff_added'],0)

    def test_limits(self):
        with patch('archsonde.integrations.git_diff.MAX_BLOB',1):
            with self.assertRaises(ValueError):self.diff()
        with patch('archsonde.integrations.git_diff.MAX_LINES',1):
            with self.assertRaises(ValueError):self.diff()
        for context in (-1,21):
            with self.assertRaises(ValueError):self.diff(context=context)

    def test_bad_inputs(self):
        for path in ('../a','missing','/etc/passwd'):
            with self.assertRaises(ValueError):file_diff(self.root,path,self.before,self.after)
        with self.assertRaises(ValueError):file_diff(self.root,self.path,'--all',self.after)

    def test_multiple_hunks(self):
        self.write(self.path,b'a\n'+b'middle\n'*30+b'z\n');self.commit('many');old=self.git('rev-parse','HEAD');self.write(self.path,b'A\n'+b'middle\n'*30+b'Z\n');self.commit('two changes');g=file_diff(self.root,self.path,old,'HEAD',context=1);self.assertEqual(len(g['nodes']),2);self.assertEqual((g['git_diff_added'],g['git_diff_deleted']),(2,2))

    def test_patch_validation(self):
        with self.assertRaises(ValueError):parse_patch(b'@@ -1 +1 @@\n-fake\n+new\n',b'old\n',b'new\n')
