# SPDX-License-Identifier: GPL-3.0-only
"""Локальное представление графа: один HTML, без сервера и внешних ресурсов."""
import base64
import hashlib
from html import escape
import json
from pathlib import Path

WEB = Path(__file__).parent / 'web'
MAX_NODES = 50000
MAX_EDGES = 100000
MAX_DATA = 32 * 1024 * 1024
LABELS = ('layout_budget', 'layout_frame_cpu', 'layout_motion_fps', 'layout_gpu', 'layout_gpu_active', 'layout_gpu_fallback', 'layout_gpu_svg', 'layout_state_title', 'layout_state_save', 'layout_state_restore', 'layout_state_forget', 'layout_state_export', 'layout_state_import', 'layout_state_json', 'layout_state_help', 'layout_state_saved', 'layout_state_restored', 'layout_state_forgotten', 'layout_state_exported', 'layout_state_missing', 'layout_state_invalid', 'layout_state_unavailable', 'layout_overview_inline', 'layout_overview_collapse', 'layout_overview_budget', 'layout_overview_inline_help', 'layout_overview', 'layout_group', 'layout_overview_up', 'layout_overview_home', 'layout_overview_members', 'layout_overview_cross', 'layout_overview_internal', 'layout_mode', 'layout_tree', 'layout_network', 'layout_space_tree', 'layout_space', 'layout_isolate', 'layout_contents', 'layout_related', 'layout_neighbors', 'layout_depth', 'layout_relation', 'layout_contains', 'layout_calls', 'layout_fit', 'layout_zoom_in', 'layout_zoom_out', 'layout_help', 'layout_shown', 'layout_no_children', 'layout_project', 'layout_module', 'layout_file', 'layout_class', 'layout_method', 'layout_artifact', 'layout_other', 'title', 'search', 'nodes', 'incoming', 'outgoing', 'details', 'empty', 'partial',
          'relations', 'limit', 'kind', 'path', 'evidence', 'line', 'home', 'back', 'forward', 'projects', 'all', 'none', 'export_view', 'view_json', 'project_id', 'errors', 'logs', 'error_match', 'error_candidate', 'error_ancestor', 'error_unmatched', 'error_warning', 'error_truncated', 'error_system', 'error_player', 'error_network', 'error_other', 'error_messages', 'error_search', 'error_source', 'error_nodes', 'source_line', 'original_name', 'original_signature', 'original_descriptor', 'mapping_evidence', 'source_analysis', 'source_node_id', 'semantic_analysis', 'semantic_node_id', 'semantic_sha256', 'file_match', 'source_edge_index', 'jvm_descriptor', 'jvm_name', 'jvm_identity_evidence', 'external_identity', 'analyzer', 'external_reference', 'original_resolution', 'cross_language_links', 'cross_language_matched', 'cross_language_ambiguous', 'source_set', 'source_root_kind', 'source_root_status', 'module_id', 'source_sets', 'artifact_group', 'artifact_name', 'requested_version', 'requested_version_count', 'request_count', 'artifact_version_groups', 'plugin_id', 'plugin_apply', 'catalog_bundle', 'build_type', 'flavor_dimension', 'android_variant_candidates', 'variant_scope', 'dependency_bucket', 'android_variant_dependencies', 'source_root_replacements', 'configuration', 'classpath_entry_kind', 'classpath_index', 'classpath_entries', 'resolved_group', 'resolved_name', 'resolved_version', 'classpath_matches', 'classpath_unmatched_requests', 'classpath_unmatched_entries', 'requested_group', 'requested_name', 'dependency_origin', 'resolved_components', 'direct_dependencies', 'transitive_dependencies', 'dependency_constraints', 'unresolved_dependencies', 'resolution_artifact_matches', 'resolution_artifact_ambiguous', 'resolution_artifact_unmatched', 'symbol_artifact_matches', 'symbol_artifact_ambiguous', 'symbol_artifact_unmatched', 'symbol_archive_scan_partial', 'compiler_frontend', 'elf_machine', 'elf_bits', 'native_methods', 'native_libraries', 'native_exports', 'jni_candidates', 'jni_ambiguous', 'jni_unmatched', 'native_abi', 'access')


