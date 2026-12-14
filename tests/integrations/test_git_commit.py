import subprocess,tempfile,unittest
from pathlib import Path
from archsonde.integrations.git_commit import commit_files,parse_changes
from archsonde.ui.git_commit import render_commit_files

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.git('init','-qb','main');self.git('config','user.name','Test Author');self.git('config','user.email','test@example.test')
        self.write('old.kt','a\nb\nc\n');self.write('delete.kt','delete');self.commit('root');self.base=self.git('rev-parse','HEAD')
        self.git('mv','old.kt','новый [1].kt');self.git('rm','delete.kt');self.write('new.kt','new');self.commit('change <script>');self.head=self.git('rev-parse','HEAD')
    def git(self,*args):return subprocess.run(['git','-C',str(self.root),*args],check=True,text=True,capture_output=True).stdout.strip()
    def write(self,p,s):(self.root/p).write_text(s,encoding='utf-8')
    def commit(self,s):self.git('add','-A');self.git('commit','-qm',s)
    def test_changes(self):
        g=commit_files(self.root);self.assertEqual(g['git_commit_parent'],self.base);self.assertEqual(g['revision'],self.head);self.assertEqual({n['git_change_status'] for n in g['nodes']},{'R100','A','D'});self.assertEqual(g['git_commit_file_count'],3)
        r=next(n for n in g['nodes'] if n['git_change_status']=='R100');self.assertEqual((r['git_file_old_path'],r['git_file_new_path']),('old.kt','новый [1].kt'))
    def test_root(self):
        g=commit_files(self.root,self.base);self.assertIsNone(g['git_commit_parent']);self.assertEqual(g['git_commit_parents'],[]);self.assertEqual({n['git_change_status'] for n in g['nodes']},{'A'})
    def test_limit(self):
        g=commit_files(self.root,limit=1);self.assertFalse(g['complete']);self.assertEqual(len(g['nodes']),1);self.assertEqual(g['git_commit_file_count'],3)
    def test_merge(self):
        self.git('switch','-qc','side',self.base);self.write('side.kt','side');self.commit('side');side=self.git('rev-parse','HEAD');self.git('switch','main');self.git('merge','--no-ff','-qm','merge','side')
        with self.assertRaisesRegex(ValueError,'choose --parent'):commit_files(self.root)
        a=commit_files(self.root,parent=1);b=commit_files(self.root,parent=2);self.assertEqual(a['git_commit_parents'],[self.head,side]);self.assertEqual(a['git_commit_parent'],self.head);self.assertEqual(b['git_commit_parent'],side);self.assertEqual([n['path'] for n in a['nodes']],['side.kt']);self.assertNotEqual(a['nodes'],b['nodes'])
    def test_no_checkout(self):
        self.write('new.kt','working');g=commit_files(self.root,self.base);self.assertEqual(g['revision'],self.base);self.assertEqual(self.git('rev-parse','HEAD'),self.head);self.assertEqual((self.root/'new.kt').read_text(),'working')
    def test_invalid(self):
        for kwargs in ({'parent':0},{'parent':2},{'limit':0},{'ref':'--all'}):
            with self.assertRaises(ValueError):commit_files(self.root,**kwargs)
    def test_html(self):
        g=commit_files(self.root);html=render_commit_files(g);self.assertIn('&lt;script&gt;',html);self.assertNotIn('<script>',html);self.assertIn('новый [1].kt',html);self.assertIn(self.base,html);self.assertNotIn('test@example.test',html)
    def test_raw(self):
        with self.assertRaises(ValueError):parse_changes(b'invalid\0',1)
    def test_symlink(self):
        (self.root/'link').symlink_to('new.kt');self.commit('link');g=commit_files(self.root);self.assertFalse(g['nodes'][0]['git_file_diff_candidate'])
    def test_empty_commit(self):
        self.git('commit','--allow-empty','-qm','empty');g=commit_files(self.root);self.assertEqual(g['nodes'],[]);self.assertTrue(g['complete'])
if __name__=='__main__':unittest.main()
