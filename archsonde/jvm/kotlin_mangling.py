# SPDX-License-Identifier: GPL-3.0-only
"""Кандидат имени top-level функции по современной JVM-схеме value-class mangling."""
import base64
import hashlib
import re
from archsonde.jvm.kotlin_type_mapper import type_descriptor

NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]*\Z')


def mangled_name_candidate(meta, *, values, classes=None, generic_classes=None):
    """Только явно допущенные FIR функции; не JVM-идентичность и не основание для связей."""
    name = meta.get('name')
    if (meta.get('kotlin_mangling_scope') != 'public_top_level_unannotated'
            or not isinstance(name, str) or not NAME.fullmatch(name)
            or meta.get('kotlin_type_evidence') != 'fir_debug_rendering'
            or type(meta.get('kotlin_is_suspend')) is not bool
            or meta.get('kotlin_context_types') != []
            or meta.get('kotlin_type_parameter_bounds')
            or 'kotlin_extension_receiver' not in meta
            or meta.get('jvm_signature_candidate_evidence') != 'fir_value_class_projection'):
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
    fragments = []
    has_value = False
    for typ in types:
        if not isinstance(typ, str) or not type_descriptor(typ, values=values, classes=classes,
                                                          generic_classes=generic_classes):
            return None
        key = typ.removesuffix('?')
        if key in values:
            has_value = True
            fragments.append('L'+key.replace('/', '.')+('?' if typ.endswith('?') else '')+';')
        else:
            fragments.append('_')
    if not has_value:
        return None
    if meta['kotlin_is_suspend']:
        fragments.append('_')
    # Kotlin ABI uses the first five MD5 bytes, URL-safe base64 without padding.
    suffix = base64.urlsafe_b64encode(hashlib.md5(''.join(fragments).encode('utf-8'),
                                                usedforsecurity=False).digest()[:5]).decode('ascii').rstrip('=')
    return name+'-'+suffix