def render_studio(graph, text, language='en', *, log_report=None):
    """Проверяем целостность ссылок и экранируем данные отдельно от исполняемого JS."""
    if graph.get('schema_version') != 1:
        raise ValueError('Unsupported graph schema')
    nodes, edges = graph['nodes'], graph['edges']
    if len(nodes) > MAX_NODES or len(edges) > MAX_EDGES:
        raise ValueError('Studio graph budget exceeded')
    ids = {n['id'] for n in nodes}
    if len(ids) != len(nodes) or any(e['source'] not in ids or e['target'] not in ids for e in edges):
        raise ValueError('Duplicate node or dangling edge')
    labels = {k: text('studio_' + k) for k in LABELS}
    # Не включаем произвольные поля узлов и диагностические сообщения в экспорт.
    data = dict(nodes=[{k: n[k] for k in ('id', 'name', 'kind', 'path', 'line', 'evidence', 'source_set', 'source_root_kind', 'source_root_status', 'module_id', 'artifact_group', 'artifact_name', 'requested_version', 'requested_version_count', 'plugin_id', 'build_type', 'flavor_dimension', 'configuration', 'classpath_entry_kind', 'classpath_index', 'resolved_group', 'resolved_name', 'resolved_version', 'compiler_frontend', 'elf_machine', 'elf_bits', 'native_abi', 'access', 'language', 'jvm_descriptor', 'jvm_name', 'jvm_signature', 'signature', 'jvm_identity_evidence', 'external_identity', 'project_id', 'sha256', 'class_major', 'class_minor', 'original_name', 'original_signature', 'original_descriptor', 'mapping_evidence', 'source_analysis', 'source_node_id', 'semantic_analysis', 'semantic_node_id', 'semantic_sha256', 'file_match') if k in n} for n in nodes],
                edges=[{k: e[k] for k in ('source', 'target', 'kind', 'evidence', 'path', 'line', 'configuration', 'classpath_index', 'variant_scope', 'dependency_bucket', 'catalog_path', 'catalog_alias', 'catalog_key', 'catalog_bundle', 'plugin_apply', 'request_count', 'requested_group', 'requested_name', 'requested_version', 'dependency_origin', 'resolution', 'link_status', 'offset', 'offset_unit', 'dex_offset', 'opcode', 'reference_index', 'source_line', 'source_file', 'line_evidence', 'source_analysis', 'source_edge_index', 'analyzer', 'external_reference', 'original_resolution') if k in e} for e in edges],
                complete=graph.get('complete'), labels=labels, cross_language_links=graph.get('cross_language_links'), source_set_count=graph.get('source_set_count'), artifact_version_group_count=graph.get('artifact_version_group_count'), android_variant_candidate_count=graph.get('android_variant_candidate_count'), android_variant_dependency_count=graph.get('android_variant_dependency_count'), source_root_replacement_count=graph.get('source_root_replacement_count'), classpath_entry_count=graph.get('classpath_entry_count'), classpath_match_count=graph.get('classpath_match_count'), classpath_unmatched_request_count=graph.get('classpath_unmatched_request_count'), classpath_unmatched_entry_count=graph.get('classpath_unmatched_entry_count'), native_method_count=graph.get('native_method_count'), native_library_count=graph.get('native_library_count'), native_export_count=graph.get('native_export_count'), jni_candidate_count=graph.get('jni_candidate_count'), jni_ambiguous_count=graph.get('jni_ambiguous_count'), jni_unmatched_count=graph.get('jni_unmatched_count'), symbol_artifact_matches=graph.get('symbol_artifact_matches'), symbol_artifact_ambiguous=graph.get('symbol_artifact_ambiguous'), symbol_artifact_unmatched=graph.get('symbol_artifact_unmatched'), symbol_archive_scan_partial=graph.get('symbol_archive_scan_partial'), resolution_artifact_matches=graph.get('resolution_artifact_matches'), resolution_artifact_ambiguous=graph.get('resolution_artifact_ambiguous'), resolution_artifact_unmatched=graph.get('resolution_artifact_unmatched'), resolved_component_count=graph.get('resolved_component_count'), direct_dependency_count=graph.get('direct_dependency_count'), transitive_dependency_count=graph.get('transitive_dependency_count'), dependency_constraint_count=graph.get('dependency_constraint_count'), unresolved_dependency_count=graph.get('unresolved_dependency_count'), source_scope={k: v for k, v in (graph.get('source_scope') or {}).items() if k in {'module', 'variant', 'source_root_count', 'selected_file_count', 'source_scope_verified'} and type(v) in (str, int, bool)},
                projects=[{k:p[k] for k in ('id','name') } for p in graph.get('projects',[])],
                view={k:graph.get('view',{}).get(k) for k in ('projects','focus','search')})
    # Отчёт создаётся по тому же графу в одной CLI-операции; индексы рёбер не переносим между снимками.
    if log_report is not None:
        if log_report.get('analysis') != 'log_inspection' or len(log_report['errors']) > 500:
            raise ValueError('Invalid log report')
        for error in log_report['errors']:
            if any(n not in ids for key in ('node_ids', 'candidate_ids', 'ancestor_ids') for n in error[key]):
                raise ValueError('Log report references absent nodes')
            if any(not isinstance(i, int) or not 0 <= i < len(edges) for i in error['edge_indices']):
                raise ValueError('Log report references absent edges')
        data['logReport'] = log_report
    # IDs of synthetic clusters are valid only for this exact exported graph and language.
    identity = {k: data[k] for k in ('nodes', 'edges', 'projects')}
    identity['language'] = language
    data['layout_fingerprint'] = hashlib.sha256(json.dumps(identity, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
    encoded = json.dumps(data, ensure_ascii=True, separators=(',', ':')).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    if len(encoded) > MAX_DATA:
        raise ValueError('Studio data budget exceeded')
    script = (WEB / 'studio-pointer.js').read_text(encoding='utf-8') + '\n' + (WEB / 'studio-spatial.js').read_text(encoding='utf-8') + '\n' + (WEB / 'studio-overview.js').read_text(encoding='utf-8') + '\n' + (WEB / 'studio-webgl.js').read_text(encoding='utf-8') + '\n' + (WEB / 'studio-layout.js').read_text(encoding='utf-8') + '\n' + (WEB / 'studio-state.js').read_text(encoding='utf-8') + '\n' + (WEB / 'studio.js').read_text(encoding='utf-8')
    css = (WEB / 'studio.css').read_text(encoding='utf-8')
    digest = base64.b64encode(hashlib.sha256(script.encode('utf-8')).digest()).decode('ascii')
    label = lambda k: escape(labels[k])
    toolbar = ('<div class="layout-toolbar"><label for="layout-mode">' + label('layout_mode') + '</label>'
               '<select id="layout-mode"><option value="tree">' + label('layout_tree') + '</option><option value="network">' + label('layout_network') + '</option><option value="space-tree">' + label('layout_space_tree') + '</option><option value="space">' + label('layout_space') + '</option><option value="overview">' + label('layout_overview') + '</option><option value="neighbors">' + label('layout_neighbors') + '</option></select>'
               '<label for="layout-relation">' + label('layout_relation') + '</label><select id="layout-relation"><option value="contains">' + label('layout_contains') + '</option><option value="calls">' + label('layout_calls') + '</option></select>'
               '<label for="layout-depth">' + label('layout_depth') + '</label><select id="layout-depth"><option>1</option><option selected>2</option><option>3</option><option>4</option></select>'
               '<button id="layout-zoom-in" aria-label="' + label('layout_zoom_in') + '">+</button><button id="layout-zoom-out" aria-label="' + label('layout_zoom_out') + '">−</button><button id="layout-fit">' + label('layout_fit') + '</button><button id="layout-isolate">' + label('layout_isolate') + '</button><label class="overview-inline"><input type="checkbox" id="layout-gpu">' + label('layout_gpu') + '</label><span id="layout-gpu-status" role="status"></span><label for="layout-budget">' + label('layout_budget') + '</label><select id="layout-budget"><option value="80">80</option><option value="320">320</option></select><span id="layout-metrics"></span></div>'
               '<details id="layout-state-details"><summary>' + label('layout_state_title') + '</summary><div class="layout-toolbar"><button id="layout-state-save">' + label('layout_state_save') + '</button><button id="layout-state-restore">' + label('layout_state_restore') + '</button><button id="layout-state-forget">' + label('layout_state_forget') + '</button><button id="layout-state-export">' + label('layout_state_export') + '</button><button id="layout-state-import">' + label('layout_state_import') + '</button></div><label for="layout-state-json">' + label('layout_state_json') + '</label><textarea id="layout-state-json" rows="3" spellcheck="false"></textarea><small>' + label('layout_state_help') + '</small><p id="layout-state-status" role="status"></p></details>'
               '<div id="layout-overview-controls" class="layout-toolbar" hidden><button id="layout-overview-home">' + label('layout_overview_home') + '</button><button id="layout-overview-up">' + label('layout_overview_up') + '</button><label class="overview-inline"><input type="checkbox" id="layout-overview-inline">' + label('layout_overview_inline') + '</label><button id="layout-overview-collapse">' + label('layout_overview_collapse') + '</button><span id="layout-overview-scope" aria-live="polite"></span><small class="overview-inline-help">' + label('layout_overview_inline_help') + '</small><span id="layout-overview-notice" role="status"></span></div>'
               '<div id="layout-legend" class="layout-legend">' + ''.join('<span class="kind-' + kind + '"><i></i>' + label('layout_' + kind) + '</span>' for kind in ('project', 'module', 'file', 'class', 'method', 'artifact', 'other')) + '<span id="layout-cluster-legend" class="kind-cluster" hidden><i></i>' + label('layout_group') + '</span></div><p class="layout-help">' + label('layout_help') + '</p><div id="layout-preview" role="tooltip" hidden></div>')
    workspace = ('<fieldset id="workspace"><legend>' + label('projects') + '</legend>'
                 '<div class="workspace-actions"><button id="select-all">' + label('all') + '</button>'
                 '<button id="select-none">' + label('none') + '</button></div>'
                 '<div id="project-list"></div><button id="export-view">' + label('export_view') + '</button>'
                 '<label for="view-json" id="view-label" hidden>' + label('view_json') + '</label>'
                 '<textarea id="view-json" readonly hidden></textarea></fieldset>') if data['projects'] else ''
    inspector = ('<section id="log-inspector"><h2>' + label('errors') + '</h2><p>' + label('error_warning') + '</p>'
                 '<label for="error-search">' + label('error_search') + '</label><input id="error-search" type="search">'
                 '<div class="workspace-actions"><button id="errors-all">' + label('all') + '</button>'
                 '<button id="errors-none">' + label('none') + '</button></div><div id="error-list"></div>'
                 '<p id="error-summary" aria-live="polite"></p><h3>' + label('error_nodes') + '</h3><ul id="affected-nodes"></ul><h2>' + label('logs') + '</h2><pre id="log-excerpts"></pre></section>') if log_report is not None else ''
    return ('<!doctype html><html lang="' + escape(language) + '"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; script-src \'sha256-' + digest + '\'">'
            '<title>' + label('title') + '</title><style>' + css + '</style></head><body>'
            '<header><strong>ArchSonde <span>Studio</span></strong><nav aria-label="' + label('relations') + '">'
            '<button id="home">' + label('home') + '</button><button id="back">' + label('back') + '</button><button id="forward">' + label('forward') + '</button></nav><small id="coverage"></small></header>'
            '<main' + (' class="with-logs"' if log_report is not None else '') + '><aside>' + workspace + '<h2>' + label('nodes') + '</h2><label for="search">' + label('search') + '</label><input id="search" type="search" autocomplete="off"><p id="count" aria-live="polite"></p><ul id="nodes"></ul></aside>'
            '<section><h2 id="focus-name">' + label('empty') + '</h2><p id="focus-meta"></p>' + toolbar + '<div class="canvas"><canvas id="graph-gpu" aria-hidden="true" hidden></canvas><svg id="graph" viewBox="0 0 780 480" role="img" aria-label="' + label('relations') + '"></svg></div><p id="limit"></p>'
            '<div class="relations"><div><h3>' + label('incoming') + '</h3><ul id="incoming"></ul></div><div><h3>' + label('outgoing') + '</h3><ul id="outgoing"></ul></div></div></section>'
            '<aside><h2>' + label('details') + '</h2><dl id="details"></dl></aside>' + inspector + '</main>'
            '<script type="application/json" id="data">' + encoded + '</script><script>' + script + '</script></body></html>')
