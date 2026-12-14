# SPDX-License-Identifier: GPL-3.0-only
"""Local immutable workspace history, with transactional latest-snapshot selection."""
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from archsonde.core.unified import fingerprint
from archsonde.core.workspace import ID, MAX_BYTES, workspace_graph


def connect(path, *, write=False, create=False):
    path = Path(path).resolve()
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
    mode = 'rwc' if create else 'rw' if write else 'ro'
    db = sqlite3.connect(path.as_uri()+'?mode='+mode, uri=True, timeout=5)
    try:
        db.execute('PRAGMA trusted_schema=OFF')
        if write:
            db.execute('BEGIN IMMEDIATE')
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version == 0 and create:
            if db.execute('SELECT name FROM sqlite_master LIMIT 1').fetchone():
                raise ValueError('Not an ArchSonde catalog')
            db.execute('CREATE TABLE snapshots (seq INTEGER PRIMARY KEY, name TEXT NOT NULL, '
                       'digest TEXT NOT NULL UNIQUE, created TEXT NOT NULL, metadata TEXT NOT NULL, payload BLOB NOT NULL)')
            db.execute('CREATE INDEX snapshots_name_seq ON snapshots(name,seq DESC)')
            db.execute('PRAGMA user_version=1')
        elif version != 1:
            raise ValueError('Unsupported catalog schema')
        return db
    except BaseException:
        db.close()
        raise


def latest(db, name):
    row = db.execute('SELECT digest FROM snapshots WHERE name=? ORDER BY seq DESC LIMIT 1',(name,)).fetchone()
    return row[0] if row else None


def store(path, session, *, expected_latest=None):
    workspace_graph(session)
    name = session.get('name')
    if not isinstance(name,str) or not ID.fullmatch(name):
        raise ValueError('Invalid catalog workspace name')
    payload = json.dumps(session,sort_keys=True,ensure_ascii=True,separators=(',',':')).encode('ascii')
    if len(payload)>MAX_BYTES:
        raise ValueError('Catalog snapshot size limit exceeded')
    digest = fingerprint(session)
    metadata = json.dumps([dict(id=p['id'],name=p['name'],analysis=p['graph'].get('analysis'),
                                revision=p['graph'].get('revision')) for p in session['projects']],ensure_ascii=True)
    with closing(connect(path,write=True,create=True)) as db, db:
        if expected_latest is not None and latest(db,name)!=expected_latest:
            raise ValueError('Catalog changed during refresh; reopen latest snapshot')
        cursor = db.execute('INSERT INTO snapshots(name,digest,created,metadata,payload) VALUES(?,?,?,?,?) '
                            'ON CONFLICT(digest) DO NOTHING',
                            (name,digest,datetime.now(timezone.utc).isoformat(),metadata,payload))
        return dict(name=name,snapshot=digest,inserted=cursor.rowcount==1,latest=latest(db,name))


def history(path, name=None, *, limit=30, offset=0):
    if not 1<=limit<=100 or not 0<=offset<=1000000:
        raise ValueError('Invalid catalog page')
    with closing(connect(path)) as db:
        if name is None:
            sql = ('SELECT name,digest,created,metadata FROM snapshots s WHERE seq='
                   '(SELECT max(seq) FROM snapshots WHERE name=s.name) ORDER BY seq DESC LIMIT ? OFFSET ?')
            params=(limit+1,offset)
        else:
            sql='SELECT name,digest,created,metadata FROM snapshots WHERE name=? ORDER BY seq DESC LIMIT ? OFFSET ?'
            params=(name,limit+1,offset)
        rows=db.execute(sql,params).fetchall()
    return dict(items=[dict(name=n,snapshot=d,created_at=t,projects=json.loads(m)) for n,d,t,m in rows[:limit]],
                next_offset=offset+limit if len(rows)>limit else None)


def load(path, name, snapshot=None):
    with closing(connect(path)) as db:
        digest=snapshot if snapshot is not None else latest(db,name)
        row=db.execute('SELECT length(payload), CASE WHEN length(payload)<=? THEN payload END '
                       'FROM snapshots WHERE name=? AND digest=?',(MAX_BYTES,name,digest)).fetchone()
    if row is None:
        raise ValueError('Unknown catalog snapshot')
    if row[0]>MAX_BYTES or not isinstance(row[1],bytes):
        raise ValueError('Invalid catalog payload')
    session=json.loads(row[1])
    if session.get('name')!=name or fingerprint(session)!=digest:
        raise ValueError('Catalog snapshot integrity mismatch')
    workspace_graph(session)
    return session,digest


def refresh(path, name, project_id, source, *, input_kind='source'):
    from archsonde.core.workspace_refresh import rebuild_project
    session,digest=load(path,name)
    updated=rebuild_project(session,project_id,source,input_kind=input_kind)
    return store(path,updated,expected_latest=digest)


def save_profile(path,name,project_id,root,options):
    from archsonde.core.analysis_profile import configure
    session,digest=load(path,name)
    return store(path,configure(session,project_id,root,options),expected_latest=digest)


def show_profile(path,name,project_id,snapshot=None):
    from archsonde.core.analysis_profile import project, validate_profile
    session,digest=load(path,name,snapshot)
    selected=project(session,project_id)
    profile=validate_profile(selected.get('analysis_profile'),selected['graph'])
    return dict(name=name,project_id=project_id,snapshot=digest,profile=profile)


def run_profile(path,name,project_id,*,trust_profile=False):
    from archsonde.core.analysis_profile import run
    session,digest=load(path,name)
    return store(path,run(session,project_id,trust_profile=trust_profile),expected_latest=digest)
