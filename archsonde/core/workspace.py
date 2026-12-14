# SPDX-License-Identifier: GPL-3.0-only
"""Снимки нескольких проектов: независимые идентификаторы, связи и состояние просмотра."""
import json
import os
from pathlib import Path
import re
import tempfile
from archsonde.core.workspace_links import link_calls
from archsonde.core.android_links import link_android_requests
from archsonde.core.android_chain import attach_android_chain
from archsonde.core.android_intent import attach_android_fields
from archsonde.core.android_flow import attach_dispatch_senders
from archsonde.core.android_providers import attach_provider_links
from archsonde.core.android_provider_handlers import attach_provider_handlers
from archsonde.core.android_service import attach_service_handlers
from archsonde.core.android_binding_links import attach_binding_releases
from archsonde.core.android_connection import attach_connection_callbacks
from archsonde.core.android_binder import attach_binder_returns
from archsonde.core.android_binder_client import attach_binder_client_calls
from archsonde.core.android_binder_transaction import attach_binder_transactions

MAX_BYTES = 64 * 1024 * 1024
MAX_NODES = 50000
MAX_EDGES = 100000
INTERACTION_KINDS = frozenset({'android_intent', 'android_deep_link', 'android_content_provider',
                               'android_service', 'android_broadcast', 'http_api', 'ipc'})
ID = re.compile(r'[a-zA-Z0-9_-]{1,64}\Z')


def read_json(path):
    """Ограничиваем объём читаемого снимка."""
    with Path(path).open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('Workspace size limit exceeded')
    return json.loads(data)


def make_session(manifest, base):
    """Встраиваем графы в снимок; зависимости задаются явно, не по похожим именам."""
    projects = manifest['projects']
    if not isinstance(projects, list) or not 1 <= len(projects) <= 100:
        raise ValueError('Expected 1–100 projects')
    result = dict(session_version=1, name=manifest['name'], projects=[], links=manifest.get('links', []))
    if not isinstance(result['name'], str) or not ID.fullmatch(result['name']):
        raise ValueError('Invalid session name')
    size = 0
    for p in projects:
        path = Path(base) / p['graph']
        size += path.stat().st_size
        if size > MAX_BYTES:
            raise ValueError('Workspace input budget exceeded')
        result['projects'].append(dict(id=p['id'], name=p.get('name', p['id']), graph=read_json(path)))
    if 'interactions' in manifest:
        result['interactions'] = manifest['interactions']
    result['view'] = manifest.get('view', dict(projects=[p['id'] for p in projects], focus=None, search=''))
    workspace_graph(result)
    return result


