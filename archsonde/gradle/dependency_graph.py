# SPDX-License-Identifier: GPL-3.0-only
"""Граф компонентов из Gradle ResolutionResult, независимо от файлов classpath."""
import json

from .classpath import _object
from .resolution import PART

TASK = 'archsondeExportResolution'
MAX_BYTES = 4 * 1024 * 1024
MAX_COMPONENTS = 4096
MAX_DEPENDENCIES = 20000

INIT = '''import groovy.json.JsonOutput
import org.gradle.api.artifacts.component.ModuleComponentIdentifier
import org.gradle.api.artifacts.component.ModuleComponentSelector
import org.gradle.api.artifacts.result.ResolvedDependencyResult
import org.gradle.api.artifacts.result.UnresolvedDependencyResult

gradle.projectsEvaluated { g ->
    if (g.parent != null) return
    def module = System.getenv('ARCHSONDE_EXPORT_MODULE')
    def config = System.getenv('ARCHSONDE_EXPORT_CONFIG')
    def target = g.rootProject.findProject(module)
    if (target == null) throw new GradleException('Unknown export module')
    def taskName = 'archsondeExportResolution'
    if (target.tasks.names.contains(taskName)) throw new GradleException('Export task collision')
    def taskPath = (module == ':' ? '' : module) + ':' + taskName
    target.tasks.register(taskName) {
        doLast {
            def cfg = target.configurations.findByName(config)
            if (cfg == null || !cfg.canBeResolved) throw new GradleException('Configuration is not resolvable')
            def result = cfg.incoming.resolutionResult
            def components = [[kind: 'root']]
            def ids = [(result.root.id): 0]
            def valid = { v -> v instanceof String && v ==~ /[A-Za-z0-9_][A-Za-z0-9_.+~-]{0,127}/ }
            result.allComponents.each { c ->
                if (!ids.containsKey(c.id)) {
                    if (components.size() >= 4096) throw new GradleException('Component budget exceeded')
                    def id = c.id
                    ids[id] = components.size()
                    components.add(id instanceof ModuleComponentIdentifier && [id.group, id.module, id.version].every(valid) ?
                        [kind: 'module', group: id.group, name: id.module, version: id.version] : [kind: 'opaque'])
                }
            }
            def dependencies = []
            result.allDependencies.each { d ->
                if (dependencies.size() >= 20000) throw new GradleException('Dependency budget exceeded')
                if (!(d instanceof ResolvedDependencyResult || d instanceof UnresolvedDependencyResult)) throw new GradleException('Unknown dependency result')
                def edge = [from: ids[d.from.id], to: d instanceof ResolvedDependencyResult ? ids[d.selected.id] : null, constraint: d.constraint]
                if (edge.from == null || (d instanceof ResolvedDependencyResult && edge.to == null)) throw new GradleException('Unknown component')
                def req = d.requested
                if (req instanceof ModuleComponentSelector && [req.group, req.module].every(valid)) {
                    edge.request = [group: req.group, name: req.module]
                    if (valid(req.version)) edge.request.version = req.version
                }
                dependencies.add(edge)
            }
            def bytes = JsonOutput.toJson([schema_version: 1, module: module, configuration: config, components: components, dependencies: dependencies]).getBytes('UTF-8')
            if (bytes.length > 4194304) throw new GradleException('Resolution budget exceeded')
            new File(System.getenv('ARCHSONDE_EXPORT_FILE')).bytes = bytes
        }
    }
    g.taskGraph.whenReady { graph ->
        if (graph.allTasks.any { it.path != taskPath }) throw new GradleException('Unexpected additional project task')
    }
}
'''


def _coordinate(value, *, request=False):
    required = {'group', 'name'} if request else {'kind', 'group', 'name', 'version'}
    allowed = required | ({'version'} if request else set())
    if not isinstance(value, dict) or not required <= set(value) <= allowed:
        raise ValueError('Invalid dependency coordinate')
    if any(not isinstance(value[k], str) or not PART.fullmatch(value[k]) for k in set(value) - {'kind'}):
        raise ValueError('Invalid dependency coordinate')
    return value


