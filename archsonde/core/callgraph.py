# SPDX-License-Identifier: GPL-3.0-only
"""Ограниченный обход графа вызовов с сохранением исходных доказательств."""
from collections import defaultdict, deque

CALLS = {'calls', 'candidate_call', 'unresolved_call', 'observed_call'}
INTERACTIONS = {'interaction_' + kind for kind in ('android_intent', 'android_deep_link',
                'android_package', 'android_request', 'android_component', 'android_lifecycle', 'android_intent_field', 'android_dispatch', 'android_flow_step', 'android_content_provider', 'android_provider_request', 'android_provider_handler', 'android_service_handler', 'android_binding_release', 'android_binding_field_release', 'android_binder_return', 'android_binder_client_call', 'android_binder_transaction', 'android_connection', 'android_connection_callback', 'android_service', 'android_broadcast', 'http_api', 'ipc')}


def hierarchy(graph, node_id, direction='outgoing', depth=3, limit=500):
    """Обходим циклический граф в ширину; глубина считается по рёбрам, не по узлам."""
    if graph.get('schema_version') != 1 or direction not in {'incoming', 'outgoing'} or not 0 <= depth <= 20 or not 1 <= limit <= 5000:
        raise ValueError('Invalid hierarchy parameters')
    nodes = {n['id']: n for n in graph['nodes']}
    if node_id not in nodes or len(nodes) != len(graph['nodes']):
        raise ValueError('Unknown node or duplicate node ID')
    index = defaultdict(list)
    for edge in graph['edges']:
        if edge['source'] not in nodes or edge['target'] not in nodes:
            raise ValueError('Dangling graph edge')
        if edge['kind'] in CALLS:
            index[edge['source' if direction == 'outgoing' else 'target']].append(edge)
    distances = {node_id: 0}
    queue = deque([node_id])
    result = []
    truncated = False
    while queue and not truncated:
        current = queue.popleft()
        if distances[current] == depth:
            continue
        for edge in index[current]:
            other = edge['target' if direction == 'outgoing' else 'source']
            if len(result) >= limit or (other not in distances and len(distances) >= limit):
                truncated = True
                break
            result.append(edge)
            if other not in distances:
                distances[other] = distances[current] + 1
                queue.append(other)
    return dict(schema_version=1, analysis='call_hierarchy', root=node_id, direction=direction,
                depth=depth, truncated=truncated, source_complete=graph.get('complete'),
                nodes=[dict(nodes[n], distance=d) for n, d in distances.items()], edges=result)


def audit_chain(nodes, index, node, direction='outgoing', scope='calls_and_interactions'):
    """Полный обход доступного снимка без глубинного ограничения; не runtime-трасса."""
    if node not in nodes or direction not in {'incoming', 'outgoing'} or scope not in {'calls', 'calls_and_interactions', 'all'}:
        raise ValueError('Invalid chain parameters')
    kinds = CALLS | INTERACTIONS if scope == 'calls_and_interactions' else CALLS
    distances, queue, edges = {node: 0}, deque([node]), []
    while queue:
        current = queue.popleft()
        for edge in index.get(current, ()):
            if scope != 'all' and edge.get('kind') not in kinds:
                continue
            other = edge['source' if direction == 'incoming' else 'target']
            edges.append(edge)
            if other not in distances:
                distances[other] = distances[current] + 1
                queue.append(other)
    return distances, edges


def cyclic_membership(nodes, edges):
    """Итеративный SCC: отображение узлов циклических компонент в общий ID."""
    forward, reverse = {n: [] for n in nodes}, {n: [] for n in nodes}
    for e in edges:
        a, b = e['source'], e['target']
        forward[a].append(b)
        reverse[b].append(a)
    visited, order = set(), []
    for root in forward:
        if root in visited:
            continue
        visited.add(root)
        stack = [(root, iter(forward[root]))]
        while stack:
            node, children = stack[-1]
            other = next(children, None)
            if other is None:
                order.append(node)
                stack.pop()
            elif other not in visited:
                visited.add(other)
                stack.append((other, iter(forward[other])))
    assigned, result = set(), {}
    group_id = 0
    for root in reversed(order):
        if root in assigned:
            continue
        assigned.add(root)
        members, stack = [], [root]
        while stack:
            node = stack.pop()
            members.append(node)
            for other in reverse[node]:
                if other not in assigned:
                    assigned.add(other)
                    stack.append(other)
        if len(members) > 1 or root in forward[root]:
            group_id += 1
            result.update((node, group_id) for node in members)
    return result