def workspace_graph(session, visible=None, link_jvm=False, link_android=False):
    """Объединяем графы с namespace; скрытие не создаёт новых транзитивных рёбер."""
    if session.get('session_version') != 1:
        raise ValueError('Unsupported session version')
    projects = session['projects']
    if not isinstance(projects, list) or not 1 <= len(projects) <= 100:
        raise ValueError('Invalid workspace projects')
    by_id = {}
    for p in projects:
        key = p['id']
        if not isinstance(key, str) or not ID.fullmatch(key) or key in by_id or not isinstance(p['name'], str):
            raise ValueError('Invalid or duplicate project ID')
        by_id[key] = p
    selected = session['view']['projects'] if visible is None else visible
    if not isinstance(selected, list) or len(set(selected)) != len(selected) or not set(selected) <= by_id.keys():
        raise ValueError('Invalid project selection')
    if not isinstance(session['view'].get('search', ''), str) or len(session['view'].get('search', '')) > 4096:
        raise ValueError('Invalid search state')
    nodes, edges, all_ids = [], [], set()
    total_nodes, total_edges = 0, 0
    for key, p in by_id.items():
        g = p['graph']
        if g.get('schema_version') != 1:
            raise ValueError('Unsupported project graph')
        ids = {n['id'] for n in g['nodes']}
        if len(ids) != len(g['nodes']) or not all(isinstance(n, str) and n for n in ids):
            raise ValueError('Duplicate or invalid node ID')
        prefix = key + ':'
        root = prefix + '@project'
        if '@project' in ids:
            raise ValueError('Reserved node ID')
        all_ids.update(prefix + n for n in ids)
        all_ids.add(root)
        total_nodes += len(ids) + 1
        total_edges += len(g['edges']) + 1
        if total_nodes > MAX_NODES or total_edges > MAX_EDGES:
            raise ValueError('Workspace graph budget exceeded')
        for e in g['edges']:
            if e['source'] not in ids or e['target'] not in ids:
                raise ValueError('Dangling project edge')
        if key not in selected:
            continue
        nodes.append(dict(id=root, name=p['name'], kind='workspace_project', project_id=key, evidence='declared', revision=g.get('revision')))
        for n in g['nodes']:
            nodes.append(dict(n, id=prefix+n['id'], project_id=key, original_id=n['id']))
        for e in g['edges']:
            edges.append(dict(e, source=prefix+e['source'], target=prefix+e['target'], project_id=key))
        if 'project' in ids:
            edges.append(dict(source=root, target=prefix+'project', kind='contains', evidence='declared'))
    links = session['links']
    if not isinstance(links, list) or total_edges + len(links) > MAX_EDGES:
        raise ValueError('Invalid link count')
    seen = set()
    for link in links:
        a, b = link['from'], link['to']
        if a not in by_id or b not in by_id or a == b or (a,b) in seen:
            raise ValueError('Invalid or duplicate project link')
        seen.add((a,b))
        if a in selected and b in selected:
            edges.append(dict(source=a+':@project', target=b+':@project', kind='project_depends_on', evidence='declared', analyzer='workspace_user'))
    # Межпроцессные контракты не являются зависимостями компиляции JVM.
    interactions = session.get('interactions', [])
    if not isinstance(interactions, list) or total_edges + len(links) + len(interactions) > MAX_EDGES:
        raise ValueError('Invalid interaction count')
    interaction_keys = set()
    for item in interactions:
        if not isinstance(item, dict) or not set(item) <= {'from', 'to', 'from_node', 'to_node', 'kind', 'contract'}:
            raise ValueError('Invalid interaction fields')
        a, b = item.get('from'), item.get('to')
        source, target, kind = item.get('from_node'), item.get('to_node'), item.get('kind')
        contract = item.get('contract', '')
        if not all(isinstance(v, str) for v in (a, b, source, target, kind, contract)):
            raise ValueError('Invalid interaction values')
        if a not in by_id or b not in by_id or a == b or kind not in INTERACTION_KINDS or len(contract) > 256:
            raise ValueError('Invalid interaction contract')
        source_id, target_id = a + ':' + source, b + ':' + target
        if source_id not in all_ids or target_id not in all_ids:
            raise ValueError('Unknown interaction endpoint')
        identity = (source_id, target_id, kind, contract)
        if identity in interaction_keys:
            raise ValueError('Duplicate interaction')
        interaction_keys.add(identity)
        if a in selected and b in selected:
            edges.append(dict(source=source_id, target=target_id, kind='interaction_' + kind,
                              evidence='user_declared', analyzer='workspace_user', contract=contract))
    focus = session['view'].get('focus')
    if focus is not None and (not isinstance(focus, str) or focus not in all_ids):
        raise ValueError('Invalid focus node')
    result = dict(schema_version=1, analysis='workspace', complete=False, nodes=nodes, edges=edges,
                projects=[dict(id=k,name=p['name'], revision=p['graph'].get('revision'), complete=p['graph'].get('complete')) for k,p in by_id.items()],
                view=dict(projects=selected, focus=focus if any(n['id']==focus for n in nodes) else None, search=session['view'].get('search','')),
                limitations=['Project links are user declarations, not resolved cross-project calls', 'Hidden projects do not create shortcut edges',
                             'Interaction contracts are user declarations; dispatch and runtime unverified'])
    if not link_jvm and not link_android:
        return result
    # Решение о неоднозначности принимаем до фильтра отображения проектов.
    full = result if len(selected) == len(by_id) else workspace_graph(session, list(by_id))
    linked = link_calls(full) if link_jvm else full
    if link_android:
        linked = attach_binding_releases(attach_service_handlers(attach_provider_handlers(attach_provider_links(attach_dispatch_senders(attach_android_fields(attach_android_chain(link_android_requests(linked))))))))
        linked = attach_binder_transactions(attach_binder_client_calls(attach_binder_returns(attach_connection_callbacks(linked))))
    ids = {n['id'] for n in result['nodes']}
    return dict(linked, nodes=[n for n in linked['nodes'] if n['id'] in ids],
                edges=[e for e in linked['edges'] if e['source'] in ids and e['target'] in ids],
                view=result['view'], cross_project_links_scope='all_projects')


def save_session(session, path, replace=False):
    """Записываем атомарно в выбранную папку; по умолчанию не перезаписываем снимки."""
    workspace_graph(session)
    data = json.dumps(session, ensure_ascii=True, separators=(',', ':')).encode('utf-8')
    if len(data) > MAX_BYTES:
        raise ValueError('Workspace size limit exceeded')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.session-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(tmp, path)
        else:
            # Атомарно публикуем новый файл, не уничтожая существующий.
            os.link(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return path


def default_sessions_dir():
    """Portable checkout хранит сессии рядом с программой; системная установка — в профиле."""
    override = os.environ.get('ARCHSONDE_SESSIONS_DIR')
    if override:
        return Path(override).expanduser()
    root = Path(__file__).resolve().parent.parent.parent
    if (root / 'pyproject.toml').is_file() and os.access(root, os.W_OK):
        return root / 'sessions'
    return Path(os.environ.get('ARCHSONDE_CONFIG_DIR') or Path.home() / '.archsonde') / 'sessions'
