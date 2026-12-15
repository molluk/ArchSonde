# SPDX-License-Identifier: GPL-3.0-only
"""Snapshot coordinates and explicit, bounded local source preview."""
import hashlib
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat

SUFFIXES = frozenset({'.java', '.kt', '.kts', '.xml', '.gradle'})
SOURCE_ANALYSES = frozenset({'inventory', 'gradle_literals', 'java_source', 'kotlin_source', 'unified_source'})
MAX_FILE = 512 * 1024
MAX_EXCERPT = 64 * 1024


def relative_source(path):
    if (not isinstance(path, str) or not 1 <= len(path) <= 4096 or
            any(ord(c) < 32 or ord(c) == 127 for c in path) or '\\' in path or
            PureWindowsPath(path).drive or any(p in {'', '.', '..'} or p.startswith('.') for p in path.split('/')) or
            PurePosixPath(path).suffix.lower() not in SUFFIXES):
        raise ValueError('Unsupported relative source path')
    return path


def source_location(graph, node_id):
    if graph.get('schema_version') != 1 or len(graph['nodes']) > 100000:
        raise ValueError('Unsupported source graph')
    if not isinstance(node_id, str) or not 1 <= len(node_id) <= 4096:
        raise ValueError('Invalid source node ID')
    hits = [n for n in graph['nodes'] if n['id'] == node_id]
    if len(hits) != 1:
        raise ValueError('Unknown or ambiguous source node ID')
    node = hits[0]
    path = relative_source(node.get('path'))
    project = node.get('project_id')
    files = [n for n in graph['nodes'] if n['kind'] == 'file' and n.get('path') == path
             and n.get('project_id') == project]
    line = node.get('line')
    if type(line) is not int or line < 1:
        line = None
    digests = {n[k] for n in files for k in ('sha256', 'semantic_sha256')
               if isinstance(n.get(k), str) and re.fullmatch('[0-9a-f]{64}', n[k])}
    status = ('not_indexed' if not files else 'ambiguous' if len(files) != 1 or len(digests) > 1
              else 'hash_available' if digests else 'unverified')
    return dict(node=node_id, path=path, line=line, project_id=project,
                evidence=node.get('evidence'), revision=graph.get('revision'),
                file_id=files[0]['id'] if len(files) == 1 else None,
                sha256=next(iter(digests)) if status == 'hash_available' else None,
                status=status, limitation='Snapshot coordinates only; no proof of current working tree or runtime')


def read_source(graph, node_id, root):
    """Explicit local operation; reject symlinks, nonregular files and stale hashes."""
    if graph.get('analysis') not in SOURCE_ANALYSES or graph.get('projects'):
        raise ValueError('Local preview requires a single source project snapshot')
    location = source_location(graph, node_id)
    if location['status'] in {'not_indexed', 'ambiguous'}:
        raise ValueError('Source file is missing or ambiguous in snapshot')
    if not hasattr(os, 'O_NOFOLLOW') or os.open not in os.supports_dir_fd:
        raise ValueError('Secure local source preview unavailable on this platform')
    root = Path(root).expanduser().resolve(strict=True)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(root, flags | os.O_DIRECTORY)
    try:
        parts = location['path'].split('/')
        for part in parts[:-1]:
            child = os.open(part, flags | os.O_DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        file_fd = os.open(parts[-1], flags, dir_fd=fd)
        try:
            before = os.fstat(file_fd)
            if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_FILE:
                raise ValueError('Source is not a regular bounded file')
            with os.fdopen(os.dup(file_fd), 'rb') as stream:
                data = stream.read(MAX_FILE + 1)
            after = os.fstat(file_fd)
            if len(data) > MAX_FILE or (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError('Source changed during preview or exceeds size limit')
        finally:
            os.close(file_fd)
    finally:
        os.close(fd)
    actual = hashlib.sha256(data).hexdigest()
    if location['sha256'] and actual != location['sha256']:
        return dict(location, preview_status='changed', actual_sha256=actual)
    text = data.decode('utf-8-sig')
    if '\x00' in text:
        raise ValueError('Binary source preview refused')
    lines = text.split('\n')
    line = location['line']
    target = line if line is not None and line <= len(lines) else None
    start = max(1, (target or 1) - 20)
    end = min(len(lines), (target or 1) + 20)
    excerpt = '\n'.join(lines[start-1:end])
    if len(excerpt.encode('utf-8')) > MAX_EXCERPT:
        raise ValueError('Source excerpt exceeds size limit')
    return dict(location, preview_status='hash_match' if location['sha256'] else 'unverified',
                actual_sha256=actual, start_line=start, end_line=end, selected_line=target, text=excerpt)
