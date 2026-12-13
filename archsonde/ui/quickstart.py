# SPDX-License-Identifier: GPL-3.0-only
"""Быстрый вход в Studio: учебный граф и локальная структура проекта."""
from pathlib import Path


def demo_graph():
    """Вымышленный Android TV пример, а не результат анализа реального проекта."""
    nodes, edges = [], []

    def node(key, kind, name, path, parent=None, **extra):
        nodes.append(dict(id=key, kind=kind, name=name, path=path,
                          evidence='illustrative', **extra))
        if parent:
            edge(parent, key, 'contains')

    def edge(source, target, kind):
        edges.append(dict(source=source, target=target, kind=kind, evidence='illustrative'))

    node('project', 'project', 'DEMO · Android TV Player', '.')
    for module in ('app', 'player', 'network'):
        node('module:'+module, 'module_candidate', ':'+module, module, 'project')
    for module, cls, methods in (
        ('app', 'PlayerActivity', ('onCreate', 'openVideo')),
        ('player', 'PlayerController', ('play', 'seek', 'onPlaybackError')),
        ('player', 'MediaPlayer', ('prepare', 'start', 'seekTo')),
        ('network', 'VideoRepository', ('loadStream', 'warmUp')),
        ('network', 'HttpClient', ('request',)),
    ):
        path = module + '/src/main/kotlin/demo/' + cls + '.kt'
        node('file:'+cls, 'file', cls+'.kt', path, 'module:'+module, language='kotlin')
        node('class:'+cls, 'class', cls, path, 'file:'+cls, language='kotlin')
        for method in methods:
            node(cls+'.'+method, 'method', method, path, 'class:'+cls, language='kotlin')
    for a,b in (('app','player'), ('player','network')):
        edge('module:'+a, 'module:'+b, 'depends_on')
    for a,b in (
        ('PlayerActivity.onCreate','PlayerActivity.openVideo'),
        ('PlayerActivity.openVideo','PlayerController.play'),
        ('PlayerController.play','VideoRepository.loadStream'),
        ('PlayerController.play','MediaPlayer.prepare'),
        ('MediaPlayer.prepare','MediaPlayer.start'),
        ('PlayerController.seek','VideoRepository.warmUp'),
        ('PlayerController.seek','MediaPlayer.seekTo'),
        ('VideoRepository.loadStream','HttpClient.request'),
        ('VideoRepository.warmUp','HttpClient.request'),
    ):
        edge(a,b,'calls')
    return dict(schema_version=1, analysis='illustrative_demo', complete=False,
                nodes=nodes, edges=edges, diagnostics=[],
                limitations=['Illustrative nodes and edges; not analyzed source or observed execution'])


def explore_graph(root, analyzer='inventory'):
    """Статическая локальная инвентаризация без Gradle, JDK и сети."""
    root = Path(root)
    if analyzer == 'inventory':
        from archsonde.core.graph import scan
        return scan(root)
    if analyzer == 'gradle':
        from archsonde.gradle import gradle_graph
        return gradle_graph(root)
    raise ValueError('Unsupported quick exploration analyzer')
