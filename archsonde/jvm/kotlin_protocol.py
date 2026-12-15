# SPDX-License-Identifier: GPL-3.0-only
"""Строгий протокол вывода Kotlin-адаптеров (K1 и FIR/K2)."""
import base64
import re
from archsonde.core.android_binder_parcel import parcel_fields
from archsonde.core.android_binder_reply import reply_fields
from archsonde.core.android_screen_protocol import screen_fields
from archsonde.jvm.kotlin_generic import parse_type_parameter_tag, class_parameter_bounds

FIELDS = {'diagnostic': 4, 'coverage': 3, 'class': 7, 'method': 10, 'call': 11, 'connection': 7, 'connection_class': 7, 'connection_scope': 8, 'binder_handler': 4, 'binder_return': 7, 'binder_client': 8, 'binder_transaction_handler': 4, 'binder_case': 6, 'screen_call': 14, 'screen_transaction': 14}
CALL_STATES = {'resolved', 'inferred', 'unresolved', 'unindexed_target',
               'resolved_external', 'inferred_external'}

CONNECTION_CALLBACK_NAMES = {'onServiceConnected','onServiceDisconnected','onBindingDied','onNullBinding'}
MAX_FIR_TYPE = 4096
MAX_FIR_PARAMETERS = 255
OWNER_HINT = re.compile(r'L(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z_][A-Za-z0-9_$]*;\Z')
EXPLICIT_NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]*\Z')


def _valid_type(value):
    return bool(value) and len(value) <= MAX_FIR_TYPE and not any(
        ord(ch) < 32 or ord(ch) == 127 for ch in value)


def fir_type_metadata(values, version):
    """Разбираем типизированный метод; старые записи не утверждают отсутствие receiver."""
    if not _valid_type(values[11]):
        raise ValueError('Invalid FIR return type')
    pairs = list(zip(values[12::2], values[13::2]))
    result = dict(kotlin_return_type=values[11], kotlin_value_parameters=[],
                  kotlin_type_evidence='fir_debug_rendering')
    shape = bool(pairs and pairs[0][1] == 'function_kind')
    if shape:
        value, _ = pairs.pop(0)
        if value not in {'regular', 'suspend'}:
            raise ValueError('Invalid FIR function kind')
        result.update(kotlin_is_suspend=value == 'suspend', kotlin_extension_receiver=None,
                      kotlin_context_types=[], kotlin_context_kind='receiver' if version == '1.9.0' else 'parameter')
    if shape and pairs and pairs[0][1] == 'mangling_scope':
        scope, _ = pairs.pop(0)
        if scope not in {'public_top_level_unannotated', 'public_member_unannotated',
                         'internal_top_level_unannotated', 'internal_member_unannotated',
                         'published_internal_top_level', 'published_internal_member'}:
            raise ValueError('Invalid FIR mangling scope')
        result['kotlin_mangling_scope'] = scope
    for tag, field, pattern in (
            ('owner_hint', 'kotlin_jvm_owner_hint', OWNER_HINT),
            ('explicit_jvm_name', 'kotlin_jvm_name_annotation', EXPLICIT_NAME)):
        if shape and pairs and pairs[0][1] == tag:
            value, _ = pairs.pop(0)
            if not _valid_type(value) or not pattern.fullmatch(value):
                raise ValueError('Invalid FIR JVM name or owner hint')
            result[field] = value
    if 'kotlin_mangling_scope' in result and 'kotlin_jvm_name_annotation' in result:
        raise ValueError('Contradictory FIR explicit name and mangling scope')
    if len(pairs) > MAX_FIR_PARAMETERS:
        raise ValueError('Too many FIR parameters')
    context_tag = 'context_receiver' if version == '1.9.0' else 'context_parameter'
    rank = -1
    for value, tag in pairs:
        parameter = parse_type_parameter_tag(tag)
        if parameter is not None:
            if not shape or rank != -1 or (value and not _valid_type(value)):
                raise ValueError('Invalid FIR type parameter bound or order')
            bounds = result.setdefault('kotlin_type_parameter_bounds', {})
            if parameter in bounds:
                raise ValueError('Duplicate FIR type parameter')
            bounds[parameter] = value
            continue
        order = {'extension_receiver': 0, context_tag: 1, 'value': 2, 'vararg': 2}.get(tag, -1)
        if not _valid_type(value) or order < 0 or order < rank or (order < 2 and not shape):
            raise ValueError('Invalid FIR parameter type or order')
        rank = order
        if tag == 'extension_receiver':
            if result['kotlin_extension_receiver'] is not None:
                raise ValueError('Duplicate FIR extension receiver')
            result['kotlin_extension_receiver'] = value
        elif tag == context_tag:
            result['kotlin_context_types'].append(value)
        else:
            result['kotlin_value_parameters'].append(dict(type=value, vararg=tag == 'vararg'))
    if 'kotlin_mangling_scope' in result and (result.get('kotlin_type_parameter_bounds') or result.get('kotlin_context_types')):
        raise ValueError('Contradictory FIR mangling scope')
    return result


