# SPDX-License-Identifier: GPL-3.0-only
"""Read-only Git Studio requests, independent of Qt."""
from pathlib import Path

FIELDS = {
    'history': ('file', 'ref', 'scope', 'limit'),
    'commit': ('ref', 'parent', 'limit'),
    'diff': ('file', 'before', 'after', 'old_path', 'context'),
    'blame': ('file', 'ref'),
    'revision': ('before', 'after', 'left', 'right'),
}


def analyze_git(repo, mode, options):
    if mode not in FIELDS or not isinstance(options, dict) or set(options) != set(FIELDS[mode]):
        raise ValueError('Invalid Git Studio request')
    if not repo:
        raise ValueError('Select the repository root')
    root = Path(repo).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError('Select the repository root')
    if mode == 'history':
        from archsonde.integrations.git_history import file_history
        scope = options['scope']
        if scope not in {'revision', 'branches', 'renames'}:
            raise ValueError('Invalid history scope')
        return file_history(root, options['file'], None if scope == 'branches' else options['ref'],
                            options['limit'], all_branches=scope == 'branches', follow_renames=scope == 'renames')
    if mode == 'commit':
        from archsonde.integrations.git_commit import commit_files
        return commit_files(root, options['ref'], parent=options['parent'] or None, limit=options['limit'])
    if mode == 'diff':
        from archsonde.integrations.git_diff import file_diff
        return file_diff(root, options['file'], options['before'], options['after'],
                         old_path=options['old_path'] or None, context=options['context'], include_content=True)
    if mode == 'blame':
        from archsonde.integrations.git_blame import file_blame
        return file_blame(root, options['file'], options['ref'], include_content=True)
    from archsonde.integrations.git_revision_delta import revision_diff
    return revision_diff(root, options['before'], options['after'], Path(options['left']), Path(options['right']))
