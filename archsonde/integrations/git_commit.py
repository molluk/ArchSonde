# SPDX-License-Identifier: GPL-3.0-only
"""Метаданные файлов коммита относительно явно выбранного настоящего родителя."""
from pathlib import Path
import re
from archsonde.integrations.git_history import git_read, normalize_path, bounded_text, HASH
from archsonde.integrations.git_diff import pin

MAX_FILES = 2000
MAX_PARENTS = 128
RAW = re.compile(rb':([0-7]{6}) ([0-7]{6}) ([0-9a-f]{40}|[0-9a-f]{64}) ([0-9a-f]{40}|[0-9a-f]{64}) ([AMDT]|R[0-9]{1,3})\Z')
REGULAR = {'100644','100755'}


def direct_parents(raw):
    header,sep,_=raw.partition(b'\n\n')
    if not sep:raise ValueError('Invalid Git commit header')
    parents=[line[7:].decode('ascii') for line in header.split(b'\n') if line.startswith(b'parent ')]
    if len(parents)>MAX_PARENTS or any(not HASH.fullmatch(p) for p in parents) or len(set(parents))!=len(parents):
        raise ValueError('Invalid or excessive Git commit parents')
    return parents


def parse_changes(raw,limit):
    if not raw:return [],0
    if not raw.endswith(b'\0'):raise ValueError('Incomplete Git change record')
    fields=raw.split(b'\0')[:-1];i=0;total=0;nodes=[]
    while i<len(fields):
        match=RAW.fullmatch(fields[i]);i+=1
        if not match or i>=len(fields):raise ValueError('Invalid Git raw change')
        old_mode,new_mode,old_oid,new_oid,status=(v.decode('ascii') for v in match.groups())
        old_path=normalize_path(fields[i].decode('utf-8'));i+=1
        new_path=old_path
        if status.startswith('R'):
            if int(status[1:])>100 or i>=len(fields):raise ValueError('Invalid rename record')
            new_path=normalize_path(fields[i].decode('utf-8'));i+=1
        if status=='A':old_path=None
        elif status=='D':new_path=None
        if (old_mode=='000000')!=(old_path is None) or (new_mode=='000000')!=(new_path is None):
            raise ValueError('Inconsistent Git change modes')
        if (not old_oid.strip('0'))!=(old_path is None) or (not new_oid.strip('0'))!=(new_path is None):
            raise ValueError('Inconsistent Git change object IDs')
        total+=1
        if total<=limit:
            nodes.append(dict(id=f'change:{total}',kind='git_commit_file',name=new_path or old_path,path=new_path or old_path,
                              evidence='declared',git_order=total,git_change_status=status,
                              git_file_old_path=old_path,git_file_new_path=new_path,
                              git_file_old_mode=old_mode,git_file_new_mode=new_mode,
                              git_file_old_oid=old_oid if old_path is not None else None,
                              git_file_new_oid=new_oid if new_path is not None else None,
                              git_file_diff_candidate=old_mode in REGULAR|{'000000'} and new_mode in REGULAR|{'000000'}))
    return nodes,total


def commit_files(repo,ref='HEAD',*,parent=None,limit=500):
    if type(limit) is not int or not 1<=limit<=MAX_FILES:raise ValueError('File limit must be 1..2000')
    root=Path(repo).resolve(strict=True)
    if Path(git_read(root,['rev-parse','--show-toplevel']).decode('utf-8').rstrip('\n')).resolve()!=root:
        raise ValueError('Select the repository root')
    sha=pin(root,ref)
    parents=direct_parents(git_read(root,['cat-file','commit',sha]))
    if len(parents)>1 and parent is None:raise ValueError('Merge commit: choose --parent 1..'+str(len(parents)))
    if parent is not None and (type(parent) is not int or not 1<=parent<=len(parents)):
        raise ValueError('Invalid direct parent number')
    index=parent if parent is not None else (1 if parents else None)
    before=parents[index-1] if index is not None else None
    if before is not None:pin(root,before)
    raw=git_read(root,['diff-tree','-r','--no-commit-id','--raw','-z','--no-abbrev','--no-color','--no-ext-diff','--no-textconv','--no-relative','--ignore-submodules=none','--find-renames=50%','-l1000',*([before,sha] if before else ['--root',sha]),'--'])
    nodes,total=parse_changes(raw,limit)
    meta=git_read(root,['log','-1','--no-notes','--no-show-signature','--encoding=UTF-8','-z','--format=%an%x00%aI%x00%cI%x00%s',sha,'--']).split(b'\0')
    if len(meta)!=5 or meta[-1]:raise ValueError('Invalid Git metadata')
    author,a=bounded_text(meta[0],256);subject,s=bounded_text(meta[3],512)
    return dict(schema_version=1,analysis='git_commit_files',revision=sha,complete=total<=limit,
                git_commit_parent=before,git_commit_parent_index=index,git_commit_parents=parents,
                git_author=author,git_author_date=meta[1].decode('ascii'),git_commit_date=meta[2].decode('ascii'),git_subject=subject,
                git_text_truncated=a or s,git_commit_file_count=total,git_commit_files_truncated=total>limit,
                nodes=nodes,edges=[],limitations=['Changes relative to one direct parent (empty tree for root); no working tree changes',
                    'Rename similarity 50% with detection limit 1000; identity not proven, unmatched renames may appear as add/delete',
                    'Regular-file diff candidates require two commits; root comparisons and non-regular files are not supported by file-diff'])
