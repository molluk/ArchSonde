# SPDX-License-Identifier: GPL-3.0-only
"""Интеграция с реальным JDK: анализ уже скомпилированных библиотек."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from archsonde.jvm.class_dirs import validate_class_dirs
from archsonde.jvm.java import java_graph
from archsonde.core.workspace_links import link_calls


class ClassDirTests(unittest.TestCase):
    def test_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            self.assertEqual(validate_class_dirs([p,p]), [p.resolve()])
            f = p/'library.jar'; f.touch()
            with self.assertRaises(ValueError): validate_class_dirs([f])
            with self.assertRaises(ValueError): validate_class_dirs([p]*33)

    @unittest.skipUnless(shutil.which('java') and shutil.which('javac'), 'JDK required')
    def test_real_three_projects(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {k:v for k,v in os.environ.items() if k not in {'JDK_JAVA_OPTIONS','JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVAC_OPTIONS','CLASSPATH'}}
            def source(project, name, code, deps=()):
                src = root/project; src.mkdir()
                f = src/(name+'.java'); f.write_text(code, encoding='utf-8')
                out = root/(project+' classes'); out.mkdir()
                subprocess.run(['javac','-proc:none','-d',str(out),'-classpath',os.pathsep.join(map(str,deps)) or str(out),str(f)],env=env,check=True,timeout=30)
                g = java_graph(src, class_dirs=deps)
                self.assertTrue(g['compiler_clean'],g['diagnostics'])
                return g,out
            adv, a = source('adv','Adv','package demo; public class Adv { public static void show(int n) {} }')
            sdk, s = source('sdk','SDK','package demo; public class SDK { public static void play(int n) { Adv.show(n); } public static void play(long n) {} }',[a])
            app, _ = source('app','App','package demo; public class App { public void run() { SDK.play(1); } }',[s,a])
            nodes,edges=[],[]
            for key,g in [('app',app),('sdk',sdk),('adv',adv)]:
                nodes.append(dict(id=key+':@project',kind='workspace_project',project_id=key))
                nodes.extend(dict(n,id=key+':'+n['id'],original_id=n['id'],project_id=key) for n in g['nodes'])
                edges.extend(dict(e,source=key+':'+e['source'],target=key+':'+e['target']) for e in g['edges'])
            edges += [dict(source='app:@project',target='sdk:@project',kind='project_depends_on'),dict(source='sdk:@project',target='adv:@project',kind='project_depends_on')]
            result = link_calls(dict(nodes=nodes,edges=edges))
            by_id = {n['id']:n for n in nodes}
            matched = [e for e in result['edges'] if e.get('resolution')=='cross_project_identity']
            self.assertEqual(len(matched),2)
            self.assertEqual({(by_id[e['source']]['project_id'],by_id[e['target']]['project_id'],by_id[e['target']]['jvm_signature']) for e in matched},{('app','sdk','(I)V'),('sdk','adv','(I)V')})
            self.assertTrue(all(e['evidence']=='inferred' for e in matched))
