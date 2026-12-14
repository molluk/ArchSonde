# SPDX-License-Identifier: GPL-3.0-only
"""Compiler and manifest-route integration for the two pinned FIR frontends."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from archsonde.jvm.kotlin import kotlin_graph
from archsonde.core.android_service import attach_service_handlers
from archsonde.core.android_binder import attach_binder_returns
from tests.jvm.test_fir_helper import local_jars

SOURCE = '''package demo
import android.app.Service
import android.content.Intent
import android.os.*
class B : Binder()
class Direct : Service() { override fun onBind(i: Intent): IBinder = B() }
class Field : Service() { private val b: IBinder = B(); override fun onBind(i: Intent): IBinder { return this.b } }
class Null : Service() { override fun onBind(i: Intent): IBinder? = null }
class Mutable : Service() { private var b: IBinder = B(); override fun onBind(i: Intent): IBinder = b }
class Alias : Service() { private val b: IBinder = B(); private val a = b; override fun onBind(i: Intent): IBinder = a }
class Branch : Service() { override fun onBind(i: Intent): IBinder? = if (true) null else B() }
class Anonymous : Service() { override fun onBind(i: Intent): IBinder = object : Binder() {} }
class Fake { fun onBind(i: Intent): IBinder = B() }
class Custom : Service() { private val b: IBinder = B(); get() = field; override fun onBind(i: Intent): IBinder = b }
class Factory : Service() { fun create(): B = B(); override fun onBind(i: Intent): IBinder = create() }
'''


def check_binder(test, **options):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        stubs={'android/content/Intent.java':'package android.content; public class Intent {}',
               'android/os/IBinder.java':'package android.os; public interface IBinder {}',
               'android/os/Binder.java':'package android.os; public class Binder implements IBinder {}',
               'android/app/Service.java':'package android.app; public abstract class Service { public abstract android.os.IBinder onBind(android.content.Intent i); }'}
        files=[]
        for rel,code in stubs.items():
            path=root/'api'/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(code,encoding='utf-8');files.append(str(path))
        classes=root/'classes';classes.mkdir()
        env={k:v for k,v in os.environ.items() if k not in {'JDK_JAVA_OPTIONS','JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVAC_OPTIONS','CLASSPATH'}}
        subprocess.run(['javac','-proc:none','-classpath',str(classes),'-d',str(classes),*files],env=env,check=True,timeout=30)
        src=root/'src';file=src/'app/src/main/kotlin/demo/Services.kt'
        file.parent.mkdir(parents=True);file.write_text(SOURCE,encoding='utf-8')
        g=kotlin_graph(src,class_dirs=[classes],**options)
        test.assertTrue(g['compiler_clean'],g['diagnostics'])
        nodes={n['id']:n for n in g['nodes']}
        methods={nodes[e['source']]['name']:nodes[e['target']] for e in g['edges'] if e['kind']=='contains'
                 and nodes[e['source']]['kind']=='class' and nodes[e['target']].get('name')=='onBind'}
        test.assertEqual({name for name,m in methods.items() if m.get('android_binder_handler_evidence')},set(methods)-{'Fake'})
        actual={name:m['android_binder_return_evidence'] for name,m in methods.items() if m.get('android_binder_return_evidence')}
        test.assertEqual(actual,{'Direct':'direct_new','Field':'final_field_new','Null':'null_literal'})
        typed=[e for e in g['edges'] if e['kind']=='android_binder_return_type']
        test.assertEqual(len(typed),2)
        test.assertTrue(all(nodes[e['target']]['kotlin_class_id']=='demo/B' and e['evidence']=='inferred' for e in typed))
        test.assertFalse(any(n.get('jvm_identity_evidence') for n in methods.values()))
        g=dict(g,nodes=[dict(n,project_id='server') for n in g['nodes']],edges=list(g['edges']))
        g['nodes'].append(dict(id='manifest',kind='android_manifest',project_id='server',path='app/src/main/AndroidManifest.xml',source_set='main',module_id='app'))
        for name in methods:
            d,r,c='dispatch:'+name,'request:'+name,'component:'+name
            common=dict(project_id='client',path='Client.kt',android_target_package='demo',android_target_component='demo.'+name)
            g['nodes'].extend([dict(common,id=d,kind='android_intent_dispatch',android_dispatch_operation='bindService',android_flow_status='dispatch_candidate',android_flow_step_status='linked_steps',android_flow_origin='Intent',android_binding_flags='0'),
                               dict(common,id=r,kind='android_package_request',android_api='setClassName',android_link_status='component_candidate'),
                               dict(id=c,kind='android_component',project_id='server',android_component_type='service',android_component_class='demo.'+name)])
            g['edges'].extend([dict(source=d,target=r,kind='interaction_android_flow_step',android_flow_role='route'),
                               dict(source=r,target=c,kind='interaction_android_package',analyzer='workspace_android_literals'),
                               dict(source='manifest',target=c,kind='contains')])
        result=attach_binder_returns(attach_service_handlers(g))
        test.assertEqual(result['android_binder_returns'],{'binder_class_candidate':2,'null_return':1,'no_return_evidence':6,'unverified_service':1})
        test.assertFalse(list(src.rglob('*.class')))
        file.write_text(SOURCE+'\nfun broken() { unresolvedName() }\n',encoding='utf-8')
        partial=kotlin_graph(src,class_dirs=[classes],**options)
        test.assertFalse(partial['compiler_clean'])
        test.assertFalse(any(n.get('android_binder_handler_evidence') for n in partial['nodes']))
        test.assertFalse(any(e['kind']=='android_binder_return_type' for e in partial['edges']))


@unittest.skipUnless(local_jars() and shutil.which('javac'),'FIR 1.9.0 and JDK required')
class FirBinderAcceptanceTests(unittest.TestCase):
    def test_binder_returns(self):
        check_binder(self,experimental_fir=True)
