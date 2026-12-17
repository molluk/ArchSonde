# SPDX-License-Identifier: GPL-3.0-only
"""Единый реестр CLI: группы, совместимость, справка и безопасные подсказки."""
import argparse
from difflib import get_close_matches
from pathlib import Path
import re

# Стабильный ID обработчика, группа/действие и ключ описания.
COMMANDS = (
    ('scan', 'project', 'scan', 'cli_scan'),
    ('file-history', 'project', 'file-history', 'cli_file_history'),
    ('commit-files', 'project', 'commit-files', 'cli_commit_files'),
    ('revision-diff', 'project', 'revision-diff', 'cli_revision_diff'),
    ('revision-changes', 'graph', 'revision-changes', 'cli_revision_changes'),
    ('commit-file-list', 'graph', 'commit-file-list', 'cli_commit_file_list'),
    ('file-diff', 'project', 'file-diff', 'cli_file_diff'),
    ('file-blame', 'project', 'file-blame', 'cli_file_blame'),
    ('file-blame-ranges', 'graph', 'file-blame-ranges', 'cli_file_blame_ranges'),
    ('file-diff-hunks', 'graph', 'file-diff-hunks', 'cli_file_diff_hunks'),
    ('file-commits', 'graph', 'file-commits', 'cli_file_commits'),
    ('clone', 'project', 'clone', 'cli_clone'),
    ('remote-tree', 'project', 'remote-tree', 'cli_remote_tree'),
    ('build', 'graph', 'build', 'cli_build'),
    ('gradle', 'graph', 'gradle', 'cli_gradle'),
    ('classpath', 'graph', 'classpath', 'cli_classpath'),
    ('collect-classpath', 'graph', 'collect-classpath', 'cli_collect_classpath'),
    ('collect-resolution', 'graph', 'collect-resolution', 'cli_collect_resolution'),
    ('java', 'graph', 'java', 'cli_java'),
    ('kotlin', 'graph', 'kotlin', 'cli_kotlin'),
    ('binary', 'graph', 'binary', 'cli_binary'),
    ('jvm', 'graph', 'jvm', 'cli_jvm'),
    ('jni', 'graph', 'jni', 'cli_jni'),
    ('android-jni', 'graph', 'android-jni', 'cli_android_jni'),
    ('mapping', 'graph', 'mapping', 'cli_mapping'),
    ('merge', 'graph', 'merge', 'cli_merge'),
    ('compare', 'graph', 'compare', 'cli_compare'),
    ('capture-build-evidence', 'graph', 'capture-build-evidence', 'cli_capture_build_evidence'),
    ('prepare-build-evidence', 'graph', 'prepare-build-evidence', 'cli_prepare_build_evidence'),
    ('observe-build', 'graph', 'observe-build', 'cli_observe_build'),
    ('neighbors', 'graph', 'neighbors', 'cli_neighbors'),
    ('hierarchy', 'graph', 'hierarchy', 'cli_hierarchy'),
    ('audit', 'graph', 'audit', 'cli_audit'),
    ('android-requests', 'graph', 'android-requests', 'cli_android_requests'),
    ('android-intent-fields', 'graph', 'android-intent-fields', 'cli_android_intent_fields'),
    ('android-dispatches', 'graph', 'android-dispatches', 'cli_android_dispatches'),
    ('android-contract-review', 'graph', 'android-contract-review', 'cli_android_contract_review'),
    ('android-provider-requests', 'graph', 'android-provider-requests', 'cli_android_provider_requests'),
    ('studio', 'graph', 'studio', 'cli_studio'),
    ('screens', 'graph', 'screens', 'cli_screens'),
    ('runtime-screens', 'graph', 'runtime-screens', 'cli_runtime_screens'),
    ('runtime-source', 'graph', 'runtime-source', 'cli_runtime_source'),
    ('runtime-screenshot', 'graph', 'runtime-screenshot', 'cli_runtime_screenshot'),
    ('runtime-fragment', 'graph', 'runtime-fragment', 'cli_runtime_fragment'),
    ('runtime-images-pack', 'graph', 'runtime-images-pack', 'cli_runtime_images_pack'),
    ('runtime-images-inspect', 'graph', 'runtime-images-inspect', 'cli_runtime_images_inspect'),
    ('source-location', 'graph', 'source-location', 'cli_source_location'),
    ('demo', 'graph', 'demo', 'cli_demo'),
    ('explore', 'graph', 'explore', 'cli_explore'),
    ('workspace-create', 'workspace', 'create', 'cli_workspace_create'),
    ('workspace-view', 'workspace', 'view', 'cli_workspace_view'),
    ('workspace-update', 'workspace', 'update', 'cli_workspace_update'),
    ('workspace-refresh', 'workspace', 'refresh', 'cli_workspace_refresh'),
    ('catalog-save', 'workspace', 'catalog-save', 'cli_catalog_save'),
    ('catalog-list', 'workspace', 'catalog-list', 'cli_catalog_list'),
    ('catalog-open', 'workspace', 'catalog-open', 'cli_catalog_open'),
    ('catalog-refresh', 'workspace', 'catalog-refresh', 'cli_catalog_refresh'),
    ('catalog-profile', 'workspace', 'catalog-profile', 'cli_catalog_profile'),
    ('catalog-profile-show', 'workspace', 'catalog-profile-show', 'cli_catalog_profile_show'),
    ('catalog-run', 'workspace', 'catalog-run', 'cli_catalog_run'),
    ('workspace-studio', 'workspace', 'studio', 'cli_workspace_studio'),
    ('devices', 'device', 'list', 'cli_devices'),
    ('mirror', 'device', 'mirror', 'cli_mirror'),
    ('pull-screen', 'device', 'pull-screen', 'cli_pull_screen'),
    ('pull-fragment', 'device', 'pull-fragment', 'cli_pull_fragment'),
    ('capture-screen', 'device', 'capture-screen', 'cli_capture_screen'),
    ('doctor', 'tools', 'doctor', 'cli_doctor'),
    ('toolchains', 'tools', 'list', 'cli_toolchains'),
    ('locales', 'settings', 'locales', 'cli_locales'),
    ('logs-analyze', 'logs', 'analyze', 'cli_logs_analyze'),
    ('logs-studio', 'logs', 'studio', 'cli_logs_studio'),
    ('logs-report', 'logs', 'report', 'cli_logs_report'),
    ('mcp-serve', 'mcp', 'serve', 'cli_mcp_serve'),
    ('gui-launch', 'gui', 'launch', 'cli_gui_launch'),
    ('gui-install-shortcut', 'gui', 'install-shortcut', 'cli_gui_install_shortcut'),
)
ALIASES = {'tree': {'build': 'build', 'show': 'neighbors', 'hierarchy': 'hierarchy', 'studio': 'studio'}}


