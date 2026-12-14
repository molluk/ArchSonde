# SPDX-License-Identifier: GPL-3.0-only
"""Атрибуция строк закреплённой Git-ревизии, без чтения рабочего дерева."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
from archsonde.integrations.git_history import git_read, normalize_path, HASH, bounded_text
from archsonde.integrations.git_diff import pin, entry, text_blob, blob_lines

HEADER = re.compile(rb'([0-9a-f]{40}|[0-9a-f]{64}) ([1-9][0-9]*) ([1-9][0-9]*) ([1-9][0-9]*)\Z')
TZ = re.compile(rb'([+-])([0-9]{2})([0-9]{2})\Z')
ESCAPES = {ord('a'):7,ord('b'):8,ord('t'):9,ord('n'):10,ord('v'):11,ord('f'):12,ord('r'):13,ord('"'):34,ord('\\'):92}


def origin_path(value):
    """Decode Git's C-quoted filename; reject unsupported/non-UTF-8 paths."""
    if value.startswith(b'"'):
        if not value.endswith(b'"') or len(value)<2:raise ValueError('Invalid quoted blame path')
        raw=value[1:-1];out=bytearray();i=0
        while i<len(raw):
            c=raw[i];i+=1
            if c!=92:out.append(c);continue
            if i>=len(raw):raise ValueError('Invalid blame path escape')
            c=raw[i];i+=1
            if c in ESCAPES:out.append(ESCAPES[c])
            elif 48<=c<=51 and i+2<=len(raw) and all(48<=x<=55 for x in raw[i:i+2]):
                out.append(int(bytes([c])+raw[i:i+2],8));i+=2
            else:raise ValueError('Invalid blame path escape')
        value=bytes(out)
    return normalize_path(value.decode('utf-8'))


def author_date(seconds, offset):
    m=TZ.fullmatch(offset)
    if not m or not re.fullmatch(rb'-?[0-9]{1,16}',seconds):raise ValueError('Invalid blame author date')
    sign,h,mn=m.groups();h,mn=int(h),int(mn)
    if h>23 or mn>59:raise ValueError('Invalid blame author timezone')
    delta=timedelta(hours=h,minutes=mn)*(1 if sign==b'+' else -1)
    try:return datetime.fromtimestamp(int(seconds),timezone(delta)).isoformat()
    except (OverflowError,OSError,ValueError) as exc:raise ValueError('Invalid blame timestamp') from exc


def parse_incremental(raw, total):
    """Incremental blame is unordered and may omit previously seen commit metadata."""
    if raw and not raw.endswith(b'\n'):raise ValueError('Incomplete blame output')
    cache={};rows=[];current=None;meta={}
    for line in raw.split(b'\n')[:-1]:
        if current is None:
            m=HEADER.fullmatch(line)
            if not m:raise ValueError('Invalid blame range header')
            sha,origin,start,count=m.groups();sha=sha.decode('ascii');origin,start,count=map(int,(origin,start,count))
            if origin<1 or start+count-1>total:raise ValueError('Invalid blame line range')
            current=(sha,origin,start,count);meta={};continue
        key,_,value=line.partition(b' ')
        if key in {b'author',b'author-time',b'author-tz',b'summary'}:
            if key in meta:raise ValueError('Duplicate blame metadata')
            meta[key]=value
        elif key==b'boundary':meta[key]=True
        elif key==b'filename':
            sha,origin,start,count=current
            combined={**cache.get(sha,{}),**meta}
            if any(k not in combined for k in (b'author',b'author-time',b'author-tz',b'summary')):raise ValueError('Missing blame metadata')
            cache[sha]=combined
            name,a=bounded_text(combined[b'author'],256);subject,s=bounded_text(combined[b'summary'],512)
            rows.append(dict(id=f'blame:{start}',kind='git_blame_range',name=subject or sha[:12],evidence='declared',
                             git_commit=sha,git_author=name,git_subject=subject,git_author_date=author_date(combined[b'author-time'],combined[b'author-tz']),
                             git_text_truncated=a or s,git_blame_start=start,git_blame_end=start+count-1,git_blame_count=count,
                             git_blame_origin_line=origin,git_blame_origin_path=origin_path(value),git_blame_boundary=bool(combined.get(b'boundary'))))
            current=None
        # Ignore email, committer, previous and forward-compatible metadata; never export them.
    if current is not None:raise ValueError('Incomplete blame range')
    rows.sort(key=lambda n:n['git_blame_start']);expected=1
    for n in rows:
        if n['git_blame_start']!=expected:raise ValueError('Overlapping or missing blame lines')
        expected=n['git_blame_end']+1
    if expected!=total+1:raise ValueError('Incomplete blame coverage')
    return rows


def file_blame(repo,path,ref='HEAD',*,include_content=False):
    path=normalize_path(path);root=Path(repo).resolve(strict=True)
    if Path(git_read(root,['rev-parse','--show-toplevel']).decode('utf-8').rstrip('\n')).resolve()!=root:
        raise ValueError('Select the repository root')
    sha=pin(root,ref);blob=entry(root,sha,path)
    if blob is None:raise ValueError('File absent at selected revision')
    if not text_blob(blob[1]):raise ValueError('Blame requires a UTF-8 text file')
    lines=blob_lines(blob[1]);shallow=git_read(root,['rev-parse','--is-shallow-repository']).strip()==b'true'
    raw=git_read(root,['-c','core.quotePath=true','blame','--incremental','--no-progress','--no-textconv','--ignore-revs-file','','--encoding=UTF-8',sha,'--',path]) if lines else b''
    nodes=parse_incremental(raw,len(lines))
    for n in nodes:
        n['path']=path;n['line']=n['git_blame_start']
        if include_content:n['git_blame_lines']=[x.decode('utf-8') for x in lines[n['git_blame_start']-1:n['git_blame_end']]]
    return dict(schema_version=1,analysis='git_file_blame',revision=sha,complete=not shallow,
                git_blame_path=path,git_blame_ref=ref,git_blame_total_lines=len(lines),git_blame_shallow=shallow,
                git_blame_content=bool(include_content),nodes=nodes,edges=[],limitations=[
                    'Git blame attributes surviving lines at a pinned revision, not original authorship or proof of defect responsibility',
                    'Default Git history traversal, no explicit copy/move detection or ignored-revision list; shallow boundaries may hide earlier changes',
                    'Regular UTF-8 files only; author name may be mailmap-normalized; no separate email field; source lines require explicit export'])
