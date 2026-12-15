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


def screen_projection(graph):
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
    result = dict(schema_version=1, analysis='screen_map', complete=False,
                  nodes=selected_nodes, edges=selected_edges,
                  source_analysis=graph.get('analysis'), revision=graph.get('revision'),
                  screen_map_count=len(seeds),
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
