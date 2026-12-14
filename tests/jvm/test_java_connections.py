# SPDX-License-Identifier: GPL-3.0-only
"""Реальный javac на синтетическом Android API, без выполнения анализируемого кода."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from archsonde.jvm.java import java_graph
from archsonde.gradle.analyzer import tokens
from archsonde.core.android_flow import intent_dispatches, attach_dispatch_senders
from archsonde.core.android_connection import attach_connection_callbacks


SOURCE = '''package demo;
import android.content.*;
import android.os.IBinder;
final class Conn implements ServiceConnection {
 public void onServiceConnected(ComponentName name, IBinder binder) {}
 public void onServiceDisconnected(ComponentName name) {}
 public void onBindingDied(ComponentName name) {}
 public void onNullBinding(ComponentName name) {}
 public void onServiceConnected(ComponentName name, Object unrelated) {}
}
class OpenConn implements ServiceConnection {
 public void onServiceConnected(ComponentName name, IBinder binder) {}
 public void onServiceDisconnected(ComponentName name) {}
}
class Client {
 private final Conn connection = new Conn();
 private final Conn other = new Conn();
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
 void parameter(Context ctx, final Conn c) {
  ctx.unbindService(c);
 }
 void nonFinal(Context ctx, Conn c) {
  ctx.unbindService(c);
 }
 void interfaceType(Context ctx, ServiceConnection c) {
  ctx.unbindService(c);
 }
 void openType(Context ctx, OpenConn c) {
  ctx.unbindService(c);
 }
 void local(Context ctx) {
  final Conn c = new Conn();
  ctx.unbindService(c);
 }
}
'''


def attach(graph, source=SOURCE):
    graph = dict(graph, nodes=[dict(n,project_id='client') for n in graph['nodes']], edges=list(graph['edges']))
    for i,(n,steps) in enumerate(intent_dispatches(tokens(source,source=True))):
        assert not steps
        graph['nodes'].append(dict(n,id=f'dispatch:{i}',kind='android_intent_dispatch',path='Client.java',project_id='client',android_flow_step_status='linked_steps'))
    return attach_dispatch_senders(graph)


@unittest.skipUnless(shutil.which('java') and shutil.which('javac'), 'JDK required')
class JavaConnectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        root = Path(cls.temp.name)
        stubs = {
            'android/content/Intent.java': 'package android.content; public class Intent {}',
            'android/content/ComponentName.java': 'package android.content; public class ComponentName {}',
            'android/os/IBinder.java': 'package android.os; public interface IBinder {}',
            'android/content/ServiceConnection.java': 'package android.content; import android.os.IBinder; public interface ServiceConnection { void onServiceConnected(ComponentName n, IBinder b); void onServiceDisconnected(ComponentName n); default void onBindingDied(ComponentName n) {} default void onNullBinding(ComponentName n) {} }',
            'android/content/Context.java': 'package android.content; public class Context { public boolean bindService(Intent i, ServiceConnection c, int flags) { return false; } public void unbindService(ServiceConnection c) {} }',
        }
        files=[]
        for rel,code in stubs.items():
            path=root/'stubs'/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(code,encoding='utf-8');files.append(str(path))
        cls.classes=root/'classes';cls.classes.mkdir()
        env={k:v for k,v in os.environ.items() if k not in {'JDK_JAVA_OPTIONS','JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVAC_OPTIONS','CLASSPATH'}}
        subprocess.run(['javac','-proc:none','-classpath',str(cls.classes),'-d',str(cls.classes),*files],env=env,check=True,timeout=30)
        cls.root=root/'client';cls.root.mkdir()
        (cls.root/'Client.java').write_text(SOURCE,encoding='utf-8')
        cls.graph=java_graph(cls.root,class_dirs=[cls.classes])
        if not cls.graph['compiler_clean']:
            raise AssertionError(cls.graph['diagnostics'])

    def test_typed_evidence_and_final_slots(self):
        nodes={n['id']:n for n in self.graph['nodes']}
        evidence={nodes[e['source']]['name']:e for e in self.graph['edges'] if e['kind']=='android_connection_type'}
        self.assertEqual(set(evidence),{'start','stop','stopOther','parameter','nonFinal','local'})
        self.assertTrue(all(nodes[e['target']]['jvm_descriptor']=='Ldemo/Conn;' for e in evidence.values()))
        self.assertEqual(evidence['start']['android_connection_slot'],evidence['stop']['android_connection_slot'])
        self.assertNotEqual(evidence['start']['android_connection_slot'],evidence['stopOther']['android_connection_slot'])
        self.assertEqual(evidence['parameter']['android_connection_slot_kind'],'parameter')
        self.assertEqual(evidence['local']['android_connection_slot_kind'],'local_variable')
        self.assertNotIn('android_connection_slot',evidence['nonFinal'])

    def test_callbacks_and_release_type(self):
        g=attach_connection_callbacks(attach(self.graph));nodes={n['id']:n for n in g['nodes']}
        b=nodes['dispatch:0'];u=nodes['dispatch:1']
        self.assertEqual(b['android_connection_status'],'callback_candidates')
        self.assertEqual(b['android_connection_callback_count'],4)
        self.assertEqual(u['android_connection_status'],'type_candidate')
        self.assertEqual(b['android_connection_slot'],u['android_connection_slot'])
        callbacks=[nodes[e['target']] for e in g['edges'] if e['kind']=='interaction_android_connection_callback']
        self.assertEqual({n['name'] for n in callbacks},{'onServiceConnected','onServiceDisconnected','onBindingDied','onNullBinding'})
        self.assertFalse(any('Ljava/lang/Object;' in n['jvm_signature'] for n in callbacks))
        self.assertEqual(g['android_connection_links'],{'callback_candidates':1,'type_candidate':5,'no_typed_connection':2})

    def test_wrong_offset_and_budget(self):
        g=attach(self.graph)
        g['edges']=[dict(e,offset=e['offset']+1) if e['kind']=='android_connection_type' else e for e in g['edges']]
        result=attach_connection_callbacks(g)
        self.assertEqual(result['android_connection_links'],{'unverified_type':6,'no_typed_connection':2})
        g=attach(self.graph);result=attach_connection_callbacks(g,max_edges=len(g['edges']))
        self.assertEqual(result['android_connection_links'],{'budget_exceeded':6,'no_typed_connection':2})
        self.assertFalse(any(e['kind']=='interaction_android_connection_callback' for e in result['edges']))

    def test_ambiguity(self):
        g=attach(self.graph)
        g['edges'].append(dict(next(e for e in g['edges'] if e['kind']=='android_connection_type')))
        result=attach_connection_callbacks(g)
        self.assertEqual(result['android_connection_links']['ambiguous_connection'],1)
        self.assertFalse(any(e['kind']=='interaction_android_connection_callback' for e in result['edges']))

    def test_partial_compiler_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'Client.java').write_text(SOURCE+'\nclass Broken { Missing value; }',encoding='utf-8')
            g=java_graph(root,class_dirs=[self.classes])
            self.assertFalse(g['compiler_clean'])
            self.assertFalse(any(e['kind']=='android_connection_type' for e in g['edges']))
