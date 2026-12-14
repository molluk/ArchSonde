# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic Android classpath; only source attribution, not Android runtime."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from archsonde.jvm.java import java_graph
from archsonde.core.android_binder import attach_binder_returns

SOURCE = '''package demo;
import android.app.Service; import android.content.Intent; import android.os.*;
class B extends Binder {}
class Direct extends Service { public IBinder onBind(Intent i){return new B();} }
class Field extends Service { final IBinder b = new B(); public IBinder onBind(Intent i){return this.b;} }
class Null extends Service { public IBinder onBind(Intent i){return null;} }
class Mutable extends Service { IBinder b = new B(); public IBinder onBind(Intent i){return b;} }
class Alias extends Service { final IBinder b = new B(); final IBinder alias=b; public IBinder onBind(Intent i){return alias;} }
class Branch extends Service { public IBinder onBind(Intent i){if(i==null)return null; return new B();} }
class Anonymous extends Service { public IBinder onBind(Intent i){return new Binder(){};} }
class Fake { public IBinder onBind(Intent i){return new B();} }
'''


@unittest.skipUnless(shutil.which('java') and shutil.which('javac'),'JDK required')
class JavaBinderReturnTests(unittest.TestCase):
    def test_compiler_and_workspace(self):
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
            src=root/'src';src.mkdir();(src/'Services.java').write_text(SOURCE,encoding='utf-8')
            g=java_graph(src,class_dirs=[classes])
            self.assertTrue(g['compiler_clean'],g['diagnostics'])
            nodes={n['id']:n for n in g['nodes']}
            methods={nodes[e['source']]['name']:nodes[e['target']] for e in g['edges'] if e['kind']=='contains'
                     and nodes[e['source']]['kind']=='class' and nodes[e['target']].get('name')=='onBind'}
            actual={name:n.get('android_binder_return_evidence') for name,n in methods.items() if n.get('android_binder_return_evidence')}
            self.assertEqual(actual,{'Direct':'direct_new','Field':'final_field_new','Null':'null_literal'})
            typed=[e for e in g['edges'] if e['kind']=='android_binder_return_type']
            self.assertEqual(len(typed),2)
            self.assertTrue(all(nodes[e['target']]['jvm_descriptor']=='Ldemo/B;' for e in typed))
            # Use the same service-handler evidence consumed by the workspace pass.
            g=dict(g,nodes=[dict(n,project_id='server') for n in g['nodes']],edges=list(g['edges']))
            for name,m in methods.items():
                g['nodes'].append(dict(id='d:'+name,kind='android_intent_dispatch',project_id='client',android_dispatch_operation='bindService',android_service_status='handler_candidates'))
                g['edges'].append(dict(source='d:'+name,target=m['id'],kind='interaction_android_service_handler',analyzer='workspace_android_service',evidence='inferred'))
            result=attach_binder_returns(g)
            self.assertEqual(result['android_binder_returns'],{'binder_class_candidate':2,'null_return':1,'no_return_evidence':5})
            self.assertFalse(list(src.rglob('*.class')))
