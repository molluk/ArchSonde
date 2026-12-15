# SPDX-License-Identifier: GPL-3.0-only
"""Консервативный граф буквальных деклараций Gradle без исполнения сборки."""
from dataclasses import dataclass
from pathlib import Path
import re

from archsonde.core.graph import scan
from archsonde.gradle.source_sets import attach_source_sets
from archsonde.jvm.kotlin_module_name import literal_module_name
from archsonde.gradle.artifacts import artifact_dependencies, plugin_requests
from archsonde.gradle.catalog_extras import parse_extras
from archsonde.gradle.catalog import CATALOG_PATH, parse_catalog
from archsonde.gradle.versions import attach_version_groups
from archsonde.gradle.custom_roots import custom_roots, attach_custom_roots, MAX_ROOTS
from archsonde.gradle.variants import parse_variants, attach_variants
from archsonde.gradle.root_replacements import parse_root_replacements, attach_root_replacements
from archsonde.gradle.android_manifest import attach_android_contracts, literal_identity
from archsonde.gradle.android_screens import attach_android_screens
from archsonde.gradle.android_screen_uses import attach_layout_uses
from archsonde.gradle.android_navigation import attach_navigation

MAX_SCRIPT = 1024 * 1024
PROJECT_PATH = re.compile(r":[A-Za-z0-9_.-]+(?::[A-Za-z0-9_.-]+)*\Z")
CONFIG = re.compile(r"(?:api|implementation|compileOnly|runtimeOnly|compileOnlyApi|classpath|kapt|ksp|annotationProcessor|[A-Za-z][A-Za-z0-9]*(?:Api|Implementation|CompileOnly|RuntimeOnly|AnnotationProcessor))\Z")


@dataclass(frozen=True)
class Token:
    """Лексема с типом, значением и строкой исходного файла."""
    kind: str
    value: str
    line: int


def tokens(text: str, *, source=False) -> list[Token]:
    """Распознаём простые литералы и комментарии; не полноценный парсер Groovy/Kotlin."""
    result = []
    i, line = 0, 1
    while i < len(text):
        c = text[i]
        if c == "\n":
            result.append(Token("newline", "\n", line))
            line += 1
            i += 1
        elif c.isspace():
            i += 1
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
        elif text.startswith("/*", i):
            depth = 1
            i += 2
            while i < len(text) and depth:
                if text.startswith("/*", i):
                    depth += 1
                    i += 2
                elif text.startswith("*/", i):
                    depth -= 1
                    i += 2
                else:
                    line += text[i] == "\n"
                    i += 1
        elif c in "\"'":
            start_line = line
            delimiter = c * 3 if text.startswith(c * 3, i) else c
            i += len(delimiter)
            start = i
            simple = len(delimiter) == 1
            while i < len(text) and not text.startswith(delimiter, i):
                if text[i] == "\\" and len(delimiter) == 1:
                    simple = False
                    i += 1
                    if i >= len(text):
                        break
                if text[i] in "$\n":
                    simple = False
                line += text[i] == "\n"
                i += 1
            if i < len(text):
                result.append(Token("string" if simple and not (source and c == "'") else "opaque", text[start:i] if simple and not (source and c == "'") else "", start_line))
                i += len(delimiter)
            else:
                result.append(Token("opaque", "", start_line))
        elif c.isalpha() or c == "_":
            start = i
            i += 1
            while i < len(text) and (text[i].isalnum() or text[i] == "_"):
                i += 1
            result.append(Token("identifier", text[start:i], line))
        else:
            result.append(Token("symbol", c, line))
            i += 1
    return result


def _project_path(token: Token) -> bool:
    return token.kind == "string" and bool(PROJECT_PATH.fullmatch(token.value))


