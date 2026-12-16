# SPDX-License-Identifier: GPL-3.0-only
"""Сквозная проверка stdio через публичный CLI; без сети и реальных данных."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.integrations.test_mcp_server import fixture, req, PROTOCOL


class McpCliTests(unittest.TestCase):
    def test_stdio_subprocess(self):
        graph, report = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            g, r = root / 'graph.json', root / 'report.json'
            g.write_text(json.dumps(graph), encoding='utf-8')
            r.write_text(json.dumps(report), encoding='utf-8')
            requests = [req(1, 'initialize', {'protocolVersion': PROTOCOL, 'capabilities': {}, 'clientInfo': {'name':'fixture','version':'1'}}), dict(jsonrpc='2.0', method='notifications/initialized'), req(2, 'tools/list'), req(3, 'tools/call', {'name':'get_error','arguments':{'error':'error:1'}})]
            payload = '\n'.join(json.dumps(x) for x in requests) + '\n'
            result = subprocess.run([sys.executable, '-m', 'archsonde', 'mcp', 'serve', str(g), '--report', str(r)], input=payload, text=True, capture_output=True, timeout=20, env={**os.environ, 'ARCHSONDE_CONFIG_DIR':tmp})
            self.assertEqual(result.returncode, 0, result.stderr)
            responses = [json.loads(x) for x in result.stdout.splitlines()]
            self.assertEqual([x['id'] for x in responses], [1,2,3])
            self.assertEqual(len(responses[1]['result']['tools']), 22)
            self.assertNotIn('SECRET', result.stdout)
            self.assertFalse(responses[2]['result']['isError'])


    def test_graph_audit_cli_matches_mcp(self):
        from archsonde.integrations.mcp_server import SnapshotTools
        graph,_=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            g=Path(tmp)/'graph.json'
            g.write_text(json.dumps(graph),encoding='utf-8')
            cmd=[sys.executable,'-m','archsonde','graph','audit',str(g),'a','--section','issues','--limit','1']
            result=subprocess.run(cmd,text=True,capture_output=True,timeout=20,
                                  env={**os.environ,'ARCHSONDE_CONFIG_DIR':tmp})
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout),
                             SnapshotTools(graph).invoke('audit_call_chain',{'node':'a','section':'issues','limit':1}))


    def test_android_contract_review_cli_matches_mcp(self):
        from archsonde.integrations.mcp_server import SnapshotTools
        from tests.core.test_android_contract_review import fixture as contract_fixture
        nodes,outgoing,_=contract_fixture()
        graph=dict(schema_version=1,analysis='workspace',complete=False,
                   nodes=[dict(n,name=n['id']) for n in nodes.values()],
                   edges=[dict(e,evidence='inferred') for es in outgoing.values() for e in es])
        with tempfile.TemporaryDirectory() as tmp:
            g=Path(tmp)/'graph.json'
            g.write_text(json.dumps(graph),encoding='utf-8')
            cmd=[sys.executable,'-m','archsonde','graph','android-contract-review',str(g),'d','--limit','1']
            result=subprocess.run(cmd,text=True,capture_output=True,timeout=20,
                                  env={**os.environ,'ARCHSONDE_CONFIG_DIR':tmp})
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout),SnapshotTools(graph).invoke('review_android_dispatch',{'dispatch':'d','limit':1}))

    def test_provider_requests_cli_matches_mcp(self):
        from archsonde.integrations.mcp_server import SnapshotTools
        from tests.core.test_android_providers import fixture as provider_fixture
        from archsonde.core.android_providers import attach_provider_links
        graph=attach_provider_links(provider_fixture())
        graph['nodes']=[dict(n,name=n.get('name',n['id'])) for n in graph['nodes']]
        graph['edges']=[dict(e,evidence=e.get('evidence','inferred')) for e in graph['edges']]
        with tempfile.TemporaryDirectory() as tmp:
            g=Path(tmp)/'graph.json'
            g.write_text(json.dumps(graph),encoding='utf-8')
            cmd=[sys.executable,'-m','archsonde','graph','android-provider-requests',str(g),'--authority','demo.catalog','--limit','1']
            result=subprocess.run(cmd,text=True,capture_output=True,timeout=20,env={**os.environ,'ARCHSONDE_CONFIG_DIR':tmp})
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout),SnapshotTools(graph).invoke('list_android_provider_requests',{'authority':'demo.catalog','limit':1}))


    def test_provider_handler_cli_matches_mcp(self):
        from archsonde.integrations.mcp_server import SnapshotTools
        from tests.core.test_android_provider_handlers import fixture
        from archsonde.core.android_provider_handlers import attach_provider_handlers
        graph=attach_provider_handlers(dict(fixture(),schema_version=1,analysis='workspace',complete=False))
        graph['nodes']=[dict(n,name=n.get('name',n['id'])) for n in graph['nodes']]
        graph['edges']=[dict(e,evidence=e.get('evidence','inferred')) for e in graph['edges']]
        with tempfile.TemporaryDirectory() as tmp:
            g=Path(tmp)/'graph.json'
            g.write_text(json.dumps(graph),encoding='utf-8')
            cmd=[sys.executable,'-m','archsonde','graph','android-provider-requests',str(g),'--handler-status','handler_candidates']
            result=subprocess.run(cmd,text=True,capture_output=True,timeout=20,env={**os.environ,'ARCHSONDE_CONFIG_DIR':tmp})
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout),SnapshotTools(graph).invoke('list_android_provider_requests',{'handler_status':'handler_candidates'}))


    def test_service_dispatch_cli_matches_mcp(self):
        from archsonde.integrations.mcp_server import SnapshotTools
        from tests.core.test_android_service import fixture as service_fixture
        from archsonde.core.android_service import attach_service_handlers
        graph=attach_service_handlers(dict(service_fixture(),schema_version=1,analysis='workspace',complete=False))
        graph['nodes']=[dict(n,name=n.get('name',n['id'])) for n in graph['nodes']]
        graph['edges']=[dict(e,evidence=e.get('evidence','inferred')) for e in graph['edges']]
        with tempfile.TemporaryDirectory() as tmp:
            g=Path(tmp)/'graph.json'
            g.write_text(json.dumps(graph),encoding='utf-8')
            cmd=[sys.executable,'-m','archsonde','graph','android-dispatches',str(g),'--operation','startService','--service-status','handler_candidates']
            result=subprocess.run(cmd,text=True,capture_output=True,timeout=20,env={**os.environ,'ARCHSONDE_CONFIG_DIR':tmp})
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout),SnapshotTools(graph).invoke('list_android_dispatches',{'operation':'startService','service_status':'handler_candidates'}))

    def test_file_commits_cli_matches_mcp(self):
        from archsonde.integrations.mcp_server import SnapshotTools
        graph=dict(schema_version=1,analysis='git_file_history',revision='b'*40,complete=True,nodes=[dict(id='b'*40,kind='git_commit',name='Change',git_commit='b'*40,git_order=1,git_subject='Change',git_author='Author')],edges=[])
        with tempfile.TemporaryDirectory() as tmp:
            g=Path(tmp)/'history.json'
            g.write_text(json.dumps(graph),encoding='utf-8')
            result=subprocess.run([sys.executable,'-m','archsonde','graph','file-commits',str(g),'--author','Author','--limit','1'],text=True,capture_output=True,timeout=20,env={**os.environ,'ARCHSONDE_CONFIG_DIR':tmp})
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout),SnapshotTools(graph).invoke('list_file_commits',{'author':'Author','limit':1}))

    def test_file_history_all_branches_cli(self):
        from tests.integrations.test_git_history import HistoryTests
        case=HistoryTests();case.setUp()
        try:
            result=subprocess.run([sys.executable,'-m','archsonde','project','file-history',str(case.root),case.file,'--all-branches'],text=True,capture_output=True,timeout=30,env={**os.environ,'ARCHSONDE_CONFIG_DIR':case.tmp.name})
            self.assertEqual(result.returncode,0,result.stderr)
            graph=json.loads(result.stdout)
            self.assertEqual(graph['history_scope'],'local_branches')
            self.assertIsNone(graph['revision'])
            self.assertEqual(len(graph['history_roots']),2)
        finally:
            case.doCleanups()

    def test_file_diff_hunks_cli_matches_mcp(self):
        from archsonde.integrations.mcp_server import SnapshotTools
        from tests.integrations.test_git_diff import DiffTests
        case=DiffTests();case.setUp()
        try:
            g=Path(case.tmp.name)/'diff.json'
            result=subprocess.run([sys.executable,'-m','archsonde','project','file-diff',str(case.root),case.path,case.before,case.after,'--output',str(g)],text=True,capture_output=True,timeout=30,env={**os.environ,'ARCHSONDE_CONFIG_DIR':case.tmp.name})
            self.assertEqual(result.returncode,0,result.stderr)
            graph=json.loads(g.read_text(encoding='utf-8'))
            result=subprocess.run([sys.executable,'-m','archsonde','graph','file-diff-hunks',str(g),'--limit','1'],text=True,capture_output=True,timeout=20,env={**os.environ,'ARCHSONDE_CONFIG_DIR':case.tmp.name})
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout),SnapshotTools(graph).invoke('list_file_diff_hunks',{'limit':1}))
        finally:
            case.doCleanups()

    def test_file_blame_cli_matches_mcp(self):
        from archsonde.integrations.mcp_server import SnapshotTools
        from tests.integrations.test_git_blame import BlameTests
        case=BlameTests();case.setUp()
        try:
            g=Path(case.tmp.name)/'blame.json'
            result=subprocess.run([sys.executable,'-m','archsonde','project','file-blame',str(case.root),'new.kt','--output',str(g)],text=True,capture_output=True,timeout=30,env={**os.environ,'ARCHSONDE_CONFIG_DIR':case.tmp.name})
            self.assertEqual(result.returncode,0,result.stderr)
            graph=json.loads(g.read_text(encoding='utf-8'))
            result=subprocess.run([sys.executable,'-m','archsonde','graph','file-blame-ranges',str(g),'--line','3'],text=True,capture_output=True,timeout=20,env={**os.environ,'ARCHSONDE_CONFIG_DIR':case.tmp.name})
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout),SnapshotTools(graph).invoke('list_file_blame_ranges',{'line':3}))
        finally:
            case.doCleanups()

    def test_commit_file_list_cli_matches_mcp(self):
        from archsonde.integrations.mcp_server import SnapshotTools
        from tests.integrations.test_git_commit import Tests
        case=Tests();case.setUp()
        try:
            g=Path(case.tmp.name)/'commit.json'
            result=subprocess.run([sys.executable,'-m','archsonde','project','commit-files',str(case.root),'--output',str(g)],text=True,capture_output=True,timeout=30,env={**os.environ,'ARCHSONDE_CONFIG_DIR':case.tmp.name})
            self.assertEqual(result.returncode,0,result.stderr)
            graph=json.loads(g.read_text(encoding='utf-8'))
            result=subprocess.run([sys.executable,'-m','archsonde','graph','commit-file-list',str(g),'--status','R'],text=True,capture_output=True,timeout=20,env={**os.environ,'ARCHSONDE_CONFIG_DIR':case.tmp.name})
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout),SnapshotTools(graph).invoke('list_commit_files',{'status':'R','limit':10}))
        finally:
            case.doCleanups()


    def test_runtime_observation_stdio_and_cli_parity(self):
        graph, _ = fixture()
        root = Path(__file__).resolve().parents[2]
        observation = root / 'tests/fixtures/runtime-screen-example.json'
        with tempfile.TemporaryDirectory() as tmp:
            g = Path(tmp) / 'graph.json'
            g.write_text(json.dumps(graph), encoding='utf-8')
            env = {**os.environ, 'ARCHSONDE_CONFIG_DIR':tmp}
            command = [sys.executable, '-m', 'archsonde', 'mcp', 'serve', str(g)]
            requests = [req(1,'initialize',{'protocolVersion':PROTOCOL}),
                        dict(jsonrpc='2.0',method='notifications/initialized'),
                        req(2,'tools/call',{'name':'list_runtime_screens','arguments':{'root':'f2','limit':1}})]
            payload = '\n'.join(json.dumps(x) for x in requests)+'\n'
            result = subprocess.run(command+['--runtime-snapshot',str(observation)], input=payload,
                                    capture_output=True,text=True,timeout=30,env=env)
            self.assertEqual(result.returncode,0,result.stderr)
            response = json.loads(result.stdout.splitlines()[1])['result']
            self.assertFalse(response['isError'])
            expected = subprocess.run([sys.executable,'-m','archsonde','graph','runtime-screens',
                                       str(observation),'--root','f2','--limit','1'],
                                      capture_output=True,text=True,timeout=30,env=env)
            self.assertEqual(expected.returncode,0,expected.stderr)
            page = json.loads(expected.stdout)
            page['root_count'] = len(page.pop('roots'))
            self.assertEqual(json.loads(response['content'][0]['text']),page)
            missing = subprocess.run(command+['--runtime-snapshot',str(Path(tmp)/'absent.json')],
                                     input=payload,capture_output=True,text=True,timeout=30,env=env)
            self.assertNotEqual(missing.returncode,0)
            self.assertEqual(missing.stdout,'')


    def test_runtime_source_cli_matches_mcp(self):
        from tests.runtime.test_screen_source import fixture
        from archsonde.integrations.mcp_server import SnapshotTools
        graph, raw = fixture()
        for n in graph['nodes']:
            n['name'] = n['id']
        for e in graph['edges']:
            e['evidence'] = 'declared'
        graph['complete'] = False
        with tempfile.TemporaryDirectory() as tmp:
            g, r = Path(tmp)/'graph.json', Path(tmp)/'runtime.json'
            g.write_text(json.dumps(graph), encoding='utf-8')
            r.write_text(json.dumps(raw), encoding='utf-8')
            cmd = [sys.executable, '-m', 'archsonde', 'graph', 'runtime-source', str(g), str(r), 'f1']
            result = subprocess.run(cmd, text=True, capture_output=True, timeout=30,
                                    env={**os.environ,'ARCHSONDE_CONFIG_DIR':tmp})
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout), SnapshotTools(graph, runtime_observation=raw).invoke(
                'get_runtime_source_candidates', {'instance':'f1'}))


    def test_runtime_screenshot_bundle_stdio_parity(self):
        from tests.runtime.test_screen_image import capture, png
        from archsonde.runtime.screen_image_bundle import pack_bundle
        graph, _ = fixture()
        raw = capture()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            g, obs, image, bundle = (root / x for x in ('graph.json','obs.json','private.png','bundle.json'))
            g.write_text(json.dumps(graph), encoding='utf-8')
            obs.write_text(json.dumps(raw), encoding='utf-8')
            image.write_bytes(png())
            pack_bundle(raw, ['f2='+str(image)], bundle)
            env = {**os.environ,'ARCHSONDE_CONFIG_DIR':tmp}
            cmd = [sys.executable,'-m','archsonde','mcp','serve',str(g)]
            requests = [req(1,'initialize',{'protocolVersion':PROTOCOL}),
                        dict(jsonrpc='2.0',method='notifications/initialized'),
                        req(2,'tools/call',{'name':'list_runtime_screenshots','arguments':{'instance':'f2'}})]
            payload = '\n'.join(json.dumps(x) for x in requests)+'\n'
            def call(*args):
                return subprocess.run(cmd+list(args),input=payload,text=True,capture_output=True,timeout=30,env=env)
            result = call('--runtime-snapshot',str(obs),'--runtime-images',str(bundle))
            self.assertEqual(result.returncode,0,result.stderr)
            response = json.loads(result.stdout.splitlines()[1])['result']
            self.assertFalse(response['isError'])
            cli = subprocess.run([sys.executable,'-m','archsonde','graph','runtime-images-inspect',
                                  str(obs),str(bundle),'--instance','f2'],capture_output=True,text=True,timeout=30,env=env)
            self.assertEqual(cli.returncode,0,cli.stderr)
            self.assertEqual(json.loads(response['content'][0]['text']),json.loads(cli.stdout))
            self.assertNotIn('png_base64',result.stdout)
            self.assertNotIn(str(image),result.stdout)
            for args in (('--runtime-images',str(bundle)),('--runtime-snapshot',str(obs),'--runtime-images',str(root/'absent'))):
                refused = call(*args)
                self.assertNotEqual(refused.returncode,0)
                self.assertEqual(refused.stdout,'')
            obs.write_text(json.dumps(capture('other')),encoding='utf-8')
            refused = call('--runtime-snapshot',str(obs),'--runtime-images',str(bundle))
            self.assertNotEqual(refused.returncode,0)
            self.assertEqual(refused.stdout,'')
