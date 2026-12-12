# SPDX-License-Identifier: GPL-3.0-only
"""Сопоставление внешних JVM-вызовов с объявлениями подключённых проектов."""
from collections import defaultdict

MAX_EDGES = 100000


def link_calls(graph):
    """Только прямые объявленные зависимости и точные JVM-идентичности.

    Исходные рёбра остаются на месте. Совпадение сигнатуры не доказывает,
    что библиотека собрана именно из подключённого снимка исходников.
    """
    nodes = {n['id']: n for n in graph['nodes']}
    dependencies = defaultdict(set)
    owners = defaultdict(set)
    classes = defaultdict(set)
    methods = defaultdict(set)
    for e in graph['edges']:
        a, b = nodes[e['source']], nodes[e['target']]
        if e['kind'] == 'project_depends_on':
            dependencies[a['project_id']].add(b['project_id'])
        elif e['kind'] == 'contains' and a.get('kind') == 'class' and b.get('kind') == 'method':
            if a.get('project_id') == b.get('project_id'):
                owners[b['id']].add(a['id'])
    def descriptor(n):
        return n.get('jvm_descriptor') or n.get('descriptor')
    for n in nodes.values():
        if n.get('kind') == 'class' and descriptor(n):
            classes[(n['project_id'], descriptor(n))].add(n['id'])
        if n.get('kind') != 'method' or len(owners[n['id']]) != 1:
            continue
        owner = nodes[next(iter(owners[n['id']]))]
        desc = descriptor(owner)
        name = n.get('jvm_name') or n.get('name')
        sig = n.get('jvm_signature') or n.get('signature')
        if all(isinstance(x, str) and x for x in (desc, name, sig)) and name not in {'<init>', '<clinit>'}:
            methods[(n['project_id'], desc + '->' + name + sig)].add(n['id'])
    edges, added = [], []
    counts = dict(matched=0, ambiguous=0, unmatched=0, budget_exceeded=0)
    for original in graph['edges']:
        e = dict(original)
        edges.append(e)
        a, b = nodes[e['source']], nodes[e['target']]
        if e.get('resolution') not in {'resolved_external', 'inferred_external'} or e['kind'] not in {'calls', 'candidate_call'}:
            continue
        if a.get('kind') != 'method' or b.get('kind') != 'method_reference' or a['project_id'] != b['project_id']:
            continue
        identity = b.get('external_identity', '')
        if not identity:
            ref = b.get('source_node_id', '') or b.get('original_id', '')
            identity = ref.removeprefix('external:') if ref.startswith('external:') else ''
        if not isinstance(identity, str) or '->' not in identity:
            continue
        desc, _ = identity.split('->', 1)
        deps = dependencies[a['project_id']]
        class_ids = set().union(*(classes[(p, desc)] for p in deps))
        targets = set().union(*(methods[(p, identity)] for p in deps))
        # Даже одна найденная перегрузка не снимает неоднозначность владельца.
        if len(class_ids) > 1 or len(targets) > 1:
            status = 'ambiguous'
        elif len(targets) != 1 or len(class_ids) != 1:
            status = 'unmatched'
        elif len(graph['edges']) + len(added) >= MAX_EDGES:
            status = 'budget_exceeded'
        else:
            status = 'matched'
            added.append(dict(e, target=next(iter(targets)), kind='candidate_call', evidence='inferred',
                              analyzer='workspace_jvm', resolution='cross_project_identity',
                              external_reference=e['target'], original_resolution=e['resolution']))
        counts[status] += 1
        e['link_status'] = status
    return dict(graph, edges=edges+added, cross_project_links=counts,
                limitations=[*graph.get('limitations', []),
                             'Cross-project JVM identity candidates; build and runtime correspondence unverified',
                             'Only direct declared project dependencies are considered'])


