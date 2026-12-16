# SPDX-License-Identifier: GPL-3.0-only
"""Локальный MCP-сервер: только явно выбранные снимки, без доступа к путям от агента."""
import hashlib
import json
from copy import deepcopy
from collections import Counter, defaultdict, deque
from archsonde.core.callgraph import audit_chain, INTERACTIONS, cyclic_membership
from archsonde.core.android_contract_review import review_dispatch

PROTOCOL = '2025-06-18'
MAX_MESSAGE = 256 * 1024
MAX_RESULT = 256 * 1024
NODE_FIELDS = ('id', 'kind', 'name', 'path', 'line', 'evidence', 'project_id', 'jvm_descriptor', 'jvm_name', 'jvm_signature', 'descriptor', 'signature', 'sha256', 'class_major', 'class_minor', 'original_name', 'original_signature', 'original_descriptor', 'mapping_evidence', 'jvm_identity_evidence', 'external_identity', 'source_set', 'source_root_kind', 'source_root_status', 'module_id', 'artifact_group', 'artifact_name', 'requested_version', 'requested_version_count', 'plugin_id', 'build_type', 'flavor_dimension', 'configuration', 'classpath_entry_kind', 'classpath_index', 'resolved_group', 'resolved_name', 'resolved_version', 'compiler_frontend', 'elf_machine', 'elf_bits', 'native_abi', 'access', 'language', 'source_analysis', 'source_node_id', 'semantic_analysis', 'semantic_node_id', 'semantic_sha256', 'file_match', 'android_manifest_package', 'android_identity_source', 'android_application_id_line', 'android_namespace_line', 'android_namespace', 'android_application_id', 'android_component_type', 'android_component_name', 'android_component_class', 'android_exported', 'android_enabled', 'android_permission', 'android_read_permission', 'android_write_permission', 'android_authorities', 'android_alias_target', 'android_auto_verify', 'android_name', 'android_scheme', 'android_host', 'android_port', 'android_path', 'android_pathPrefix', 'android_pathPattern', 'android_pathAdvancedPattern', 'android_pathSuffix', 'android_mimeType', 'android_schemeSpecificPart', 'android_target_package', 'android_target_component', 'android_api', 'android_link_status', 'android_package_match_count', 'android_sender_status', 'android_class_status', 'android_lifecycle_status', 'android_lifecycle_count', 'android_lifecycle_ambiguous_count', 'android_intent_operation', 'android_intent_key', 'android_intent_type', 'android_intent_status', 'android_constant_reference', 'android_constant_path', 'android_constant_line', 'android_component_constant_reference', 'android_component_constant_path', 'android_component_constant_line', 'android_flow_origin', 'android_flow_origin_line', 'android_flow_action', 'android_flow_flags', 'android_flow_flag_mode', 'android_flow_step_count', 'android_flow_status', 'android_flow_step_status', 'android_dispatch_api_evidence', 'android_provider_authority', 'android_provider_parse_line', 'android_provider_api_status', 'android_provider_link_status', 'android_provider_match_count', 'android_provider_handler_status', 'android_provider_handler_count', 'android_binder_reply_status', 'android_binder_reply_match_count', 'android_binder_reply_mismatch_count', 'android_binder_reply_sequence', 'android_binder_parcel_status', 'android_binder_parcel_match_count', 'android_binder_parcel_mismatch_count', 'android_binder_parcel_sequence', 'android_binder_parcel_token', 'android_binder_transaction_handler_evidence', 'android_binder_transaction_status', 'android_binder_transaction_count', 'android_binder_transaction_code', 'android_binder_client_status', 'android_binder_client_call_count', 'android_binder_client_cast_count', 'android_binder_status', 'android_binder_descriptor', 'android_binder_type_evidence', 'android_binder_handler_evidence', 'android_binder_return_evidence', 'android_binder_return_line', 'android_binding_field_status', 'android_connection_receiver_scope', 'android_connection_anonymous', 'android_connection_type_evidence', 'android_connection_descriptor', 'android_connection_slot', 'android_connection_slot_kind', 'android_connection_status', 'android_connection_callback_count', 'android_binding_connection', 'android_binding_flags', 'android_binding_receiver', 'android_binding_previous_line', 'android_binding_status', 'android_dispatch_operation', 'android_service_status', 'android_service_handler_count', 'git_commit', 'git_author', 'git_author_date', 'git_commit_date', 'git_subject', 'git_body', 'git_refs', 'git_text_truncated', 'git_order', 'git_parent_count', 'git_omitted_parents', 'git_change_status', 'git_previous_path', 'git_diff_order', 'git_diff_old_start', 'git_diff_old_count', 'git_diff_new_start', 'git_diff_new_count', 'git_diff_added', 'git_diff_deleted', 'git_blame_start', 'git_blame_end', 'git_blame_count', 'git_blame_origin_line', 'git_blame_origin_path', 'git_blame_boundary', 'git_file_old_path', 'git_file_new_path', 'git_file_old_mode', 'git_file_new_mode', 'git_file_old_oid', 'git_file_new_oid', 'git_file_diff_candidate')
EDGE_FIELDS = ('source', 'target', 'kind', 'evidence', 'path', 'line', 'configuration', 'classpath_index', 'variant_scope', 'dependency_bucket', 'catalog_path', 'catalog_alias', 'catalog_key', 'catalog_bundle', 'plugin_apply', 'request_count', 'requested_group', 'requested_name', 'requested_version', 'dependency_origin', 'resolution', 'link_status', 'offset', 'offset_unit', 'dex_offset', 'opcode', 'reference_index', 'source_line', 'source_file', 'line_evidence', 'source_analysis', 'source_edge_index', 'analyzer', 'external_reference', 'original_resolution', 'contract', 'android_flow_order', 'android_flow_role', 'android_connection_operation', 'android_connection_callback_name', 'android_connection_slot', 'android_connection_slot_kind', 'android_binder_return_evidence', 'android_binder_client_mode', 'android_binder_cast_descriptor', 'android_binder_cast_class_id', 'android_binder_transaction_code', 'android_binder_parcel_status', 'android_binder_parcel_sequence', 'android_binder_parcel_token', 'android_binder_parcel_client_sequence', 'android_binder_parcel_client_token', 'android_binder_parcel_server_sequence', 'android_binder_parcel_server_token', 'android_binder_reply_status', 'android_binder_reply_sequence', 'android_binder_reply_client_sequence', 'android_binder_reply_server_sequence')
DELTA_NODE_FIELDS = ('delta_identity', 'delta_status', 'delta_before_id', 'delta_after_id',
                     'delta_before_path', 'delta_after_path', 'delta_before_line', 'delta_after_line')
DELTA_EDGE_FIELDS = ('delta_status', 'delta_before_count', 'delta_after_count')
DELTA_META_FIELDS = ('delta_before', 'delta_after', 'delta_analysis', 'delta_before_sha256',
                     'delta_after_sha256', 'delta_revision_verified', 'delta_before_complete',
                     'delta_after_complete', 'delta_before_clean', 'delta_after_clean',
                     'delta_before_unknown', 'delta_after_unknown', 'delta_ambiguous_identities',
                     'delta_before_skipped_edges', 'delta_after_skipped_edges')
