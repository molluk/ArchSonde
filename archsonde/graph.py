# SPDX-License-Identifier: GPL-3.0-only
"""Независимая от языка инвентаризация файлов с доказательствами; не граф вызовов."""
from pathlib import Path
import os

IGNORED = {".git", ".hg", ".svn", ".gradle", ".idea", ".archsonde",
           "archsonde-out", ".venv", "venv", "node_modules", "build",
           "dist", "target", "__pycache__", ".tox"}
LANGUAGES = {".java": "java", ".kt": "kotlin", ".kts": "kotlin",
             ".py": "python", ".js": "javascript", ".ts": "typescript",
             ".tsx": "typescript", ".jsx": "javascript", ".c": "c",
             ".h": "c/c++", ".cpp": "cpp", ".hpp": "cpp", ".cs": "csharp",
             ".dart": "dart", ".go": "go", ".rs": "rust", ".swift": "swift",
             ".php": "php", ".xml": "xml", ".gradle": "gradle",
             ".groovy": "groovy"}
BUILD_NAMES = {"build.gradle", "build.gradle.kts"}
DESCRIPTORS = BUILD_NAMES | {"settings.gradle", "settings.gradle.kts",
                             "pyproject.toml", "package.json", "Cargo.toml", "libs.versions.toml",
                             "go.mod", "pubspec.yaml", "pom.xml", "CMakeLists.txt"}


def _link(path: Path) -> bool:
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def scan(root: Path) -> dict:
    """Перечисляем известные файлы без чтения исходников и исполнения кода."""
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Project path must be a directory")
    paths = []
    issues = []
    def onerror(exc):
        # Не переносим абсолютный путь рабочей области в диагностику.
        issues.append({"kind": "walk_error", "message": type(exc).__name__})
    for folder, dirs, names in os.walk(root, followlinks=False, onerror=onerror):
        here = Path(folder)
        dirs[:] = sorted(d for d in dirs if d not in IGNORED
                         and not d.startswith(".")
                         and not _link(here / d)
                         and (here / d).resolve().is_relative_to(root))
        for name in sorted(names):
            path = here / name
            if name.startswith(".") or _link(path) or not path.is_file():
                continue
            if not path.resolve().is_relative_to(root):
                continue
            if name in DESCRIPTORS or path.suffix.lower() in LANGUAGES:
                paths.append(path.relative_to(root))
    paths.sort(key=lambda p: p.as_posix())
    modules = {p.parent for p in paths if p.name in BUILD_NAMES}
    nodes = [{"id": "project", "kind": "project", "name": root.name,
              "path": ".", "evidence": "declared"}]
    edges = []
    def connect(source, target, path):
        edges.append({"source": source, "target": target, "kind": "contains",
                      "evidence": "declared", "analyzer": "inventory",
                      "path": path})
    for module in sorted(modules, key=lambda p: p.as_posix()):
        rel = module.as_posix()
        mid = "module:" + rel
        nodes.append({"id": mid, "kind": "module_candidate", "name": rel,
                      "path": rel, "evidence": "inferred",
                      "analyzer": "gradle_descriptor"})
        # Наличие build-файла не доказывает включение в сборку Gradle.
        connect("project", mid, rel)
        edges[-1]["evidence"] = "inferred"
    for path in paths:
        rel = path.as_posix()
        fid = "file:" + rel
        nodes.append({"id": fid, "kind": "file", "name": path.name,
                      "path": rel, "language": LANGUAGES.get(path.suffix.lower()),
                      "evidence": "declared", "analyzer": "inventory"})
        owner = next((p for p in path.parents if p in modules), None)
        connect("module:" + owner.as_posix() if owner is not None else "project",
                fid, rel)
        if owner is not None:
            edges[-1]["evidence"] = "inferred"
    return {"schema_version": 1, "analysis": "inventory",
            "nodes": nodes, "edges": edges, "diagnostics": issues,
            "limitations": ["Gradle modules are candidates based on build files",
                            "No semantic dependencies or method calls resolved"]}


def neighbors(graph: dict, node_id: str) -> dict:
    """Возвращаем непосредственно входящие и исходящие связи выбранного узла."""
    if graph.get("schema_version") != 1:
        raise ValueError("Unsupported graph schema version")
    nodes = {node["id"]: node for node in graph["nodes"]}
    if node_id not in nodes:
        raise ValueError("Unknown node id")
    return {"node": nodes[node_id],
            "incoming": [edge for edge in graph["edges"] if edge["target"] == node_id],
            "outgoing": [edge for edge in graph["edges"] if edge["source"] == node_id]}