class HintParser(argparse.ArgumentParser):
    """Подсказываем похожую команду, но никогда не исправляем её автоматически."""
    def __init__(self, *args, translate=str, **kwargs):
        self.translate = translate
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message):
        hint = None
        match = re.search(r"invalid choice: ['\"]([^'\"]+)['\"]", message)
        if match:
            # argparse сообщает ошибку в том парсере, где находятся варианты.
            choices = [str(c) for a in self._actions if a.choices for c in a.choices]
            hint = get_close_matches(match.group(1), choices, n=1, cutoff=.6)
        elif message.startswith('unrecognized arguments:'):
            unknown = message.split(':', 1)[1].strip().split()
            options = [s for a in self._actions for s in a.option_strings]
            for token in unknown:
                if token.startswith('-'):
                    hint = get_close_matches(token.split('=', 1)[0], options, n=1, cutoff=.6)
                    if hint:
                        break
        if hint:
            message += '\n' + self.translate('cli_did_you_mean') + ' ' + hint[0] + '?'
        message += '\n' + self.translate('cli_help_hint') + ' ' + self.prog + ' --help'
        super().error(message)


def arguments(parser, command, tr):
    """Аргументы регистрируются один раз логически и доступны во всех алиасах."""
    add = parser.add_argument
    if command in {'revision-diff', 'revision-changes', 'commit-files', 'commit-file-list', 'file-blame', 'file-blame-ranges', 'file-diff', 'file-diff-hunks', 'file-history', 'file-commits', 'scan', 'gradle', 'java', 'binary', 'jvm', 'build', 'remote-tree', 'compare', 'neighbors', 'hierarchy', 'audit', 'android-requests', 'android-intent-fields', 'android-dispatches', 'android-contract-review', 'android-provider-requests', 'studio', 'screens', 'runtime-screens', 'runtime-source', 'runtime-screenshot', 'source-location', 'workspace-view', 'workspace-studio', 'logs-analyze', 'logs-studio', 'logs-report', 'mapping', 'kotlin', 'merge', 'classpath', 'jni', 'android-jni', 'capture-build-evidence', 'prepare-build-evidence', 'demo', 'explore'}:
        add('--output', type=Path, help=tr('cli_output_file'))
    if command == 'file-commits':
        add('graph',type=Path,help=tr('cli_graph_file'))
        add('--author',help=tr('cli_history_author'))
        add('--query',help=tr('cli_history_query'))
        add('--limit',type=int,default=10,help=tr('cli_limit'))
        add('--offset',type=int,default=0,help=tr('cli_audit_offset'))
    if command == 'revision-diff':
        add('path', type=Path, help=tr('cli_history_repo'))
        add('before', help=tr('cli_diff_before'))
        add('after', help=tr('cli_diff_after'))
        add('left', type=Path, help=tr('cli_delta_left'))
        add('right', type=Path, help=tr('cli_delta_right'))
        add('--html', action='store_true', help=tr('cli_html'))
    if command == 'revision-changes':
        add('graph', type=Path, help=tr('cli_graph_file'))
        add('--section', choices=['nodes','edges'], default='nodes', help=tr('cli_delta_section'))
        add('--status', choices=['all','before_only','after_only','changed','context'], default='all', help=tr('cli_delta_status'))
        add('--kind', help=tr('cli_delta_kind'))
        add('--limit', type=int, default=30, help=tr('cli_limit'))
        add('--offset', type=int, default=0, help=tr('cli_audit_offset'))
    if command == 'commit-files':
        add('path', type=Path, help=tr('cli_history_repo'))
        add('--ref', default='HEAD', help=tr('cli_history_ref'))
        add('--parent', type=int, help=tr('cli_commit_parent'))
        add('--limit', type=int, default=500, help=tr('cli_commit_file_limit'))
        add('--html', action='store_true', help=tr('cli_commit_files_html'))
    if command == 'commit-file-list':
        add('graph', type=Path, help=tr('cli_graph_file'))
        add('--status', choices=['all','A','M','D','R','T'], default='all', help=tr('cli_commit_file_status'))
        add('--query', help=tr('cli_commit_file_query'))
        add('--limit', type=int, default=10, help=tr('cli_limit'))
        add('--offset', type=int, default=0, help=tr('cli_audit_offset'))
    if command == 'file-blame':
        add('path', type=Path, help=tr('cli_history_repo'))
        add('file', help=tr('cli_history_file'))
        add('--ref', default='HEAD', help=tr('cli_history_ref'))
        add('--include-content', action='store_true', help=tr('cli_diff_include_content'))
        add('--html', action='store_true', help=tr('cli_blame_html'))
    if command == 'file-blame-ranges':
        add('graph',type=Path,help=tr('cli_graph_file'))
        add('--line',type=int,help=tr('cli_blame_line'))
        add('--author',help=tr('cli_history_author'))
        add('--limit',type=int,default=10,help=tr('cli_limit'))
        add('--offset',type=int,default=0,help=tr('cli_audit_offset'))
    if command == 'file-diff':
        add('path', type=Path, help=tr('cli_history_repo'))
        add('file', help=tr('cli_history_file'))
        add('before', help=tr('cli_diff_before'))
        add('after', help=tr('cli_diff_after'))
        add('--old-path', help=tr('cli_diff_old_path'))
        add('--context', type=int, default=3, help=tr('cli_diff_context'))
        add('--include-content', action='store_true', help=tr('cli_diff_include_content'))
        add('--html', action='store_true', help=tr('cli_diff_html'))
    if command == 'file-diff-hunks':
        add('graph',type=Path,help=tr('cli_graph_file'))
        add('--limit',type=int,default=30,help=tr('cli_limit'))
        add('--offset',type=int,default=0,help=tr('cli_audit_offset'))
    if command == 'file-history':
        add('path', type=Path, help=tr('cli_history_repo'))
        add('file', help=tr('cli_history_file'))
        add('--ref', help=tr('cli_history_ref'))
        add('--all-branches', action='store_true', help=tr('cli_history_all_branches'))
        add('--follow-renames', action='store_true', help=tr('cli_history_follow_renames'))
        add('--limit', type=int, default=200, help=tr('cli_history_limit'))
        add('--html', action='store_true', help=tr('cli_history_html'))
    if command == 'explore':
        add('--analyzer', choices=['inventory', 'gradle'], default='inventory', help=tr('cli_explore_analyzer'))
    if command in {'scan', 'gradle', 'binary', 'jvm', 'java', 'kotlin', 'build', 'explore'}:
        add('path', type=Path, help=tr('cli_path'))
    if command in {'collect-classpath', 'collect-resolution'}:
        add('path', type=Path, help=tr('cli_path'))
        add('module', help=tr('cli_collect_module'))
        add('configuration', help=tr('cli_collect_configuration'))
        add('--gradle-executable', type=Path, required=True, help=tr('cli_collect_executable'))
        add('--output', type=Path, required=True, help=tr('cli_collect_output'))
        add('--trust-build', action='store_true', help=tr('cli_collect_trust'))
    if command == 'classpath':
        add('path', type=Path, help=tr('cli_classpath_root'))
        add('manifest', type=Path, help=tr('cli_classpath_manifest'))
        add('--allow-root', action='append', type=Path, help=tr('cli_classpath_extra_root'))
        add('--structure', type=Path, help=tr('cli_classpath_structure'))
        add('--resolution', type=Path, help=tr('cli_classpath_resolution'))
        add('--source-graph', type=Path, help=tr('cli_classpath_source_graph'))
    if command in {'binary', 'build'}:
        add('--calls', action='store_true', help=tr('cli_dex_calls'))
    if command in {'java', 'kotlin', 'build'}:
        add('--java-executable', type=Path, help=tr('cli_java_executable'))
        add('--class-dir', action='append', type=Path, help=tr('cli_class_dir'))
        add('--source-module', help=tr('cli_source_module'))
        add('--source-variant', help=tr('cli_source_variant'))
        add('--classpath-manifest', type=Path, help=tr('cli_source_classpath_manifest'))
        add('--classpath-root', type=Path, help=tr('cli_source_classpath_root'))
        add('--allow-root', action='append', type=Path, help=tr('cli_classpath_extra_root'))
    if command in {'java', 'build'}:
        add('--library', action='append', type=Path, help=tr('cli_library'))
    if command in {'kotlin', 'build'}:
        add('--kotlin-home', type=Path, help=tr('cli_kotlin_home'))
        add('--experimental-fir', action='store_true', help=tr('cli_experimental_fir'))
        add('--k2-preview', action='store_true', help=tr('cli_k2_preview'))
    if command == 'build':
        add('--analyzer', choices=['inventory', 'gradle', 'java', 'binary', 'jvm', 'kotlin'], default='inventory', help=tr('cli_analyzer'))
    if command in {'clone', 'remote-tree'}:
        add('url', help=tr('cli_url'))
    if command == 'clone':
        add('destination', type=Path, help=tr('cli_path'))
        add('--branch')
    if command == 'remote-tree':
        add('--provider', choices=['github', 'gitlab'], required=True)
        add('--ref', required=True)
        add('--token-env', help=tr('cli_token'))
    if command in {'capture-build-evidence', 'prepare-build-evidence', 'observe-build'}:
        add('path', type=Path, help=tr('cli_classpath_root'))
        add('source', type=Path, help=tr('cli_classpath_source_graph'))
        add('metadata', type=Path, help=tr('cli_agp_output_metadata'))
    if command == 'observe-build':
        add('--gradle-executable', type=Path, required=True, help=tr('cli_collect_executable'))
        add('--output', type=Path, required=True, help=tr('cli_output_file'))
        add('--trust-build', action='store_true', help=tr('cli_collect_trust'))
    if command == 'capture-build-evidence':
        add('--baseline', type=Path, help=tr('cli_build_baseline'))
    if command == 'compare':
        add('left', type=Path)
        add('right', type=Path)
        add('--build-evidence', type=Path, help=tr('cli_build_evidence'))
        add('--html', action='store_true', help=tr('cli_html'))
    if command == 'merge':
        add('structure', type=Path, help=tr('cli_merge_structure'))
        add('sources', type=Path, nargs='+', help=tr('cli_merge_sources'))
    if command == 'android-jni':
        add('path', type=Path, help=tr('cli_android_jni_package'))
        add('--abi', choices=['arm64-v8a', 'armeabi-v7a', 'x86', 'x86_64'], required=True, help=tr('cli_android_jni_abi'))
        add('--calls', action='store_true', help=tr('cli_dex_calls'))
    if command == 'jni':
        add('graph', type=Path, help=tr('cli_jni_graph'))
        add('--native-library', type=Path, action='append', required=True, help=tr('cli_jni_library'))
    if command == 'mapping':
        add('graph', type=Path, help=tr('cli_graph_file'))
        add('mapping', type=Path, help=tr('cli_mapping_file'))
    if command in {'neighbors', 'hierarchy', 'audit', 'android-requests', 'android-intent-fields', 'android-dispatches', 'android-contract-review', 'android-provider-requests', 'studio'}:
        add('graph', type=Path, help=tr('cli_graph_file'))
    if command == 'studio':
        add('--screens', action='store_true', help=tr('cli_studio_screens'))
        add('--screen-root', help=tr('cli_screen_root'))
    if command == 'source-location':
        add('graph', type=Path, help=tr('cli_graph_file'))
        add('node', help=tr('cli_node'))
        add('--project-root', type=Path, help=tr('cli_source_preview_root'))
    if command in {'runtime-images-pack', 'runtime-images-inspect'}:
        add('snapshot', type=Path, help=tr('cli_runtime_snapshot'))
    if command == 'runtime-images-pack':
        add('--attachment', action='append', required=True, help=tr('cli_runtime_image_entry'))
        add('--output', type=Path, required=True, help=tr('cli_output_file'))
    if command == 'runtime-images-inspect':
        add('bundle', type=Path, help=tr('cli_runtime_image_bundle'))
        add('--instance', help=tr('qt_runtime_id'))
        add('--output', type=Path, help=tr('cli_output_file'))
    if command == 'runtime-fragment':
        add('transfer', type=Path, help=tr('cli_fragment_file'))
        add('--section', choices=['metadata', 'observation'], default='metadata', help=tr('cli_fragment_section'))
        add('--bundle-output', type=Path, help=tr('cli_fragment_bundle_output'))
        add('--output', type=Path, help=tr('cli_output_file'))
    if command == 'runtime-screenshot':
        add('snapshot', type=Path, help=tr('cli_runtime_snapshot'))
        add('instance', help=tr('qt_runtime_id'))
        add('image', type=Path, help=tr('cli_runtime_image_file'))
    if command == 'runtime-source':
        add('graph', type=Path, help=tr('cli_graph_file'))
        add('snapshot', type=Path, help=tr('cli_runtime_snapshot'))
        add('instance', help=tr('qt_runtime_id'))
        add('--limit', type=int, default=10, help=tr('cli_limit'))
        add('--offset', type=int, default=0, help=tr('cli_audit_offset'))
    if command == 'runtime-screens':
        add('snapshot', type=Path, help=tr('cli_runtime_snapshot'))
        add('--root', help=tr('qt_runtime_id'))
        add('--limit', type=int, default=100, help=tr('cli_limit'))
        add('--offset', type=int, default=0, help=tr('cli_audit_offset'))
    if command == 'screens':
        add('graph', type=Path, help=tr('cli_graph_file'))
        add('--root', help=tr('cli_screen_root'))
        add('--section', choices=['roots','nodes','edges'], default='roots', help=tr('cli_screen_section'))
        add('--limit', type=int, default=30, help=tr('cli_limit'))
        add('--offset', type=int, default=0, help=tr('cli_audit_offset'))
    if command in {'neighbors', 'hierarchy', 'audit'}:
        add('node', help=tr('cli_node'))
    if command == 'android-provider-requests':
        add('--authority', help=tr('cli_android_provider_authority'))
        add('--handler-status', choices=['all','not_linked','unverified_provider','unsupported_operation','unmatched_class','ambiguous_class','no_direct_handler','ambiguous_handler','budget_exceeded','handler_candidates'], default='all', help=tr('cli_android_provider_handler_status'))
        add('--project', help=tr('cli_android_intent_project'))
        add('--status', choices=['all','not_linked','provider_candidate','unverified_api','unmatched_authority','ambiguous_authority','same_project','budget_exceeded'], default='all', help=tr('cli_android_request_status'))
        add('--limit', type=int, default=30, help=tr('cli_limit'))
        add('--offset', type=int, default=0, help=tr('cli_audit_offset'))
    if command == 'android-contract-review':
        add('dispatch', help=tr('cli_android_dispatch_id'))
        add('--limit', type=int, default=30, help=tr('cli_limit'))
        add('--offset', type=int, default=0, help=tr('cli_audit_offset'))
    if command == 'android-dispatches':
        add('--operation', choices=['all','startActivity','startService','startForegroundService','stopService','bindService','unbindService'], default='all', help=tr('cli_android_dispatch_operation'))
        add('--binder-reply-status', choices=['all','not_linked','no_transaction_candidates','no_reply_evidence','partial_evidence','not_requested','match_candidates','mismatch_candidates'], default='all', help=tr('cli_android_binder_reply_status'))
        add('--binder-parcel-status', choices=['all','not_linked','no_transaction_candidates','no_parcel_evidence','partial_evidence','match_candidates','mismatch_candidates'], default='all', help=tr('cli_android_binder_parcel_status'))
        add('--binder-transaction-status', choices=['all','not_linked','unverified_client','no_transaction_calls','no_constant_code','unverified_server','no_case_evidence','unverified_case','ambiguous_case','unmatched_code','budget_exceeded','partial_candidates','transaction_candidates'], default='all', help=tr('cli_android_binder_transaction_status'))
        add('--binder-client-status', choices=['all','not_linked','unverified_callback','ambiguous_callback','no_client_evidence','unverified_call','ambiguous_call','budget_exceeded','client_call_candidates'], default='all', help=tr('cli_android_binder_client_status'))
        add('--binder-status', choices=['all','not_linked','unverified_service','no_return_evidence','ambiguous_return','unverified_return','null_return','budget_exceeded','binder_class_candidate'], default='all', help=tr('cli_android_binder_status'))
        add('--field-binding-status', choices=['all','not_linked','no_scope','unverified_scope','unmatched_field','ambiguous_field','unverified_pair','same_method','type_mismatch','budget_exceeded','field_release_candidate'], default='all', help=tr('cli_android_field_binding_status'))
        add('--connection-status', choices=['all','not_linked','unverified_dispatch','no_typed_connection','ambiguous_connection','unverified_type','no_direct_callback','ambiguous_callback','budget_exceeded','callback_candidates','type_candidate'], default='all', help=tr('cli_android_connection_status'))
        add('--binding-status', choices=['all','not_linked','unverified_dispatch','no_adjacent_bind','ambiguous_bind','unverified_bind','budget_exceeded','release_candidate'], default='all', help=tr('cli_android_binding_status'))
        add('--service-status', choices=['all','not_linked','unverified_dispatch','unsupported_route','unresolved_service','wrong_component_type','unmatched_class','ambiguous_class','no_direct_handler','ambiguous_handler','budget_exceeded','handler_candidates'], default='all', help=tr('cli_android_service_status'))
        add('--package', help=tr('cli_android_request_package'))
        add('--project', help=tr('cli_android_intent_project'))
        add('--status', choices=['all','lexical_candidate','dispatch_candidate','ambiguous_dispatch','unmatched_dispatch','unverified_steps','budget_exceeded'], default='all', help=tr('cli_android_request_status'))
        add('--limit', type=int, default=30, help=tr('cli_limit'))
        add('--offset', type=int, default=0, help=tr('cli_audit_offset'))
    if command == 'android-intent-fields':
        add('--operation', choices=['all','read','write','remove','action','category','uri'], default='all', help=tr('cli_android_intent_operation'))
        add('--key', help=tr('cli_android_intent_key'))
        add('--project', help=tr('cli_android_intent_project'))
        add('--status', choices=['all','not_linked','api_candidate','ambiguous_api','unmatched_api','budget_exceeded'], default='all', help=tr('cli_android_request_status'))
        add('--limit', type=int, default=30, help=tr('cli_limit'))
        add('--offset', type=int, default=0, help=tr('cli_audit_offset'))
    if command == 'android-requests':
        add('--package', help=tr('cli_android_request_package'))
        add('--sender-status', choices=['all', 'not_linked', 'sender_candidate', 'ambiguous_sender', 'unmatched_sender', 'budget_exceeded'], default='all', help=tr('cli_android_sender_status'))
        add('--status', choices=['all', 'not_linked', 'package_candidate', 'component_candidate', 'unsupported', 'unmatched_package', 'ambiguous_package', 'same_project', 'unmatched_component', 'ambiguous_component', 'blocked_declaration', 'access_unverified', 'budget_exceeded'], default='all', help=tr('cli_android_request_status'))
        add('--limit', type=int, default=30, help=tr('cli_limit'))
        add('--offset', type=int, default=0, help=tr('cli_audit_offset'))
    if command == 'audit':
        add('--direction', choices=['incoming', 'outgoing'], default='outgoing', help=tr('cli_direction'))
        add('--scope', choices=['calls', 'calls_and_interactions', 'all'], default='calls_and_interactions', help=tr('cli_audit_scope'))
        add('--section', choices=['nodes', 'edges', 'issues'], default='issues', help=tr('cli_audit_section'))
        add('--limit', type=int, default=30, help=tr('cli_limit'))
        add('--offset', type=int, default=0, help=tr('cli_audit_offset'))
    if command == 'hierarchy':
        add('--direction', choices=['incoming', 'outgoing'], default='outgoing', help=tr('cli_direction'))
        add('--depth', type=int, default=3, help=tr('cli_depth'))
        add('--limit', type=int, default=500, help=tr('cli_limit'))
    if command == 'toolchains':
        add('--probe', action='store_true', help=tr('cli_probe'))
        add('--tool', action='append', default=[], metavar='NAME=PATH', help=tr('cli_tool_override'))
        add('--kotlin-home', type=Path, help=tr('cli_kotlin_preflight_home'))
    if command == 'workspace-create':
        add('manifest', type=Path)
        add('--output', type=Path, help=tr('cli_session_output'))
    if command in {'workspace-view', 'workspace-update', 'workspace-studio'}:
        add('session', type=Path)
    if command in {'workspace-view', 'workspace-studio'}:
        add('--link-calls', action='store_true', help=tr('cli_link_calls'))
        add('--link-android', action='store_true', help=tr('cli_link_android'))
    if command in {'workspace-view', 'workspace-update'}:
        add('--projects', nargs='*', help=tr('cli_visible_projects'))
    if command == 'workspace-update':
        add('--view', type=Path, help=tr('cli_view_file'))
    if command in {'catalog-save','catalog-list','catalog-open','catalog-refresh','catalog-profile','catalog-profile-show','catalog-run'}:
        add('catalog',type=Path,help=tr('cli_catalog_path'))
    if command == 'catalog-save':
        add('session',type=Path,help=tr('cli_refresh_session'))
    if command == 'catalog-list':
        add('--name',help=tr('cli_catalog_name'))
        add('--limit',type=int,default=30,help=tr('cli_limit'))
        add('--offset',type=int,default=0,help=tr('cli_audit_offset'))
    if command in {'catalog-open','catalog-refresh','catalog-profile','catalog-profile-show','catalog-run'}:
        add('name',help=tr('cli_catalog_name'))
    if command == 'catalog-open':
        add('--snapshot',help=tr('cli_catalog_snapshot'))
        add('--output',type=Path,help=tr('cli_output_file'))
        add('--link-calls',action='store_true',help=tr('cli_link_calls'))
        add('--link-android',action='store_true',help=tr('cli_link_android'))
    if command in {'catalog-profile','catalog-profile-show','catalog-run'}:
        add('project_id',help=tr('cli_refresh_project'))
    if command == 'catalog-profile':
        add('path',type=Path,help=tr('cli_path'))
        add('--java-executable',type=Path,help=tr('cli_java_executable'))
        add('--kotlin-home',type=Path,help=tr('cli_kotlin_home'))
        add('--frontend',choices=['k1','fir_1_9_experimental','k2_2_2_20_preview'],help=tr('cli_profile_frontend'))
        add('--class-dir',action='append',type=Path,help=tr('cli_class_dir'))
        add('--library',action='append',type=Path,help=tr('cli_library'))
        add('--classpath-manifest',type=Path,help=tr('cli_source_classpath_manifest'))
        add('--classpath-root',type=Path,help=tr('cli_source_classpath_root'))
        add('--allow-root',action='append',type=Path,help=tr('cli_classpath_extra_root'))
        add('--source-module',help=tr('cli_source_module'))
        add('--source-variant',help=tr('cli_source_variant'))
    if command == 'catalog-profile-show':
        add('--snapshot',help=tr('cli_catalog_snapshot'))
    if command == 'catalog-run':
        add('--trust-profile',action='store_true',help=tr('cli_profile_trust'))
    if command == 'catalog-refresh':
        add('project_id',help=tr('cli_refresh_project'))
        add('path',type=Path,help=tr('cli_refresh_path'))
        add('--input-kind',choices=['source','graph'],default='source',help=tr('cli_refresh_input_kind'))
    if command == 'workspace-refresh':
        add('session', type=Path, help=tr('cli_refresh_session'))
        add('project_id', help=tr('cli_refresh_project'))
        add('path', type=Path, help=tr('cli_refresh_path'))
        add('--input-kind', choices=['source', 'graph'], default='source', help=tr('cli_refresh_input_kind'))
        add('--output', type=Path, required=True, help=tr('cli_refresh_output'))
    if command == 'capture-screen':
        add('snapshot', type=Path, help=tr('cli_runtime_snapshot'))
        add('instance', help=tr('qt_runtime_id'))
        add('--serial', required=True, help=tr('cli_screen_serial'))
        add('--output', type=Path, required=True, help=tr('cli_output_file'))
    if command == 'pull-fragment':
        add('--serial', required=True, help=tr('cli_screen_serial'))
        add('--package', required=True, help=tr('cli_screen_package'))
        add('--name', required=True, help=tr('cli_fragment_file'))
        add('--output', type=Path, required=True, help=tr('cli_output_file'))
    if command == 'pull-screen':
        add('--serial', required=True, help=tr('cli_screen_serial'))
        add('--package', required=True, help=tr('cli_screen_package'))
        add('--name', required=True, help=tr('cli_screen_filename'))
        add('--output', type=Path, help=tr('cli_output_file'))
    if command == 'mirror':
        add('--serial', required=True)
        add('--control', action='store_true', help=tr('cli_control'))
    if command in {'logs-analyze', 'logs-studio'}:
        add('graph', type=Path, help=tr('cli_graph_file'))
        add('log', type=Path, nargs='+', help=tr('cli_log_files'))
        add('--include-messages', action='store_true', help=tr('cli_log_messages'))
    if command == 'logs-report':
        add('graph', type=Path, help=tr('cli_graph_file'))
        add('report', type=Path, help=tr('cli_log_report_file'))
        add('--error', action='append', help=tr('cli_log_error_id'))
        add('--category', action='append', choices=['system', 'player', 'network', 'other'], help=tr('cli_log_category'))
        add('--html', action='store_true', help=tr('cli_logs_studio'))
    if command == 'mcp-serve':
        add('graph', type=Path, help=tr('cli_graph_file'))
        add('--report', type=Path, help=tr('cli_log_report_file'))
        add('--runtime-snapshot', type=Path, help=tr('cli_runtime_snapshot'))
        add('--runtime-images', type=Path, help=tr('cli_runtime_image_bundle'))
    if command == 'gui-launch':
        add('--legacy-tk', action='store_true', help=tr('qt_legacy'))
    if command == 'gui-install-shortcut':
        add('--menu-only', action='store_true', help=tr('cli_gui_menu_only'))
    if command == 'locales':
        add('--save', action='store_true', help=tr('cli_save'))


