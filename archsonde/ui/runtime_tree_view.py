# SPDX-License-Identifier: GPL-3.0-only
"""Состояние представления runtime-дерева, без Qt, изображений и I/O."""


class RuntimeTreeView:
    """Состояние развёртывания живёт только в одном объекте наблюдения."""
    def __init__(self):
        self.snapshot = None
        self.root = None
        self.rows = ()
        self.expanded = set()

    def rebuild(self, snapshot, root=None, *, selected=None, expanded=()):
        """При смене ветви сохраняем раскрытие невидимых узлов; при импорте сбрасываем."""
        rows = snapshot['instances']
        if root is not None and root not in {row['id'] for row in rows}:
            raise ValueError('Unknown runtime branch')
        fresh = snapshot is not self.snapshot
        if fresh:
            self.expanded.clear()
            self.expanded.update(row['id'] for row in rows if row['parent_id'] is None)
            selected = None
        else:
            visible = {row['id'] for row in self.rows}
            self.expanded.difference_update(visible)
            self.expanded.update(visible.intersection(expanded))
        parents = {}
        branch = []
        for row in rows:
            key, parent = row['id'], row['parent_id']
            if root is None or key == root or parent in parents:
                parents[key] = parent
                branch.append(row)
        if root is not None and (fresh or root != self.root):
            self.expanded.add(root)
        selected = selected if selected in parents else root
        # Родители выбранной строки раскрываются, даже если ветвь была свёрнута.
        ancestor = parents.get(selected)
        while ancestor in parents:
            self.expanded.add(ancestor)
            ancestor = parents[ancestor]
        self.snapshot, self.root, self.rows = snapshot, root, tuple(branch)
        return self.rows, selected, frozenset(self.expanded.intersection(parents))

    def next_match(self, query, current=None):
        """Поиск в текущей ветви с циклическим переходом; дерево не фильтруется."""
        query = query.strip().casefold()
        if not query:
            return None
        matches = [row['id'] for row in self.rows
                   if query in row['id'].casefold() or query in row['class_name'].casefold()]
        if not matches:
            return None
        return matches[(matches.index(current) + 1) % len(matches)] if current in matches else matches[0]
