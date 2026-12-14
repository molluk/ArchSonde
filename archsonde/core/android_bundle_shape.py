# SPDX-License-Identifier: GPL-3.0-only
"""Bounded flat Bundle key/type evidence attached to one Parcel operation."""
import re

BUNDLE_TYPES=frozenset({'string','int','long','float','double','boolean','byte','short','char','string_array','int_array','long_array','float_array','double_array','boolean_array','byte_array','short_array','char_array'})
MAX_KEYS=8
MAX_KEY_CHARS=64
MAX_BUNDLE_OP_CHARS=8+MAX_KEYS*(MAX_KEY_CHARS+max(map(len,BUNDLE_TYPES))+2)
KEY=re.compile(r'[A-Za-z0-9_.$-]{1,64}')


def bundle_fields(op):
    """None = opaque envelope; dict = canonical, bounded flat evidence."""
    if op=='bundle':
        return None
    if not op.startswith('bundle[') or not op.endswith(']') or len(op)>MAX_BUNDLE_OP_CHARS:
        raise ValueError('Invalid Bundle operation')
    body=op[7:-1]
    fields={}
    if body:
        for field in body.split(';'):
            key,sep,kind=field.partition(':')
            if not sep or not KEY.fullmatch(key) or kind not in BUNDLE_TYPES or key in fields:
                raise ValueError('Invalid Bundle key/type')
            fields[key]=kind
    if len(fields)>MAX_KEYS or list(fields)!=sorted(fields):
        raise ValueError('Invalid Bundle key order or budget')
    return fields


def valid_shape_op(op,allowed):
    if op in allowed:
        return True
    if 'bundle' not in allowed or not op.startswith('bundle['):
        return False
    try:
        bundle_fields(op)
        return True
    except ValueError:
        return False


def compare_shapes(writer,reader):
    """Compare positional Parcel operations; Bundle readers may consume a subset."""
    w=writer.split(',');r=reader.split(',')
    if len(w)!=len(r):
        return 'sequence_mismatch'
    partial=False
    for left,right in zip(w,r):
        if left==right:
            continue
        if not ((left=='bundle' or left.startswith('bundle[')) and
                (right=='bundle' or right.startswith('bundle['))):
            return 'sequence_mismatch'
        a=bundle_fields(left);b=bundle_fields(right)
        if a is None or b is None:
            partial=True
        elif any(a.get(key)!=kind for key,kind in b.items()):
            return 'sequence_mismatch'
    return 'partial_evidence' if partial else 'matching_sequence'