def link_language_calls(graph):
    """Связываем Java/Kotlin-вызовы только по консервативной точной JVM-идентичности.

    Новые связи всегда candidate_call/inferred: совпадение символа не подтверждает
    конкретный артефакт, runtime-dispatch или выбранный Gradle variant.
    Межмодульное сопоставление допускается только по прямой декларации Gradle.
    """
    nodes = {n['id']: n for n in graph['nodes']}
    if len(nodes) != len(graph['nodes']) or any(
        e.get('source') not in nodes or e.get('target') not in nodes for e in graph['edges']
    ):
        raise ValueError('Invalid graph for mixed-language linking')
    if any(e.get('analyzer') == 'mixed_source_identity' for e in graph['edges']):
        return graph
    analyses = {component.get('analysis') for component in graph.get('components', ())}
    analyses.update(n.get('source_analysis') for n in nodes.values())
    if not {'java_source', 'kotlin_source'} <= analyses:
        return dict(graph, cross_language_links=dict(matched=0, ambiguous=0, unmatched=0,
                    dependency_blocked=0, budget_exceeded=0))

    owners = defaultdict(set)       # method -> class
    class_files = defaultdict(set) # class -> file
    module_files = defaultdict(set)# file -> Gradle module candidate
    source_sets_by_file = defaultdict(set) # file -> inferred Gradle source set
    gradle_modules = defaultdict(set) # module candidate -> Gradle project path
    dependencies = set()
    for e in graph['edges']:
        a, b = nodes[e['source']], nodes[e['target']]
        if e.get('kind') == 'contains':
            if a.get('kind') == 'class' and b.get('kind') == 'method':
                owners[b['id']].add(a['id'])
            elif a.get('kind') == 'file' and b.get('kind') == 'class':
                class_files[b['id']].add(a['id'])
            elif a.get('kind') == 'gradle_source_set' and b.get('kind') == 'file':
                source_sets_by_file[b['id']].add(a.get('source_set'))
            elif a.get('kind') in {'module_candidate', 'module'} and b.get('kind') == 'file':
                module_files[b['id']].add(a['id'])
        elif e.get('kind') == 'maps_to_candidate':
            gradle_modules[b['id']].add(a['id'])
        elif e.get('kind') == 'candidate_depends_on':
            configuration = str(e.get('configuration', '')).casefold()
            if configuration.endswith(('api', 'implementation', 'compileonly', 'compileonlyapi')):
                dependencies.add((a['id'], b['id']))

    def project(n):
        return n.get('project_id')

    def files_for_method(method_id):
        result = set()
        for class_id in owners.get(method_id, ()):
            result.update(class_files.get(class_id, ()))
        return result

    def module_for_method(method_id):
        result = set()
        for file_id in files_for_method(method_id):
            result.update(module_files.get(file_id, ()))
        return result

    def infer_source_set(path):
        if not isinstance(path, str):
            return None
        parts = path.replace(chr(92), '/').split('/')
        for index, part in enumerate(parts[:-2]):
            if part == 'src' and parts[index + 2] in {'java', 'kotlin'}:
                return parts[index + 1]
        return None

    def source_set_for_file(file_id):
        explicit = {value for value in source_sets_by_file.get(file_id, ()) if isinstance(value, str)}
        return explicit if explicit else {infer_source_set(nodes[file_id].get('path'))}

    def source_sets_compatible(caller_sets, target_sets):
        if not caller_sets and not target_sets:
            return True
        if not caller_sets or not target_sets or len(caller_sets) != 1 or len(target_sets) != 1:
            return False
        caller_set, target_set = next(iter(caller_sets)), next(iter(target_sets))
        if caller_set is None and target_set is None:
            return True
        if caller_set == target_set:
            return True
        # Test/debug source sets may consume main output; main must never consume test output.
        return caller_set not in {None, 'main'} and target_set == 'main'

    def source_sets_allowed(caller_id, target_id):
        caller_files = files_for_method(caller_id)
        target_files = files_for_method(target_id)
        caller_sets = set().union(*(source_set_for_file(f) for f in caller_files)) if caller_files else set()
        target_sets = set().union(*(source_set_for_file(f) for f in target_files)) if target_files else set()
        return source_sets_compatible(caller_sets, target_sets)

    def modules_allowed(caller_id, target_modules):
        caller_modules = module_for_method(caller_id)
        if not caller_modules and not target_modules:
            return True
        if len(caller_modules) != 1 or len(target_modules) != 1:
            return False
        caller_module = next(iter(caller_modules))
        target_module = next(iter(target_modules))
        if caller_module == target_module:
            return True
        caller_projects = gradle_modules.get(caller_module, ())
        target_projects = gradle_modules.get(target_module, ())
        return len(caller_projects) == 1 and len(target_projects) == 1 and (
            next(iter(caller_projects)), next(iter(target_projects))
        ) in dependencies

    def module_allowed(caller_id, target_id):
        return source_sets_allowed(caller_id, target_id) and modules_allowed(caller_id, module_for_method(target_id))

    def module_allowed_class(caller_id, class_id):
        target_modules = set()
        for file_id in class_files.get(class_id, ()):
            target_modules.update(module_files.get(file_id, ()))
        caller_files = files_for_method(caller_id)
        target_files = class_files.get(class_id, ())
        caller_sets = set().union(*(source_set_for_file(f) for f in caller_files)) if caller_files else set()
        target_sets = set().union(*(source_set_for_file(f) for f in target_files)) if target_files else set()
        return source_sets_compatible(caller_sets, target_sets) and modules_allowed(caller_id, target_modules)

    class_index = defaultdict(set)
    method_index = defaultdict(set)
    for class_id, class_node in nodes.items():
        if class_node.get('kind') != 'class' or class_node.get('jvm_identity_evidence') not in {'javac_exact', 'k1_conservative'}:
            continue
        descriptor = class_node.get('jvm_descriptor') or class_node.get('descriptor')
        if isinstance(descriptor, str) and descriptor.startswith('L') and descriptor.endswith(';'):
            class_index[(project(class_node), class_node.get('source_analysis'), descriptor)].add(class_id)
    for method_id, method_node in nodes.items():
        if method_node.get('kind') != 'method' or method_node.get('jvm_identity_evidence') not in {'javac_exact', 'k1_conservative'} or len(owners.get(method_id, ())) != 1:
            continue
        class_id = next(iter(owners[method_id]))
        owner = nodes[class_id]
        descriptor = owner.get('jvm_descriptor') or owner.get('descriptor')
        name = method_node.get('jvm_name')
        signature = method_node.get('jvm_signature') or method_node.get('signature')
        if all(isinstance(x, str) and x for x in (descriptor, name, signature)) and name not in {'<init>', '<clinit>'}:
            method_index[(project(method_node), method_node.get('source_analysis'), descriptor, name, signature)].add(method_id)

    edges, added = [], []
    counts = dict(matched=0, ambiguous=0, unmatched=0, dependency_blocked=0, budget_exceeded=0)
    for original in graph['edges']:
        edge = dict(original)
        edges.append(edge)
        caller = nodes[edge['source']]
        reference = nodes[edge['target']]
        if edge.get('resolution') not in {'resolved_external', 'inferred_external'} or edge.get('kind') not in {'calls', 'candidate_call'}:
            continue
        if caller.get('kind') != 'method' or reference.get('kind') != 'method_reference':
            continue
        if caller.get('source_analysis') not in {'java_source', 'kotlin_source'}:
            continue
        if reference.get('source_analysis') != caller.get('source_analysis') or reference.get('jvm_identity_evidence') not in {'javac_exact', 'k1_conservative'}:
            continue
        identity = (reference.get('jvm_descriptor'), reference.get('jvm_name'), reference.get('jvm_signature'))
        if not all(isinstance(value, str) and value for value in identity):
            continue
        owner_desc, method_name, method_signature = identity
        if method_name in {'<init>', '<clinit>'}:
            continue
        other_analysis = 'kotlin_source' if caller['source_analysis'] == 'java_source' else 'java_source'
        all_class_ids = class_index[(project(caller), other_analysis, owner_desc)]
        class_ids = {class_id for class_id in all_class_ids if module_allowed_class(caller['id'], class_id)}
        all_targets = method_index[(project(caller), other_analysis, owner_desc, method_name, method_signature)]
        candidates = {target for target in all_targets if module_allowed(caller['id'], target)}
        if len(class_ids) > 1 or len(candidates) > 1:
            status = 'ambiguous'
        elif len(class_ids) == 1 and len(candidates) == 1:
            target = next(iter(candidates))
            if len(edges) + len(added) >= MAX_EDGES:
                status = 'budget_exceeded'
            else:
                status = 'matched'
                added.append(dict(edge, target=target, kind='candidate_call', evidence='inferred',
                                  analyzer='mixed_source_identity', resolution='cross_language_identity',
                                  external_reference=edge['target'], original_resolution=edge['resolution'],
                                  link_status='matched'))
        elif (all_class_ids and not class_ids) or (all_targets and not candidates):
            status = 'dependency_blocked'
        else:
            status = 'unmatched'
        counts[status] += 1
        edge['link_status'] = status

    return dict(graph, edges=edges + added, cross_language_links=counts,
                limitations=[*graph.get('limitations', []),
                              'Cross-language edges are inferred from conservative JVM identities, not runtime dispatch',
                              'Cross-module source links require a direct declared Gradle compile dependency',
                              'Kotlin suspend, value-class, @JvmName and non-member function identities are not linked'])