def build_parser(tr, version):
    """Новые команды обязаны входить в реестр; старые плоские имена сохраняются."""
    root = HintParser(prog='archsonde', translate=tr, description=tr('cli_description'), epilog=tr('cli_legacy_note'))
    root.add_argument('--lang', help=tr('cli_lang'))
    root.add_argument('--fallback-lang', help=tr('cli_fallback'))
    root.add_argument('--locale-dir', type=Path, help=tr('cli_locale_dir'))
    root.add_argument('--version', action='version', version=version)
    sub = root.add_subparsers(dest='group')
    root.set_defaults(command=None, active_parser=root)
    groups = {}
    for group in dict.fromkeys([c[1] for c in COMMANDS] + list(ALIASES)):
        p = sub.add_parser(group, translate=tr, help=tr('cli_group_' + group), description=tr('cli_group_' + group))
        p.set_defaults(command=None, active_parser=p)
        groups[group] = p.add_subparsers(dest='action')
    def leaf(parent, name, command, key):
        p = parent.add_parser(name, translate=tr, help=tr(key), description=tr(key))
        arguments(p, command, tr)
        p.set_defaults(command=command, active_parser=p)
    keys = {c[0]: c[3] for c in COMMANDS}
    for command, group, action, key in COMMANDS:
        leaf(groups[group], action, command, key)
        if command != 'build':
            leaf(sub, command, command, key)
    for group, aliases in ALIASES.items():
        for action, command in aliases.items():
            leaf(groups[group], action, command, keys[command])
    return root


def parse_args(parser, argv):
    """Неизвестные флаги направляем в справку выбранного действия, а не корня."""
    args, extra = parser.parse_known_args(argv)
    if extra:
        args.active_parser.error('unrecognized arguments: ' + ' '.join(extra))
    return args
