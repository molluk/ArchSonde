# SPDX-License-Identifier: GPL-3.0-only
import tempfile
from pathlib import Path
import shutil
import unittest
from archsonde.jvm.java import java_graph
from archsonde.core.android_connection import attach_connection_callbacks
from tests.jvm import test_java_connections as fixtures

SOURCE='''package demo;
import android.content.*;
import android.os.IBinder;
class Client {
 private final ServiceConnection connection = new ServiceConnection() {
  public void onServiceConnected(ComponentName name, IBinder binder) {}
  public void onServiceDisconnected(ComponentName name) {}
  public void onBindingDied(ComponentName name) {}
  public void onNullBinding(ComponentName name) {}
 };
 private final ServiceConnection other = new ServiceConnection() {
  public void onServiceConnected(ComponentName name, IBinder binder) {}
  public void onServiceDisconnected(ComponentName name) {}
 };
 private ServiceConnection mutable = new ServiceConnection() {
  public void onServiceConnected(ComponentName name, IBinder binder) {}
  public void onServiceDisconnected(ComponentName name) {}
 };
 void start(Context ctx) {
  Intent i = new Intent();
  ctx.bindService(i, this.connection, 0);
 }
 void stop(Context ctx) {
  ctx.unbindService(connection);
 }
 void stopOther(Context ctx) {
  ctx.unbindService(other);
 }
 void stopMutable(Context ctx) {
  ctx.unbindService(mutable);
 }
 void local(Context ctx) {
  final ServiceConnection c = new ServiceConnection() {
   public void onServiceConnected(ComponentName name, IBinder binder) {}
   public void onServiceDisconnected(ComponentName name) {}
  };
  ctx.unbindService(c);
 }
}
'''


@unittest.skipUnless(shutil.which('java') and shutil.which('javac'), 'JDK required')
class AnonymousJavaConnectionTests(unittest.TestCase):
    def test_anonymous_initializers(self):
        # Reuse the exact synthetic API builder of the named-connection tests.
        fixtures.JavaConnectionTests.setUpClass()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);(root/'Client.java').write_text(SOURCE,encoding='utf-8')
                g=java_graph(root,class_dirs=[fixtures.JavaConnectionTests.classes])
                self.assertTrue(g['compiler_clean'],g['diagnostics'])
                result=attach_connection_callbacks(fixtures.attach(g,SOURCE))
                nodes={n['id']:n for n in result['nodes']}
                self.assertEqual(result['android_connection_links'],{'callback_candidates':1,'type_candidate':3,'no_typed_connection':1})
                typed={e['source']:e['target'] for e in result['edges'] if e['kind']=='interaction_android_connection'}
                self.assertEqual(typed['dispatch:0'],typed['dispatch:1'])
                self.assertNotEqual(typed['dispatch:0'],typed['dispatch:2'])
                self.assertNotEqual(typed['dispatch:2'],typed['dispatch:4'])
                self.assertNotIn('dispatch:3',typed)
                self.assertTrue(nodes['dispatch:0']['android_connection_anonymous'])
                self.assertEqual(nodes['dispatch:0']['android_connection_type_evidence'],'javac_anonymous_initializer')
                self.assertNotIn('android_connection_descriptor',nodes['dispatch:0'])
                self.assertTrue(all('jvm_descriptor' not in nodes[c] for c in typed.values()))
                self.assertEqual(nodes['dispatch:0']['android_connection_callback_count'],4)
        finally:
            fixtures.JavaConnectionTests.doClassCleanups()
