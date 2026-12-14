# SPDX-License-Identifier: GPL-3.0-only
"""Регрессии мультипроектных снимков, фильтров и сохранения."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from archsonde.core.workspace import make_session, workspace_graph, save_session, read_json, default_sessions_dir
from archsonde.core.toolchains import inventory
from archsonde.core.workspace_refresh import refresh_session, refresh_file


def fixture():
    graph = dict(schema_version=1, nodes=[dict(id='project'),dict(id='method:1')], edges=[dict(source='project',target='method:1',kind='contains')])
    return dict(session_version=1,name='demo',projects=[dict(id=k,name=k,graph=graph) for k in ['app','sdk','adv']],links=[{'from':'app','to':'sdk'},{'from':'sdk','to':'adv'}],view=dict(projects=['app','sdk','adv'],focus='sdk:method:1',search='play'))


class WorkspaceTests(unittest.TestCase):
    def test_namespaces(self):
        g = workspace_graph(fixture())
        self.assertEqual(len({n['id'] for n in g['nodes']}),9)
        self.assertEqual([(e['source'],e['target']) for e in g['edges'] if e['kind']=='project_depends_on'], [('app:@project','sdk:@project'),('sdk:@project','adv:@project')])

    def test_filter(self):
        g = workspace_graph(fixture(), ['app','adv'])
        self.assertEqual({n['project_id'] for n in g['nodes']},{'app','adv'})
        self.assertFalse(any(e['kind']=='project_depends_on' for e in g['edges']))
        self.assertIsNone(g['view']['focus'])
        self.assertEqual(workspace_graph(fixture(),[])['nodes'],[])

    def test_invalid(self):
        for field in ['projects','links','focus']:
            s=fixture()
            if field=='projects': s['projects'].append(s['projects'][0])
            elif field=='links': s['links'].append({'from':'app','to':'missing'})
            else: s['view']['focus']='missing'
            with self.assertRaises(ValueError): workspace_graph(s)

    def test_roundtrip_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'custom'/'session.json'
            s=fixture()
            save_session(s,path)
            self.assertEqual(read_json(path),s)
            with self.assertRaises(FileExistsError): save_session(s,path)
            s['view']['projects']=['adv']
            save_session(s,path,replace=True)
            self.assertEqual(read_json(path)['view']['projects'],['adv'])

    def test_manifest_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            g=root/'graph.json'
            g.write_text(json.dumps(fixture()['projects'][0]['graph']))
            s=make_session(dict(name='demo',projects=[dict(id='app',graph='graph.json')]),root)
            g.unlink()
            self.assertEqual(len(workspace_graph(s)['nodes']),3)

    def test_default_override(self):
        with patch.dict('os.environ', {'ARCHSONDE_SESSIONS_DIR':'/custom'}):
            self.assertEqual(default_sessions_dir(),Path('/custom'))

    @patch('archsonde.core.toolchains.shutil.which', return_value=None)
    @patch('archsonde.core.toolchains.subprocess.run')
    def test_missing_tools(self, run, which):
        self.assertTrue(all(t['status']=='missing' for t in inventory(True)['tools'].values()))
        run.assert_not_called()

    @patch('archsonde.core.toolchains.shutil.which', return_value='/trusted/tool')
    @patch('archsonde.core.toolchains.subprocess.run')
    def test_inventory_no_execution(self, run, which):
        self.assertTrue(all(t['status']=='available' for t in inventory()['tools'].values()))
        run.assert_not_called()

    def test_invalid_tool_override(self):
        with self.assertRaises(ValueError): inventory(overrides={'java':'relative'})

    @patch('archsonde.core.toolchains.shutil.which', return_value=None)
    @patch('archsonde.core.toolchains.subprocess.run')
    def test_inventory_selected_kotlin_distribution(self, run, which):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'build.txt').write_text('2.2.20', encoding='ascii')
            result = inventory(kotlin_home=root)
            self.assertEqual(result['kotlin_analysis']['status'], 'unsupported_version')
            self.assertEqual(result['kotlin_analysis']['version'], '2.2.20')
            self.assertEqual(result['tools']['kotlinc']['status'], 'missing')
            run.assert_not_called()


    def test_explicit_interactions_keep_namespaces_and_no_shortcuts(self):
        s=fixture()
        s['interactions']=[
            dict(**{'from':'app','to':'sdk'},from_node='method:1',to_node='method:1',kind='android_intent',contract='open_item'),
            dict(**{'from':'sdk','to':'adv'},from_node='method:1',to_node='method:1',kind='http_api',contract='catalog')]
        g=workspace_graph(s)
        edges=[e for e in g['edges'] if e['kind'].startswith('interaction_')]
        self.assertEqual([(e['source'],e['target'],e['evidence']) for e in edges],
                         [('app:method:1','sdk:method:1','user_declared'),('sdk:method:1','adv:method:1','user_declared')])
        self.assertEqual(edges[0]['contract'],'open_item')
        self.assertFalse(any(e['kind'].startswith('interaction_') for e in workspace_graph(s,['app','adv'])['edges']))
        self.assertEqual(len([e for e in workspace_graph(s,link_jvm=True)['edges'] if e['kind'].startswith('interaction_')]),2)

    def test_invalid_interaction_is_rejected_even_when_hidden(self):
        s=fixture()
        s['interactions']=[dict(**{'from':'app','to':'sdk'},from_node='missing',to_node='method:1',kind='android_intent')]
        with self.assertRaises(ValueError):
            workspace_graph(s,['adv'])
        s['interactions'][0]['from_node']='method:1'
        s['interactions'][0]['kind']='calls'
        with self.assertRaises(ValueError):
            workspace_graph(s)


class WorkspaceRefreshTests(unittest.TestCase):
    def initial(self):
        s=fixture()
        for p in s['projects']:
            p['graph']['analysis']='inventory'
            p['graph']['nodes'][0].update(kind='project',name=p['id'])
        s['notes']=['manual investigation']
        return s

    def test_preserves_other_projects_and_view(self):
        s=self.initial();before=json.dumps(s)
        g=dict(s['projects'][1]['graph'],nodes=[dict(id='project',kind='project',name='sdk')],edges=[])
        updated=refresh_session(s,'sdk',g,input_kind='graph')
        self.assertEqual(json.dumps(s),before)
        self.assertEqual(updated['projects'][0],s['projects'][0])
        self.assertEqual(updated['projects'][2],s['projects'][2])
        self.assertEqual(updated['links'],s['links'])
        self.assertEqual(updated['notes'],s['notes'])
        self.assertEqual(updated['view']['search'],'play')
        self.assertIsNone(updated['view']['focus'])
        self.assertTrue(updated['analysis_refresh']['focus_reset'])
        self.assertEqual(len(updated['analysis_refresh']['previous_session_sha256']),64)

    def test_changed_interaction_and_wrong_analysis_rejected(self):
        s=self.initial()
        s['interactions']=[dict(**{'from':'app','to':'sdk'},from_node='method:1',to_node='method:1',kind='ipc')]
        original=s['projects'][0]['graph']
        for graph in (dict(original,analysis='java_source'),
                      dict(original,nodes=[dict(id='project',kind='project',name='app'),dict(id='method:1',name='new')])):
            with self.assertRaises(ValueError):refresh_session(s,'app',graph,input_kind='graph')
        updated=refresh_session(s,'app',original,input_kind='graph')
        self.assertEqual(updated['interactions'],s['interactions'])

    def test_refresh_from_source_and_import_without_overwrite(self):
        from archsonde.core.graph import scan
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);project=root/'app';project.mkdir()
            s=self.initial();s['projects'][0]['graph']=scan(project)
            old=root/'old.json';save_session(s,old)
            old_bytes=old.read_bytes()
            (project/'Main.kt').write_text('class Main',encoding='utf-8')
            new=root/'new.json'
            meta=refresh_file(old,'app',project,new)
            self.assertTrue(any(n.get('path')=='Main.kt' for n in read_json(new)['projects'][0]['graph']['nodes']))
            self.assertEqual(old.read_bytes(),old_bytes)
            self.assertEqual(meta['saved'],str(new))
            with self.assertRaises(FileExistsError):refresh_file(old,'app',project,new)
            with self.assertRaises(FileExistsError):refresh_file(old,'app',project,old)
            graph=root/'graph.json';graph.write_text(json.dumps(scan(project)),encoding='utf-8')
            imported=root/'imported.json';refresh_file(new,'app',graph,imported,input_kind='graph')
            self.assertEqual(read_json(imported)['projects'][0]['graph'],read_json(new)['projects'][0]['graph'])