def includes(text: str) -> list[tuple[str, int]]:
    """Извлекаем только буквальные include верхнего уровня."""
    ts = tokens(text)
    if any(t.kind == "symbol" and t.value == "/" for t in ts):
        return []  # Слэш-строки и другой синтаксис со слэшем неоднозначны.
    depth = 0
    result = []
    for i, tok in enumerate(ts):
        if tok.kind == "symbol" and tok.value == "{":
            depth += 1
        elif tok.kind == "symbol" and tok.value == "}":
            depth = max(0, depth - 1)
        elif depth == 0 and tok.kind == "identifier" and tok.value == "include":
            if i and ts[i-1].value in {".", ":"}:
                continue
            j = i + 1
            paren = j < len(ts) and ts[j].value == "("
            if paren:
                j += 1
            candidates = []
            expecting = True
            while j < len(ts):
                item = ts[j]
                if paren and item.kind == "newline":
                    j += 1
                    continue
                if expecting and _project_path(item):
                    candidates.append((item.value, item.line))
                    expecting = False
                elif not expecting and item.kind == "symbol" and item.value == ",":
                    expecting = True
                else:
                    break
                j += 1
            valid_end = (j < len(ts) and ts[j].kind == "symbol" and ts[j].value == ")") if paren else (j == len(ts) or ts[j].kind == "newline" or ts[j].value == ";")
            if candidates and not expecting and valid_end:
                result.extend(candidates)
    return result


def dependencies(text: str) -> list[tuple[str, str, int]]:
    """Извлекаем прямые вызовы конфигураций внутри блока dependencies верхнего уровня."""
    ts = [t for t in tokens(text) if t.kind != "newline"]
    if any(t.kind == "symbol" and t.value == "/" for t in ts):
        return []
    stack = []
    result = []
    for i, tok in enumerate(ts):
        if tok.kind == "symbol" and tok.value == "{":
            stack.append(i > 0 and ts[i-1].kind == "identifier" and ts[i-1].value == "dependencies")
        elif tok.kind == "symbol" and tok.value == "}":
            if stack:
                stack.pop()
        elif len(stack) == 1 and stack[-1] and tok.kind == "identifier" and CONFIG.fullmatch(tok.value):
            if i and ts[i-1].value in {".", ":"}:
                continue
            j = i + 1
            outer = j < len(ts) and ts[j].value == "("
            j += int(outer)
            if j + 3 >= len(ts) or [t.value for t in ts[j:j+2]] != ["project", "("] or ts[j].kind != "identifier":
                continue
            k = j + 2
            if k + 1 < len(ts) and ts[k].kind == "identifier" and ts[k].value == "path" and ts[k+1].value in {":", "="}:
                k += 2
            if k + 1 >= len(ts) or not _project_path(ts[k]) or ts[k+1].value != ")":
                continue
            end = k + 2
            if outer and (end >= len(ts) or ts[end].value != ")"):
                continue
            result.append((tok.value, ts[k].value, tok.line))
    return result


