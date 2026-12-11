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


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="archsonde")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="Find optional external tools")
    local = commands.add_parser("scan", help="Read-only project inventory")
    local.add_argument("path", type=Path)
    gradle = commands.add_parser("gradle", help="Read literal Gradle module dependencies without executing scripts")
    gradle.add_argument("path", type=Path)
    binary = commands.add_parser("binary", help="Inspect trusted APK/AAB/DEX declarations without execution")
    binary.add_argument("path", type=Path)
    tree = commands.add_parser("remote-tree", help="Read remote Git tree metadata via HTTPS API without cloning")
    tree.add_argument("url")
    tree.add_argument("--provider", choices=["github", "gitlab"], required=True)
    tree.add_argument("--ref", required=True)
    tree.add_argument("--token-env", help="Name of environment variable containing a read-only API token")
    diff = commands.add_parser("compare", help="Compare two graph JSON files by conservative identity")
    diff.add_argument("left", type=Path)
    diff.add_argument("right", type=Path)
    diff.add_argument("--html", action="store_true", help="Emit a local side-by-side HTML identity report")
    query = commands.add_parser("neighbors", help="Inspect a node in a saved graph")
    query.add_argument("graph", type=Path)
    query.add_argument("node")
    remote = commands.add_parser("clone", help="Explicit checkout of a trusted Git repository")
    remote.add_argument("url")
    remote.add_argument("destination", type=Path)
    remote.add_argument("--branch")
    commands.add_parser("devices", help="List connected ADB devices")
    display = commands.add_parser("mirror", help="Open external scrcpy window")
    display.add_argument("--serial", required=True)
    display.add_argument("--control", action="store_true",
                         help="Explicitly enable device input")
    args = parser.parse_args(argv)
    try:
        if args.command == "doctor":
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
                print(render_html(result).encode("ascii", "xmlcharrefreplace").decode("ascii"))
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
        # ASCII escaping keeps redirected JSON valid across console encodings.
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        print(f"archsonde: {exc}", file=sys.stderr)
        return 1
