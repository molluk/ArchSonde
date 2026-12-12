# SPDX-License-Identifier: GPL-3.0-only
"""Реальный экспериментальный FIR 1.9.0 без Gradle и генерации классов."""
import base64
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

HELPER = Path(__file__).resolve().parents[2] / 'archsonde/jvm/KotlinFirGraph.java'
JARS = ('kotlin-compiler.jar', 'kotlin-stdlib.jar', 'kotlin-reflect.jar',
        'trove4j.jar', 'annotations-13.0.jar', 'kotlin-script-runtime.jar')


def local_jars():
    exe = shutil.which('kotlinc')
    if not exe or not shutil.which('java'):
        return []
    home = Path(exe).resolve().parent.parent
    try:
        version = (home/'build.txt').read_text().strip()
    except OSError:
        return []
    jars = [home/'lib'/name for name in JARS]
    return jars if (version == '1.9.0' or version.startswith('1.9.0-release-')) and all(p.is_file() for p in jars) else []


@unittest.skipUnless(local_jars(), 'Kotlin 1.9.0 and JDK required')
class FirHelperTests(unittest.TestCase):
    def analyze(self, files):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); src = root/'src'; src.mkdir()
            for name, text in files.items():
                (src/name).write_text(text, encoding='utf-8')
            manifest = root/'files.txt'; manifest.write_text('\n'.join(sorted(files)))
            cp = root/'cp.txt'; cp.write_text(str(local_jars()[1]))
            java_roots = root/'java.txt'; java_roots.touch()
            env = {k:v for k,v in os.environ.items() if k not in {'JDK_JAVA_OPTIONS','JDK_JAVAC_OPTIONS','JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','CLASSPATH','KOTLIN_HOME'}}
            run = subprocess.run(['java','-Xmx512m','--class-path',os.pathsep.join(map(str,local_jars())),str(HELPER),str(src),str(manifest),str(cp),str(java_roots)],cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=90)
            self.assertFalse(list(root.rglob('*.class')))
            self.assertNotIn(b'hidden', run.stdout)
            return [[base64.b64decode(v,validate=True).decode() for v in line.split('\t')] for line in run.stdout.decode('ascii').splitlines()]

    def test_overloads_and_external(self):
        rows=self.analyze({'A.kt':'fun target(x: Int) {}\nfun target(x: Long) {}\nfun run() { target(1); println("hidden") }\n'})
        self.assertIn(['coverage','clean','1.9.0'],rows)
        call=next(r for r in rows if r[0]=='call' and r[6]=='resolved')
        self.assertEqual(call[2],'kt:A.kt:0')
        self.assertTrue(any(r[0]=='call' and r[7]=='kotlin.io.println' and r[8:]==['','',''] for r in rows))

    def test_errors_and_nested_bodies(self):
        rows=self.analyze({'A.kt':'fun target() {}\nfun run() { target(); missing(); val x = { target() }; fun nested() { target() } }\n'})
        self.assertIn(['coverage','partial','1.9.0'],rows)
        self.assertIn(['diagnostic','A.kt','2','UNRESOLVED_REFERENCE'],rows)
        self.assertEqual([r[6] for r in rows if r[0]=='call'],['inferred','unresolved'])

    def test_cross_file_member(self):
        rows=self.analyze({'A.kt':'class Player { fun play(x:Int) {}; fun run() { play(1) } }\n', 'B.kt':'fun go() { Player().run() }\n'})
        methods={r[1]:r[2] for r in rows if r[0]=='method'}
        self.assertEqual({(methods[r[1]],methods[r[2]]) for r in rows if r[0]=='call' and r[6]=='resolved'},{('run','play'),('go','run')})
        self.assertTrue(any(r[0]=='class' and r[2]=='Player' for r in rows))
