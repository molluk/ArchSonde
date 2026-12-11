# SPDX-License-Identifier: GPL-3.0-only
"""Метаданные удалённого дерева GitHub/GitLab через HTTPS API без checkout."""
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_RESPONSE = 16 * 1024 * 1024
MAX_ENTRIES = 20000
MAX_PAGES = 200
SHA = re.compile(r'[0-9a-fA-F]{40}(?:[0-9a-fA-F]{24})?\Z')


class NoRedirect(HTTPRedirectHandler):
    """Запрещаем перенаправления, чтобы не переслать токен другому серверу."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def endpoint(url, provider):
    """Проверяем URL и выбираем API конкретного провайдера."""
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username is not None
            or parsed.password is not None or parsed.query or parsed.fragment
            or any(ord(c) <= 32 for c in url)):
        raise ValueError('Use a credential-free HTTPS repository URL')
    parts = parsed.path.strip('/').removesuffix('.git').split('/')
    if len(parts) < 2 or any(not re.fullmatch(r'[A-Za-z0-9_.-]+', p) or p in {'.', '..'} for p in parts):
        raise ValueError('Expected a repository URL, not a file or branch URL')
    if provider == 'github':
        if parsed.netloc.lower() != 'github.com' or len(parts) != 2:
            raise ValueError('GitHub adapter currently accepts github.com/owner/repo only')
        return 'https://api.github.com/repos/' + '/'.join(parts), '/'.join(parts)
    if provider == 'gitlab':
        return 'https://' + parsed.netloc + '/api/v4/projects/' + quote('/'.join(parts), safe=''), '/'.join(parts)
    raise ValueError('Unsupported provider')


def request_json(url, token, provider):
    headers = {'Accept': 'application/json', 'User-Agent': 'ArchSonde/0.1'}
    if token:
        headers['Authorization' if provider == 'github' else 'PRIVATE-TOKEN'] = ('Bearer ' + token) if provider == 'github' else token
    try:
        with build_opener(NoRedirect()).open(Request(url, headers=headers), timeout=20) as response:
            data = response.read(MAX_RESPONSE + 1)
    except HTTPError as exc:
        raise ValueError(f'Remote API HTTP {exc.code}; check access, ref, provider and rate limits') from None
    except URLError:
        raise ValueError('Remote API connection failed') from None
    if len(data) > MAX_RESPONSE:
        raise ValueError('Remote response budget exceeded')
    return json.loads(data)


def remote_tree(url, provider, ref, token_env=None):
    """Получаем метаданные дерева строго для закреплённого коммита."""
    base, name = endpoint(url, provider)
    if not ref or len(ref) > 512 or any(ord(c) < 32 for c in ref):
        raise ValueError('An explicit branch, tag or commit is required')
    token = None
    if token_env:
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', token_env):
            raise ValueError('Invalid environment variable name')
        token = os.environ.get(token_env)
        if not token or any(ord(c) < 33 or ord(c) > 126 for c in token):
            raise ValueError('Missing or invalid API token in requested environment variable')
    encoded = quote(ref, safe='')
    get = lambda path: request_json(base + path, token, provider)
    commit = get(('/commits/' if provider == 'github' else '/repository/commits/') + encoded)
    revision = commit['sha' if provider == 'github' else 'id']
    if not SHA.fullmatch(revision):
        raise ValueError('API did not return a valid immutable commit ID')
    complete = True
    entries = []
    if provider == 'github':
        tree_id = commit['commit']['tree']['sha']
        if not SHA.fullmatch(tree_id):
            raise ValueError('Invalid tree ID')
        result = get('/git/trees/' + tree_id + '?recursive=1')
        entries = result['tree']
        complete = result.get('truncated') is False
    else:
        for page in range(1, MAX_PAGES + 1):
            result = get('/repository/tree?' + urlencode({'ref': revision, 'recursive': 'true', 'per_page': 100, 'page': page}))
            if not isinstance(result, list):
                raise ValueError('Unexpected GitLab tree response')
            entries.extend(result)
            if len(result) < 100:
                break
        else:
            complete = False
    if len(entries) > MAX_ENTRIES:
        entries = entries[:MAX_ENTRIES]
        complete = False
    nodes = [dict(id='project', kind='remote_repository', name=name, path='.', evidence='declared', analyzer='remote_tree')]
    edges = []
    found = {'project'}
    kinds = {}
    for entry in entries:
        path = entry['path']
        parts = path.split('/')
        if (len(path) > 4096 or len(parts) > 128 or any(p in {'', '.', '..'} for p in parts)
                or any(ord(c) < 32 for c in path)):
            raise ValueError('Invalid remote tree path')
        kind = {'tree': 'directory', 'blob': 'file', 'commit': 'submodule'}.get(entry['type'], 'unknown')
        if entry.get('mode') == '120000':
            kind = 'symlink'
        oid = entry.get('sha' if provider == 'github' else 'id')
        if not isinstance(oid, str) or not SHA.fullmatch(oid):
            raise ValueError('Invalid remote object ID')
        if path in kinds:
            raise ValueError('Duplicate remote tree path')
        kinds[path] = (kind, oid)
    for path in sorted(kinds):
        kind, oid = kinds[path]
        key = 'remote:' + path
        if key in found:
            raise ValueError('Duplicate remote node')
        found.add(key)
        nodes.append(dict(id=key, kind=kind, name=path.rsplit('/', 1)[-1], path=path,
                          object_id=oid, revision=revision, evidence='declared', analyzer='remote_tree'))
        parent = path.rpartition('/')[0]
        # Усечённое дерево может не содержать предков; не выдумываем отсутствующие узлы.
        source = 'remote:' + parent if parent in kinds and kinds[parent][0] == 'directory' else 'project'
        edges.append(dict(source=source, target=key, kind='contains', path=path,
                          evidence='declared' if not parent or source != 'project' else 'inferred', analyzer='remote_tree'))
    return dict(schema_version=1, analysis='remote_tree', provider=provider, revision=revision,
                complete=complete, nodes=nodes, edges=edges,
                diagnostics=[] if complete else [dict(kind='tree_incomplete')],
                limitations=['Tree metadata only; no source file contents fetched', 'No class or method dependencies resolved'])
