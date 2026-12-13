# SPDX-License-Identifier: GPL-3.0-only
"""Кандидаты JVM-имён по современной схеме value-class mangling."""
import base64
import hashlib
import re
from archsonde.jvm.kotlin_type_mapper import type_descriptor

NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]*\Z')
TOP_LEVEL = {'public_top_level_unannotated', 'internal_top_level_unannotated', 'published_internal_top_level'}
MEMBER = {'public_member_unannotated', 'internal_member_unannotated', 'published_internal_member'}
SCOPES = TOP_LEVEL | MEMBER


def _name_base(meta, *, values, classes=None, generic_classes=None):
    """Имя без суффикса модуля; None при неполном подтверждении формы."""
    name = meta.get('name')
    scope = meta.get('kotlin_mangling_scope')
    if (scope not in SCOPES or not isinstance(name, str) or not NAME.fullmatch(name)
            or meta.get('kotlin_type_evidence') != 'fir_debug_rendering'
            or type(meta.get('kotlin_is_suspend')) is not bool
            or meta.get('kotlin_context_types') != []
            or meta.get('kotlin_type_parameter_bounds') or meta.get('kotlin_inherited_type_parameter_bounds')
            or 'kotlin_extension_receiver' not in meta
            or not meta.get('jvm_signature_candidate_evidence')):
        return None
    parameters = meta.get('kotlin_value_parameters')
    if not isinstance(parameters, list) or len(parameters) > 255:
        return None
    receiver = meta['kotlin_extension_receiver']
    types = [] if receiver is None else [receiver]
    for param in parameters:
        if not isinstance(param, dict) or param.get('vararg') is not False:
            return None
        types.append(param.get('type'))

    def fragment(typ):
        if not isinstance(typ, str) or not type_descriptor(typ, values=values, classes=classes,
                                                          generic_classes=generic_classes):
            return None
        key = typ.removesuffix('?')
        if key in values:
            return 'L'+key.replace('/', '.')+('?' if typ.endswith('?') else '')+';'
        return '_'

    fragments = [fragment(typ) for typ in types]
    if any(f is None for f in fragments):
        return None
    has_value = any(f != '_' for f in fragments)
    return_fragment = None
    if scope in MEMBER:
        return_fragment = fragment(meta.get('kotlin_return_type'))
        if return_fragment is None:
            return None
        if return_fragment == '_':
            return_fragment = None
    if not has_value and return_fragment is None:
        return name
    if meta.get('jvm_signature_candidate_evidence') != 'fir_value_class_projection':
        return None
    if meta['kotlin_is_suspend']:
        fragments.append('_')
    material = ''.join(fragments)
    if return_fragment is not None:
        material += ':'+return_fragment
    # Kotlin ABI uses the first five MD5 bytes, URL-safe base64 without padding.
    suffix = base64.urlsafe_b64encode(hashlib.md5(material.encode('utf-8'),
                                                usedforsecurity=False).digest()[:5]).decode('ascii').rstrip('=')
    return name+'-'+suffix


def mangled_name_candidate(meta, *, values, classes=None, generic_classes=None):
    """Только полное имя в пределах поддерживаемой формы, без суффикса неизвестного модуля."""
    scope = meta.get('kotlin_mangling_scope')
    if scope == 'internal_member_unannotated':
        return None
    base = _name_base(meta, values=values, classes=classes, generic_classes=generic_classes)
    if base == meta.get('name') and scope not in {'internal_top_level_unannotated', 'published_internal_member', 'published_internal_top_level'}:
        return None
    return base


def internal_member_base_candidate(meta, *, values, classes=None, generic_classes=None):
    """Не полное имя JVM: реальный module suffix пока не подтверждён."""
    if meta.get('kotlin_mangling_scope') != 'internal_member_unannotated':
        return None
    return _name_base(meta, values=values, classes=classes, generic_classes=generic_classes)

def ordinary_name_candidate(meta, *, values, classes=None, generic_classes=None):
    """Обычное имя публичной функции, только когда ABI не требует манглинга."""
    if meta.get('kotlin_mangling_scope') not in {'public_top_level_unannotated', 'public_member_unannotated'}:
        return None
    base = _name_base(meta, values=values, classes=classes, generic_classes=generic_classes)
    return base if base == meta.get('name') else None
