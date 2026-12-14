# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.gradle.analyzer import tokens as tokenize
from archsonde.core.android_constants import ConstantIndex, argument
from archsonde.gradle.android_manifest import package_requests
from archsonde.core.android_intent import intent_fields

def tokens(s):
    return tokenize(s,source=True)

PATH='app/src/main/kotlin/demo/C.kt'
CALL='app/src/main/java/demo/Main.java'

class ConstantTests(unittest.TestCase):
    def setUp(self):
        self.idx=ConstantIndex()
        self.idx.add(PATH,tokens('package demo\nobject C {\nconst val PACKAGE = "demo.tv"\nconst val KEY: String = "film_id"\n}\nconst val TOP = "demo.OPEN"\n'))

    def resolve(self,expr,imp='',path=CALL):
        return self.idx.resolver(path,tokens(imp))(tuple(expr.split('.')))

    def test_qualified(self):
        self.assertEqual(self.resolve('demo.C.PACKAGE')[0],'demo.tv')

    def test_import(self):
        self.assertEqual(self.resolve('C.KEY','import demo.C;')[0],'film_id')

    def test_alias(self):
        self.assertEqual(self.resolve('Open','import demo.TOP as Open\n')[0],'demo.OPEN')

    def test_java(self):
        self.idx.add(CALL,tokens('package demo; public class J { public static final String KEY = "film_id"; }'))
        self.assertEqual(self.resolve('KEY','import static demo.J.KEY;')[0],'film_id')

    def test_duplicate(self):
        self.idx.add('app/src/main/kotlin/demo/D.kt',tokens('package demo\nobject C {}'))
        self.assertIsNone(self.resolve('demo.C.KEY'))

    def test_scope(self):
        self.assertIsNone(self.resolve('demo.C.KEY',path='app/src/debug/java/demo/Main.java'))
        self.assertIsNone(self.resolve('demo.C.KEY',path='other/src/main/java/demo/Main.java'))

    def test_dynamic(self):
        self.idx.add(PATH,tokens('package demo\nconst val DYNAMIC = "x"\n + suffix\nconst val CHAR = \'x\'\n'))
        self.assertIsNone(self.resolve('demo.DYNAMIC'))
        self.assertIsNone(self.resolve('demo.CHAR'))

    def test_no_short_name_wildcard(self):
        self.assertIsNone(self.resolve('KEY'))
        self.assertIsNone(self.resolve('C.KEY','import demo.*;'))

    def test_provenance(self):
        v,end,meta=argument(tokens('C.KEY,1'),0,self.idx.resolver(CALL,tokens('import demo.C;')))
        self.assertEqual((v,end,meta['android_constant_path'],meta['android_constant_line']),('film_id',3,PATH,4))

    def test_private_and_nested(self):
        self.idx.add('app/src/main/kotlin/demo/E.kt',tokens('package demo\nprivate const val P = "x"\nclass A { companion object { const val Q = "y" } }'))
        self.assertIsNone(self.resolve('demo.P'))
        self.assertIsNone(self.resolve('demo.A.Q'))

    def test_extractors(self):
        self.idx.add(PATH,tokens('package demo\nconst val COMPONENT = "demo.Player"\n'))
        ts=tokens('import demo.C; import demo.COMPONENT; i.setClassName(C.PACKAGE, COMPONENT); i.putExtra(C.KEY, "SECRET"); i.setPackage(C.PACKAGE + suffix);')
        resolve=self.idx.resolver(CALL,ts)
        rows=list(package_requests(ts,resolve,provenance=True))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][1:3],('demo.tv','demo.Player'))
        self.assertEqual(rows[0][4]['android_component_constant_reference'],'COMPONENT')
        fields=list(intent_fields(ts,resolve))
        self.assertEqual(fields[0]['android_intent_key'],'film_id')
        self.assertNotIn('SECRET',str(fields))
