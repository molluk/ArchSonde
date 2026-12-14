# SPDX-License-Identifier: GPL-3.0-only
"""Локальная история пути: ограниченный read-only запрос Git, без чтения патчей."""
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
from threading import Thread

MAX_COMMITS = 500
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


def file_history(repo, path, ref='HEAD', limit=200):
    """Порядок topo; родители переписаны Git для истории пути, не сырые parents."""
    if type(limit) is not int or not 1<=limit<=MAX_COMMITS:
        raise ValueError('History limit must be 1..500')
    if not isinstance(ref,str) or not ref or ref.startswith('-') or '\0' in ref or len(ref)>1024:
        raise ValueError('Invalid Git revision')
    path=normalize_path(path)
    root=Path(repo).resolve(strict=True)
    top=git_read(root,['rev-parse','--show-toplevel']).decode('utf-8').rstrip('\n')
    if Path(top).resolve()!=root:
        raise ValueError('Select the repository root')
    revision=git_read(root,['rev-parse','--verify','--end-of-options',ref+'^{commit}']).decode('ascii').strip()
    if not HASH.fullmatch(revision):
        raise ValueError('Invalid resolved commit')
    shallow=git_read(root,['rev-parse','--is-shallow-repository']).strip()==b'true'
    raw=git_read(root,['log','--full-history','--simplify-merges','--parents','--topo-order','--no-notes','--no-show-signature',
                      '--decorate=full','--encoding=UTF-8','--no-follow','--root','--no-renames','-z',f'--max-count={limit+1}',
                      '--format=%H%x00%P%x00%an%x00%aI%x00%cI%x00%s%x00%b%x00%D',revision,'--',path])
    fields=raw.split(b'\0')[:-1] if raw else []
    if len(fields)%8 or (raw and not raw.endswith(b'\0')):
        raise ValueError('Invalid Git history record')
    truncated=len(fields)//8>limit
    nodes,parents=[],{}
    for i in range(0,min(len(fields),limit*8),8):
        commit=fields[i].decode('ascii'); ps=fields[i+1].decode('ascii').split()
        if not HASH.fullmatch(commit) or any(not HASH.fullmatch(p) for p in ps) or commit in parents:
            raise ValueError('Invalid Git commit identity')
        author,a=bounded_text(fields[i+2],256)
        subject,s=bounded_text(fields[i+5],512)
        body,b=bounded_text(fields[i+6],2048)
        refs,r=bounded_text(fields[i+7],1024)
        nodes.append(dict(id=commit,kind='git_commit',name=subject or commit[:12],path=path,evidence='declared',
                          git_commit=commit,git_author=author,git_author_date=fields[i+3].decode('ascii'),
                          git_commit_date=fields[i+4].decode('ascii'),git_subject=subject,git_body=body,
                          git_refs=refs,git_text_truncated=a or s or b or r,git_order=i//8+1))
        parents[commit]=ps
    edges=[]
    for n in nodes:
        ps=parents[n['id']]
        n['git_parent_count']=len(ps)
        n['git_omitted_parents']=sum(p not in parents for p in ps)
        for p in ps:
            if p in parents:
                edges.append(dict(source=n['id'],target=p,kind='git_history_parent',evidence='inferred',resolution='path_history_parent'))
    return dict(schema_version=1,analysis='git_file_history',revision=revision,history_ref=ref,history_path=path,
                complete=not truncated and not shallow and not any(n['git_omitted_parents'] for n in nodes),
                history_truncated=truncated,history_shallow=shallow,nodes=nodes,edges=edges,
                limitations=['History of one literal path reachable from the selected revision; merges may be included without a file edit',
                             'Parent edges are Git path-history projections, not necessarily direct commit parents',
                             'No rename following, uncommitted changes, patch content or commits outside selected ancestry; author identity unverified'])