def helper_records(stream, version, *, fir=False):
    """Диагностика, одна запись покрытия, объявления и вызовы — строго в этом порядке."""
    coverage = None
    has_errors = False
    for record in stream:
        values = [base64.b64decode(v, validate=True).decode('utf-8')
                  for v in record.rstrip('\n').split('\t')]
        kind = values[0]
        extended = fir and kind in {'class', 'method'} and len(values) == FIELDS[kind] + 1
        typed = fir and kind == 'method' and 12 <= len(values) <= 12 + 2 * (MAX_FIR_PARAMETERS + 1) and len(values) % 2 == 0
        class_shape = fir and kind == 'class' and (len(values) == 10 or
            11 <= len(values) <= 11 + 2 * MAX_FIR_PARAMETERS and len(values) % 2 == 1)
        client_code = fir and kind=='binder_client' and len(values) in {9,11,12}
        case_shape = fir and kind=='binder_case' and len(values) in {8,9}
        connection = kind == 'connection' and fir and 7 <= len(values) <= 15 and len(values)%2 == 1
        if kind not in FIELDS or (len(values) != FIELDS[kind] and not extended and not typed and not class_shape and not connection and not client_code and not case_shape):
            raise ValueError('Invalid Kotlin helper record')
        if kind == 'diagnostic':
            if coverage is not None:
                raise ValueError('Late Kotlin helper diagnostic')
            has_errors = True
        elif kind == 'coverage':
            if coverage is not None or values[1] not in {'clean', 'partial'}:
                raise ValueError('Invalid Kotlin helper coverage')
            if values[2] != version:
                raise ValueError('Unexpected Kotlin helper version')
            coverage = values[1]
            if coverage == 'clean' and has_errors:
                raise ValueError('Contradictory Kotlin helper coverage')
        else:
            if coverage is None:
                raise ValueError('Missing Kotlin helper coverage')
            if kind == 'call':
                status = values[6]
                if status not in CALL_STATES:
                    raise ValueError('Invalid Kotlin call status')
                if status in {'resolved', 'resolved_external'} and coverage != 'clean':
                    raise ValueError('Resolved Kotlin call in partial compiler output')
                if fir and (status.endswith('_external') or any(values[8:])):
                    raise ValueError('Unexpected FIR JVM identity')
            elif kind=='screen_transaction':
                if (not fir or coverage!='clean' or any(not _valid_type(v) for v in values[1:3])
                        or any(not v.isascii() or not v.isdecimal() or len(v)>9 for v in values[3:7])
                        or int(values[3])<=0 or not int(values[4])<int(values[6])<int(values[5])
                        or len(values[13])>640):
                    raise ValueError('Invalid FIR transaction record')
            elif kind=='screen_call':
                if (not fir or coverage!='clean' or any(not _valid_type(v) for v in values[1:3])
                        or any(not v.isascii() or not v.isdecimal() or len(v)>9 or str(int(v))!=v for v in values[3:6])
                        or int(values[3])<=0 or int(values[5])<=int(values[4])):
                    raise ValueError('Invalid FIR screen call location')
                screen_fields(*values[6:],fir=True)
            elif kind in {'binder_transaction_handler','binder_case'}:
                if (not fir or coverage!='clean' or any(not _valid_type(v) for v in values[1:3])
                        or any(not v.isascii() or not v.isdecimal() or len(v)>10 or str(int(v))!=v for v in values[3:6])
                        or int(values[3])<=0 or (kind=='binder_case' and not 1<=int(values[5])<=0x00ffffff)):
                    raise ValueError('Invalid FIR Binder transaction declaration')
                if case_shape:
                    shape=parcel_fields(*values[6:8])
                    if len(values)==9 and reply_fields(values[8]) and not shape:
                        raise ValueError('Reply shape requires request shape')
            elif kind == 'binder_client':
                if (not fir or coverage!='clean' or any(not _valid_type(v) for v in (values[1],values[3]))
                        or any(not v.isascii() or not v.isdecimal() or len(v)>10 or str(int(v))!=v
                               for v in values[4:6]) or int(values[4])<=0
                        or values[6] not in {'parameter_api','direct_cast','final_local_cast'}
                        or (values[6]=='parameter_api' and (values[2] or values[7]))
                        or (values[6]!='parameter_api' and (not _valid_type(values[2]) or not _valid_type(values[7])
                            or not re.fullmatch(r'(?:[A-Za-z_][A-Za-z0-9_]*/)*[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*',values[7])))):
                    raise ValueError('Invalid FIR Binder client call')
                if client_code and values[8] and (values[6]!='parameter_api' or not values[8].isascii()
                        or not values[8].isdecimal() or len(values[8])>8 or str(int(values[8]))!=values[8]
                        or not 1<=int(values[8])<=0x00ffffff):
                    raise ValueError('Invalid FIR Binder client transaction code')
                if len(values)>=11:
                    shape=parcel_fields(*values[9:11])
                    if shape and not values[8]:
                        raise ValueError('Parcel shape requires transaction code')
                    if len(values)==12 and reply_fields(values[11],client=True) and not shape:
                        raise ValueError('Reply shape requires request shape')
            elif kind == 'binder_handler':
                if (not fir or coverage!='clean' or any(not _valid_type(v) for v in values[1:3])
                        or not values[3].isascii() or not values[3].isdecimal() or len(values[3])>10
                        or str(int(values[3]))!=values[3] or int(values[3])<=0):
                    raise ValueError('Invalid FIR Binder handler')
            elif kind == 'binder_return':
                if (not fir or coverage!='clean' or any(not _valid_type(v) for v in (values[1],values[3]))
                        or any(not v.isascii() or not v.isdecimal() or len(v)>10 or str(int(v))!=v
                               for v in values[4:6]) or int(values[4])<=0
                        or values[6] not in {'null_literal','direct_new','final_field_new'}
                        or (values[6]=='null_literal' and values[2])
                        or (values[6]!='null_literal' and not _valid_type(values[2]))):
                    raise ValueError('Invalid FIR Binder return')
            elif kind == 'connection_scope':
                if (not fir or coverage!='clean' or values[6] not in {'bindService','unbindService'}
                        or any(not _valid_type(v) for v in values[1:4])
                        or any(not v.isascii() or not v.isdecimal() or len(v)>10 or str(int(v))!=v
                               for v in (values[4],values[5],values[7])) or int(values[4])<=0):
                    raise ValueError('Invalid FIR connection scope')
            elif kind == 'connection_class':
                if (not fir or coverage!='clean' or not values[1].startswith('kt-anonymous:')
                        or values[2]!='ServiceConnection (anonymous)' or not _valid_type(values[3])
                        or not values[4].isascii() or not values[4].isdecimal() or len(values[4])>10 or int(values[4])<=0
                        or not _valid_type(values[5]) or values[6]):
                    raise ValueError('Invalid FIR anonymous connection class')
            elif kind == 'connection':
                if (not connection or coverage != 'clean' or values[6] not in {'bindService','unbindService'}
                        or (values[6]=='unbindService' and len(values)!=7)
                        or any(not _valid_type(v) for v in values[1:4])
                        or any(not v.isascii() or not v.isdecimal() or len(v)>10 for v in values[4:6])
                        or int(values[4])<=0 or any(not _valid_type(v) for v in values[7::2])
                        or len(set(values[7::2]))!=len(values[7::2])
                        or len(set(values[8::2]))!=len(values[8::2])
                        or not set(values[8::2]) <= CONNECTION_CALLBACK_NAMES):
                    raise ValueError('Invalid FIR connection record')
            elif fir and any(values[6:FIELDS[kind]]):
                raise ValueError('Unexpected FIR JVM identity')
        if extended or typed or class_shape:
            name = values[FIELDS[kind]]
            if not name or len(name) > 4096 or any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
                raise ValueError('Invalid FIR qualified symbol name')
        if class_shape:
            shapes = {'reference', 'unsupported'} if len(values) == 10 else {'reference', 'generic_reference', 'unsupported', 'value_class'}
            if coverage != 'clean' or not _valid_type(values[8]) or values[9] not in shapes:
                raise ValueError('Invalid FIR class shape')
            if len(values) >= 11:
                count = values[10]
                if (not count.isascii() or not count.isdecimal() or len(count) > 3
                        or str(int(count)) != count or int(count) > MAX_FIR_PARAMETERS
                        or (values[9] == 'reference' and int(count) != 0)
                        or (values[9] == 'generic_reference' and int(count) == 0)):
                    raise ValueError('Invalid FIR class type parameter count')
                if values[9] == 'value_class':
                    if count != '0' or len(values) != 13 or values[12] != 'value_underlying' or not _valid_type(values[11]):
                        raise ValueError('Invalid FIR value class shape')
                else:
                    class_parameter_bounds(values)
        if typed:
            if coverage != 'clean':
                raise ValueError('Invalid FIR type coverage')
            fir_type_metadata(values, version)
        yield values
    if coverage is None:
        raise ValueError('Missing Kotlin helper coverage')
