# SPDX-License-Identifier: GPL-3.0-only
import argparse
import json
from pathlib import Path
import subprocess
import sys
import zipfile

from . import __version__
from .adapters import clone_repo, devices, doctor, mirror
from .graph import neighbors, scan
from .gradle import gradle_graph
from .binary import binary_graph
from .remote import remote_tree
from .compare import compare, load_graph, render_html
from .java import java_graph
from .callgraph import hierarchy
from .studio import render_studio
from .workspace import read_json, make_session, workspace_graph, save_session, default_sessions_dir
from .toolchains import inventory
from .i18n import Catalog, config_dir, read_preferences, save_preferences


def main(argv=None) -> int:
    """Обрабатываем локальные команды, сохраняя стабильный машинный JSON."""
    # Сначала определяем языковые настройки, затем строим справку.
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--lang")
    pre.add_argument("--fallback-lang")
    pre.add_argument("--locale-dir", type=Path)
    preliminary, _ = pre.parse_known_args(argv)
    settings = config_dir() / "locale.json"
    preferences = read_preferences(settings)
    catalog = Catalog(Path(__file__).parent / "locales", preliminary.locale_dir or config_dir() / "locales")
    language = preliminary.lang or preferences.get("language", "en")
    fallback = preliminary.fallback_lang or preferences.get("fallback", "en")
    tr = lambda key: catalog.text(key, language, fallback)
    parser = argparse.ArgumentParser(prog="archsonde")
    parser.add_argument("--lang", help=tr("cli_lang"))
    parser.add_argument("--fallback-lang", help=tr("cli_fallback"))
    parser.add_argument("--locale-dir", type=Path, help=tr("cli_locale_dir"))
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help=tr("cli_doctor"))
    local = commands.add_parser("scan", help=tr("cli_scan"))
    local.add_argument("path", type=Path)
    gradle = commands.add_parser("gradle", help=tr("cli_gradle"))
    gradle.add_argument("path", type=Path)
    binary = commands.add_parser("binary", help=tr("cli_binary"))
    binary.add_argument("path", type=Path)
    tree = commands.add_parser("remote-tree", help=tr("cli_remote_tree"))
    tree.add_argument("url")
    tree.add_argument("--provider", choices=["github", "gitlab"], required=True)
    tree.add_argument("--ref", required=True)
    tree.add_argument("--token-env", help=tr("cli_token"))
    diff = commands.add_parser("compare", help=tr("cli_compare"))
    diff.add_argument("left", type=Path)
    diff.add_argument("right", type=Path)
    diff.add_argument("--html", action="store_true", help=tr("cli_html"))
    jvm = commands.add_parser("java", help=tr("cli_java"))
    jvm.add_argument("path", type=Path)
    jvm.add_argument("--java-executable", type=Path, help=tr("cli_java_executable"))
    chain = commands.add_parser("hierarchy", help=tr("cli_hierarchy"))
    chain.add_argument("graph", type=Path)
    chain.add_argument("node")
    chain.add_argument("--direction", choices=["incoming", "outgoing"], default="outgoing", help=tr("cli_direction"))
    chain.add_argument("--depth", type=int, default=3, help=tr("cli_depth"))
    chain.add_argument("--limit", type=int, default=500, help=tr("cli_limit"))
    studio = commands.add_parser("studio", help=tr("cli_studio"))
    studio.add_argument("graph", type=Path)
    tools = commands.add_parser("toolchains", help=tr("cli_toolchains"))
    tools.add_argument("--probe", action="store_true", help=tr("cli_probe"))
    tools.add_argument("--tool", action="append", default=[], metavar="NAME=PATH", help=tr("cli_tool_override"))
    ws = commands.add_parser("workspace-create", help=tr("cli_workspace_create"))
    ws.add_argument("manifest", type=Path)
    ws.add_argument("--output", type=Path, help=tr("cli_session_output"))
    view = commands.add_parser("workspace-view", help=tr("cli_workspace_view"))
    view.add_argument("session", type=Path)
    view.add_argument("--projects", nargs="*", help=tr("cli_visible_projects"))
    edit = commands.add_parser("workspace-update", help=tr("cli_workspace_update"))
    edit.add_argument("session", type=Path)
    edit.add_argument("--projects", nargs="*", help=tr("cli_visible_projects"))
    edit.add_argument("--view", type=Path, help=tr("cli_view_file"))
    wstudio = commands.add_parser("workspace-studio", help=tr("cli_workspace_studio"))
    wstudio.add_argument("session", type=Path)
    query = commands.add_parser("neighbors", help=tr("cli_neighbors"))
    query.add_argument("graph", type=Path)
    query.add_argument("node")
    remote = commands.add_parser("clone", help=tr("cli_clone"))
    remote.add_argument("url")
    remote.add_argument("destination", type=Path)
    remote.add_argument("--branch")
    commands.add_parser("devices", help=tr("cli_devices"))
    display = commands.add_parser("mirror", help=tr("cli_mirror"))
    display.add_argument("--serial", required=True)
    display.add_argument("--control", action="store_true",
                         help=tr("cli_control"))
    locales = commands.add_parser("locales", help=tr("cli_locales"))
    locales.add_argument("--save", action="store_true", help=tr("cli_save"))
    args = parser.parse_args(argv)
    try:
        if args.command == "locales":
            if args.save:
                if language not in catalog.catalogs or fallback not in catalog.catalogs:
                    raise ValueError(tr("cli_invalid_language"))
                save_preferences(settings, language, fallback)
            result = {"language": language, "fallback": fallback,
                      "languages": catalog.languages(), "diagnostics": catalog.diagnostics}
        elif args.command == "doctor":
            result = doctor()
        elif args.command == "scan":
            result = scan(args.path)
        elif args.command == "gradle":
            result = gradle_graph(args.path)
        elif args.command == "binary":
            result = binary_graph(args.path)
        elif args.command == "remote-tree":
            result = remote_tree(args.url, args.provider, args.ref, args.token_env)
        elif args.command == "compare":
            result = compare(load_graph(args.left), load_graph(args.right))
            if args.html:
                print(render_html(result, catalog, language, fallback).encode("ascii", "xmlcharrefreplace").decode("ascii"))
                return 0
        elif args.command == "java":
            result = java_graph(args.path, args.java_executable)
        elif args.command == "hierarchy":
            result = hierarchy(load_graph(args.graph), args.node, args.direction, args.depth, args.limit)
        elif args.command == "studio":
            page = render_studio(load_graph(args.graph), tr, language)
            # Записываем UTF-8 без преобразований: CSP проверяет точные байты JS.
            sys.stdout.buffer.write(page.encode("utf-8"))
            return 0
        elif args.command == "toolchains":
            overrides = dict(item.split("=", 1) for item in args.tool)
            result = inventory(args.probe, overrides)
        elif args.command == "workspace-create":
            session = make_session(read_json(args.manifest), args.manifest.parent)
            destination = args.output or default_sessions_dir() / (session["name"] + ".json")
            result = {"saved": str(save_session(session, destination))}
        elif args.command == "workspace-view":
            result = workspace_graph(read_json(args.session), args.projects)
        elif args.command == "workspace-update":
            session = read_json(args.session)
            if args.view is not None:
                session["view"] = read_json(args.view)
            if args.projects is not None:
                session["view"]["projects"] = args.projects
            save_session(session, args.session, replace=True)
            result = {"saved": str(args.session)}
        elif args.command == "workspace-studio":
            session = read_json(args.session)
            initial = workspace_graph(session)
            full = workspace_graph(session, [p["id"] for p in session["projects"]])
            full["view"] = initial["view"]
            sys.stdout.buffer.write(render_studio(full, tr, language).encode("utf-8"))
            return 0
        elif args.command == "neighbors":
            result = neighbors(json.loads(args.graph.read_text(encoding="utf-8")), args.node)
        elif args.command == "clone":
            clone_repo(args.url, args.destination, args.branch)
            result = {"status": "cloned"}
        elif args.command == "devices":
            result = devices()
        else:
            mirror(args.serial, args.control)
            result = {"status": "mirror_closed"}
        # ASCII-экранирование сохраняет корректный JSON при разных кодировках консоли.
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        print(f"archsonde: {exc}", file=sys.stderr)
        return 1
