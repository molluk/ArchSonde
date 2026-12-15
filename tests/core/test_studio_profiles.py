# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import sqlite3
import tempfile
import unittest

from archsonde.core.studio_profiles import profile, list_profiles, save_profile, delete_profile


class StudioProfileTests(unittest.TestCase):
    def test_explicit_save_and_reload(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'settings' / 'profiles.sqlite3'
            self.assertEqual(list_profiles(db), [])
            self.assertFalse(db.parent.exists())
            item = profile('Лаунчер', str(Path(tmp)/'project dir'), 'unified', '/opt/kotlin', '/opt/jdk/bin/java')
            save_profile(db, item)
            self.assertEqual(list_profiles(db), [item])
            # Settings only, no graph data or snapshot tables.
            with sqlite3.connect(db) as conn:
                self.assertEqual(conn.execute('SELECT name FROM sqlite_master WHERE type="table"').fetchall(), [('profiles',)])

    def test_conflict_update_and_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'profiles.db'
            a = profile('app', tmp, 'gradle')
            b = profile('app', tmp, 'unified', '/opt/kotlin')
            save_profile(db, a)
            with self.assertRaises(ValueError):
                save_profile(db, b)
            save_profile(db, b, expected=a)
            with self.assertRaises(ValueError):
                delete_profile(db, a)
            self.assertEqual(list_profiles(db), [b])
            delete_profile(db, b)
            self.assertEqual(list_profiles(db), [])

    def test_invalid_and_foreign(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'foreign.db'
            with sqlite3.connect(db) as conn:
                conn.execute('CREATE TABLE unrelated(x)')
            with self.assertRaises(ValueError):
                save_profile(db, profile('app', tmp, 'gradle'))
            with self.assertRaises(ValueError):
                list_profiles(db)
            with sqlite3.connect(db) as conn:
                self.assertEqual(conn.execute('SELECT name FROM sqlite_master WHERE type="table"').fetchall(), [('unrelated',)])
            for args in [('app', 'relative', 'gradle'), ('app', tmp, 'demo'), ('bad\nname', tmp, 'java')]:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    profile(*args)

    def test_independent_profiles_same_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'profiles.db'
            a = profile('fast', tmp, 'gradle')
            b = profile('deep', tmp, 'unified', '/opt/kotlin')
            save_profile(db, a)
            save_profile(db, b)
            self.assertEqual(list_profiles(db), [b, a])
