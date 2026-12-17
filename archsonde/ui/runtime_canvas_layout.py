# SPDX-License-Identifier: GPL-3.0-only
"""Стабильная раскладка леса runtime и ограниченное раскрытие, без Qt и I/O."""
from collections import deque

CARD_W, CARD_H = 232, 194
STEP_X, STEP_Y = 260, 232
MAX_CARDS = 160  # 129 узлов полного пути глубины 128 всегда помещаются.


class RuntimeCanvasLayout:
    def __init__(self, snapshot):
        rows = snapshot['instances']
        self.nodes = {r['id']: r for r in rows}
        self.children = {key: [] for key in self.nodes}
        self.roots = []
        for row in rows:
            key, parent = row['id'], row['parent_id']
            (self.roots if parent is None else self.children[parent]).append(key)
        # Сначала листья в порядке DFS, затем центры интервалов родителей.
        # Координаты не зависят от раскрытия, выбора, PNG или масштаба.
        self.positions = {}
        order, pending = [], list(reversed(self.roots))
        leaf = 0
        while pending:
            key = pending.pop()
            order.append(key)
            children = self.children[key]
            if children:
                pending.extend(reversed(children))
            else:
                self.positions[key] = (leaf * STEP_X, self.nodes[key]['depth'] * STEP_Y)
                leaf += 1
        for key in reversed(order):
            children = self.children[key]
            if children:
                x = (self.positions[children[0]][0] + self.positions[children[-1]][0]) / 2
                self.positions[key] = (x, self.nodes[key]['depth'] * STEP_Y)

    def project(self, root, expanded, selected=None):
        """Путь выбора приоритетен; ни один показанный потомок не теряет родителя."""
        roots = self.roots if root is None else [root]
        if root is not None and root not in self.nodes:
            raise ValueError('Unknown runtime canvas root')
        path = []
        key = selected
        while key in self.nodes:
            path.append(key)
            if key in roots:
                break
            key = self.nodes[key]['parent_id']
        if not path or path[-1] not in roots:
            path = []
        visible = dict.fromkeys(reversed(path))
        # Раскрытые дети выбранного узла получают место перед прочими ветвями.
        pending = deque(self.children[selected] if path and selected in expanded else [])
        pending.extend(roots)
        seen = set()
        while pending and len(visible) < MAX_CARDS:
            key = pending.popleft()
            if key in seen:
                continue
            seen.add(key)
            visible[key] = None
            if key in expanded:
                pending.extend(self.children[key])
        keys = set(visible)
        # Включаем путь даже при свёрнутых предках, но никогда чужую ветвь.
        cards = tuple((key, self.positions[key], sum(child not in keys for child in self.children[key]))
                      for key in self.nodes if key in keys)
        edges = tuple((self.nodes[key]['parent_id'], key) for key, _, _ in cards
                      if self.nodes[key]['parent_id'] in keys)
        return cards, edges
