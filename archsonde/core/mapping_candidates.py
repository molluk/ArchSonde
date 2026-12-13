# SPDX-License-Identifier: GPL-3.0-only
"""Индекс исходных имён из уже аннотированного бинарного графа."""
from collections import defaultdict
from archsonde.core.correlation_provenance import _valid_hash


def mapping_index(binary, groups, owner_pattern, name_pattern, signature_pattern):
    """Не подменяем остаточные идентичности и не угадываем отсутствующие алиасы."""
    metadata = binary.get('mapping')
    if not isinstance(metadata, dict) or not all(_valid_hash(metadata.get(k)) for k in ('sha256', 'graph_sha256')) or metadata.get('build_verified') is not False or type(metadata.get('unsupported_metadata')) is not bool:
        raise ValueError('Invalid mapping metadata')
    owners, methods, ambiguous = defaultdict(list), defaultdict(list), set()
    nodes = {n['id']: n for n in binary['nodes']}
    if metadata['unsupported_metadata']:
        return owners, methods, ambiguous

    def valid(pattern, value):
        return isinstance(value, str) and 0 < len(value) <= 4096 and pattern.fullmatch(value)

    for key, declarations in groups.items():
        if key[0] != 'jvm_class':
            continue
        for view in declarations:
            node = nodes[view['id']]
            original = node.get('original_descriptor')
            if node.get('mapping_evidence') == 'unverified_mapping_candidate' and valid(owner_pattern, original):
                owners[('jvm_class', original)].append(view)
    for key, declarations in groups.items():
        if key[0] != 'jvm_method':
            continue
        residual_owners = groups.get(('jvm_class', key[1]), [])
        if len(residual_owners) != 1:
            continue
        owner = nodes[residual_owners[0]['id']]
        original = owner.get('original_descriptor')
        if owner.get('mapping_evidence') != 'unverified_mapping_candidate' or not valid(owner_pattern, original):
            continue
        for view in declarations:
            node = nodes[view['id']]
            name, sig = node.get('original_name'), node.get('original_signature')
            if (node.get('mapping_evidence') != 'unverified_mapping_candidate'
                    or not valid(name_pattern, name) or not valid(signature_pattern, sig)):
                continue
            original_key = ('jvm_method', original, name, sig)
            methods[original_key].append(dict(view, original_descriptor=original, original_name=name,
                                              original_signature=sig, residual_identity=list(key)))
            if len(declarations) != 1:
                ambiguous.add(original_key)
    return owners, methods, ambiguous