DELTA_STATUSES = ('before_only', 'after_only', 'changed', 'context')
NODE_FIELDS += DELTA_NODE_FIELDS + (
    'android_layout_resource', 'android_layout_qualifier', 'android_xml_tag', 'android_xml_depth',
    'android_xml_order', 'android_view_id', 'android_fragment_class', 'android_include_resource',
    'android_nav_resource', 'android_nav_qualifier', 'android_nav_tag', 'android_nav_id',
    'android_nav_class', 'android_nav_target', 'android_nav_status', 'android_nav_graph_resource',
    'android_screen_api', 'android_screen_api_owner', 'android_screen_api_signature',
    'android_screen_symbol_evidence', 'android_screen_resource_kind', 'android_screen_resource_owner',
    'android_screen_resource_name', 'android_screen_resource_status', 'android_screen_class_status',
    'android_screen_owner_status', 'android_screen_fragment_descriptor', 'android_screen_fragment_evidence',
    'android_tx_begin_end', 'android_tx_commit', 'android_tx_back_stack', 'android_tx_receiver',
    'android_tx_step_count', 'android_tx_manager_owner', 'android_tx_manager_getter',
    'end_offset', 'kotlin_class_id', 'kotlin_symbol_evidence', 'kotlin_class_shape')
EDGE_FIELDS += DELTA_EDGE_FIELDS + ('android_tx_order',)
CALLS = {'calls', 'candidate_call', 'unresolved_call', 'observed_call'}
STR = {'type': 'string', 'minLength': 1, 'maxLength': 4096}
LIMIT = {'type': 'integer', 'minimum': 1, 'maximum': 100, 'default': 30}
OFFSET = {'type': 'integer', 'minimum': 0, 'maximum': 200000, 'default': 0}


def tool(name, description, properties, required=()):
    """Схемы одновременно описывают инструменты и ограничивают аргументы."""
    return dict(name=name, description=description, inputSchema=dict(type='object', properties=properties, required=list(required), additionalProperties=False), annotations=dict(readOnlyHint=True, destructiveHint=False, openWorldHint=False))


