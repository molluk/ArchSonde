# SPDX-License-Identifier: GPL-3.0-only
"""Инференс Gradle source sets по стандартным путям без исполнения Gradle."""
from pathlib import PurePosixPath

MAX_SOURCE_SETS = 10_000


def infer_source_set(path):
    """Возвращаем (source set, тип корня, корень) для src/<set>/{java,kotlin}."""
    if not isinstance(path, str) or not path or chr(92) in path:
        return None
    parsed = PurePosixPath(path)
    if parsed.is_absolute() or any(part in {"", ".", ".."} for part in parsed.parts):
        return None
    parts = parsed.parts
    for index, part in enumerate(parts[:-3]):
        if part == "src" and parts[index + 2] in {"java", "kotlin"}:
            source_set = parts[index + 1]
            if not source_set or len(source_set) > 128:
                return None
            root = PurePosixPath(*parts[:index + 3]).as_posix()
            return source_set, parts[index + 2], root
    return None


def attach_source_sets(graph):
    """Добавляем inferred-узлы source set и связываем их с исходными файлами."""
    nodes = {node["id"]: node for node in graph.get("nodes", [])}
    edges = graph.setdefault("edges", [])
    if len(nodes) != len(graph.get("nodes", [])):
        raise ValueError("Duplicate graph node IDs")
    if any(edge.get("source") not in nodes or edge.get("target") not in nodes for edge in edges):
        raise ValueError("Dangling graph edge")

    module_owners = {}
    for edge in edges:
        if edge.get("kind") == "contains" and nodes[edge["source"]].get("kind") in {"module_candidate", "module"} and nodes[edge["target"]].get("kind") == "file":
            module_owners.setdefault(edge["target"], set()).add(edge["source"])

    groups = {}
    for file_id, file_node in nodes.items():
        if file_node.get("kind") != "file":
            continue
        inferred = infer_source_set(file_node.get("path"))
        if inferred is None:
            continue
        source_set, root_kind, root_path = inferred
        owners = module_owners.get(file_id, set())
        if len(owners) > 1:
            diagnostic = {"kind": "ambiguous_source_set_owner", "path": file_node.get("path")}
            if diagnostic not in graph.setdefault("diagnostics", []):
                graph["diagnostics"].append(diagnostic)
            continue
        owner = next(iter(owners)) if owners else "project"
        groups.setdefault((owner, source_set, root_kind, root_path), []).append(file_id)

    if len(groups) > MAX_SOURCE_SETS:
        graph.setdefault("diagnostics", []).append({"kind": "source_set_budget_exceeded", "count": len(groups)})
        groups = dict(list(groups.items())[:MAX_SOURCE_SETS])

    existing_edges = {(edge.get("source"), edge.get("target"), edge.get("kind")) for edge in edges}
    for (owner, source_set, root_kind, root_path), file_ids in sorted(groups.items()):
        source_id = f"gradle_source_set:{owner}:{source_set}:{root_kind}:{root_path}"
        if source_id not in nodes:
            node = dict(id=source_id, kind="gradle_source_set", name=f"{source_set} · {root_kind}",
                        source_set=source_set, source_root_kind=root_kind, path=root_path,
                        module_id=owner, evidence="inferred", analyzer="gradle_source_layout")
            graph["nodes"].append(node)
            nodes[source_id] = node
        if (owner, source_id, "contains_source_set") not in existing_edges:
            edges.append(dict(source=owner, target=source_id, kind="contains_source_set",
                              evidence="inferred", analyzer="gradle_source_layout", path=root_path))
            existing_edges.add((owner, source_id, "contains_source_set"))
        for file_id in file_ids:
            if (source_id, file_id, "contains") not in existing_edges:
                edges.append(dict(source=source_id, target=file_id, kind="contains",
                                  evidence="inferred", analyzer="gradle_source_layout",
                                  path=nodes[file_id].get("path")))
                existing_edges.add((source_id, file_id, "contains"))
    graph["source_set_count"] = sum(1 for node in nodes.values() if node.get("kind") == "gradle_source_set")
    return graph