def gradle_graph(root: Path) -> dict:
    """Дополняем инвентаризацию декларациями и осторожными кандидатами связей."""
    graph = scan(root)
    root = root.resolve(strict=True)
    files = {n["path"] for n in graph["nodes"] if n["kind"] == "file"}
    nodes = {n["id"]: n for n in graph["nodes"]}
    edges = graph["edges"]
    graph["analysis"] = "gradle_literals"
    graph["limitations"].extend([
        "Only a restricted literal Gradle subset is parsed; scripts are never executed",
        "Conditional, dynamic, composite and convention-plugin dependencies are not resolved",
        "Scripts with ambiguous slash syntax may be skipped",
        "Conventional folder mapping is inferred, not the evaluated Gradle model",
        "Custom Java/Kotlin roots cover literal additions and replacements; effective membership remains inferred",
        "Android variants are partial candidates from explicit literal build types and flavors; no evaluated AGP model",
        "Variant dependency links are name-based candidates from same-script requests, not resolved classpaths",
        "External artifacts are literal fixed GAV requests; no resolved versions, classpath or transitives",
        "Default version catalog references are candidates, not evaluated accessors; simple bundles and plugin requests only; no rich versions",
    ])

    def read(rel):
        path = root / rel
        try:
            if path.is_symlink() or not path.resolve().is_relative_to(root) or path.stat().st_size > MAX_SCRIPT:
                raise ValueError("unsafe or oversized script")
            with path.open("rb") as stream:
                data = stream.read(MAX_SCRIPT + 1)
            if len(data) > MAX_SCRIPT:
                raise ValueError("oversized script")
            return data.decode("utf-8")
        except (OSError, UnicodeError, ValueError):
            graph["diagnostics"].append({"kind": "script_skipped", "path": rel})
            return None

    def module(path, evidence):
        key = "gradle:" + path
        if key not in nodes:
            node = {"id": key, "kind": "gradle_project_path", "name": path, "evidence": evidence, "analyzer": "gradle_literals"}
            graph["nodes"].append(node)
            nodes[key] = node
        return key

    def edge(source, target, kind, evidence, path, line, **extra):
        edges.append({"source": source, "target": target, "kind": kind,
                      "evidence": evidence, "analyzer": "gradle_literals", "path": path, "line": line, **extra})

    settings = sorted(files & {"settings.gradle", "settings.gradle.kts"})
    declared = set()
    conventional = False
    catalog_allowed = False
    catalog = {}
    bundles, plugins = {}, {}
    bundle_budget = 100000
    root_declarations = []
    root_replacement_models = []
    variant_models = []
    android_identities = {}
    if len(settings) == 1 and (text := read(settings[0])) is not None:
        settings_tokens = tokens(text)
        conventional = not any(t.kind == "identifier" and t.value in {"projectDir", "includeBuild", "buildFileName"} for t in settings_tokens)
        catalog_allowed = conventional and not any(
            t.kind == "identifier" and t.value in {"versionCatalogs", "defaultLibrariesExtensionName"}
            for t in settings_tokens)
        for name, line in includes(text):
            declared.add(name)
            edge("file:" + settings[0], module(name, "declared"), "declares_project", "declared", settings[0], line)
        if not conventional:
            graph["diagnostics"].append({"kind": "nonstandard_mapping", "path": settings[0]})
    elif len(settings) > 1:
        graph["diagnostics"].append({"kind": "ambiguous_settings"})
    def artifact(coordinate):
        key = "gradle_artifact:" + coordinate
        if key not in nodes:
            group, name, version = coordinate.split(":")
            node = dict(id=key, kind="gradle_artifact", name=coordinate, evidence="declared",
                        analyzer="gradle_literals", artifact_group=group, artifact_name=name,
                        requested_version=version)
            graph["nodes"].append(node)
            nodes[key] = node
        return key

    def plugin(identity):
        plugin_id, version = identity
        key = f'gradle_plugin:{plugin_id}:{version}'
        if key not in nodes:
            node = dict(id=key, kind='gradle_plugin', name=f'{plugin_id}:{version}', plugin_id=plugin_id,
                        requested_version=version, evidence='declared', analyzer='gradle_literals')
            nodes[key] = node
            graph['nodes'].append(node)
        return key

    def catalog_edge(source, target, kind, accessor, alias):
        edges.append(dict(source=source, target=target, kind=kind, evidence='declared',
                          analyzer='gradle_literals', path=CATALOG_PATH, catalog_path=CATALOG_PATH,
                          catalog_alias=accessor, catalog_key=alias))

    if CATALOG_PATH in files:
        if not catalog_allowed:
            graph["diagnostics"].append(dict(kind="catalog_scope_unverified", path=CATALOG_PATH))
        elif (catalog_text := read(CATALOG_PATH)) is not None:
            try:
                catalog, stats = parse_catalog(catalog_text)
            except ValueError:
                graph["diagnostics"].append(dict(kind="catalog_invalid", path=CATALOG_PATH))
            else:
                if any(stats.values()):
                    graph["diagnostics"].append(dict(kind="catalog_partial", path=CATALOG_PATH, **stats))
                for accessor, (alias, coordinate) in catalog.items():
                    # Позиция TOML не известна: сохраняем путь и исходный ключ, без выдуманной строки.
                    edges.append(dict(source="file:" + CATALOG_PATH, target=artifact(coordinate),
                                      kind="catalog_declares_artifact", evidence="declared", analyzer="gradle_literals",
                                      path=CATALOG_PATH, catalog_path=CATALOG_PATH, catalog_alias=accessor, catalog_key=alias))

                try:
                    bundles, plugins, extra_stats = parse_extras(catalog_text, catalog)
                except ValueError:
                    graph['diagnostics'].append(dict(kind='catalog_extras_invalid', path=CATALOG_PATH))
                else:
                    if any(extra_stats.values()):
                        graph['diagnostics'].append(dict(kind='catalog_extras_partial', path=CATALOG_PATH, **extra_stats))
                    for accessor, (alias, members) in bundles.items():
                        key = 'gradle_bundle:' + accessor
                        node = dict(id=key, kind='gradle_bundle', name=accessor, path=CATALOG_PATH,
                                    evidence='declared', analyzer='gradle_literals')
                        nodes[key] = node
                        graph['nodes'].append(node)
                        catalog_edge('file:' + CATALOG_PATH, key, 'catalog_declares_bundle', accessor, alias)
                        for member_alias, member_accessor, coordinate in members:
                            catalog_edge(key, artifact(coordinate), 'bundle_contains_artifact', member_accessor, member_alias)
                    for accessor, (alias, identity) in plugins.items():
                        catalog_edge('file:' + CATALOG_PATH, plugin(identity), 'catalog_declares_plugin', accessor, alias)

    for rel in sorted(files):
        path = Path(rel)
        if path.name not in {"build.gradle", "build.gradle.kts"}:
            continue
        if (text := read(rel)) is None:
            continue
        parent = path.parent.as_posix()
        logical = ":" if parent == "." else ":" + parent.replace("/", ":")
        source = None
        if conventional and not any((p / name).as_posix() in files for p in (path.parent, *path.parent.parents) if p != Path(".") for name in ("settings.gradle", "settings.gradle.kts")) and (logical in declared or logical == ":"):
            source = module(logical, "declared" if logical in declared else "inferred")
            edge(source, "module:" + parent, "maps_to_candidate", "inferred", rel, 1)
        for config, name, line in dependencies(text):
            target = module(name, "declared" if name in declared else "unresolved")
            edge("file:" + rel, target, "declares_dependency", "declared", rel, line, configuration=config)
            if source:
                edge(source, target, "candidate_depends_on", "inferred", rel, line, configuration=config)
        script_tokens = tokens(text)
        if sum((path.parent / name).as_posix() in files for name in ('build.gradle', 'build.gradle.kts')) == 1:
            android_identities[parent] = dict(literal_identity(script_tokens), path=rel)
        if source:
            single_script = sum((path.parent / name).as_posix() in files for name in ('build.gradle', 'build.gradle.kts')) == 1
            operations = []
            if single_script:
                hint = literal_module_name(script_tokens)
                if hint is not None:
                    nodes[source]['kotlin_module_name_hint'] = dict(hint, path=rel)
                variant_model = parse_variants(script_tokens)
                if any(variant_model.values()):
                    variant_models.append(('module:' + parent, rel, variant_model))
                operations, issue = parse_root_replacements(script_tokens)
                if issue:
                    graph['diagnostics'].append(dict(kind='source_root_replacement_partial', path=rel, reason=issue))
            roots = ([(s, k, p, line) for s, k, _, paths, line in operations for p in paths]
                     if operations else custom_roots(script_tokens))
            if len(root_declarations) + len(roots) <= MAX_ROOTS:
                root_declarations.extend(('module:' + parent, rel, *entry) for entry in roots)
                if operations:
                    root_replacement_models.append(('module:' + parent, rel, operations))
            else:
                graph['diagnostics'].append(dict(kind='custom_source_root_budget_exceeded', path=rel))
        for config, coordinate, line in artifact_dependencies(script_tokens, CONFIG):
            key = artifact(coordinate)
            edge("file:" + rel, key, "declares_artifact", "declared", rel, line, configuration=config)
            if source:
                edge(source, key, "candidate_uses_artifact", "inferred", rel, line, configuration=config)
        for config, accessor, line in artifact_dependencies(script_tokens, CONFIG, catalog=True):
            if not source or accessor not in catalog:
                graph["diagnostics"].append(dict(kind="catalog_reference_unresolved", path=rel, line=line,
                                                 catalog_alias=accessor))
                continue
            alias, coordinate = catalog[accessor]
            key = artifact(coordinate)
            extra = dict(configuration=config, catalog_path=CATALOG_PATH, catalog_alias=accessor, catalog_key=alias)
            edge("file:" + rel, key, "candidate_catalog_artifact", "inferred", rel, line, **extra)
            edge(source, key, "candidate_uses_artifact", "inferred", rel, line, **extra)
        for config, accessor, line in artifact_dependencies(script_tokens, CONFIG, catalog=True, namespace='bundles'):
            if not source or accessor not in bundles:
                graph['diagnostics'].append(dict(kind='catalog_bundle_unresolved', path=rel, line=line, catalog_alias=accessor))
                continue
            alias, members = bundles[accessor]
            cost = 2 + 2 * len(members)
            if cost > bundle_budget:
                graph['diagnostics'].append(dict(kind='catalog_bundle_budget_exceeded', path=rel, line=line))
                continue
            bundle_budget -= cost
            key = 'gradle_bundle:' + accessor
            extra = dict(configuration=config, catalog_path=CATALOG_PATH, catalog_alias=accessor, catalog_key=alias)
            edge('file:' + rel, key, 'candidate_catalog_bundle', 'inferred', rel, line, **extra)
            edge(source, key, 'candidate_uses_bundle', 'inferred', rel, line, **extra)
            for member_alias, member_accessor, coordinate in members:
                extra = dict(configuration=config, catalog_path=CATALOG_PATH, catalog_alias=member_accessor,
                             catalog_key=member_alias, catalog_bundle=accessor)
                key = artifact(coordinate)
                edge('file:' + rel, key, 'candidate_catalog_artifact', 'inferred', rel, line, **extra)
                edge(source, key, 'candidate_uses_artifact', 'inferred', rel, line, **extra)
        for apply_mode, accessor, line in plugin_requests(script_tokens):
            if not source or accessor not in plugins:
                graph['diagnostics'].append(dict(kind='catalog_plugin_unresolved', path=rel, line=line, catalog_alias=accessor))
                continue
            alias, identity = plugins[accessor]
            extra = dict(catalog_path=CATALOG_PATH, catalog_alias=accessor, catalog_key=alias, plugin_apply=apply_mode)
            key = plugin(identity)
            edge('file:' + rel, key, 'candidate_catalog_plugin', 'inferred', rel, line, **extra)
            edge(source, key, 'candidate_requests_plugin', 'inferred', rel, line, **extra)
    for parent,info in android_identities.items():
        candidate=nodes.get('module:'+parent)
        if candidate and info.get('namespace'):
            candidate.update(android_namespace=info['namespace'][0],android_namespace_line=info['namespace'][1],
                             android_identity_source=info['path'])
    graph = attach_custom_roots(attach_source_sets(graph), root_declarations)
    graph = attach_root_replacements(graph, root_replacement_models)
    graph = attach_variants(attach_version_groups(graph), variant_models)
    graph = attach_android_screens(attach_android_contracts(graph, root, lambda text: tokens(text, source=True), android_identities), root)
    return attach_navigation(attach_layout_uses(graph, root, lambda text: tokens(text, source=True)), root)