TOOLS = [
    tool('graph_summary', 'Summarize the selected graph and its analysis coverage.', {}),
    tool('find_nodes', 'Search graph identifiers, names, kinds and source locations.', {'query': STR, 'limit': LIMIT, 'offset': OFFSET}, ('query',)),
    tool('get_neighbors', 'Read direct incoming and outgoing graph edges.', {'node': STR, 'limit': LIMIT, 'offset': OFFSET}, ('node',)),
    tool('call_hierarchy', 'Traverse call edges, preserving static/candidate/observed evidence.', {'node': STR, 'direction': {'type': 'string', 'enum': ['incoming', 'outgoing'], 'default': 'outgoing'}, 'depth': {'type': 'integer', 'minimum': 0, 'maximum': 10, 'default': 3}, 'limit': LIMIT}, ('node',)),
    tool('audit_call_chain', 'Traverse every reachable edge in the selected snapshot, including optional cross-app interaction contracts. Paginate nodes, edges or potential evidence issues; not a runtime trace.', {'node': STR, 'direction': {'type': 'string', 'enum': ['incoming', 'outgoing'], 'default': 'outgoing'}, 'scope': {'type': 'string', 'enum': ['calls', 'calls_and_interactions', 'all'], 'default': 'calls_and_interactions'}, 'section': {'type': 'string', 'enum': ['nodes', 'edges', 'issues'], 'default': 'issues'}, 'limit': LIMIT, 'offset': OFFSET}, ('node',)),
    tool('list_android_requests', 'List lexical Android package requests with link status, sender attribution and exact target package filter. Candidates are not verified dispatch.', {'package': STR, 'sender_status': {'type': 'string', 'enum': ['all', 'not_linked', 'sender_candidate', 'ambiguous_sender', 'unmatched_sender', 'budget_exceeded'], 'default': 'all'}, 'status': {'type': 'string', 'enum': ['all', 'not_linked', 'package_candidate', 'component_candidate', 'unsupported', 'unmatched_package', 'ambiguous_package', 'same_project', 'unmatched_component', 'ambiguous_component', 'blocked_declaration', 'access_unverified', 'budget_exceeded'], 'default': 'all'}, 'limit': LIMIT, 'offset': OFFSET}),
    tool('list_android_intent_fields', 'List literal Intent action, category, extra key and URI scheme candidates without payload values.', {'operation': {'type': 'string', 'enum': ['all', 'read', 'write', 'remove', 'action', 'category', 'uri'], 'default': 'all'}, 'key': STR, 'project': STR, 'status': {'type': 'string', 'enum': ['all', 'not_linked', 'api_candidate', 'ambiguous_api', 'unmatched_api', 'budget_exceeded'], 'default': 'all'}, 'limit': LIMIT, 'offset': OFFSET}),
    tool('list_android_dispatches', 'List Activity/Service dispatch and unbind candidates, service handler, binding release, cross-method field pairing, server Binder return, client call, transaction code and Parcel request/reply shape candidates and typed connection/callback status. Follow edges via get_neighbors. Not runtime delivery.', {'package': STR, 'project': STR, 'operation': {'type':'string','enum':['all','startActivity','startService','startForegroundService','stopService','bindService','unbindService'],'default':'all'}, 'binder_reply_status': {'type':'string','enum':['all','not_linked','no_transaction_candidates','no_reply_evidence','partial_evidence','not_requested','match_candidates','mismatch_candidates'],'default':'all'}, 'binder_parcel_status': {'type':'string','enum':['all','not_linked','no_transaction_candidates','no_parcel_evidence','partial_evidence','match_candidates','mismatch_candidates'],'default':'all'}, 'binder_transaction_status': {'type':'string','enum':['all','not_linked','unverified_client','no_transaction_calls','no_constant_code','unverified_server','no_case_evidence','unverified_case','ambiguous_case','unmatched_code','budget_exceeded','partial_candidates','transaction_candidates'],'default':'all'}, 'binder_client_status': {'type':'string','enum':['all','not_linked','unverified_callback','ambiguous_callback','no_client_evidence','unverified_call','ambiguous_call','budget_exceeded','client_call_candidates'],'default':'all'}, 'binder_status': {'type':'string','enum':['all','not_linked','unverified_service','no_return_evidence','ambiguous_return','unverified_return','null_return','budget_exceeded','binder_class_candidate'],'default':'all'}, 'field_binding_status': {'type':'string','enum':['all','not_linked','no_scope','unverified_scope','unmatched_field','ambiguous_field','unverified_pair','same_method','type_mismatch','budget_exceeded','field_release_candidate'],'default':'all'}, 'connection_status': {'type':'string','enum':['all','not_linked','unverified_dispatch','no_typed_connection','ambiguous_connection','unverified_type','no_direct_callback','ambiguous_callback','budget_exceeded','callback_candidates','type_candidate'],'default':'all'}, 'binding_status': {'type':'string','enum':['all','not_linked','unverified_dispatch','no_adjacent_bind','ambiguous_bind','unverified_bind','budget_exceeded','release_candidate'],'default':'all'}, 'service_status': {'type':'string','enum':['all','not_linked','unverified_dispatch','unsupported_route','unresolved_service','wrong_component_type','unmatched_class','ambiguous_class','no_direct_handler','ambiguous_handler','budget_exceeded','handler_candidates'],'default':'all'}, 'status': {'type': 'string', 'enum': ['all','lexical_candidate','dispatch_candidate','ambiguous_dispatch','unmatched_dispatch','unverified_steps','budget_exceeded'], 'default': 'all'}, 'limit': LIMIT, 'offset': OFFSET}),
    tool('review_android_dispatch', 'Compare final recorded extras against reachable receiver getter candidates for one dispatch. Missing observations are not defects. Paginate by offset.', {'dispatch': STR, 'limit': LIMIT, 'offset': OFFSET}, ('dispatch',)),
    tool('list_android_provider_requests', 'List candidate ContentResolver requests and manifest authority matches; no URI paths or payloads, access unverified.', {'authority': STR, 'project': STR, 'handler_status': {'type': 'string', 'enum': ['all','not_linked','unverified_provider','unsupported_operation','unmatched_class','ambiguous_class','no_direct_handler','ambiguous_handler','budget_exceeded','handler_candidates'], 'default': 'all'}, 'status': {'type': 'string', 'enum': ['all','not_linked','provider_candidate','unverified_api','unmatched_authority','ambiguous_authority','same_project','budget_exceeded'], 'default': 'all'}, 'limit': LIMIT, 'offset': OFFSET}),
    tool('get_source_location', 'Read relative source coordinates and file hash from the selected snapshot. No filesystem access or source text.', {'node': STR}, ('node',)),
    tool('list_screen_nodes', 'List selectable screen roots or nodes/edges of a directed static screen branch. Original evidence only; no runtime or source access.', {'root': STR, 'section': {'type':'string','enum':['roots','nodes','edges'],'default':'roots'}, 'limit': LIMIT, 'offset': OFFSET}),
    tool('get_runtime_source_candidates', 'Find source class candidates for one imported instance by exact JVM name. No build identity or source text; page using next_offset.', {'instance': {'type':'string','minLength':1,'maxLength':128}, 'limit': {'type':'integer','minimum':1,'maximum':10,'default':10}, 'offset': {'type':'integer','minimum':0,'maximum':100000,'default':0}}, ('instance',)),
    tool('list_runtime_screenshots', 'Read metadata only of the explicitly selected validated screenshot set. Optional exact instance ID; at most 64 attachments. No pixels, file paths, capture or device access. Operator attachment, not proof of visibility.', {'instance': {'type':'string','minLength':1,'maxLength':128}}),
    tool('list_runtime_screens', 'Read instances of the explicitly selected imported runtime observation or one exact instance subtree; never a live trace. No paths, device or source access. Page using next_offset; roots are activity rows.', {'root': {'type':'string','minLength':1,'maxLength':128}, 'limit': {'type':'integer','minimum':1,'maximum':100,'default':100}, 'offset': {'type':'integer','minimum':0,'maximum':4096,'default':0}}),
    tool('list_revision_changes', 'Read changes in an explicitly selected revision delta snapshot. Only snapshot evidence; before/after-only does not prove deletion/addition. Follow next_offset. No Git or source access.', {'section': {'type':'string','enum':['nodes','edges'],'default':'nodes'}, 'status': {'type':'string','enum':['all','before_only','after_only','changed','context'],'default':'all'}, 'kind': STR, 'limit': LIMIT, 'offset': OFFSET}),
    tool('list_commit_files', 'List changed file metadata from a selected commit snapshot relative to a real parent. Filter by status or path; at most 10 per page. No source or live Git access.', {'status': {'type':'string','enum':['all','A','M','D','R','T'],'default':'all'}, 'query': STR, 'limit': LIMIT, 'offset': OFFSET}),
    tool('list_file_blame_ranges', 'List line attribution ranges from an explicitly selected Git blame snapshot. Optional exact author and line filter; at most 10 ranges per page, source text never exposed.', {'line': {'type':'integer','minimum':1,'maximum':20000}, 'author': STR, 'limit': LIMIT, 'offset': OFFSET}),
    tool('list_file_diff_hunks', 'List changed line ranges and added/deleted counts from an explicitly selected file diff snapshot. Source line text is never returned. No live Git access.', {'limit': LIMIT, 'offset': OFFSET}),
    tool('list_file_commits', 'List commit metadata from an explicitly selected Git file history snapshot, in topological order. Body omitted; inspect exact SHA with get_neighbors. At most 10 commits per page; follow next_offset. No live Git access.', {'author': STR, 'query': STR, 'limit': LIMIT, 'offset': OFFSET}),
    tool('list_errors', 'List saved error summaries without raw messages. Matches are not causal proof.', {'category': {'type': 'string', 'enum': ['system', 'player', 'network', 'other']}, 'limit': LIMIT, 'offset': OFFSET}),
    tool('get_error', 'Read matched symbols and existing edges for one error; no raw log messages.', {'error': STR}, ('error',)),
]


def fields(value, keys):
    return {k: value[k] for k in keys if k in value and (value[k] is None or type(value[k]) in (str, int, bool))}


def page(items, offset=0, limit=30):
    return dict(items=items[offset:offset+limit], total=len(items), next_offset=offset+limit if offset+limit < len(items) else None)


