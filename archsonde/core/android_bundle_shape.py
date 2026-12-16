# SPDX-License-Identifier: GPL-3.0-only
"""Bounded Bundle key/type evidence, including one nested level."""
import re

BUNDLE_TYPES=frozenset({'string','int','long','float','double','boolean','byte','short','char','string_array','int_array','long_array','float_array','double_array','boolean_array','byte_array','short_array','char_array'})
MAX_KEYS=8  # total keys, including keys that contain another Bundle
MAX_KEY_CHARS=64
MAX_BUNDLE_DEPTH=2  # outer envelope plus one nested envelope
MAX_BUNDLE_OP_CHARS=8+MAX_KEYS*(MAX_KEY_CHARS+max(max(map(len,BUNDLE_TYPES)),8)+2)
KEY=re.compile(r'[A-Za-z0-9_.$-]{1,64}')
FIELD=re.compile(r'([A-Za-z0-9_.$-]{1,64}):')
TYPED_OBJECT=re.compile(r'typed_object\[(L[A-Za-z_$][A-Za-z0-9_$]*(?:/[A-Za-z_$][A-Za-z0-9_$]*)*;)\]')


def typed_object(op):
    match=TYPED_OBJECT.fullmatch(op) if isinstance(op,str) and len(op)<=269 else None
    return match[1] if match and len(match[1])<=255 else None


def bundle_fields(op):
    """None = opaque envelope; dict = canonical bounded evidence (nested dicts)."""
    if op=='bundle':
        return None
    if not isinstance(op,str) or len(op)>MAX_BUNDLE_OP_CHARS:
        raise ValueError('Invalid Bundle operation')
    count=0
    def parse(pos,depth):
        nonlocal count
        if depth>MAX_BUNDLE_DEPTH or not op.startswith('bundle[',pos):
            raise ValueError('Invalid Bundle depth or operation')
        pos+=7;fields={};previous=None
        if op[pos:pos+1]==']':return fields,pos+1
        while True:
            match=FIELD.match(op,pos)
            if not match:raise ValueError('Invalid Bundle key')
            key=match[1];pos=match.end();count+=1
            if count>MAX_KEYS or (previous is not None and key<=previous):
                raise ValueError('Invalid Bundle key order or budget')
            previous=key
            if op.startswith('bundle[',pos):
                kind,pos=parse(pos,depth+1)
            else:
                end=pos
                while end<len(op) and op[end] not in ';]':end+=1
                kind=op[pos:end];pos=end
                if kind not in BUNDLE_TYPES:raise ValueError('Invalid Bundle type')
            fields[key]=kind
            sep=op[pos:pos+1];pos+=1
            if sep==']':return fields,pos
            if sep!=';':raise ValueError('Invalid Bundle separator')
    fields,end=parse(0,1)
    if end!=len(op):raise ValueError('Trailing Bundle content')
    return fields


def valid_shape_op(op,allowed):
    if op in allowed:return op!='typed_object'
    if 'typed_object' in allowed and typed_object(op):return True
    if 'bundle' not in allowed or not op.startswith('bundle['):return False
    try:
        bundle_fields(op)
        return True
    except ValueError:
        return False


def subset(writer,reader):
    """Every consumed key must exist at the same level with the same type."""
    for key,kind in reader.items():
        if key not in writer:return False
        value=writer[key]
        if isinstance(kind,dict):
            if not isinstance(value,dict) or not subset(value,kind):return False
        elif value!=kind:return False
    return True


def compare_shapes(writer,reader):
    """Compare positional Parcel operations; Bundle readers may consume a subset."""
    w=writer.split(',');r=reader.split(',')
    if len(w)!=len(r):return 'sequence_mismatch'
    partial=False
    for left,right in zip(w,r):
        a_type=typed_object(left);b_type=typed_object(right)
        if a_type or b_type:
            if a_type!=b_type:return 'sequence_mismatch'
            # Совпадение класса не подтверждает writeToParcel/createFromParcel.
            partial=True;continue
        if left==right:continue
        if not ((left=='bundle' or left.startswith('bundle[')) and
                (right=='bundle' or right.startswith('bundle['))):
            return 'sequence_mismatch'
        a=bundle_fields(left);b=bundle_fields(right)
        if a is None or b is None:partial=True
        elif not subset(a,b):return 'sequence_mismatch'
    return 'partial_evidence' if partial else 'matching_sequence'