def resolution_graph(data, module, configuration):
    """Валидируем отчет и сохраняем все рёбра, включая циклы и constraints."""
    if (not isinstance(data, dict) or set(data) != {'schema_version', 'module', 'configuration', 'components', 'dependencies'}
            or type(data['schema_version']) is not int or data['schema_version'] != 1
            or data['module'] != module or data['configuration'] != configuration):
        raise ValueError('Resolution report identity mismatch')
    components, dependencies = data['components'], data['dependencies']
    if (not isinstance(components, list) or not 1 <= len(components) <= MAX_COMPONENTS
            or not isinstance(dependencies, list) or len(dependencies) > MAX_DEPENDENCIES):
        raise ValueError('Resolution graph budget exceeded')
    if components[0] != {'kind': 'root'}:
        raise ValueError('Missing resolution root')
    cp = f'gradle_resolution:{module}:{configuration}'
    nodes = [dict(id='project', kind='project', name='Gradle resolution', evidence='declared'),
             dict(id=cp, kind='gradle_resolution', name=configuration, module_id='gradle:' + module,
                  configuration=configuration, evidence='declared')]
    edges = [dict(source='project', target=cp, kind='contains', evidence='declared')]
    ids = [cp]
    for i, c in enumerate(components[1:], 1):
        key = f'gradle_resolved_component:{i}'
        ids.append(key)
        if isinstance(c, dict) and c.get('kind') == 'module':
            _coordinate(c)
            node = dict(name=f"{c['group']}:{c['name']}:{c['version']}", resolved_group=c['group'],
                        resolved_name=c['name'], resolved_version=c['version'])
        elif c == {'kind': 'opaque'}:
            node = dict(name=f'Unidentified component {i}')
        else:
            raise ValueError('Invalid resolved component')
        nodes.append(dict(id=key, kind='gradle_resolved_component', evidence='declared', **node))
    direct = transitive = constraints = unresolved = 0
    for i, d in enumerate(dependencies):
        if (not isinstance(d, dict) or set(d) not in ({'from','to','constraint'}, {'from','to','constraint','request'})
                or type(d['constraint']) is not bool or type(d['from']) is not int or not 0 <= d['from'] < len(ids)
                or (d['to'] is not None and (type(d['to']) is not int or not 0 <= d['to'] < len(ids)))):
            raise ValueError('Invalid resolution dependency')
        req = _coordinate(d['request'], request=True) if 'request' in d else {}
        src, dest = d['from'], d['to']
        constraint = d['constraint']
        direct += src == 0 and not constraint
        transitive += src != 0 and not constraint
        constraints += constraint
        if dest is None:
            unresolved += 1
            target = f'gradle_unresolved_dependency:{i}'
            label = ':'.join(req[k] for k in ('group','name','version') if k in req) or 'Unidentified request'
            nodes.append(dict(id=target, kind='gradle_unresolved_dependency', name=label, evidence='declared'))
            status = 'unresolved'
        else:
            target = ids[dest]
            selected = components[dest]
            status = 'identity_unknown'
            if req and selected['kind'] == 'module':
                if (req['group'],req['name']) != (selected['group'],selected['name']):
                    status = 'different_component'
                elif 'version' in req:
                    status = 'same_version' if req['version'] == selected['version'] else 'different_version'
        edges.append(dict(source=ids[src], target=target, kind='reported_constraint' if constraint else 'reported_dependency',
                          evidence='declared', analyzer='gradle_resolution_result', configuration=configuration,
                          dependency_origin='root' if src == 0 else 'non_root', resolution=status,
                          **{'requested_' + k: v for k, v in req.items()}))
    return dict(schema_version=1, analysis='gradle_resolution', complete=False, nodes=nodes, edges=edges, diagnostics=[],
                resolved_component_count=len(components)-1, direct_dependency_count=direct, transitive_dependency_count=transitive,
                dependency_constraint_count=constraints, unresolved_dependency_count=unresolved,
                limitations=['Component-level Gradle ResolutionResult; variant-level edges and full version constraints not represented',
                             'Counts are reported edges, not unique libraries; non-root origin does not exclude direct reachability',
                             'No artifact collection, file dependency inventory, or independent proof of same revision',
                             'Opaque component and unsupported request identities are not guessed'])


def validated_resolution(path, module, configuration):
    with path.open('rb') as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Resolution report budget exceeded')
    graph = resolution_graph(json.loads(raw.decode('utf-8'), object_pairs_hook=_object), module, configuration)
    encoded = json.dumps(graph, ensure_ascii=True, separators=(',', ':')).encode('ascii')
    if len(encoded) > 16 * 1024 * 1024:
        raise ValueError('Resolution graph output budget exceeded')
    return encoded, len(graph['edges'])-1