class SnapshotTools:
    """Индекс одного снимка. Ни один инструмент не принимает файловый путь для чтения."""
    def __init__(self, graph, report=None, *, runtime_observation=None, runtime_images=None):
        if graph.get('schema_version') != 1 or len(graph['nodes']) > 100000 or len(graph['edges']) > 200000:
            raise ValueError('Invalid graph')
        self.nodes = {n['id']: fields(n, NODE_FIELDS) for n in graph['nodes']}
        if len(self.nodes) != len(graph['nodes']) or any(not isinstance(k, str) or not k for k in self.nodes):
            raise ValueError('Invalid node IDs')
        self.edges = [fields(e, EDGE_FIELDS) for e in graph['edges']]
        self.inc, self.out = defaultdict(list), defaultdict(list)
        for e in self.edges:
            if e['source'] not in self.nodes or e['target'] not in self.nodes:
                raise ValueError('Dangling edge')
            self.inc[e['target']].append(e)
            self.out[e['source']].append(e)
        # Only the allowlisted snapshot metadata is exposed by screen queries.
        self.screen_graph = dict(schema_version=1, analysis=graph.get('analysis'), revision=graph.get('revision'),
                                 nodes=list(self.nodes.values()), edges=self.edges)
        projects = graph.get('projects') or []
        if projects:
            ids = [p['id'] for p in projects]
            visible = graph.get('view', {}).get('projects')
            self.screen_graph['projects'] = [{'id': p} for p in ids]
            self.screen_graph['view'] = {'projects': ids if visible is None else [p for p in visible if p in ids]}
        self.hash = hashlib.sha256(json.dumps(graph, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode('ascii')).hexdigest()
        self.meta = dict(analysis=graph.get('analysis'), complete=graph.get('complete'), graph_sha256=self.hash, nodes=len(self.nodes), edges=len(self.edges), kinds=dict(Counter(n.get('kind', 'unknown') for n in self.nodes.values())), diagnostics_count=len(graph.get('diagnostics', [])), cross_language_links=graph.get('cross_language_links'), cross_project_links=graph.get('cross_project_links'), source_set_count=graph.get('source_set_count'), artifact_version_group_count=graph.get('artifact_version_group_count'), android_variant_candidate_count=graph.get('android_variant_candidate_count'), android_variant_dependency_count=graph.get('android_variant_dependency_count'), source_root_replacement_count=graph.get('source_root_replacement_count'), classpath_entry_count=graph.get('classpath_entry_count'), classpath_match_count=graph.get('classpath_match_count'), classpath_unmatched_request_count=graph.get('classpath_unmatched_request_count'), classpath_unmatched_entry_count=graph.get('classpath_unmatched_entry_count'), native_method_count=graph.get('native_method_count'), native_library_count=graph.get('native_library_count'), native_export_count=graph.get('native_export_count'), jni_candidate_count=graph.get('jni_candidate_count'), jni_ambiguous_count=graph.get('jni_ambiguous_count'), jni_unmatched_count=graph.get('jni_unmatched_count'), symbol_artifact_matches=graph.get('symbol_artifact_matches'), symbol_artifact_ambiguous=graph.get('symbol_artifact_ambiguous'), symbol_artifact_unmatched=graph.get('symbol_artifact_unmatched'), symbol_archive_scan_partial=graph.get('symbol_archive_scan_partial'), resolution_artifact_matches=graph.get('resolution_artifact_matches'), resolution_artifact_ambiguous=graph.get('resolution_artifact_ambiguous'), resolution_artifact_unmatched=graph.get('resolution_artifact_unmatched'), resolved_component_count=graph.get('resolved_component_count'), direct_dependency_count=graph.get('direct_dependency_count'), transitive_dependency_count=graph.get('transitive_dependency_count'), dependency_constraint_count=graph.get('dependency_constraint_count'), unresolved_dependency_count=graph.get('unresolved_dependency_count'), source_scope={k: v for k, v in (graph.get('source_scope') or {}).items() if k in {'module', 'variant', 'source_root_count', 'selected_file_count', 'source_scope_verified'} and type(v) in (str, int, bool)})
        self.meta['android_provider_handlers'] = dict(Counter(n.get('android_provider_handler_status','not_linked') for n in self.nodes.values() if n.get('kind') == 'android_provider_request'))
        self.meta['android_provider_requests'] = dict(Counter(n.get('android_provider_link_status','not_linked') for n in self.nodes.values() if n.get('kind') == 'android_provider_request'))
        self.meta['android_service_handlers'] = dict(Counter(n.get('android_service_status','not_linked') for n in self.nodes.values() if n.get('kind')=='android_intent_dispatch' and n.get('android_dispatch_operation') in {'startService','startForegroundService','stopService','bindService'}))
        self.meta['android_binding_releases'] = dict(Counter(n.get('android_binding_status','not_linked') for n in self.nodes.values() if n.get('kind')=='android_intent_dispatch' and n.get('android_dispatch_operation')=='unbindService'))
        self.meta['android_binder_reply_links'] = dict(Counter(n.get('android_binder_reply_status','not_linked') for n in self.nodes.values() if n.get('kind')=='android_intent_dispatch' and n.get('android_dispatch_operation')=='bindService'))
        self.meta['android_binder_parcel_links'] = dict(Counter(n.get('android_binder_parcel_status','not_linked') for n in self.nodes.values() if n.get('kind')=='android_intent_dispatch' and n.get('android_dispatch_operation')=='bindService'))
        self.meta['android_binder_transaction_links'] = dict(Counter(n.get('android_binder_transaction_status','not_linked') for n in self.nodes.values() if n.get('kind')=='android_intent_dispatch' and n.get('android_dispatch_operation')=='bindService'))
        self.meta['android_binder_client_links'] = dict(Counter(n.get('android_binder_client_status','not_linked') for n in self.nodes.values() if n.get('kind')=='android_intent_dispatch' and n.get('android_dispatch_operation')=='bindService'))
        self.meta['android_binder_returns'] = dict(Counter(n.get('android_binder_status','not_linked') for n in self.nodes.values() if n.get('kind')=='android_intent_dispatch' and n.get('android_dispatch_operation')=='bindService'))
        self.meta['android_binding_field_links'] = dict(Counter(n.get('android_binding_field_status','not_linked') for n in self.nodes.values() if n.get('kind')=='android_intent_dispatch' and n.get('android_dispatch_operation') in {'bindService','unbindService'}))
        self.meta['android_connection_links'] = dict(Counter(n.get('android_connection_status','not_linked') for n in self.nodes.values() if n.get('kind')=='android_intent_dispatch' and n.get('android_dispatch_operation') in {'bindService','unbindService'}))
        if graph.get('analysis') == 'revision_delta':
            self.meta.update(fields(graph, DELTA_META_FIELDS))
            for key in ('delta_node_counts', 'delta_edge_counts'):
                counts = graph.get(key, {})
                if not isinstance(counts, dict):
                    raise ValueError('Invalid revision delta counts')
                self.meta[key] = {s: counts[s] for s in DELTA_STATUSES if s in counts
                                  and type(counts[s]) is int and counts[s] >= 0}
            self.meta['delta_revision_verified'] = False
            self.meta['delta_scope'] = fields(graph.get('delta_scope') or {}, ('module', 'variant'))
        if graph.get('analysis')=='git_commit_files':
            self.meta.update(fields(graph,('revision','git_commit_parent','git_commit_parent_index','git_author','git_author_date','git_commit_date','git_subject','git_text_truncated','git_commit_file_count','git_commit_files_truncated')))
            parents=graph.get('git_commit_parents',[])
            if not isinstance(parents,list) or len(parents)>128 or any(not isinstance(p,str) or len(p) not in (40,64) or any(c not in '0123456789abcdef' for c in p) for p in parents):
                raise ValueError('Invalid commit parents')
            self.meta['git_commit_parents']=parents
        if graph.get('analysis')=='git_file_blame':
            self.meta.update(fields(graph,('revision','git_blame_path','git_blame_ref','git_blame_total_lines','git_blame_shallow','git_blame_content')))
            self.meta['git_blame_lines_exposed']=False
        if graph.get('analysis')=='git_file_diff':
            self.meta.update(fields(graph,('revision','git_diff_before','git_diff_after','git_diff_old_path','git_diff_path','git_diff_status','git_diff_text','git_diff_content','git_diff_added','git_diff_deleted')))
            self.meta['git_diff_rows_exposed']=False
        if graph.get('analysis')=='git_file_history':
            self.meta.update(revision=graph.get('revision'),history_ref=graph.get('history_ref'),history_path=graph.get('history_path'),history_truncated=graph.get('history_truncated'),history_shallow=graph.get('history_shallow'),history_scope=graph.get('history_scope','revision'),history_root_count=len(graph.get('history_roots',[])))
        self.meta['android_dispatches'] = dict(Counter(n.get('android_flow_status','lexical_candidate') for n in self.nodes.values() if n.get('kind') == 'android_intent_dispatch'))
        self.meta['android_constant_candidates'] = sum('android_constant_reference' in n or 'android_component_constant_reference' in n for n in self.nodes.values())
        self.meta['android_intent_fields'] = dict(Counter(n.get('android_intent_operation','unknown') for n in self.nodes.values() if n.get('kind') == 'android_intent_field'))
        self.meta['android_sender_links'] = dict(Counter(n.get('android_sender_status', 'not_linked') for n in self.nodes.values() if n.get('kind') == 'android_package_request'))
        self.meta['android_component_links'] = dict(Counter(n['android_class_status'] for n in self.nodes.values() if 'android_class_status' in n))
        self.meta['android_package_links'] = dict(Counter(n.get('android_link_status', 'not_linked') for n in self.nodes.values() if n.get('kind') == 'android_package_request'))
        # Независимое наблюдение выбирается оператором только при запуске.
        self._runtime_observation = None
        if runtime_observation is not None:
            from archsonde.runtime.screen_snapshot import normalize_snapshot
            selected = deepcopy(runtime_observation)
            normalize_snapshot(selected)
            self._runtime_observation = selected
        self._runtime_images = None
        if runtime_images is not None:
            if self._runtime_observation is None:
                raise ValueError('Runtime images require a selected observation')
            from archsonde.runtime.screen_image_bundle import ScreenImageMetadata
            # Храним только метаданные; PNG и исходный путь не остаются в MCP-индексе.
            self._runtime_images = ScreenImageMetadata(self._runtime_observation, runtime_images)
        self.errors = None
        if report is not None:
            if report.get('schema_version') != 1 or report.get('analysis') != 'log_inspection' or report.get('graph_sha256') != self.hash or len(report['errors']) > 500:
                raise ValueError('Report does not match graph')
            self.errors = {}
            for e in report['errors']:
                item = fields(e, ('id', 'source_id', 'line', 'category', 'exception', 'evidence'))
                if not isinstance(item.get('id'), str) or item['id'] in self.errors:
                    raise ValueError('Invalid error ID')
                for key in ('node_ids', 'candidate_ids', 'ancestor_ids'):
                    values = e[key]
                    if not isinstance(values, list) or any(n not in self.nodes for n in values):
                        raise ValueError('Unknown report node')
                    item[key] = values[:2000]
                indices = e['edge_indices']
                if not isinstance(indices, list) or any(type(i) is not int or not 0 <= i < len(self.edges) for i in indices):
                    raise ValueError('Unknown report edge')
                item['edge_indices'] = indices[:2000]
                item['truncated'] = bool(report.get('truncated')) or any(len(e[k]) > 2000 for k in ('node_ids', 'candidate_ids', 'ancestor_ids', 'edge_indices'))
                self.errors[item['id']] = item

    def invoke(self, name, args):
        """Проверяем схему до обращения к индексу; неизвестные поля запрещены."""
        spec = next((t for t in TOOLS if t['name'] == name), None)
        if spec is None or not isinstance(args, dict):
            raise ValueError('Unknown tool or invalid arguments')
        schema = spec['inputSchema']
        props = schema['properties']
        if not set(args) <= props.keys() or not set(schema['required']) <= args.keys():
            raise ValueError('Invalid argument names')
        for key, v in args.items():
            p = props[key]
            if p['type'] == 'integer' and (type(v) is not int or not p['minimum'] <= v <= p['maximum']):
                raise ValueError('Invalid integer argument')
            if p['type'] == 'string' and (not isinstance(v, str) or not 1 <= len(v) <= p.get('maxLength', 4096) or ('enum' in p and v not in p['enum'])):
                raise ValueError('Invalid string argument')
        limit, offset = args.get('limit', 30), args.get('offset', 0)
        if name == 'graph_summary':
            return dict(self.meta, report_loaded=self.errors is not None,
                        runtime_observation_loaded=self._runtime_observation is not None,
                        runtime_images_loaded=self._runtime_images is not None)
        if name == 'list_runtime_screenshots':
            if self._runtime_images is None:
                raise ValueError('No screenshot set selected at startup')
            return self._runtime_images.query(args.get('instance'))
        if name == 'get_runtime_source_candidates':
            if self._runtime_observation is None:
                raise ValueError('No runtime observation selected at startup')
            from archsonde.runtime.screen_source import query_runtime_source
            return query_runtime_source(self.screen_graph, self._runtime_observation, args['instance'],
                                        limit=args.get('limit', 10), offset=offset, graph_sha256=self.hash)
        if name == 'list_runtime_screens':
            if self._runtime_observation is None:
                raise ValueError('No runtime observation selected at startup')
            from archsonde.runtime.screen_snapshot import query_snapshot
            result = query_snapshot(self._runtime_observation, root=args.get('root'),
                                    limit=args.get('limit', 100), offset=offset)
            # Корни могут занимать сотни КиБ; доступны постранично как Activity.
            result['root_count'] = len(result.pop('roots'))
            return result
        if name == 'get_source_location':
            from archsonde.core.source_location import source_location
            return dict(source_location(self.screen_graph, args['node']), graph_sha256=self.hash)
        if name == 'list_screen_nodes':
            from archsonde.core.screen_map import query_screens
            result = query_screens(self.screen_graph, root=args.get('root'),
                                   section=args.get('section','roots'), limit=min(limit, 30), offset=offset)
            # Reduce a page rather than returning a partially truncated row.
            while len(result['items']) > 1 and len(json.dumps(result, ensure_ascii=True)) > 100000:
                result['items'].pop()
                result['next_offset'] = offset + len(result['items'])
            if len(json.dumps(result, ensure_ascii=True)) > 100000:
                raise ValueError('Screen row exceeds result budget')
            return dict(result, graph_sha256=self.hash)
        if name == 'review_android_dispatch':
            result = review_dispatch(self.nodes, self.out, self.inc, args['dispatch'])
            items = result.pop('items')
            return dict(result, graph_sha256=self.hash, **page(items, offset, limit))
        if name == 'list_android_provider_requests':
            rows = [dict(n,android_provider_link_status=n.get('android_provider_link_status','not_linked'))
                    for n in self.nodes.values() if n.get('kind') == 'android_provider_request'
                    and (args.get('authority') is None or n.get('android_provider_authority') == args['authority'])
                    and (args.get('project') is None or n.get('project_id') == args['project'])]
            counts = dict(Counter(n['android_provider_link_status'] for n in rows))
            status = args.get('status','all')
            handler = args.get('handler_status','all')
            items = [n for n in rows if (status == 'all' or n['android_provider_link_status'] == status)
                     and (handler == 'all' or n.get('android_provider_handler_status','not_linked') == handler)]
            return dict(graph_sha256=self.hash,status_counts=counts,handler_counts=dict(Counter(n.get('android_provider_handler_status','not_linked') for n in rows)),**page(items,offset,limit))
        if name == 'list_revision_changes':
            if self.meta['analysis'] != 'revision_delta':
                raise ValueError('Select a revision delta snapshot')
            section, status, kind = args.get('section','nodes'), args.get('status','all'), args.get('kind')
            source = self.nodes.values() if section == 'nodes' else self.edges
            rows = [dict(n) for n in source if n.get('delta_status') in DELTA_STATUSES
                    and (status == 'all' or status == n.get('delta_status'))
                    and (kind is None or kind == n.get('kind'))]
            if section == 'edges':
                for row in rows:
                    row['source_identity'] = self.nodes[row['source']].get('delta_identity')
                    row['target_identity'] = self.nodes[row['target']].get('delta_identity')
            size = min(limit, 30)
            while size > 1 and len(json.dumps(rows[offset:offset+size],ensure_ascii=True)) > 100000:
                size -= 1
            if len(json.dumps(rows[offset:offset+size],ensure_ascii=True)) > 100000:
                raise ValueError('Revision delta row exceeds result budget')
            meta = {k: v for k,v in self.meta.items() if k.startswith('delta_')}
            return dict(graph_sha256=self.hash, section=section, **meta, **page(rows,offset,size))
        if name == 'list_commit_files':
            if self.meta['analysis']!='git_commit_files':
                raise ValueError('Select a Git commit files snapshot')
            status=args.get('status','all');q=args.get('query','').casefold()
            rows=[fields(n,('id','kind','git_order','git_change_status','git_file_old_path', 'git_file_new_path', 'git_file_old_mode', 'git_file_new_mode', 'git_file_old_oid', 'git_file_new_oid', 'git_file_diff_candidate')) for n in self.nodes.values() if n.get('kind')=='git_commit_file'
                  and (status=='all' or n.get('git_change_status','').startswith(status))
                  and q in ' '.join(str(n.get(k) or '') for k in ('git_file_old_path','git_file_new_path')).casefold()]
            rows.sort(key=lambda n:n.get('git_order',0))
            size=min(limit,10)
            while size>1 and len(json.dumps(rows[offset:offset+size],ensure_ascii=True))>100000:
                size-=1
            return dict(graph_sha256=self.hash,**fields(self.meta,('revision','git_commit_parent','git_commit_parent_index','git_commit_file_count','git_commit_files_truncated','complete')),**page(rows,offset,size))
        if name == 'list_file_blame_ranges':
            if self.meta['analysis']!='git_file_blame':
                raise ValueError('Select a Git file blame snapshot')
            line,author=args.get('line'),args.get('author')
            rows=[fields(n,('id','kind','git_commit','git_author','git_author_date','git_subject','git_text_truncated','git_blame_start', 'git_blame_end', 'git_blame_count', 'git_blame_origin_line', 'git_blame_origin_path', 'git_blame_boundary')) for n in self.nodes.values() if n.get('kind')=='git_blame_range'
                  and (line is None or n['git_blame_start']<=line<=n['git_blame_end'])
                  and (author is None or n.get('git_author')==author)]
            rows.sort(key=lambda n:n['git_blame_start'])
            size=min(limit,10)
            while size>1 and len(json.dumps(rows[offset:offset+size],ensure_ascii=True))>100000:
                size-=1
            return dict(graph_sha256=self.hash,**fields(self.meta,('revision','git_blame_path','git_blame_total_lines','git_blame_shallow','git_blame_lines_exposed','complete')),**page(rows,offset,size))
        if name == 'list_file_diff_hunks':
            if self.meta['analysis']!='git_file_diff':
                raise ValueError('Select a Git file diff snapshot')
            rows=[fields(n,('id','kind','git_diff_order', 'git_diff_old_start', 'git_diff_old_count', 'git_diff_new_start', 'git_diff_new_count', 'git_diff_added', 'git_diff_deleted')) for n in self.nodes.values() if n.get('kind')=='git_diff_hunk']
            rows.sort(key=lambda n:n.get('git_diff_order',0))
            return dict(graph_sha256=self.hash,**fields(self.meta,('git_diff_before','git_diff_after','git_diff_status','git_diff_text','git_diff_added','git_diff_deleted','git_diff_rows_exposed','complete')),**page(rows,offset,limit))
        if name == 'list_file_commits':
            if self.meta['analysis']!='git_file_history':
                raise ValueError('Select a Git file history snapshot')
            author=args.get('author')
            q=args.get('query','').casefold()
            rows=[fields(n,('id','kind','git_commit','git_author','git_author_date','git_commit_date','git_subject','git_refs','git_order','git_parent_count','git_omitted_parents','git_text_truncated','path','git_previous_path','git_change_status')) for n in self.nodes.values() if n.get('kind')=='git_commit'
                  and (author is None or n.get('git_author')==author)
                  and q in ' '.join(str(n.get(k,'')) for k in ('git_subject','git_commit','git_refs','path','git_previous_path')).casefold()]
            rows.sort(key=lambda n:n.get('git_order',0))
            size=min(limit,10)
            while size>1 and len(json.dumps(rows[offset:offset+size],ensure_ascii=True))>100000:
                size-=1
            return dict(graph_sha256=self.hash,revision=self.meta.get('revision'),history_scope=self.meta.get('history_scope'),history_root_count=self.meta.get('history_root_count'),complete=self.meta.get('complete'),**page(rows,offset,size))
        if name == 'list_android_dispatches':
            status, operation, service_status = args.get('status','all'), args.get('operation','all'), args.get('service_status','all')
            binding_status = args.get('binding_status','all')
            connection_status = args.get('connection_status','all')
            field_binding_status = args.get('field_binding_status','all')
            binder_status = args.get('binder_status','all')
            binder_client_status = args.get('binder_client_status','all')
            binder_transaction_status = args.get('binder_transaction_status','all')
            binder_parcel_status = args.get('binder_parcel_status','all')
            binder_reply_status = args.get('binder_reply_status','all')
            rows = [dict(n,android_dispatch_operation=n.get('android_dispatch_operation','startActivity'))
                    for n in self.nodes.values() if n.get('kind') == 'android_intent_dispatch'
                    and (args.get('package') is None or n.get('android_target_package') == args['package'])
                    and (args.get('project') is None or n.get('project_id') == args['project'])
                    and (operation == 'all' or n.get('android_dispatch_operation','startActivity') == operation)]
            counts = dict(Counter(n.get('android_flow_status','lexical_candidate') for n in rows))
            service_counts = dict(Counter(n.get('android_service_status','not_linked') for n in rows if n['android_dispatch_operation'] not in {'startActivity','unbindService'}))
            binding_counts = dict(Counter(n.get('android_binding_status','not_linked') for n in rows if n['android_dispatch_operation']=='unbindService'))
            binder_reply_counts = dict(Counter(n.get('android_binder_reply_status','not_linked') for n in rows if n['android_dispatch_operation']=='bindService'))
            binder_parcel_counts = dict(Counter(n.get('android_binder_parcel_status','not_linked') for n in rows if n['android_dispatch_operation']=='bindService'))
            binder_transaction_counts = dict(Counter(n.get('android_binder_transaction_status','not_linked') for n in rows if n['android_dispatch_operation']=='bindService'))
            binder_client_counts = dict(Counter(n.get('android_binder_client_status','not_linked') for n in rows if n['android_dispatch_operation']=='bindService'))
            binder_counts = dict(Counter(n.get('android_binder_status','not_linked') for n in rows if n['android_dispatch_operation']=='bindService'))
            field_binding_counts = dict(Counter(n.get('android_binding_field_status','not_linked') for n in rows if n['android_dispatch_operation'] in {'bindService','unbindService'}))
            connection_counts = dict(Counter(n.get('android_connection_status','not_linked') for n in rows if n['android_dispatch_operation'] in {'bindService','unbindService'}))
            items = [n for n in rows if (status == 'all' or n.get('android_flow_status','lexical_candidate') == status)
                     and (binder_reply_status=='all' or (n['android_dispatch_operation']=='bindService' and n.get('android_binder_reply_status','not_linked')==binder_reply_status))
                     and (binder_parcel_status=='all' or (n['android_dispatch_operation']=='bindService' and n.get('android_binder_parcel_status','not_linked')==binder_parcel_status))
                     and (binder_transaction_status=='all' or (n['android_dispatch_operation']=='bindService' and n.get('android_binder_transaction_status','not_linked')==binder_transaction_status))
                     and (binder_client_status=='all' or (n['android_dispatch_operation']=='bindService' and n.get('android_binder_client_status','not_linked')==binder_client_status))
                     and (binder_status=='all' or (n['android_dispatch_operation']=='bindService' and n.get('android_binder_status','not_linked')==binder_status))
                     and (field_binding_status=='all' or (n['android_dispatch_operation'] in {'bindService','unbindService'} and n.get('android_binding_field_status','not_linked')==field_binding_status))
                     and (connection_status=='all' or (n['android_dispatch_operation'] in {'bindService','unbindService'} and n.get('android_connection_status','not_linked')==connection_status))
                     and (binding_status=='all' or (n['android_dispatch_operation']=='unbindService' and n.get('android_binding_status','not_linked')==binding_status))
                     and (service_status=='all' or (n['android_dispatch_operation'] not in {'startActivity','unbindService'}
                          and n.get('android_service_status','not_linked')==service_status))]
            return dict(graph_sha256=self.hash,status_counts=counts,service_counts=service_counts,binding_counts=binding_counts,connection_counts=connection_counts,field_binding_counts=field_binding_counts,binder_counts=binder_counts,binder_client_counts=binder_client_counts,binder_transaction_counts=binder_transaction_counts,binder_parcel_counts=binder_parcel_counts,binder_reply_counts=binder_reply_counts,**page(items,offset,limit))
        if name == 'list_android_intent_fields':
            operation, status = args.get('operation','all'), args.get('status','all')
            items = [dict(n, android_intent_status=n.get('android_intent_status','not_linked'))
                     for n in self.nodes.values() if n.get('kind') == 'android_intent_field'
                     and (args.get('key') is None or n.get('android_intent_key') == args['key'])
                     and (args.get('project') is None or n.get('project_id') == args['project'])]
            counts = dict(Counter(n.get('android_intent_operation','unknown') for n in items))
            items = [n for n in items if (operation == 'all' or n.get('android_intent_operation') == operation)
                     and (status == 'all' or n['android_intent_status'] == status)]
            return dict(graph_sha256=self.hash, operation_counts=counts, **page(items, offset, limit))
        if name == 'list_android_requests':
            status, package = args.get('status', 'all'), args.get('package')
            requests = [dict(n, android_link_status=n.get('android_link_status', 'not_linked'))
                        for n in self.nodes.values() if n.get('kind') == 'android_package_request']
            if package is not None:
                requests = [n for n in requests if n.get('android_target_package') == package]
            counts = dict(Counter(n['android_link_status'] for n in requests))
            sender = args.get('sender_status','all')
            items = [n for n in requests if (status == 'all' or n['android_link_status'] == status) and (sender == 'all' or n.get('android_sender_status','not_linked') == sender)]
            return dict(graph_sha256=self.hash, status_counts=counts, sender_counts=dict(Counter(n.get('android_sender_status','not_linked') for n in requests)), **page(items, offset, limit))
        if name == 'find_nodes':
            q = args['query'].casefold()
            return page([n for n in self.nodes.values() if q in ' '.join(str(n.get(k, '')) for k in ('id', 'name', 'kind', 'path', 'jvm_descriptor', 'jvm_name', 'jvm_signature', 'external_identity', 'jvm_identity_evidence', 'source_set', 'source_root_kind', 'source_root_status', 'module_id', 'language', 'original_name', 'original_descriptor', 'original_signature', 'android_application_id', 'android_namespace', 'android_manifest_package', 'android_target_package', 'android_component_class', 'android_target_component', 'android_link_status', 'android_sender_status', 'android_class_status', 'android_lifecycle_status', 'android_intent_operation', 'android_intent_key', 'android_intent_type', 'android_intent_status', 'android_provider_authority', 'android_provider_api_status', 'android_provider_link_status', 'android_provider_handler_status', 'android_binder_reply_status', 'android_binder_reply_match_count', 'android_binder_reply_mismatch_count', 'android_binder_reply_sequence', 'android_binder_parcel_status', 'android_binder_parcel_match_count', 'android_binder_parcel_mismatch_count', 'android_binder_parcel_sequence', 'android_binder_parcel_token', 'android_binder_transaction_handler_evidence', 'android_binder_transaction_status', 'android_binder_transaction_count', 'android_binder_transaction_code', 'android_binder_client_status', 'android_binder_client_call_count', 'android_binder_client_cast_count', 'android_binder_status', 'android_binder_descriptor', 'android_binder_type_evidence', 'android_binder_handler_evidence', 'android_binder_return_evidence', 'android_binder_return_line', 'android_binding_field_status', 'android_connection_receiver_scope', 'android_connection_anonymous', 'android_connection_type_evidence', 'android_connection_descriptor', 'android_connection_slot', 'android_connection_slot_kind', 'android_connection_status', 'android_connection_callback_count', 'android_binding_connection', 'android_binding_flags', 'android_binding_receiver', 'android_binding_previous_line', 'android_binding_status', 'android_dispatch_operation', 'android_service_status','git_author','git_subject','git_commit','git_refs')).casefold()], offset, limit)
        if name in ('get_neighbors', 'call_hierarchy'):
            node = args['node']
            if node not in self.nodes:
                raise ValueError('Unknown node ID')
            if name == 'get_neighbors':
                return dict(node=self.nodes[node], incoming=page(self.inc[node], offset, limit), outgoing=page(self.out[node], offset, limit))
            incoming = args.get('direction') == 'incoming'
            index = self.inc if incoming else self.out
            depth = args.get('depth', 3)
            distances, todo, edges = {node: 0}, deque([node]), []
            truncated = False
            while todo and not truncated:
                current = todo.popleft()
                if distances[current] >= depth:
                    continue
                for edge in index[current]:
                    if edge['kind'] not in CALLS:
                        continue
                    other = edge['source' if incoming else 'target']
                    if len(edges) >= limit or (other not in distances and len(distances) >= limit):
                        truncated = True
                        break
                    edges.append(edge)
                    if other not in distances:
                        distances[other] = distances[current] + 1
                        todo.append(other)
            return dict(nodes=[dict(self.nodes[n], distance=d) for n,d in distances.items()], edges=edges, truncated=truncated, source_complete=self.meta['complete'])
        if name == 'audit_call_chain':
            direction = args.get('direction', 'outgoing')
            scope = args.get('scope', 'calls_and_interactions')
            section = args.get('section', 'issues')
            distances, edges = audit_chain(self.nodes, self.inc if direction == 'incoming' else self.out,
                                           args['node'], direction, scope)
            cycles = cyclic_membership(distances, edges)
            issues = []
            counts = Counter()
            cross_project = 0
            for edge in edges:
                flags = []
                kind, evidence = edge.get('kind'), edge.get('evidence')
                if kind == 'unresolved_call' or edge.get('resolution') == 'unresolved':
                    flags.append('unresolved_call')
                if edge.get('link_status') in {'ambiguous', 'unmatched', 'budget_exceeded'}:
                    flags.append('link_' + edge['link_status'])
                if kind in INTERACTIONS:
                    flags.append('unverified_interaction_contract')
                elif evidence not in {'declared', 'resolved', 'observed'}:
                    flags.append('non_verified_evidence')
                if edge['source'] == edge['target']:
                    flags.append('self_reference')
                if edge['source'] in cycles and cycles[edge['source']] == cycles.get(edge['target']):
                    flags.append('cyclic_dependency')
                if self.nodes[edge['source']].get('project_id') != self.nodes[edge['target']].get('project_id'):
                    cross_project += 1
                if flags:
                    counts.update(flags)
                    issues.append(dict(edge=edge, flags=flags))
            items = (list(dict(self.nodes[n], distance=d) for n, d in distances.items()) if section == 'nodes'
                     else edges if section == 'edges' else issues)
            return dict(root=args['node'], direction=direction, scope=scope, section=section,
                        graph_sha256=self.hash, source_complete=self.meta['complete'],
                        reachable_nodes=len(distances), reachable_edges=len(edges),
                        max_distance=max(distances.values()), cross_project_edges=cross_project,
                        cyclic_groups=len(set(cycles.values())), cyclic_nodes=len(cycles),
                        issue_counts=dict(counts), evidence_counts=dict(Counter(str(e.get('evidence') or 'unknown') for e in edges)),
                        traversal_complete=True, **page(items, offset, limit),
                        limitation='Complete only within the selected static snapshot and scope; issues are review signals, not proven defects or runtime execution.')
        if self.errors is None:
            raise ValueError('No error report selected at startup')
        if name == 'list_errors':
            return page([dict(fields(e, ('id', 'source_id', 'line', 'category', 'exception', 'evidence', 'truncated')), matches=len(e['node_ids']), candidates=len(e['candidate_ids'])) for e in self.errors.values() if not args.get('category') or e.get('category') == args['category']], offset, limit)
        if args['error'] not in self.errors:
            raise ValueError('Unknown error ID')
        e = self.errors[args['error']]
        return dict(e, related_edges=[self.edges[i] for i in e['edge_indices'][:100]], truncated=e['truncated'] or len(e['edge_indices']) > 100, limitation='Unverified build; symbol matches are not causal proof')


def serve(snapshot, reader, writer, version):
    """Подмножество MCP 2025-06-18 по stdio; stdout исключительно JSON-RPC."""
    state = 'new'

    def send(payload):
        data = json.dumps(dict(jsonrpc='2.0', **payload), ensure_ascii=True, separators=(',', ':')).encode('ascii')
        writer.write(data + b'\n')
        writer.flush()

    def error(id, code, message):
        send(dict(id=id, error=dict(code=code, message=message)))

    while True:
        line = reader.readline(MAX_MESSAGE+1)
        if not line:
            return
        if len(line) > MAX_MESSAGE:
            error(None, -32600, 'Message size limit exceeded')
            return  # Не читаем остаток чрезмерно длинной строки как новое сообщение.
        try:
            request = json.loads(line)
        except (ValueError, UnicodeError, RecursionError):
            error(None, -32700, 'Parse error')
            continue
        if not isinstance(request, dict) or request.get('jsonrpc') != '2.0' or not isinstance(request.get('method'), str):
            error(None, -32600, 'Invalid request')
            continue
        method, id, params = request['method'], request.get('id'), request.get('params', {})
        if 'id' not in request:
            if method == 'notifications/initialized' and state == 'initializing':
                state = 'ready'
            continue
        if type(id) not in (int, str):
            error(None, -32600, 'Invalid request ID')
            continue
        if not isinstance(params, dict):
            error(id, -32602, 'Invalid parameters')
            continue
        if method == 'initialize' and state == 'new' and isinstance(params.get('protocolVersion'), str):
            state = 'initializing'
            send(dict(id=id, result=dict(protocolVersion=PROTOCOL, capabilities=dict(tools=dict(listChanged=False)), serverInfo=dict(name='archsonde', version=version))))
        elif method == 'ping':
            send(dict(id=id, result={}))
        elif state != 'ready':
            error(id, -32002, 'Server not initialized')
        elif method == 'tools/list':
            send(dict(id=id, result=dict(tools=TOOLS)))
        elif method == 'tools/call':
            try:
                result = snapshot.invoke(params.get('name'), params.get('arguments', {}))
                text = json.dumps(result, ensure_ascii=True, separators=(',', ':'))
                # Учитываем повторное экранирование текста в JSON-RPC.
                if len(json.dumps(text, ensure_ascii=True)) > MAX_RESULT:
                    raise ValueError('Result too large; narrow the query or lower limit')
                response = dict(content=[dict(type='text', text=text)], isError=False)
            except (ValueError, KeyError, TypeError, RecursionError) as exc:
                response = dict(content=[dict(type='text', text=str(exc) if isinstance(exc, ValueError) else 'Invalid tool request')], isError=True)
            send(dict(id=id, result=response))
        else:
            error(id, -32601, 'Method not found')
