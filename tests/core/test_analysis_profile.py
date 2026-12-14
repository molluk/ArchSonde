# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from archsonde.core.analysis_profile import configure, run, validate_profile
from archsonde.core.project_catalog import store, load, save_profile, show_profile, run_profile
from archsonde.core.graph import scan


def session(root,analysis='inventory',**meta):
    graph=dict(scan(root),analysis=analysis,**meta)
    return dict(session_version=1,name='demo',projects=[dict(id='app',name='App',graph=graph)],
                links=[],view=dict(projects=['app'],focus=None,search='play'))


class ProfileTests(unittest.TestCase):
    def test_catalog_saved_profile_reopen_run_and_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'app';root.mkdir();db=root.parent/'catalog.db'
            initial=session(root);a=store(db,initial)
            b=save_profile(db,'demo','app',root,{})
            self.assertNotEqual(a['snapshot'],b['snapshot'])
            self.assertEqual(load(db,'demo',a['snapshot'])[0],initial)
            self.assertEqual(show_profile(db,'demo','app')['profile']['root'],str(root.resolve()))
            (root/'New.kt').write_text('class New',encoding='utf-8')
            c=run_profile(db,'demo','app')
            updated,_=load(db,'demo')
            self.assertEqual(c['snapshot'],load(db,'demo')[1])
            self.assertIn('profile_sha256',updated['analysis_refresh'])
            self.assertTrue(any(n.get('path')=='New.kt' for n in updated['projects'][0]['graph']['nodes']))

    def test_frontend_scope_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);s=session(root,'kotlin_source',compiler_frontend='k2_2_2_20_preview',source_scope=dict(module=':app',variant='debug'))
            options=dict(frontend='k2_2_2_20_preview',source_module=':app',source_variant='debug')
            profile=configure(s,'app',root,options)['projects'][0]['analysis_profile']
            self.assertEqual(validate_profile(profile,s['projects'][0]['graph']),profile)
            for bad in (dict(options,frontend='k1'),dict(options,source_variant='release'),
                        dict(options,manifest_root=str(root)),dict(options,java_executable='relative'),
                        dict(options,command='sh'),dict(options,manifest=str(root/'m'),class_dirs=[str(root)])):
                with self.subTest(bad=bad),self.assertRaises(ValueError):configure(s,'app',root,bad)
            with self.assertRaises(ValueError):configure(session(root),'app',root,dict(frontend='k1'))

    def test_compiler_trust_and_failure_keep_latest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);db=root/'catalog.db'
            initial=session(root,'kotlin_source',compiler_frontend='k2_2_2_20_preview',compiler_clean=True)
            store(db,initial)
            saved=save_profile(db,'demo','app',root,dict(frontend='k2_2_2_20_preview',kotlin_home=str(root)))
            with patch('archsonde.jvm.kotlin.kotlin_graph') as analyzer:
                with self.assertRaises(ValueError):run_profile(db,'demo','app')
                analyzer.assert_not_called()
                graph=initial['projects'][0]['graph']
                analyzer.return_value=dict(graph,compiler_clean=False)
                with self.assertRaises(ValueError):run_profile(db,'demo','app',trust_profile=True)
                self.assertEqual(load(db,'demo')[1],saved['snapshot'])
                analyzer.return_value=graph
                run_profile(db,'demo','app',trust_profile=True)
                analyzer.assert_called_with(root.resolve(),experimental_fir=False,k2_preview=True,kotlin_home=root)

    def test_invalid_profile_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);s=session(root)
            profile=configure(s,'app',root,{})['projects'][0]['analysis_profile']
            for bad in (dict(profile,version=True),dict(profile,root='relative'),dict(profile,options=[])):
                with self.assertRaises(ValueError):validate_profile(bad,s['projects'][0]['graph'])
