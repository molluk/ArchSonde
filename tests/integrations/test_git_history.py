# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from archsonde.integrations.git_history import file_history, normalize_path
from archsonde.ui.git_history import history_layout, render_history


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'repo';self.root.mkdir()
        self.git('init','-q','-b','main')
        self.git('config','user.name','Test Author')
        self.git('config','user.email','not-exported@example.test')
        self.file='src name.kt'
        self.write(self.file,'first\n2\n3\n4\n5\nlast\n');self.git('add','--',self.file);self.git('commit','-qm','base')
        self.base=self.git('rev-parse','HEAD').strip()
        self.git('switch','-qc','feature');self.write(self.file,'first\n2\n3\n4\n5\nfeature\n');self.git('commit','-qam','feature <script>')
        self.feature=self.git('rev-parse','HEAD').strip()
        self.git('switch','-q','main');self.write(self.file,'main\n2\n3\n4\n5\nlast\n');self.git('commit','-qam','main change');self.main=self.git('rev-parse','HEAD').strip();self.write('unrelated','other');self.git('add','unrelated');self.git('commit','-qm','unrelated')
        self.unrelated=self.git('rev-parse','HEAD').strip()
        self.git('merge','--no-ff','-qm','merge feature','feature')
        self.merge=self.git('rev-parse','HEAD').strip()

    def git(self,*args):
        env={**os.environ,'GIT_AUTHOR_DATE':'2024-01-02T03:04:05+02:00','GIT_COMMITTER_DATE':'2024-01-02T04:05:06+02:00'}
        return subprocess.run(['git','-C',str(self.root),*args],env=env,check=True,text=True,capture_output=True).stdout

    def write(self,path,text):
        (self.root/path).write_text(text,encoding='utf-8')

    def test_projection(self):
        g=file_history(self.root,self.file);self.assertEqual(g['nodes'][0]['id'],self.merge);self.assertEqual(g['nodes'][-1]['id'],self.base);self.assertEqual({n['id'] for n in g['nodes']},{self.merge,self.feature,self.main,self.base});self.assertNotIn(self.unrelated,str(g));self.assertTrue(g['complete']);self.assertEqual({(e['source'],e['target']) for e in g['edges']},{(self.merge,self.main),(self.merge,self.feature),(self.feature,self.base),(self.main,self.base)})
    def test_metadata(self):
        n=file_history(self.root,self.file)['nodes'][0];self.assertEqual(n['git_author'],'Test Author');self.assertEqual(n['git_author_date'],'2024-01-02T03:04:05+02:00');self.assertEqual(n['git_commit_date'],'2024-01-02T04:05:06+02:00');self.assertNotIn('not-exported@example.test',str(n));self.assertIn('refs/heads/main',n['git_refs'])
    def test_ref_and_read_only(self):
        g=file_history(self.root,self.file,'feature');self.assertEqual(g['revision'],self.feature);self.assertEqual(self.git('rev-parse','HEAD').strip(),self.merge);self.assertEqual(self.git('status','--porcelain'),'')
    def test_limit(self):
        g=file_history(self.root,self.file,limit=1);self.assertTrue(g['history_truncated']);self.assertFalse(g['complete']);self.assertEqual(g['edges'],[]);self.assertGreater(g['nodes'][0]['git_omitted_parents'],0)
    def test_deleted_and_absent(self):
        self.git('rm','--',self.file);self.git('commit','-qm','delete');self.assertEqual(file_history(self.root,self.file)['nodes'][0]['git_subject'],'delete');self.assertEqual(file_history(self.root,'missing')['nodes'],[])
    def test_invalid(self):
        for path in ('../x','/etc/passwd','a/../b','a//b','C:/x',''):
            with self.assertRaises(ValueError):normalize_path(path)
        for ref in ('--all','not-a-ref'):
            with self.assertRaises(ValueError):file_history(self.root,self.file,ref)
    def test_literal_pathspec(self):
        self.write('a[1].kt','one');self.write('a1.kt','two');self.git('add','--','a[1].kt','a1.kt');self.git('commit','-qm','both');self.write('a1.kt','updated');self.git('commit','-qam','other only');self.assertEqual([n['git_subject'] for n in file_history(self.root,'a[1].kt')['nodes']],['both'])
    def test_layout_html(self):
        g=file_history(self.root,self.file);width,rows=history_layout(g);self.assertGreaterEqual(width,2);self.assertEqual(len(rows),4);page=render_history(g);self.assertIn('&lt;script&gt;',page);self.assertNotIn('<script>',page);self.assertIn('default-src',page);self.assertIn(self.merge[:12],page)
