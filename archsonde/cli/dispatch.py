# SPDX-License-Identifier: GPL-3.0-only
import argparse
import json
from pathlib import Path
import subprocess
import sqlite3
import sys
import zipfile

from .. import __version__
from archsonde.integrations.adapters import clone_repo, devices, doctor, mirror
from archsonde.core.graph import neighbors, scan
from archsonde.gradle import gradle_graph
from archsonde.gradle.classpath import classpath_graph
from archsonde.gradle.resolution import reconcile_classpath
from archsonde.gradle.resolution_links import link_resolution
from archsonde.jvm.attribution import attribute_classpath
from archsonde.gradle.collect_classpath import collect_classpath
from archsonde.bytecode.binary import binary_graph
from archsonde.bytecode.jvm_binary import jvm_binary_graph
from archsonde.bytecode.native import native_graph
from archsonde.bytecode.android_native import android_jni_graph
from archsonde.bytecode.mapping import annotate_mapping
from archsonde.integrations.remote import remote_tree
from archsonde.integrations.git_history import file_history
from archsonde.ui.git_history import render_history
from archsonde.integrations.git_diff import file_diff
from archsonde.ui.git_diff import render_diff
from archsonde.integrations.git_blame import file_blame
from archsonde.ui.git_blame import render_blame
from archsonde.integrations.git_commit import commit_files
from archsonde.integrations.git_revision_delta import revision_diff
from archsonde.ui.revision_delta import render_delta
from archsonde.ui.git_commit import render_commit_files
from archsonde.core.compare import compare, load_graph
from archsonde.core.build_evidence import load_build_evidence
from archsonde.gradle.capture_build_evidence import capture_build_evidence
from archsonde.gradle.build_window import prepare_build_baseline, finish_build_window, load_baseline
from archsonde.gradle.observe_build import observe_build
from archsonde.ui.report import render_html
from archsonde.jvm.java import java_graph
from archsonde.jvm.kotlin import kotlin_graph
from archsonde.core.unified import merge_files
from archsonde.core.callgraph import hierarchy
from archsonde.ui.studio import render_studio
from archsonde.ui.quickstart import demo_graph, explore_graph
from archsonde.core.workspace import read_json, make_session, workspace_graph, save_session, default_sessions_dir
from archsonde.core.workspace_refresh import refresh_file
from archsonde.core import project_catalog
from archsonde.core.toolchains import inventory
from archsonde.core.i18n import Catalog, config_dir, read_preferences, save_preferences
from archsonde.cli.commands import build_parser, parse_args
from archsonde.cli.output import emit_result
from archsonde.runtime.log_batch import inspect_batch, select_report
from archsonde.integrations.mcp_server import SnapshotTools, serve


