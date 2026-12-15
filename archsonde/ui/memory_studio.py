# SPDX-License-Identifier: GPL-3.0-only
"""In-memory desktop analysis; independent of GUI toolkit."""
from pathlib import Path

from archsonde.ui.quickstart import demo_graph, explore_graph
from archsonde.ui.studio import render_studio

MAX_PAGE = 40 * 1024 * 1024
SCHEME = b'archsonde-studio'
HOST = 'session'


def session_url(revision):
    if not isinstance(revision, int) or revision < 1:
        raise ValueError('Invalid Studio session revision')
    return f'{SCHEME.decode()}://{HOST}/{revision}/index.html'


class MemoryReport:
    """Only the current report is served; export is an explicit action."""
    def __init__(self):
        self.revision = 0
        self.data = b''

    @property
    def url(self):
        return session_url(self.revision) if self.revision else ''

    def replace(self, data):
        if not isinstance(data, bytes) or not data or len(data) > MAX_PAGE:
            raise ValueError('Invalid or oversized Studio report')
        self.revision += 1
        self.data = data
        return self.url

    def get(self, url):
        return self.data if self.url and url == self.url else None

    def export(self, path):
        if not self.data:
            raise ValueError('No Studio report to export')
        with Path(path).open('xb') as stream:
            stream.write(self.data)


def analyze(path, mode, text, language, kotlin_home=None):
    """Never executes Gradle or writes a persistent report."""
    if mode == 'demo':
        graph = demo_graph()
    elif mode in {'inventory', 'gradle', 'java', 'kotlin'}:
        root = Path(path).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError('Project directory required')
        if mode in {'inventory', 'gradle'}:
            graph = explore_graph(root, mode)
        elif mode == 'java':
            from archsonde.jvm.java import java_graph
            graph = java_graph(root)
        else:
            from archsonde.jvm.kotlin import kotlin_graph
            if not kotlin_home:
                raise ValueError('Select Kotlin 2.2.20 home for K2')
            graph = kotlin_graph(root, Path(kotlin_home).expanduser(), k2_preview=True)
    else:
        raise ValueError('Unsupported Studio analysis mode')
    data = render_studio(graph, text, language).encode('utf-8')
    if len(data) > MAX_PAGE:
        raise ValueError('Studio report exceeds memory budget')
    return data, len(graph['nodes']), len(graph['edges']), bool(graph.get('complete'))
