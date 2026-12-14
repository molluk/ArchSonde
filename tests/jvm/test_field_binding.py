# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import shutil
import tempfile
import unittest
from archsonde.jvm.java import java_graph
from archsonde.core.android_connection import attach_connection_callbacks
from tests.jvm import test_java_connections as fixtures

SOURCE='''package demo;
import android.content.*;
import android.os.IBinder;
class Client extends Context {
 private final ServiceConnection connection = new ServiceConnection() {
  public void onServiceConnected(ComponentName n, IBinder b) {}
  public void onServiceDisconnected(ComponentName n) {}
 };
 private final ServiceConnection other = new ServiceConnection() {
  public void onServiceConnected(ComponentName n, IBinder b) {}
  public void onServiceDisconnected(ComponentName n) {}
 };
 void onStart() {
  Intent i = new Intent();
  bindService(i, connection, 0);
 }
 void onStop() {
  this.unbindService(this.connection);
 }
 void releaseOther() {
  unbindService(other);
 }
 void wrongContext(Context ctx) {
  ctx.unbindService(connection);
 }
}
'''


@unittest.skipUnless(shutil.which('java') and shutil.which('javac'),'JDK required')
class FieldBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.JavaConnectionTests.setUpClass()
        cls.addClassCleanup(fixtures.JavaConnectionTests.doClassCleanups)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'Client.java').write_text(SOURCE,encoding='utf-8')
            g=java_graph(root,class_dirs=[fixtures.JavaConnectionTests.classes])
            if not g['compiler_clean']:raise AssertionError(g['diagnostics'])
            cls.graph=fixtures.attach(g,SOURCE)

    def outcome(self,g=None,**kw):
        result=attach_connection_callbacks(self.graph if g is None else g,**kw)
        statuses={n['id']:n['android_binding_field_status'] for n in result['nodes'] if n['kind']=='android_intent_dispatch'}
        pairs=[(e['source'],e['target']) for e in result['edges'] if e['kind']=='interaction_android_binding_field_release']
        return statuses,pairs

    def test_same_field_this(self):
        statuses,pairs=self.outcome()
        self.assertEqual(statuses,{'dispatch:0':'field_release_candidate','dispatch:1':'field_release_candidate',
                                   'dispatch:2':'unmatched_field','dispatch:3':'no_scope'})
        self.assertEqual(pairs,[('dispatch:0','dispatch:1')])

    def test_duplicate_raw_scope(self):
        g=dict(self.graph,edges=list(self.graph['edges']))
        edge=next(e for e in g['edges'] if e['kind']=='android_connection_scope' and e['android_connection_operation']=='bindService')
        g['edges'].append(dict(edge,line=edge['line']+200,offset=edge['offset']+200))
        statuses,pairs=self.outcome(g)
        self.assertEqual(statuses['dispatch:0'],'ambiguous_field')
        self.assertEqual(statuses['dispatch:1'],'ambiguous_field')
        self.assertEqual(pairs,[])

    def test_offset_mismatch(self):
        g=dict(self.graph,edges=[dict(e,offset=e['offset']+1) if e['kind']=='android_connection_scope' and e['android_connection_operation']=='bindService' else e for e in self.graph['edges']])
        statuses,pairs=self.outcome(g)
        self.assertEqual(statuses['dispatch:0'],'unverified_scope')
        self.assertEqual(statuses['dispatch:1'],'unverified_pair')
        self.assertEqual(pairs,[])

    def test_budget(self):
        result=attach_connection_callbacks(self.graph)
        statuses,pairs=self.outcome(max_edges=len(result['edges'])-1)
        self.assertEqual(statuses['dispatch:0'],'budget_exceeded')
        self.assertEqual(pairs,[])
