# SPDX-License-Identifier: GPL-3.0-only
"""Сравнение двух закреплённых Git-объектов без checkout и внешних diff-драйверов."""
from pathlib import Path
import re
from archsonde.integrations.git_history import git_read, normalize_path, HASH

MAX_BLOB = 512 * 1024
MAX_LINES = 20000
HUNK = re.compile(rb'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?\Z')


def pin(root, ref):
    if not isinstance(ref,str) or not ref or ref.startswith('-') or '\0' in ref or len(ref)>1024:
        raise ValueError('Invalid Git revision')
    sha=git_read(root,['rev-parse','--verify','--end-of-options',ref+'^{commit}']).decode('ascii').strip()
    if not HASH.fullmatch(sha):raise ValueError('Invalid commit identity')
    return sha


def entry(root,sha,path):
    raw=git_read(root,['ls-tree','-z','--full-tree',sha,'--',path])
    if not raw:return None
    records=raw.split(b'\0')
    if len(records)!=2 or records[-1]:raise ValueError('Select one regular file')
    meta,sep,name=records[0].partition(b'\t')
    mode,kind,oid=meta.decode('ascii').split()
    if not sep or name.decode('utf-8')!=path or kind!='blob' or mode not in {'100644','100755'} or not HASH.fullmatch(oid):
        raise ValueError('Select one regular file; directories, symlinks and submodules are unsupported')
    size=int(git_read(root,['cat-file','-s',oid]).strip())
    if size<0 or size>MAX_BLOB:raise ValueError('File diff blob budget exceeded (512 KiB)')
    raw=git_read(root,['cat-file','blob',oid])
    if len(raw)!=size:raise ValueError('Unexpected Git blob size')
    return dict(oid=oid,mode=mode,size=size),raw


def text_blob(raw):
    if b'\0' in raw:return False
    try:raw.decode('utf-8')
    except UnicodeDecodeError:return False
    if raw.count(b'\n')+bool(raw and not raw.endswith(b'\n'))>MAX_LINES:
        raise ValueError('File diff line budget exceeded (20000 lines)')
    return True


def blob_lines(raw):
    if not raw:return []
    lines=raw.split(b'\n')
    return lines[:-1] if not lines[-1] else lines


def parse_patch(raw, old, new):
    """Validate every patch row against actual blob lines and hunk counts."""
    left,right=blob_lines(old),blob_lines(new)
    hunks=[];current=None;oi=ni=0
    for line in raw.split(b'\n'):
        m=HUNK.fullmatch(line)
        if m:
            if current is not None and (oi!=current['old_start']-1+current['old_count']+(current['old_count']==0) or ni!=current['new_start']-1+current['new_count']+(current['new_count']==0)):
                raise ValueError('Incomplete Git hunk')
            a,ac,b,bc=m.groups();a,b=int(a),int(b);ac,bc=int(ac or b'1'),int(bc or b'1')
            oi=a-1 if ac else a;ni=b-1 if bc else b
            if oi<0 or ni<0 or oi+ac>len(left) or ni+bc>len(right):raise ValueError('Invalid Git hunk ranges')
            current=dict(old_start=a,old_count=ac,new_start=b,new_count=bc,rows=[]);hunks.append(current)
        elif current is not None and line==b'\\ No newline at end of file':
            if not current['rows']:raise ValueError('Invalid newline marker')
            current['rows'][-1]['no_newline']=True
        elif current is not None and line[:1] in {b' ',b'+',b'-'}:
            mark,text=line[:1],line[1:];old_line=new_line=None
            if mark!=b'+':
                if oi>=len(left) or left[oi]!=text:raise ValueError('Git old line mismatch')
                oi+=1;old_line=oi
            if mark!=b'-':
                if ni>=len(right) or right[ni]!=text:raise ValueError('Git new line mismatch')
                ni+=1;new_line=ni
            current['rows'].append(dict(kind={b' ':'context',b'+':'add',b'-':'delete'}[mark],old_line=old_line,new_line=new_line,text=text.decode('utf-8')))
        elif current is not None and line:
            raise ValueError('Unsupported Git patch row')
    for h in hunks:
        if sum(r['old_line'] is not None for r in h['rows'])!=h['old_count'] or sum(r['new_line'] is not None for r in h['rows'])!=h['new_count']:
            raise ValueError('Incomplete Git hunk')
    return hunks


def file_diff(repo,path,before,after,*,old_path=None,context=3,include_content=False):
    if type(context) is not int or not 0<=context<=20:raise ValueError('Diff context must be 0..20')
    path=normalize_path(path);old_path=normalize_path(old_path) if old_path is not None else path
    root=Path(repo).resolve(strict=True)
    if Path(git_read(root,['rev-parse','--show-toplevel']).decode('utf-8').rstrip('\n')).resolve()!=root:
        raise ValueError('Select the repository root')
    left,right=pin(root,before),pin(root,after)
    a,b=entry(root,left,old_path),entry(root,right,path)
    if a is None and b is None:raise ValueError('File absent in both revisions')
    old,new=a[1] if a else b'',b[1] if b else b''
    is_text=text_blob(old) and text_blob(new)
    status='added' if a is None else 'deleted' if b is None else 'unchanged' if a[0]==b[0] and old_path==path else 'changed'
    hunks=[]
    if is_text and old!=new:
        if a and b:
            raw=git_read(root,['diff','--no-color','--no-ext-diff','--no-textconv','--no-renames','--text','--diff-algorithm=myers','--no-indent-heuristic',f'--unified={context}',a[0]['oid'],b[0]['oid'],'--'])
            hunks=parse_patch(raw,old,new)
            if not hunks:raise ValueError('Git patch unexpectedly empty')
        else:
            rows=[];lines=blob_lines(new if b else old)
            for i,line in enumerate(lines,1):
                rows.append(dict(kind='add' if b else 'delete',old_line=None if b else i,new_line=i if b else None,text=line.decode('utf-8')))
            if rows and not (new if b else old).endswith(b'\n'):rows[-1]['no_newline']=True
            hunks=[dict(old_start=1 if a else 0,old_count=len(lines) if a else 0,new_start=1 if b else 0,new_count=len(lines) if b else 0,rows=rows)]
    nodes=[];adds=deletes=0
    for i,h in enumerate(hunks,1):
        rows=h['rows'];added=sum(r['kind']=='add' for r in rows);deleted=sum(r['kind']=='delete' for r in rows);adds+=added;deletes+=deleted
        node=dict(id=f'hunk:{i}',kind='git_diff_hunk',name=f'Hunk {i}',path=path,evidence='declared',git_diff_order=i,
                  git_diff_old_start=h['old_start'],git_diff_old_count=h['old_count'],git_diff_new_start=h['new_start'],git_diff_new_count=h['new_count'],git_diff_added=added,git_diff_deleted=deleted)
        if include_content:node['git_diff_rows']=rows
        nodes.append(node)
    return dict(schema_version=1,analysis='git_file_diff',complete=True,revision=right,git_diff_before=left,git_diff_after=right,
                git_diff_old_path=old_path,git_diff_path=path,git_diff_old_entry=a[0] if a else None,git_diff_new_entry=b[0] if b else None,
                git_diff_status=status,git_diff_text=is_text,git_diff_content=bool(include_content and is_text),git_diff_added=adds if is_text else None,git_diff_deleted=deletes if is_text else None,
                nodes=nodes,edges=[],limitations=['Explicit paths at two commits; no automatic rename identity, blame or regression proof','Binary/non-UTF-8 files expose metadata only; text rows require explicit content export'])