def main(argv=None) -> int:
    """Обрабатываем локальные команды, сохраняя стабильный машинный JSON."""
    # Сначала определяем языковые настройки, затем строим справку.
    pre = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    pre.add_argument("--lang")
    pre.add_argument("--fallback-lang")
    pre.add_argument("--locale-dir", type=Path)
    preliminary, _ = pre.parse_known_args(argv)
    settings = config_dir() / "locale.json"
    preferences = read_preferences(settings)
    try:
        catalog = Catalog(Path(__file__).parent.parent / "locales", preliminary.locale_dir or config_dir() / "locales")
    except (OSError, ValueError, RecursionError) as exc:
        print(f"archsonde: {exc}", file=sys.stderr)
        return 1
    language = preliminary.lang or preferences.get("language", "en")
    fallback = preliminary.fallback_lang or preferences.get("fallback", "en")
    tr = lambda key: catalog.text(key, language, fallback)
    parser = build_parser(tr, __version__)
    args = parse_args(parser, argv)
    if args.command is None:
        args.active_parser.print_help()
        return 0
    try:
        source_cp = {}
        if args.command in {'build', 'java', 'kotlin'}:
            if args.classpath_manifest is not None or args.classpath_root is not None or args.allow_root:
                if args.command == 'build' and args.analyzer not in {'java', 'kotlin'}:
                    args.active_parser.error(tr('cli_jvm_source_only'))
                if args.classpath_manifest is None or args.class_dir or getattr(args, 'library', None):
                    args.active_parser.error(tr('cli_source_classpath_exclusive'))
                source_cp = dict(manifest=args.classpath_manifest, manifest_root=args.classpath_root, allowed_roots=args.allow_root)
        if args.command in {'build', 'java', 'kotlin'} and (args.source_module is not None or args.source_variant is not None):
            if args.command == 'build' and args.analyzer not in {'java', 'kotlin'}:
                args.active_parser.error(tr('cli_jvm_source_only'))
            if not args.source_module or not args.source_variant:
                args.active_parser.error(tr('cli_source_scope_pair'))
            source_cp.update(source_module=args.source_module, source_variant=args.source_variant)
        if args.command in {'build', 'kotlin'} and args.experimental_fir:
            if args.command == 'build' and args.analyzer != 'kotlin':
                args.active_parser.error(tr('cli_kotlin_only'))
            source_cp['experimental_fir'] = True
        if args.command in {'build', 'kotlin'} and args.k2_preview:
            if args.command == 'build' and args.analyzer != 'kotlin':
                args.active_parser.error(tr('cli_kotlin_only'))
            if args.experimental_fir:
                args.active_parser.error(tr('cli_kotlin_frontend_exclusive'))
            source_cp['k2_preview'] = True
        if args.command == "locales":
            if args.save:
                if language not in catalog.catalogs or fallback not in catalog.catalogs:
                    raise ValueError(tr("cli_invalid_language"))
                save_preferences(settings, language, fallback)
            result = {"language": language, "fallback": fallback,
                      "languages": catalog.languages(), "diagnostics": catalog.diagnostics}
        elif args.command == "doctor":
            result = doctor()
        elif args.command == "build":
            if (args.java_executable is not None or args.class_dir) and args.analyzer not in {"java", "kotlin"}:
                args.active_parser.error(tr("cli_jvm_source_only"))
            if args.library and args.analyzer != "java":
                args.active_parser.error(tr("cli_java_library_only"))
            if args.kotlin_home is not None and args.analyzer != "kotlin":
                args.active_parser.error(tr("cli_kotlin_only"))
            if args.calls and args.analyzer != "binary":
                args.active_parser.error(tr("cli_dex_calls_only"))
            if args.analyzer == "binary":
                result = binary_graph(args.path, args.calls)
            elif args.analyzer == "java":
                result = java_graph(args.path, args.java_executable, args.class_dir, args.library, **source_cp)
            elif args.analyzer == "kotlin":
                result = kotlin_graph(args.path, args.kotlin_home, args.java_executable, args.class_dir, **source_cp)
            else:
                result = {"inventory": scan, "gradle": gradle_graph, "binary": binary_graph, "jvm": jvm_binary_graph}[args.analyzer](args.path)
        elif args.command == "scan":
            result = scan(args.path)
        elif args.command == "gradle":
            result = gradle_graph(args.path)
        elif args.command == "collect-resolution":
            result = collect_classpath(args.path, args.gradle_executable, args.module, args.configuration,
                                       args.output, trust_build=args.trust_build, resolution_only=True)
            emit_result(result)
            return 0
        elif args.command == "collect-classpath":
            result = collect_classpath(args.path, args.gradle_executable, args.module, args.configuration,
                                       args.output, trust_build=args.trust_build)
            emit_result(result)
            return 0
        elif args.command == "classpath":
            result = classpath_graph(args.manifest, args.path, args.allow_root)
            if args.structure is not None:
                result = reconcile_classpath(load_graph(args.structure), result)
            if args.resolution is not None:
                result = link_resolution(result, load_graph(args.resolution))
            if args.source_graph is not None:
                result = attribute_classpath(result, load_graph(args.source_graph), args.manifest, args.path, args.allow_root)
        elif args.command == "merge":
            result = merge_files(args.structure, args.sources)
        elif args.command == "mapping":
            result = annotate_mapping(load_graph(args.graph), args.mapping)
        elif args.command == "android-jni":
            result = android_jni_graph(args.path, args.abi, args.calls)
        elif args.command == "jni":
            result = native_graph(load_graph(args.graph), args.native_library)
        elif args.command == "jvm":
            result = jvm_binary_graph(args.path)
        elif args.command == "binary":
            result = binary_graph(args.path, args.calls)
        elif args.command == "remote-tree":
            result = remote_tree(args.url, args.provider, args.ref, args.token_env)
        elif args.command == "observe-build":
            result = observe_build(args.path, load_graph(args.source), args.metadata, args.gradle_executable,
                                   args.output, trust_build=args.trust_build)
        elif args.command == "prepare-build-evidence":
            result = prepare_build_baseline(args.path, load_graph(args.source), args.metadata)
        elif args.command == "capture-build-evidence":
            source = load_graph(args.source)
            if args.baseline is not None:
                result = finish_build_window(args.path, source, args.metadata, load_baseline(args.baseline))
            else:
                result = capture_build_evidence(args.path, source, args.metadata)
        elif args.command == "compare":
            evidence = load_build_evidence(args.build_evidence) if args.build_evidence else None
            result = compare(load_graph(args.left), load_graph(args.right), build_evidence=evidence)
            if args.html:
                page = render_html(result, catalog, language, fallback)
                if args.output is None:
                    print(page.encode("ascii", "xmlcharrefreplace").decode("ascii"))
                else:
                    emit_result(page, args.output, html=True)
                return 0
        elif args.command == "kotlin":
            result = kotlin_graph(args.path, args.kotlin_home, args.java_executable, args.class_dir, **source_cp)
        elif args.command == "java":
            result = java_graph(args.path, args.java_executable, args.class_dir, args.library, **source_cp)
        elif args.command == "android-provider-requests":
            params = dict(status=args.status, handler_status=args.handler_status, limit=args.limit, offset=args.offset)
            for key in ("authority", "project"):
                if getattr(args,key) is not None:
                    params[key] = getattr(args,key)
            result = SnapshotTools(load_graph(args.graph)).invoke("list_android_provider_requests",params)
        elif args.command == "android-contract-review":
            result = SnapshotTools(load_graph(args.graph)).invoke("review_android_dispatch", dict(dispatch=args.dispatch, limit=args.limit, offset=args.offset))
        elif args.command == "android-dispatches":
            params = dict(status=args.status, operation=args.operation, service_status=args.service_status, binding_status=args.binding_status, connection_status=args.connection_status, field_binding_status=args.field_binding_status, binder_status=args.binder_status, binder_client_status=args.binder_client_status, binder_transaction_status=args.binder_transaction_status, binder_parcel_status=args.binder_parcel_status, binder_reply_status=args.binder_reply_status, limit=args.limit, offset=args.offset)
            for key in ("package", "project"):
                if getattr(args, key) is not None:
                    params[key] = getattr(args, key)
            result = SnapshotTools(load_graph(args.graph)).invoke("list_android_dispatches", params)
        elif args.command == "android-intent-fields":
            params = dict(operation=args.operation, status=args.status, limit=args.limit, offset=args.offset)
            for key in ("key", "project"):
                if getattr(args, key) is not None:
                    params[key] = getattr(args, key)
            result = SnapshotTools(load_graph(args.graph)).invoke("list_android_intent_fields", params)
        elif args.command == "android-requests":
            params = dict(status=args.status, sender_status=args.sender_status, limit=args.limit, offset=args.offset)
            if args.package is not None:
                params["package"] = args.package
            result = SnapshotTools(load_graph(args.graph)).invoke("list_android_requests", params)
        elif args.command == "audit":
            result = SnapshotTools(load_graph(args.graph)).invoke("audit_call_chain", dict(
                node=args.node, direction=args.direction, scope=args.scope, section=args.section,
                limit=args.limit, offset=args.offset))
        elif args.command == "hierarchy":
            result = hierarchy(load_graph(args.graph), args.node, args.direction, args.depth, args.limit)
        elif args.command in {'demo', 'explore'}:
            graph = demo_graph() if args.command == 'demo' else explore_graph(args.path, args.analyzer)
            emit_result(render_studio(graph, tr, language), args.output, html=True)
            return 0
        elif args.command == "source-location":
            from archsonde.core.source_location import source_location, read_source
            graph = load_graph(args.graph)
            result = (read_source(graph, args.node, args.project_root) if args.project_root
                      else source_location(graph, args.node))
        elif args.command == "runtime-images-pack":
            from archsonde.runtime.screen_import import load_observation
            from archsonde.runtime.screen_image_bundle import pack_bundle
            result = pack_bundle(load_observation(args.snapshot), args.attachment, args.output)
            emit_result(result)
            return 0
        elif args.command == "runtime-images-inspect":
            from archsonde.runtime.screen_import import load_observation
            from archsonde.runtime.screen_image_bundle import load_bundle, metadata
            result = metadata(load_bundle(load_observation(args.snapshot), args.bundle), args.instance)
        elif args.command == "runtime-fragment":
            from archsonde.runtime.fragment_transfer import inspect_transfer
            if args.output is not None and args.bundle_output is not None:
                raise ValueError("Select only one output destination per command")
            result = inspect_transfer(args.transfer, args.section, args.bundle_output)
        elif args.command == "runtime-screenshot":
            from archsonde.runtime.screen_import import load_observation
            from archsonde.runtime.screen_image import bind_image
            result = bind_image(load_observation(args.snapshot), args.instance, args.image).metadata()
        elif args.command == "runtime-source":
            from archsonde.runtime.screen_import import load_observation
            from archsonde.runtime.screen_source import query_runtime_source
            result = query_runtime_source(load_graph(args.graph), load_observation(args.snapshot),
                                          args.instance, limit=args.limit, offset=args.offset)
        elif args.command == "runtime-screens":
            from archsonde.runtime.screen_import import inspect_observation
            result = inspect_observation(args.snapshot, root=args.root, limit=args.limit, offset=args.offset)
        elif args.command == "screens":
            from archsonde.core.screen_map import query_screens
            result = query_screens(load_graph(args.graph), root=args.root, section=args.section,
                                   limit=args.limit, offset=args.offset)
        elif args.command == "studio":
            graph = load_graph(args.graph)
            if args.screens or args.screen_root is not None:
                from archsonde.core.screen_map import screen_projection
                graph = screen_projection(graph, args.screen_root)
            page = render_studio(graph, tr, language)
            # Записываем UTF-8 без преобразований: CSP проверяет точные байты JS.
            emit_result(page, args.output, html=True)
            return 0
        elif args.command == "toolchains":
            overrides = dict(item.split("=", 1) for item in args.tool)
            result = inventory(args.probe, overrides, args.kotlin_home)
        elif args.command == "file-commits":
            params = dict(limit=args.limit,offset=args.offset)
            for key in ("author","query"):
                if getattr(args,key) is not None:
                    params[key]=getattr(args,key)
            result=SnapshotTools(load_graph(args.graph)).invoke("list_file_commits",params)
        elif args.command == "revision-diff":
            result = revision_diff(args.path, args.before, args.after, args.left, args.right)
            if args.html:
                emit_result(render_delta(result, tr, language), args.output, html=True)
                return 0
        elif args.command == "revision-changes":
            params = dict(section=args.section, status=args.status, limit=args.limit, offset=args.offset)
            if args.kind is not None:
                params['kind'] = args.kind
            result = SnapshotTools(load_graph(args.graph)).invoke("list_revision_changes", params)
        elif args.command == "commit-file-list":
            params=dict(status=args.status,limit=args.limit,offset=args.offset)
            if args.query is not None:params['query']=args.query
            result=SnapshotTools(load_graph(args.graph)).invoke("list_commit_files",params)
        elif args.command == "commit-files":
            result=commit_files(args.path,args.ref,parent=args.parent,limit=args.limit)
            if args.html:
                emit_result(render_commit_files(result,tr,language),args.output,html=True)
                return 0
        elif args.command == "file-blame-ranges":
            params=dict(limit=args.limit,offset=args.offset)
            for key in ("line","author"):
                if getattr(args,key) is not None:params[key]=getattr(args,key)
            result=SnapshotTools(load_graph(args.graph)).invoke("list_file_blame_ranges",params)
        elif args.command == "file-blame":
            result=file_blame(args.path,args.file,args.ref,include_content=args.include_content or args.html)
            if args.html:
                emit_result(render_blame(result,tr,language),args.output,html=True)
                return 0
        elif args.command == "file-diff-hunks":
            result=SnapshotTools(load_graph(args.graph)).invoke("list_file_diff_hunks",dict(limit=args.limit,offset=args.offset))
        elif args.command == "file-diff":
            result=file_diff(args.path,args.file,args.before,args.after,old_path=args.old_path,context=args.context,include_content=args.include_content or args.html)
            if args.html:
                emit_result(render_diff(result,tr,language),args.output,html=True)
                return 0
        elif args.command == "file-history":
            result = file_history(args.path, args.file, args.ref, args.limit,
                                  all_branches=args.all_branches, follow_renames=args.follow_renames)
            if args.html:
                emit_result(render_history(result,tr,language),args.output,html=True)
                return 0
        elif args.command == "workspace-create":
            session = make_session(read_json(args.manifest), args.manifest.parent)
            destination = args.output or default_sessions_dir() / (session["name"] + ".json")
            result = {"saved": str(save_session(session, destination))}
        elif args.command == "workspace-view":
            result = workspace_graph(read_json(args.session), args.projects, args.link_calls, args.link_android)
        elif args.command == "workspace-update":
            session = read_json(args.session)
            if args.view is not None:
                session["view"] = read_json(args.view)
            if args.projects is not None:
                session["view"]["projects"] = args.projects
            save_session(session, args.session, replace=True)
            result = {"saved": str(args.session)}
        elif args.command == "workspace-refresh":
            result = refresh_file(args.session, args.project_id, args.path, args.output, input_kind=args.input_kind)
        elif args.command == "catalog-save":
            result = project_catalog.store(args.catalog,read_json(args.session))
        elif args.command == "catalog-list":
            result = project_catalog.history(args.catalog,args.name,limit=args.limit,offset=args.offset)
        elif args.command == "catalog-refresh":
            result = project_catalog.refresh(args.catalog,args.name,args.project_id,args.path,input_kind=args.input_kind)
        elif args.command == "catalog-profile":
            options={}
            for field,key in [('java_executable','java_executable'),('kotlin_home','kotlin_home'),
                              ('classpath_manifest','manifest'),('classpath_root','manifest_root')]:
                value=getattr(args,field)
                if value is not None:
                    options[key]=str(value.resolve())
            for field,key in [('class_dir','class_dirs'),('library','libraries'),('allow_root','allowed_roots')]:
                value=getattr(args,field)
                if value:
                    options[key]=[str(v.resolve()) for v in value]
            for key in ('frontend','source_module','source_variant'):
                value=getattr(args,key)
                if value is not None:
                    options[key]=value
            result=project_catalog.save_profile(args.catalog,args.name,args.project_id,args.path,options)
        elif args.command == "catalog-profile-show":
            result=project_catalog.show_profile(args.catalog,args.name,args.project_id,args.snapshot)
        elif args.command == "catalog-run":
            result=project_catalog.run_profile(args.catalog,args.name,args.project_id,trust_profile=args.trust_profile)
        elif args.command == "catalog-open":
            if args.output is not None and (args.output.resolve()==args.catalog.resolve()
                    or (args.output.exists() and args.catalog.exists() and args.output.samefile(args.catalog))):
                raise ValueError('Output cannot overwrite catalog')
            session,_ = project_catalog.load(args.catalog,args.name,args.snapshot)
            initial = workspace_graph(session)
            full = workspace_graph(session,[p['id'] for p in session['projects']],args.link_calls,args.link_android)
            full['view'] = initial['view']
            emit_result(render_studio(full,tr,language),args.output,html=True)
            return 0
        elif args.command == "workspace-studio":
            session = read_json(args.session)
            initial = workspace_graph(session)
            full = workspace_graph(session, [p["id"] for p in session["projects"]], args.link_calls, args.link_android)
            full["view"] = initial["view"]
            emit_result(render_studio(full, tr, language), args.output, html=True)
            return 0
        elif args.command == "logs-studio":
            graph = load_graph(args.graph)
            report = inspect_batch(graph, args.log, args.include_messages)
            emit_result(render_studio(graph, tr, language, log_report=report), args.output, html=True)
            return 0
        elif args.command == "logs-analyze":
            result = inspect_batch(load_graph(args.graph), args.log, args.include_messages)
        elif args.command == "logs-report":
            graph = load_graph(args.graph)
            result = select_report(graph, read_json(args.report), args.error, args.category)
            if args.html:
                emit_result(render_studio(graph, tr, language, log_report=result), args.output, html=True)
                return 0
        elif args.command == "mcp-serve":
            from archsonde.runtime.screen_import import load_observation
            observation = load_observation(args.runtime_snapshot) if args.runtime_snapshot else None
            if args.runtime_images and observation is None:
                raise ValueError('--runtime-images requires --runtime-snapshot')
            from archsonde.runtime.screen_image_bundle import load_bundle
            snapshot = SnapshotTools(load_graph(args.graph), read_json(args.report) if args.report else None,
                                     runtime_observation=observation,
                                     runtime_images=load_bundle(observation, args.runtime_images) if args.runtime_images else None)
            serve(snapshot, sys.stdin.buffer, sys.stdout.buffer, __version__)
            return 0
        elif args.command == "gui-install-shortcut":
            from archsonde.ui.linux_shortcut import install_shortcut
            result = install_shortcut(language, fallback, preliminary.locale_dir, menu_only=args.menu_only)
        elif args.command == "gui-launch":
            if args.legacy_tk:
                from archsonde.ui.desktop import launch
            else:
                from archsonde.ui.qt_studio import launch
            return launch(tr, language, fallback, preliminary.locale_dir, catalog.languages()) or 0
        elif args.command == "neighbors":
            result = neighbors(json.loads(args.graph.read_text(encoding="utf-8")), args.node)
        elif args.command == "clone":
            clone_repo(args.url, args.destination, args.branch)
            result = {"status": "cloned"}
        elif args.command == "devices":
            result = devices()
        elif args.command == "capture-screen":
            from archsonde.runtime.screen_import import load_observation
            from archsonde.integrations.screen_capture import capture_bundle
            result = capture_bundle(load_observation(args.snapshot), args.instance, args.serial, args.output)
            emit_result(result)
            return 0
        elif args.command == "pull-fragment":
            from archsonde.integrations.screen_transfer import export_fragment
            emit_result(export_fragment(args.serial, args.package, args.name, args.output))
            return 0
        elif args.command == "pull-screen":
            from archsonde.integrations.screen_transfer import pull_observation
            result = pull_observation(args.serial, args.package, args.name)
        elif args.command == "mirror":
            mirror(args.serial, args.control)
            result = {"status": "mirror_closed"}
        else:
            raise ValueError("Unknown command handler")
        # ASCII-экранирование сохраняет корректный JSON при разных кодировках консоли.
        emit_result(result, None if args.command in {"workspace-create", "workspace-refresh"} else getattr(args, "output", None))
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError, zipfile.BadZipFile, sqlite3.Error, RuntimeError, NotImplementedError) as exc:
        print(f"archsonde: {exc}", file=sys.stderr)
        return 1
