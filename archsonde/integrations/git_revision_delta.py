# SPDX-License-Identifier: GPL-3.0-only
"""Связываем выбранные снимки с локальными Git-ревизиями без checkout."""
from pathlib import Path

from archsonde.core.compare import load_graph
from archsonde.core.revision_delta import compare_revisions
from archsonde.integrations.git_diff import pin
from archsonde.integrations.git_history import git_read


def revision_diff(repo, before, after, left, right):
    root = Path(repo).resolve(strict=True)
    if Path(git_read(root, ['rev-parse', '--show-toplevel']).decode('utf-8').rstrip('\n')).resolve() != root:
        raise ValueError('Select the repository root')
    a, b = pin(root, before), pin(root, after)
    return compare_revisions(load_graph(Path(left)), load_graph(Path(right)), a, b)
