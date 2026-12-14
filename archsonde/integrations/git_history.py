# SPDX-License-Identifier: GPL-3.0-only
"""Локальная история пути: ограниченный read-only запрос Git, без чтения патчей."""
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
from threading import Thread

MAX_COMMITS = 500
MAX_BRANCHES = 128
MAX_BYTES = 8 * 1024 * 1024
TIMEOUT = 30
HASH = re.compile(r'(?:[0-9a-f]{40}|[0-9a-f]{64})\Z')


def git_read(root, args):
    """Ограничиваем stdout до разбора; исключаем унаследованные Git overrides."""
    env = {k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_TERMINAL_PROMPT='0', GIT_OPTIONAL_LOCKS='0', GIT_NO_LAZY_FETCH='1',
               GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL='')
    command = ['git','--no-pager','--no-replace-objects','--literal-pathspecs',
               '-c','core.fsmonitor=false','-C',str(root),*args]
    data, errors = [], []
    with subprocess.Popen(command,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as process:
        def read():
            try:
                data.append(process.stdout.read(MAX_BYTES+1))
            except OSError as exc:
                errors.append(exc)
        worker=Thread(target=read,daemon=True)
        worker.start();worker.join(TIMEOUT)
        if worker.is_alive():
            process.kill();worker.join();process.wait()
            raise ValueError('Git history read timed out')
        if errors or not data or len(data[0])>MAX_BYTES:
            process.kill();process.wait()
            raise ValueError('Git history output limit exceeded or read failed')
        try:
            status=process.wait(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            process.kill();process.wait()
            raise ValueError('Git history read timed out') from None
        if status:
            raise ValueError('Git history query failed; verify local repository, revision and objects')
    return data[0]


def normalize_path(path):
    """Путь относительно корня, включая удалённые файлы; без pathspec magic."""
    value=str(path).replace(os.sep,'/')
    if not value or '\0' in value or '\\' in value or any(p in {'','.','..'} for p in value.split('/')):
        raise ValueError('Use a literal repository-relative path')
    if PurePosixPath(value).is_absolute() or re.match(r'^[A-Za-z]:',value) or len(value)>4096:
        raise ValueError('Use a literal repository-relative path')
    return value


def bounded_text(raw, limit):
    value=raw.decode('utf-8',errors='replace')
    return value[:limit],len(value)>limit


def local_branches(root):
    """Pin a bounded set of local branch tips; no remote refs or detached HEAD."""
    raw=git_read(root,['for-each-ref','--sort=refname',f'--count={MAX_BRANCHES+1}',
                       '--format=%(objectname)%09%(refname)','refs/heads/'])
    tips=[]
    for line in raw.decode('utf-8').rstrip('\n').split('\n'):
        sha,sep,name=line.partition('\t')
        if not sep or not HASH.fullmatch(sha) or not name.startswith('refs/heads/'):
            raise ValueError('Invalid local branch reference')
        tips.append(dict(ref=name,revision=sha))
    if not tips or len(tips)>MAX_BRANCHES:
        raise ValueError('Select one revision; local branch count must be 1..128')
    return tips


def rename_records(raw,path):
    """Read one NUL-delimited name-status per selected first-parent commit."""
    if not raw:return []
    if not raw.endswith(b'\0'):raise ValueError('Invalid rename history record')
    fields=raw.split(b'\0')[:-1];rows=[];i=0;current=path
    while i<len(fields):
        if i+9>=len(fields):raise ValueError('Incomplete rename history record')
        record=fields[i:i+8];status=fields[i+8];i+=9
        if not status.startswith(b'\n'):raise ValueError('Missing rename status')
        status=status[1:].decode('ascii')
        if status.startswith('R') and status[1:].isdigit() and 0<=int(status[1:])<=100:
            if i+1>=len(fields):raise ValueError('Incomplete rename paths')
            previous=normalize_path(fields[i].decode('utf-8'));new=normalize_path(fields[i+1].decode('utf-8'));i+=2
            if new!=current:raise ValueError('Unexpected rename destination')
            rows.append((record,current,previous,status));current=previous
        elif status in {'A','M','D','T'}:
            if i>=len(fields):raise ValueError('Missing changed path')
            changed=normalize_path(fields[i].decode('utf-8'));i+=1
            if changed!=current:raise ValueError('Unexpected history path')
            rows.append((record,current,'',status))
        else:raise ValueError('Unsupported rename history status')
    return rows


def file_history(repo, path, ref=None, limit=200, *, all_branches=False, follow_renames=False):
    """Порядок topo; родители переписаны Git для истории пути, не сырые parents."""
    if type(limit) is not int or not 1<=limit<=MAX_COMMITS:
        raise ValueError('History limit must be 1..500')
    if all_branches and (ref is not None or follow_renames):
        raise ValueError('All local branches cannot be combined with an explicit ref or rename following')
    ref=ref if ref is not None else 'HEAD'
    if not isinstance(ref,str) or not ref or ref.startswith('-') or '\0' in ref or len(ref)>1024:
        raise ValueError('Invalid Git revision')
    path=normalize_path(path)
    root=Path(repo).resolve(strict=True)
    top=git_read(root,['rev-parse','--show-toplevel']).decode('utf-8').rstrip('\n')
    if Path(top).resolve()!=root:
        raise ValueError('Select the repository root')
    if all_branches:
        roots=local_branches(root);revision=None;ref='refs/heads/*'
        revisions=list(dict.fromkeys(t['revision'] for t in roots))
    else:
        revision=git_read(root,['rev-parse','--verify','--end-of-options',ref+'^{commit}']).decode('ascii').strip()
        if not HASH.fullmatch(revision):raise ValueError('Invalid resolved commit')
        roots=[dict(ref=ref,revision=revision)];revisions=[revision]
    shallow=git_read(root,['rev-parse','--is-shallow-repository']).strip()==b'true'
    mode=['--follow','--first-parent','--diff-merges=first-parent','--find-renames=50%','--name-status'] if follow_renames else ['--full-history','--simplify-merges','--parents','--no-follow','--no-renames']
    raw=git_read(root,['log',*mode,'--topo-order','--no-notes','--no-show-signature','--no-ext-diff','--no-textconv',
                      '--decorate=full','--encoding=UTF-8','--root','-z',f'--max-count={limit+1}',
                      '--format=%H%x00%P%x00%an%x00%aI%x00%cI%x00%s%x00%b%x00%D',*revisions,'--',path])
    if follow_renames:
        records=rename_records(raw,path)
    else:
        fields=raw.split(b'\0')[:-1] if raw else []
        if len(fields)%8 or (raw and not raw.endswith(b'\0')):
            raise ValueError('Invalid Git history record')
        records=[(fields[i:i+8],path,'','') for i in range(0,len(fields),8)]
    truncated=len(records)>limit
    nodes,parents=[],{}
    for i,(fields,record_path,previous,status) in enumerate(records[:limit]):
        commit=fields[0].decode('ascii'); ps=fields[1].decode('ascii').split()
        if not HASH.fullmatch(commit) or any(not HASH.fullmatch(p) for p in ps) or commit in parents:
            raise ValueError('Invalid Git commit identity')
        author,a=bounded_text(fields[2],256)
        subject,s=bounded_text(fields[5],512)
        body,b=bounded_text(fields[6],2048)
        refs,r=bounded_text(fields[7],1024)
        nodes.append(dict(id=commit,kind='git_commit',name=subject or commit[:12],path=record_path,evidence='declared',
                          git_commit=commit,git_author=author,git_author_date=fields[3].decode('ascii'),
                          git_commit_date=fields[4].decode('ascii'),git_subject=subject,git_body=body,
                          git_refs=refs,git_text_truncated=a or s or b or r,git_order=i+1))
        if follow_renames:
            nodes[-1].update(git_change_status=status,git_previous_path=previous)
        parents[commit]=ps
    if follow_renames:
        # Adjacent returned commits lie on the selected first-parent line, not necessarily direct parents.
        for i,n in enumerate(nodes):
            parents[n['id']]=[nodes[i+1]['id']] if i+1<len(nodes) else ([records[limit][0][0].decode('ascii')] if truncated else [])
    edges=[]
    for n in nodes:
        ps=parents[n['id']]
        n['git_parent_count']=len(ps)
        n['git_omitted_parents']=sum(p not in parents for p in ps)
        for p in ps:
            if p in parents:
                edges.append(dict(source=n['id'],target=p,kind='git_history_parent',evidence='inferred',resolution='first_parent_rename_projection' if follow_renames else 'path_history_parent'))
    return dict(schema_version=1,analysis='git_file_history',revision=revision,history_ref=ref,history_path=path,
                complete=not truncated and not shallow and not any(n['git_omitted_parents'] for n in nodes),
                history_truncated=truncated,history_shallow=shallow,history_roots=roots,
                history_scope='first_parent_renames' if follow_renames else 'local_branches' if all_branches else 'revision',
                nodes=nodes,edges=edges,
                limitations=['History of one literal path reachable from the selected revision; merges may be included without a file edit',
                             'Parent edges are Git path-history projections, not necessarily direct commit parents',
                             ('Rename similarity heuristic (50%) on first-parent line only; merge side branches omitted; file identity unverified' if follow_renames else 'No rename following'),
                             'No uncommitted changes, patch content or commits outside selected ancestry; author identity unverified'])
