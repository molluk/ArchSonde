# SPDX-License-Identifier: GPL-3.0-only
"""Кандидаты соответствия чистого K2-графа декларациям JVM/DEX."""
from collections import defaultdict
import re
from archsonde.core.correlation_provenance import provenance
from archsonde.core.mapping_candidates import mapping_index

OWNER = re.compile(r'L(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z_][A-Za-z0-9_$]*;\Z')
NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_$-]*\Z')
TYPE = r'\[*(?:[ZBSCIJFD]|L[^;\[.()\s]+;)'
SIGNATURE = re.compile(r'\((?:' + TYPE + r')*\)(?:V|' + TYPE + r')\Z')
NAME_EVIDENCE = {'fir_explicit_jvm_name', 'fir_top_level_value_mangling', 'fir_member_value_mangling',
                 'fir_internal_top_level_name', 'fir_published_api_name', 'fir_internal_gradle_literal_module',
                 'fir_ordinary_public_name'}
SIGNATURE_EVIDENCE = {'fir_builtin_projection', 'fir_source_class_projection',
                      'fir_generic_erasure_projection', 'fir_value_class_projection'}


def _excluded_reason(node):
    if node.get('jvm_identity_evidence'):
        return 'existing_identity'
    if node.get('kotlin_type_evidence') != 'fir_debug_rendering':
        return 'missing_fir_types'
    if not node.get('jvm_signature_candidate'):
        return 'missing_signature'
    if not node.get('jvm_owner_candidate'):
        return 'missing_owner'
    if not node.get('jvm_name_candidate'):
        return 'missing_name'
    return 'unsupported_candidate_evidence_or_format'


def _key(node):
    if (node.get('kind') != 'method' or node.get('kotlin_type_evidence') != 'fir_debug_rendering'
            or node.get('jvm_owner_candidate_evidence') != 'fir_declared_owner_projection'
            or node.get('jvm_name_candidate_evidence') not in NAME_EVIDENCE
            or node.get('jvm_signature_candidate_evidence') not in SIGNATURE_EVIDENCE
            or node.get('jvm_identity_evidence')):
        return None
    fields = tuple(node.get(k) for k in ('jvm_owner_candidate', 'jvm_name_candidate', 'jvm_signature_candidate'))
    if not all(isinstance(v, str) and 0 < len(v) <= 4096 for v in fields):
        return None
    if not all(pattern.fullmatch(v) for pattern, v in zip((OWNER, NAME, SIGNATURE), fields)):
        return None
    return ('jvm_method', *fields)


def correlate_k2(source, binary, binary_groups, *, source_side):
    """Дополнительная секция compare; не добавляет identity/call-рёбра.

    binary_groups уже проверены общим индексатором compare. Сопоставляются
    по остаточным объявлениям или явно аннотированным алиасам mapping.
    """
    if (source.get('analysis') != 'kotlin_source' or source.get('compiler_clean') is not True
            or source.get('compiler_version') != '2.2.20'
            or source.get('compiler_frontend') != 'k2_2_2_20_preview'
            or source.get('diagnostics') or binary.get('analysis') not in {'jvm_binary', 'android_binary'}):
        return None
    source_groups = defaultdict(list)
    binary_nodes = {n['id']: n for n in binary['nodes']}
    excluded = defaultdict(int)
    source_methods = 0
    for node in source['nodes']:
        if node.get('kind') != 'method':
            continue
        source_methods += 1
        key = _key(node)
        if key is None:
            excluded[_excluded_reason(node)] += 1
        if key is not None:
            source_groups[key].append({k: node[k] for k in (
                'id', 'kind', 'name', 'path', 'jvm_owner_candidate', 'jvm_name_candidate',
                'jvm_signature_candidate', 'jvm_name_candidate_evidence') if k in node})
    mapped = 'mapping' in binary
    alias_owners, alias_methods, alias_ambiguous = (mapping_index(binary, binary_groups, OWNER, NAME, SIGNATURE)
                                                    if mapped else ({}, {}, set()))
    rows = []
    counts = dict(candidate_match=0, ambiguous=0, candidate_unmatched=0)
    method_counts = dict(candidate_match=0, ambiguous=0, candidate_unmatched=0)
    for key, candidates in sorted(source_groups.items()):
        declarations = (alias_methods if mapped else binary_groups).get(key, [])
        owners = (alias_owners if mapped else binary_groups).get(('jvm_class', key[1]), [])
        if len(candidates) > 1 or len(owners) > 1 or len(declarations) > 1 or key in alias_ambiguous:
            status, reason = 'ambiguous', 'duplicate_source_or_binary_identity'
        elif not declarations or len(owners) != 1:
            status, reason = 'candidate_unmatched', 'declaration_not_indexed'
        else:
            flags = binary_nodes[declarations[0]['id']].get('access')
            if type(flags) is not int or flags < 0 or flags & 0x1040:
                status, reason = 'candidate_unmatched', 'synthetic_bridge_or_unknown_access'
            else:
                status, reason = 'candidate_match', ('mapping_original_identity_match' if mapped else 'owner_name_descriptor_match')
        counts[status] += 1
        method_counts[status] += len(candidates)
        a = sorted(candidates, key=lambda n: n['id'])
        b = sorted(declarations, key=lambda n: n['id'])
        rows.append(dict(identity=list(key), status=status, resolution=reason,
                         left=a if source_side == 'left' else b, right=b if source_side == 'left' else a))
    skipped = sum(d.get('kind') in {'class_skipped', 'dex_skipped', 'dex_budget_exceeded'}
                  for d in binary.get('diagnostics', []))
    coverage = dict(source_methods=source_methods, projected_methods=sum(method_counts.values()),
                    matched_methods=method_counts['candidate_match'], ambiguous_methods=method_counts['ambiguous'],
                    unmatched_methods=method_counts['candidate_unmatched'], unprojected_methods=sum(excluded.values()),
                    unprojected_reasons=dict(sorted(excluded.items())),
                    binary_declaration_skip_diagnostics=skipped,
                    binary_declaration_coverage='known_skips' if skipped else 'no_known_skips')
    return dict(source_side=source_side, binary_analysis=binary['analysis'], build_verified=False,
                coverage=coverage, provenance=provenance(source, binary),
                identity_mode='mapping_aliases' if mapped else 'residual',
                **({'mapping_sha256': binary['mapping']['sha256'],
                    'mapping_unsupported_metadata': binary['mapping']['unsupported_metadata']} if mapped else {}),
                counts=counts, rows=rows,
                limitations=['FIR candidates only; matching binary declaration does not prove source/build correspondence',
                             'Synthetic and bridge methods excluded; no runtime links',
                             'Mapped graphs use only explicit supported aliases; no residual fallback or verified mapping/build pair',
                             'Unmatched means not found in the selected graph, not deleted'])
