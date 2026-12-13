# SPDX-License-Identifier: GPL-3.0-only
"""Отпечатки входных снимков, не аттестация происхождения сборки."""
import hashlib
import json
import re

SHA256 = re.compile(r'[0-9a-f]{64}\Z')


def _digest(value):
    """Порядок массивов значим, порядок ключей объектов — нет."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                     separators=(',', ':')).encode('ascii')).hexdigest()


def _valid_hash(value):
    return isinstance(value, str) and SHA256.fullmatch(value) is not None


def _file_set(nodes, kind, *, kotlin_only=False):
    records = []
    for node in nodes:
        if node.get('kind') != kind:
            continue
        path = node.get('path')
        if kotlin_only and (not isinstance(path, str) or not path.endswith('.kt')):
            continue
        records.append((path, node.get('sha256')))
    valid = [(path, sha) for path, sha in records
             if isinstance(path, str) and path and _valid_hash(sha)]
    unique = len({path for path, _ in valid}) == len(valid)
    return dict(count=len(records), hashed_count=len(valid),
                sha256=_digest(sorted(valid)) if records and len(valid) == len(records) and unique else None)


def provenance(source, binary):
    """Хеши относятся только к предоставленным снимкам и заявленным метаданным."""
    artifact = binary.get('artifact_sha256')
    return dict(source_graph_sha256=_digest(source), binary_graph_sha256=_digest(binary),
                binary_artifact_sha256=artifact if _valid_hash(artifact) else None,
                kotlin_files=_file_set(source['nodes'], 'file', kotlin_only=True),
                dex_entries=_file_set(binary['nodes'], 'dex'),
                source_build_verified=False,
                hash_evidence='snapshot_metadata_not_build_attestation')
