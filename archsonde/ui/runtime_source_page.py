# SPDX-License-Identifier: GPL-3.0-only
"""Контекст выбора кандидата: привязан к двум снимкам в памяти, без I/O."""
from archsonde.core.source_location import SOURCE_ANALYSES


class RuntimeSourcePage:
    def __init__(self, request, result):
        self.instance, mode, self.graph, self.raw, self.offset = request
        if mode != 'runtime-source' or result['instance']['id'] != self.instance:
            raise ValueError('Runtime source page does not match request')
        self.result = result
        self.nodes = frozenset(item['node'] for item in result['items'])

    def matches(self, graph, raw):
        return self.graph is graph and self.raw is raw

    def page_request(self, graph, raw, offset):
        if not self.matches(graph, raw) or type(offset) is not int or offset not in (0, self.result['next_offset']):
            return None
        return (self.instance, 'runtime-source', graph, raw, offset)

    def preview_request(self, graph, raw, node, last_request, origin):
        if not self.matches(graph, raw) or not isinstance(node, str) or node not in self.nodes:
            return None
        # Только исходники текущего локального анализа; импортированный граф — координаты.
        root = (last_request[0] if last_request and last_request[1] in {
            'gradle', 'inventory', 'java', 'kotlin', 'unified'}
            and graph.get('analysis') in SOURCE_ANALYSES and not graph.get('projects') else None)
        return (root, 'runtime-source-preview', graph, node, origin, raw)
