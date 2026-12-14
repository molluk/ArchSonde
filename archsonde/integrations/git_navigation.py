# SPDX-License-Identifier: GPL-3.0-only
"""Связь выбранных строк истории с настоящими родителями Git и diff."""
from archsonde.integrations.git_history import HASH, git_read
from archsonde.integrations.git_commit import direct_parents, commit_files
from archsonde.integrations.git_diff import file_diff


def selected_commit(repo, history, commit):
    if history.get('analysis') != 'git_file_history' or not HASH.fullmatch(commit):
        raise ValueError('Select a history commit')
    if not any(n['id'] == commit and n['kind'] == 'git_commit' for n in history['nodes']):
        raise ValueError('Commit outside selected history')
    return direct_parents(git_read(repo, ['cat-file', 'commit', commit]))


def selected_diff(repo, snapshot, node_id):
    if snapshot.get('analysis') != 'git_commit_files':
        raise ValueError('Select a commit file list')
    before, after = snapshot.get('git_commit_parent'), snapshot.get('revision')
    if not before or not HASH.fullmatch(before) or not after or not HASH.fullmatch(after):
        raise ValueError('File diff requires two commit revisions')
    matches = [n for n in snapshot['nodes'] if n['id'] == node_id and n['kind'] == 'git_commit_file']
    if len(matches) != 1 or not matches[0].get('git_file_diff_candidate'):
        raise ValueError('Select a regular file change')
    node = matches[0]
    old, new = node.get('git_file_old_path'), node.get('git_file_new_path')
    if not (old or new):
        raise ValueError('Missing file path')
    return file_diff(repo, new or old, before, after, old_path=old or new, include_content=True)
