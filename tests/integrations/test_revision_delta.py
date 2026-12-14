# SPDX-License-Identifier: GPL-3.0-only
"""Синтетический Git-репозиторий, общий CLI/MCP и безопасный локальный отчёт."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from archsonde.cli.dispatch import main
from archsonde.integrations.git_revision_delta import revision_diff
from archsonde.integrations.mcp_server import SnapshotTools
from archsonde.ui.revision_delta import render_delta
from archsonde.ui.studio import render_studio
from archsonde.ui.desktop import operations, argv_for, is_html_operation
from tests.core.test_revision_delta import graph, cls, method, edge, A, B
from archsonde.core.revision_delta import compare_revisions


class RevisionIntegrationTests(unittest.TestCase):
    def fixture(self):
        a = graph([cls(),method('m','run')], [edge('c','m')])
        b = graph([cls(),method('m','run'),method('n','<script>'),method('z','save')],
                  [edge('c','m'),edge('c','n'),edge('c','z'),edge('m','z','calls')])
        return a,b

    def test_pin_and_cli_mcp_parity(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def git(*args):
                return subprocess.check_output(['git','-C',temp,*args],text=True).strip()
            git('init','-q')
            git('config','user.name','Fixture')
            git('config','user.email','fixture@example.invalid')
            git('commit','--allow-empty','-qm','first')
            before = git('rev-parse','HEAD')
            git('commit','--allow-empty','-qm','second')
            after = git('rev-parse','HEAD')
            a,b = self.fixture()
            left,right,out = (root/name for name in ('a.json','b.json','delta.json'))
            left.write_text(json.dumps(a)); right.write_text(json.dumps(b))
            head = git('rev-parse','HEAD')
            d = revision_diff(root,'HEAD^','HEAD',left,right)
            self.assertEqual((d['delta_before'],d['delta_after']),(before,after))
            self.assertEqual(git('rev-parse','HEAD'),head)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(['project','revision-diff',temp,'HEAD^','HEAD',str(left),str(right),'--output',str(out)]),0)
            self.assertEqual(json.loads(out.read_text()),d)
            mcp = SnapshotTools(d)
            args = dict(section='nodes',status='after_only',limit=1,offset=0)
            first = mcp.invoke('list_revision_changes',args)
            self.assertEqual(first['next_offset'],1)
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(main(['graph','revision-changes',str(out),'--status','after_only','--limit','1']),0)
            self.assertEqual(json.loads(stdout.getvalue()),first)
            rows = mcp.invoke('list_revision_changes',dict(section='edges',kind='calls'))['items']
            self.assertEqual(len(rows),1)
            self.assertIn('save',rows[0]['target_identity'])
            with self.assertRaises(ValueError):
                SnapshotTools(a).invoke('list_revision_changes',{})
            with self.assertRaises(ValueError):
                mcp.invoke('list_revision_changes',{'path':temp})

    def test_html_and_desktop(self):
        a,b = self.fixture()
        d = compare_revisions(a,b,A,B)
        html = render_delta(d,str,'ru')
        self.assertIn('&lt;script&gt;',html)
        self.assertNotIn('<script>',html)
        self.assertIn('Content-Security-Policy',html)
        self.assertEqual(render_studio(d,str,'ru'),html)
        op = next(c for c in operations() if c[0]=='revision-diff')
        values = dict(path='repo',before='old',after='new',left='before.json',right='after.json',**{'--html':True})
        self.assertTrue(is_html_operation('revision-diff',values))
        self.assertEqual(argv_for(op,values),['project','revision-diff','repo','old','new','before.json','after.json','--html'])
