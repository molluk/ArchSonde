# SPDX-License-Identifier: GPL-3.0-only
"""In-memory desktop analysis; independent of GUI toolkit."""
from pathlib import Path

from archsonde.ui.quickstart import demo_graph, explore_graph
from archsonde.ui.studio import render_studio

MAX_PAGE = 40 * 1024 * 1024
SCHEME = b'archsonde-studio'
HOST = 'session'


def session_url(revision, host=HOST):
    if not isinstance(revision, int) or revision < 1 or host not in {HOST, 'git', 'screens'}:
        raise ValueError('Invalid Studio session revision or host')
    return f'{SCHEME.decode()}://{host}/{revision}/index.html'


class MemoryReport:
    """Only the current report is served; export is an explicit action."""
    def __init__(self, host=HOST):
        session_url(1, host)
        self.host = host
        self.revision = 0
        self.data = b''

    @property
    def url(self):
        return session_url(self.revision, self.host) if self.revision and self.data else ''

    def replace(self, data):
        if not isinstance(data, bytes) or not data or len(data) > MAX_PAGE:
            raise ValueError('Invalid or oversized Studio report')
        self.revision += 1
        self.data = data
        return self.url

    def get(self, url):
        return self.data if self.url and url == self.url else None

    def clear(self):
        # Never reuse old URLs after invalidation.
        self.data = b''

    def export(self, path):
        if not self.data:
            raise ValueError('No Studio report to export')
        with Path(path).open('xb') as stream:
            stream.write(self.data)


def analyze_graph(path, mode, kotlin_home=None, java_executable=None, progress=None):
    """One local root, separate analyzer evidence; no Gradle execution."""
    notify = progress or (lambda stage: None)
    if mode == 'demo':
        return demo_graph()
    if mode == 'snapshot':
        from archsonde.core.compare import load_graph
        return load_graph(Path(path))
    if mode == 'catalog':
        from archsonde.core.project_catalog import load
        from archsonde.core.workspace import workspace_graph
        session, _ = load(path, kotlin_home, java_executable)
        return workspace_graph(session)
    if mode not in {'inventory', 'gradle', 'java', 'kotlin', 'unified'}:
        raise ValueError('Unsupported Studio analysis mode')
    root = Path(path).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError('Project directory required')
    java = Path(java_executable).expanduser() if java_executable else None

    def java_source():
        from archsonde.jvm.java import java_graph
        notify('java')
        return java_graph(root, java_executable=java)

    def kotlin_source():
        from archsonde.jvm.kotlin import kotlin_graph
        if not kotlin_home:
            raise ValueError('Select Kotlin 2.2.20 home for K2')
        notify('kotlin')
        return kotlin_graph(root, Path(kotlin_home).expanduser(),
                            java_executable=java, k2_preview=True)

    if mode == 'java':
        return java_source()
    if mode == 'kotlin':
        return kotlin_source()
    notify('structure')
    structure = explore_graph(root, 'gradle' if mode == 'unified' else mode)
    if mode != 'unified':
        return structure
    # Only analyze languages present in the selected structure. .kts is not .kt.
    suffixes = {Path(n['path']).suffix for n in structure['nodes'] if n['kind'] == 'file'}
    if '.kt' in suffixes and not kotlin_home:
        raise ValueError('Select Kotlin 2.2.20 home for K2')
    sources = []
    if '.java' in suffixes:
        sources.append(java_source())
    if '.kt' in suffixes:
        sources.append(kotlin_source())
    if not sources:
        return structure
    from archsonde.core.unified import merge_snapshots
    notify('merge')
    return merge_snapshots(structure, sources)


def render_snapshot(graph, text, language):
    data = render_studio(graph, text, language).encode('utf-8')
    if len(data) > MAX_PAGE:
        raise ValueError('Studio report exceeds memory budget')
    return data, len(graph['nodes']), len(graph['edges']), bool(graph.get('complete'))


def analyze(path, mode, text, language, kotlin_home=None):
    """Compatibility entry point used by quickstart tests and callers."""
    return render_snapshot(analyze_graph(path, mode, kotlin_home), text, language)


def export_graph(graph, path):
    """Export exactly the current graph, not a projection of the displayed scene."""
    from archsonde.core.unified import MAX_BYTES
    import json
    if graph is None:
        raise ValueError('No graph to export')
    # Same bounded input contract used by graph readers; no partial oversized file.
    data = (json.dumps(graph, ensure_ascii=True, indent=2) + '\n').encode('ascii')
    if len(data) > MAX_BYTES:
        raise ValueError('Graph export exceeds size budget')
    # Keep the CLI no-overwrite contract, without a second serialization.
    with Path(path).open('xb') as stream:
        stream.write(data)


def save_catalog_graph(path, name, graph):
    """Explicit single-project snapshot; never nest an already flattened workspace."""
    from archsonde.core.project_catalog import store
    from archsonde.core.workspace import ID
    if not isinstance(name, str) or not ID.fullmatch(name):
        raise ValueError('Use a catalog name of 1–64 ASCII letters, digits, _ or -')
    if not isinstance(graph, dict) or graph.get('analysis') not in {
            'inventory', 'gradle_literals', 'java_source', 'kotlin_source', 'unified_source'}:
        raise ValueError('Select a source project graph before saving a catalog snapshot')
    root = next((n for n in graph['nodes'] if n['id'] == 'project'), None)
    if not root or root.get('kind') != 'project':
        raise ValueError('Project root missing')
    session = dict(session_version=1, name=name,
                   projects=[dict(id='app', name=root['name'], graph=graph)],
                   links=[], view=dict(projects=['app'], focus=None, search=''))
    return store(path, session)
