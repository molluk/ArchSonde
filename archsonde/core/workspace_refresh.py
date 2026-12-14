# SPDX-License-Identifier: GPL-3.0-only
"""Versioned workspace refresh; never splice stale semantic edges into a new graph."""
from datetime import datetime, timezone
from pathlib import Path

from archsonde.core.unified import fingerprint
from archsonde.core.workspace import read_json, save_session, workspace_graph


def refresh_session(session, project_id, graph, *, input_kind):
    """Replace one complete graph in a new session, preserving other projects."""
    workspace_graph(session)
    if input_kind not in {'source', 'graph'}:
        raise ValueError('Unsupported refresh input kind')
    previous = next((p for p in session['projects'] if p['id'] == project_id), None)
    if previous is None:
        raise ValueError('Unknown refresh project')
    old = previous['graph']
    if not isinstance(old.get('analysis'), str) or old['analysis'] != graph.get('analysis'):
        raise ValueError('Refresh requires the same graph analysis type')
    old_nodes = {n['id']: n for n in old['nodes']}
    new_nodes = {n['id']: n for n in graph['nodes']}
    old_root, new_root = old_nodes.get('project', {}), new_nodes.get('project', {})
    if (old_root.get('name') is not None and old_root.get('name') != new_root.get('name')):
        raise ValueError('Refresh project root name differs')
    # Offset-derived IDs can be reused after edits. Do not rebind manual contracts silently.
    for link in session.get('interactions', []):
        for side in ('from', 'to'):
            if link[side] == project_id:
                node = link[side + '_node']
                if node not in new_nodes or old_nodes.get(node) != new_nodes[node]:
                    raise ValueError('Refresh changed a declared interaction endpoint; review contract first')
    view = dict(session['view'])
    focus = view.get('focus')
    prefix = project_id + ':'
    focus_reset = False
    if isinstance(focus, str) and focus.startswith(prefix) and focus != prefix + '@project':
        node = focus[len(prefix):]
        if node not in new_nodes or old_nodes.get(node) != new_nodes[node]:
            view['focus'] = None
            focus_reset = True
    result = dict(session, projects=[dict(p, graph=graph) if p['id'] == project_id else p
                                    for p in session['projects']], view=view)
    result['analysis_refresh'] = dict(project_id=project_id, input_kind=input_kind,
        created_at=datetime.now(timezone.utc).isoformat(), previous_session_sha256=fingerprint(session),
        previous_graph_sha256=fingerprint(old), graph_sha256=fingerprint(graph),
        previous_revision=old.get('revision'), revision=graph.get('revision'), focus_reset=focus_reset)
    workspace_graph(result)
    return result


def rebuild_project(session, project_id, path, *, input_kind='source'):
    """Rebuild with the supported original analyzer or import an explicit graph."""
    path=Path(path)
    workspace_graph(session)
    project = next((p for p in session['projects'] if p['id'] == project_id), None)
    if project is None:
        raise ValueError('Unknown refresh project')
    if input_kind == 'graph':
        graph = read_json(path)
    elif input_kind == 'source':
        analysis = project['graph'].get('analysis')
        if analysis == 'inventory':
            from archsonde.core.graph import scan
            graph = scan(path)
        elif analysis == 'gradle_literals':
            from archsonde.gradle import gradle_graph
            graph = gradle_graph(path)
        else:
            raise ValueError('Rebuild this analysis with its original options and import the new graph')
    else:
        raise ValueError('Unsupported refresh input kind')
    return refresh_session(session, project_id, graph, input_kind=input_kind)


def refresh_file(session_path, project_id, path, output, *, input_kind='source'):
    """Create a new snapshot. The source session and prior graph are never overwritten."""
    session_path, path, output = map(Path, (session_path, path, output))
    if output.exists() or output.is_symlink():
        raise FileExistsError('Refresh output already exists')
    updated = rebuild_project(read_json(session_path),project_id,path,input_kind=input_kind)
    save_session(updated, output)
    return dict(saved=str(output), **updated['analysis_refresh'])
