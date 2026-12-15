# SPDX-License-Identifier: GPL-3.0-only
"""Explicit local Studio profiles, separate from immutable graph snapshots."""
from contextlib import closing
from pathlib import Path
import sqlite3

MODES = frozenset({'gradle', 'unified', 'inventory', 'java', 'kotlin'})
APP_ID = 0x41535046  # ASPF


def profile(name, root, mode, kotlin_home='', java_executable=''):
    def path(value, optional=False):
        if optional and not value:
            return ''
        if not isinstance(value, str) or len(value) > 4096 or not value or any(ord(c) < 32 for c in value):
            raise ValueError('Invalid profile path')
        p = Path(value).expanduser()
        if not p.is_absolute():
            raise ValueError('Profile paths must be absolute')
        return str(p)
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100 or any(ord(c) < 32 for c in name):
        raise ValueError('Invalid profile name')
    if mode not in MODES:
        raise ValueError('Unsupported analysis mode')
    return dict(name=name.strip(), root=path(root), mode=mode,
                kotlin_home=path(kotlin_home, True), java_executable=path(java_executable, True))


def connect(path, write=False):
    path = Path(path).absolute()
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path.as_uri() + ('?mode=rwc' if write else '?mode=ro'), uri=True, timeout=1)
    try:
        db.execute('PRAGMA trusted_schema=OFF')
        if write:
            db.execute('BEGIN IMMEDIATE')
        app = db.execute('PRAGMA application_id').fetchone()[0]
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if app == 0 and version == 0 and write:
            if db.execute('SELECT 1 FROM sqlite_master LIMIT 1').fetchone():
                raise ValueError('Not a Studio profile database')
            db.execute('CREATE TABLE profiles (name TEXT PRIMARY KEY, root TEXT NOT NULL, mode TEXT NOT NULL, '
                       'kotlin_home TEXT NOT NULL, java_executable TEXT NOT NULL)')
            db.execute(f'PRAGMA application_id={APP_ID}')
            db.execute('PRAGMA user_version=1')
        elif app != APP_ID or version != 1:
            raise ValueError('Unsupported Studio profile database')
        return db
    except BaseException:
        db.close()
        raise


def list_profiles(path):
    if not Path(path).exists():
        return []
    with closing(connect(path)) as db:
        rows = db.execute('SELECT name,root,mode,kotlin_home,java_executable FROM profiles ORDER BY name LIMIT 501').fetchall()
    if len(rows) > 500:
        raise ValueError('Profile count limit exceeded')
    return [profile(*row) for row in rows]


def save_profile(path, item, *, expected=None):
    item = profile(**item)
    with closing(connect(path, True)) as db, db:
        row = db.execute('SELECT name,root,mode,kotlin_home,java_executable FROM profiles WHERE name=?', (item['name'],)).fetchone()
        current = profile(*row) if row else None
        if current != expected:
            raise ValueError('Profile already exists or changed; reload before editing')
        if current is None and db.execute('SELECT count(*) FROM profiles').fetchone()[0] >= 500:
            raise ValueError('Profile count limit exceeded')
        db.execute('INSERT INTO profiles VALUES(?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET '
                   'root=excluded.root,mode=excluded.mode,kotlin_home=excluded.kotlin_home,java_executable=excluded.java_executable',
                   tuple(item.values()))
    return item


def delete_profile(path, item):
    item = profile(**item)
    if not Path(path).exists():
        raise ValueError('Profile no longer exists')
    with closing(connect(path, True)) as db, db:
        cursor = db.execute('DELETE FROM profiles WHERE name=? AND root=? AND mode=? AND kotlin_home=? AND java_executable=?',
                            tuple(item.values()))
        if cursor.rowcount != 1:
            raise ValueError('Profile changed; reload before deleting')
