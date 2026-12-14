# SPDX-License-Identifier: GPL-3.0-only
"""Одинаковый сценарий IPC для FIR 1.9 и закреплённого K2."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from archsonde.jvm.kotlin import kotlin_graph
from archsonde.gradle.analyzer import tokens
from archsonde.core.android_flow import intent_dispatches, attach_dispatch_senders
from archsonde.core.android_connection import attach_connection_callbacks
from tests.jvm.test_fir_helper import local_jars

SOURCE = '''package demo
import android.content.*
import android.os.IBinder
class Conn : ServiceConnection {
    override fun onServiceConnected(name: ComponentName, binder: IBinder) {}
    override fun onServiceDisconnected(name: ComponentName) {}
    override fun onBindingDied(name: ComponentName) {}
    override fun onNullBinding(name: ComponentName) {}
    fun onServiceConnected(name: ComponentName, binder: Any) {}
}
open class OpenConn : ServiceConnection {
    override fun onServiceConnected(name: ComponentName, binder: IBinder) {}
    override fun onServiceDisconnected(name: ComponentName) {}
}
class Client {
    private val connection = Conn()
    fun bind(ctx: Context) {
        val i = Intent()
        ctx.bindService(i, connection, 0)
    }
    fun unbind(ctx: Context) {
        ctx.unbindService(this.connection)
    }
    fun other(ctx: Context, c: ServiceConnection) {
        ctx.unbindService(c)
    }
    fun open(ctx: Context, c: OpenConn) {
        ctx.unbindService(c)
    }
    fun parameter(ctx: Context, c: Conn) {
        ctx.unbindService(c)
    }
}
'''


def check_connection(test, **options):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        stubs={
            'android/content/Intent.java':'package android.content; public class Intent {}',
            'android/content/ComponentName.java':'package android.content; public class ComponentName {}',
            'android/os/IBinder.java':'package android.os; public interface IBinder {}',
            'android/content/ServiceConnection.java':'package android.content; import android.os.IBinder; public interface ServiceConnection { void onServiceConnected(ComponentName n, IBinder b); void onServiceDisconnected(ComponentName n); default void onBindingDied(ComponentName n) {} default void onNullBinding(ComponentName n) {} }',
            'android/content/Context.java':'package android.content; public class Context { public boolean bindService(Intent i, ServiceConnection c, int flags) { return false; } public void unbindService(ServiceConnection c) {} }',
        }
        files=[]
        for rel,code in stubs.items():
            path=root/'stubs'/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(code,encoding='utf-8');files.append(str(path))
        classes=root/'classes';classes.mkdir()
        env={k:v for k,v in os.environ.items() if k not in {'JDK_JAVA_OPTIONS','JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVAC_OPTIONS','CLASSPATH'}}
        subprocess.run(['javac','-proc:none','-classpath',str(classes),'-d',str(classes),*files],env=env,check=True,timeout=30)
        src=root/'src';src.mkdir();(src/'Client.kt').write_text(SOURCE,encoding='utf-8')
        g=kotlin_graph(src,class_dirs=[classes],**options)
        test.assertTrue(g['compiler_clean'],g['diagnostics'])
        g=dict(g,nodes=[dict(n,project_id='client') for n in g['nodes']],edges=list(g['edges']))
        for i,(n,steps) in enumerate(intent_dispatches(tokens(SOURCE,source=True))):
            test.assertEqual(steps,[])
            g['nodes'].append(dict(n,id=f'dispatch:{i}',kind='android_intent_dispatch',path='Client.kt',project_id='client',android_flow_step_status='linked_steps'))
        typed=[e for e in g['edges'] if e['kind']=='android_connection_type']
        test.assertEqual(len(typed),3)
        result=attach_connection_callbacks(attach_dispatch_senders(g))
        test.assertEqual(result['android_connection_links'],{'callback_candidates':1,'type_candidate':2,'no_typed_connection':2})
        nodes={n['id']:n for n in result['nodes']}
        b=nodes['dispatch:0']
        test.assertEqual(b['android_connection_descriptor'],'Ldemo/Conn;')
        test.assertEqual(b['android_connection_type_evidence'],'fir_resolved_class_id')
        test.assertEqual(b['android_connection_callback_count'],4)
        test.assertNotIn('android_connection_slot',b)
        test.assertEqual({nodes[e['target']]['name'] for e in result['edges'] if e['kind']=='interaction_android_connection_callback'},
                         {'onServiceConnected','onServiceDisconnected','onBindingDied','onNullBinding'})
        test.assertFalse(list(src.rglob('*.class')))
        (src/'Broken.kt').write_text('fun broken() { unresolvedName() }',encoding='utf-8')
        partial=kotlin_graph(src,class_dirs=[classes],**options)
        test.assertFalse(partial['compiler_clean'])
        test.assertFalse(any(e['kind']=='android_connection_type' for e in partial['edges']))


@unittest.skipUnless(local_jars() and shutil.which('javac'),'FIR 1.9.0 and JDK required')
class FirConnectionAcceptanceTests(unittest.TestCase):
    def test_typed_connection(self):
        check_connection(self,experimental_fir=True)
