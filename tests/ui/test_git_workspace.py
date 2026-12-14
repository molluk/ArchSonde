# SPDX-License-Identifier: GPL-3.0-only
import time
import unittest
from archsonde.integrations.git_history import file_history
from archsonde.integrations.git_commit import commit_files
from archsonde.integrations.git_navigation import selected_commit, selected_diff
from tests.integrations import test_git_commit


class NavigationTests(unittest.TestCase):
    def setUp(self):
        self.case=test_git_commit.Tests();self.addCleanup(self.case.doCleanups);self.case.setUp()
        self.repo=self.case.root

    def test_selection_rename_and_delete(self):
        g=file_history(self.repo,'новый [1].kt')
        self.assertEqual(selected_commit(self.repo,g,self.case.head),[self.case.base])
        snap=commit_files(self.repo,self.case.head)
        for n in snap['nodes']:
            diff=selected_diff(self.repo,snap,n['id'])
            self.assertEqual(diff['git_diff_before'],self.case.base)
            self.assertEqual(diff['git_diff_after'],self.case.head)
            self.assertEqual(diff['git_diff_old_path'],n['git_file_old_path'] or n['git_file_new_path'])
            self.assertEqual(diff['git_diff_path'],n['git_file_new_path'] or n['git_file_old_path'])
        self.assertEqual(self.case.git('status','--porcelain'),'')

    def test_projected_parent_is_not_direct_parent(self):
        self.case.write('unrelated','one');self.case.commit('unrelated');parent=self.case.git('rev-parse','HEAD')
        self.case.write('new.kt','changed');self.case.commit('second change');sha=self.case.git('rev-parse','HEAD')
        g=file_history(self.repo,'new.kt')
        self.assertNotIn(parent,{n['id'] for n in g['nodes']})
        self.assertEqual(selected_commit(self.repo,g,sha),[parent])
        with self.assertRaises(ValueError):selected_commit(self.repo,g,parent)

    def test_root_and_non_regular(self):
        snap=commit_files(self.repo,self.case.base)
        with self.assertRaises(ValueError):selected_diff(self.repo,snap,snap['nodes'][0]['id'])
        (self.repo/'link').symlink_to('new.kt');self.case.commit('link');snap=commit_files(self.repo)
        with self.assertRaises(ValueError):selected_diff(self.repo,snap,snap['nodes'][0]['id'])
        with self.assertRaises(ValueError):selected_diff(self.repo,snap,'absent')

    def test_merge_parent_selection(self):
        self.case.git('switch','-qc','side',self.case.base)
        self.case.write('side.kt','side');self.case.commit('side');side=self.case.git('rev-parse','HEAD')
        self.case.git('switch','main');self.case.git('merge','--no-ff','-qm','merge','side')
        sha=self.case.git('rev-parse','HEAD')
        # Selection may be supplied by a projected file-history snapshot; parent lookup is independent of its edges.
        graph=dict(analysis='git_file_history',nodes=[dict(id=sha,kind='git_commit')],edges=[])
        self.assertEqual(selected_commit(self.repo,graph,sha),[self.case.head,side])
        with self.assertRaises(ValueError):commit_files(self.repo,sha)
        for index,parent in enumerate([self.case.head,side],1):
            snap=commit_files(self.repo,sha,parent=index)
            for node in snap['nodes']:
                self.assertEqual(selected_diff(self.repo,snap,node['id'])['git_diff_before'],parent)

    def test_native_window_flow(self):
        try:
            import tkinter as tk
            from tkinter import ttk
            root=tk.Tk();root.withdraw()
        except Exception:self.skipTest('Tk display unavailable')
        from archsonde.ui.git_workspace import launch_git_workspace
        self.addCleanup(root.destroy)
        win=launch_git_workspace(root)
        def children(w):
            for c in w.winfo_children():yield c;yield from children(c)
        def wait(check):
            until=time.monotonic()+10
            while time.monotonic()<until:
                root.update()
                if check():return
                time.sleep(.01)
            self.fail('Timed out waiting for Git panel')
        entries=[w for w in children(win) if type(w) is ttk.Entry]
        entries[0].insert(0,str(self.repo));entries[1].insert(0,'новый [1].kt')
        buttons={w.cget('text'):w for w in children(win) if isinstance(w,ttk.Button)}
        history,files=[w for w in children(win) if isinstance(w,ttk.Treeview)]
        diff=next(w for w in children(win) if isinstance(w,tk.Text))
        buttons['git_workspace_load'].invoke();wait(lambda:history.exists(self.case.head))
        history.selection_set(self.case.head);buttons['git_workspace_commit'].invoke();wait(lambda:len(files.get_children())==3)
        selected=next(i for i in files.get_children() if files.item(i,'values')[0]=='A')
        files.selection_set(selected);buttons['git_workspace_diff'].invoke();wait(lambda:'diff_added' in diff.get('1.0','end'))
        self.assertIn('+ new',diff.get('1.0','end'))
        win.destroy()


if __name__=='__main__':unittest.main()
