# SPDX-License-Identifier: GPL-3.0-only
"""Read-only static screen projection; original graph facts and IDs are preserved."""
from collections import defaultdict, deque

KINDS = frozenset({
    'android_layout', 'android_layout_element', 'android_fragment_slot',
    'android_layout_include', 'android_layout_use', 'android_semantic_layout_use',
    'android_fragment_operation', 'android_fragment_transaction',
    'android_navigation_graph', 'android_navigation_destination',
    'android_navigation_action', 'android_navigation_include',
})
RELATIONS = frozenset({
    'candidate_screen_class', 'candidate_screen_use_owner',
    'candidate_screen_layout_resource', 'candidate_layout_include',
    'candidate_screen_container', 'candidate_screen_fragment_class',
    'screen_transaction_step', 'candidate_nav_start', 'candidate_nav_destination',
    'candidate_nav_include', 'candidate_nav_host',
})
MAX_NODES = 50000
MAX_EDGES = 100000


ROOT_KINDS = frozenset({'android_layout', 'android_fragment_slot',
                        'android_navigation_graph', 'android_navigation_destination'})


def screen_entries(graph):
    """Stable, selectable entry points. No file reads and no subtype guesses."""
    visible = graph.get('view', {}).get('projects') if graph.get('projects') else None
    targets = {e['target'] for e in graph['edges']
               if e['kind'] in {'candidate_screen_class', 'candidate_screen_fragment_class'}}
    rows = [n for n in graph['nodes'] if
            (n['kind'] in ROOT_KINDS or
             (n['kind'] == 'android_component' and n.get('android_component_type') == 'activity') or
             (n['kind'] == 'class' and n['id'] in targets))
            and (visible is None or n.get('project_id') in visible)]
    return sorted(rows, key=lambda n: (n['kind'], str(n.get('name', '')).casefold(), n['id']))


def screen_projection(graph, root=None):
    if graph.get('schema_version') != 1:
        raise ValueError('Unsupported graph schema')
    nodes, edges = graph['nodes'], graph['edges']
    if not isinstance(nodes, list) or not isinstance(edges, list) or len(nodes) > MAX_NODES or len(edges) > MAX_EDGES:
        raise ValueError('Screen map input budget exceeded')
    index = {n['id']: n for n in nodes}
    if len(index) != len(nodes):
        raise ValueError('Duplicate screen map node')
    parents = defaultdict(set)
    seeds = {n['id'] for n in nodes if n['kind'] in KINDS or
             (n['kind'] == 'android_component' and n.get('android_component_type') == 'activity')}
    retained = set(seeds)
    for edge in edges:
        a, b = edge['source'], edge['target']
        if a not in index or b not in index:
            raise ValueError('Dangling screen map edge')
        if edge['kind'] == 'contains':
            parents[b].add(a)
        elif edge['kind'] in RELATIONS and (a in seeds or b in seeds):
            retained.update((a, b))
    # Include methods that own screen nodes before choosing directed traversal edges.
    if root is not None:
        context = deque(retained)
        while context:
            for parent in parents[context.popleft()]:
                if parent not in retained:
                    retained.add(parent)
                    context.append(parent)
        if not isinstance(root, str) or root not in {n['id'] for n in screen_entries(graph)}:
            raise ValueError('Unknown or hidden screen root')
        # Reachability is directed. Context ancestors are added only AFTER traversal,
        # so they cannot pull in sibling screens via their shared file or module.
        forward = defaultdict(list)
        visible = graph.get('view', {}).get('projects') if graph.get('projects') else None
        for edge in edges:
            a, b, kind = edge['source'], edge['target'], edge['kind']
            if a not in retained or b not in retained:
                continue
            if visible is not None and index[b].get('project_id') not in visible:
                continue
            if kind in RELATIONS or (kind == 'contains' and
                    (b in seeds or (index[a]['kind'] == 'class' and index[b]['kind'] == 'method'))):
                forward[a].append(b)
        reached = {root}
        pending = deque([root])
        while pending:
            for target in forward[pending.popleft()]:
                if target not in reached:
                    reached.add(target)
                    pending.append(target)
        retained = reached
        seeds = seeds & reached
    # Retain module, source file and method ownership, never unrelated descendants.
    queue = deque(retained)
    while queue:
        for parent in parents[queue.popleft()]:
            if parent not in retained:
                retained.add(parent)
                queue.append(parent)
    selected_nodes = [n for n in nodes if n['id'] in retained]
    selected_edges = [e for e in edges if e['source'] in retained and e['target'] in retained
                      and e['kind'] in RELATIONS | {'contains'}]
    roots = [n for n in selected_nodes if n['id'] in seeds]
    def priority(n):
        kind = n['kind']
        if kind == 'android_component':
            return 0
        if kind == 'android_layout':
            return 1
        if kind == 'android_navigation_graph':
            return 2
        return 3
    # If an Activity has no linked class, prefer an inspectable XML layout.
    linked = {e['source'] for e in selected_edges if e['kind'] == 'candidate_screen_class'}
    focus = min(roots, key=lambda n: (priority(n) if n['kind'] != 'android_component' or n['id'] in linked else 2,
                                      n['id']))['id'] if roots else None
    if root is not None:
        focus = root
    result = dict(schema_version=1, analysis='screen_map', complete=False,
                  nodes=selected_nodes, edges=selected_edges,
                  source_analysis=graph.get('analysis'), revision=graph.get('revision'),
                  screen_map_count=len(seeds), screen_map_root=root,
                  limitations=['Static projection of existing graph; no runtime instances, screenshots or actual back stack',
                               'Candidate and unresolved evidence retained; absent links do not establish absence in the app'])
    if graph.get('projects'):
        result['projects'] = graph['projects']
        visible = graph.get('view', {}).get('projects')
        result['view'] = dict(projects=visible if visible is not None else [p['id'] for p in graph['projects']],
                              focus=focus, search='')
    else:
        result['view'] = dict(focus=focus, search='')
    return result


def query_screens(graph, *, root=None, section='roots', limit=30, offset=0):
    """Paged machine-readable view of the selected static snapshot."""
    if section not in {'roots', 'nodes', 'edges'}:
        raise ValueError('Invalid screen map section')
    if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or not 0 <= offset <= 200000:
        raise ValueError('Invalid screen map pagination')
    if section == 'roots' and root is not None:
        raise ValueError('Root is only valid with nodes or edges')
    projected = screen_projection(graph, root)
    rows = screen_entries(projected) if section == 'roots' else projected[section]
    return dict(section=section, root=root, total=len(rows),
                items=rows[offset:offset+limit],
                next_offset=offset+limit if offset+limit < len(rows) else None,
                complete=False, source_analysis=graph.get('analysis'),
                revision=graph.get('revision'),
                limitation='Static screen candidates and context only; not runtime containment or execution')
