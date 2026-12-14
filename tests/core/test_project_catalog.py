# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import sqlite3
import tempfile
import unittest

from archsonde.core.project_catalog import store, load, history, refresh
from archsonde.core.graph import scan


def session(root, name='demo'):
    return dict(session_version=1,name=name,projects=[dict(id='app',name='App',graph=scan(root))],
                links=[],view=dict(projects=['app'],focus=None,search='play'),notes=['manual'])


class CatalogTests(unittest.TestCase):
    def test_roundtrip_history_and_dedup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/'app';src.mkdir();db=root/'catalog.sqlite3'
            s=session(src);a=store(db,s)
            self.assertTrue(a['inserted'])
            self.assertFalse(store(db,s)['inserted'])
            self.assertEqual(load(db,'demo'),(s,a['snapshot']))
            (src/'Main.kt').write_text('class Main',encoding='utf-8')
            b=refresh(db,'demo','app',src)
            self.assertNotEqual(a['snapshot'],b['snapshot'])
            self.assertEqual(load(db,'demo',a['snapshot'])[0],s)
            new,digest=load(db,'demo')
            self.assertEqual(digest,b['snapshot'])
            self.assertEqual(new['notes'],s['notes'])
            self.assertEqual(new['analysis_refresh']['previous_session_sha256'],a['snapshot'])
            self.assertEqual(history(db,'demo',limit=1)['next_offset'],1)
            self.assertEqual(history(db,'demo',limit=1,offset=1)['items'][0]['snapshot'],a['snapshot'])
            self.assertEqual(len(history(db)['items']),1)
            store(db,session(src,'second'))
            self.assertEqual(len(history(db)['items']),2)
            self.assertEqual(store(db,s)['latest'],b['snapshot'])

    def test_conflict_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);db=root/'catalog.db';s=session(root)
            a=store(db,s)
            b=store(db,dict(s,notes=['new']))
            with self.assertRaises(ValueError):store(db,dict(s,notes=['stale']),expected_latest=a['snapshot'])
            self.assertEqual(load(db,'demo')[1],b['snapshot'])
            with sqlite3.connect(db) as conn:
                conn.execute('UPDATE snapshots SET payload=? WHERE digest=?',(b'{}',b['snapshot']))
            with self.assertRaises(ValueError):load(db,'demo')
            self.assertEqual(load(db,'demo',a['snapshot'])[0],s)

    def test_missing_and_foreign_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);db=root/'missing.db'
            with self.assertRaises(sqlite3.Error):history(db)
            self.assertFalse(db.exists())
            with sqlite3.connect(db) as conn:conn.execute('CREATE TABLE unrelated(x)')
            with self.assertRaises(ValueError):store(db,session(root))
            with sqlite3.connect(db) as conn:self.assertIsNotNone(conn.execute("SELECT name FROM sqlite_master WHERE name='unrelated'").fetchone())
