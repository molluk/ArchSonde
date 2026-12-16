# SPDX-License-Identifier: GPL-3.0-only
"""Compare bounded Parcel request shapes, never claim runtime wire compatibility."""
import re
from archsonde.core.android_bundle_shape import MAX_BUNDLE_OP_CHARS, valid_shape_op, compare_shapes

FRONTENDS={'javac','kotlin_fir_1_9_experimental','kotlin_k2_2_2_20_preview'}
SEQUENCE='android_binder_parcel_sequence'
TOKEN='android_binder_parcel_token'
VALUE_OPS=frozenset({'int','string','long','float','double','boolean','int_array','long_array','float_array','double_array','boolean_array','byte_array','char_array','string_array','bundle','typed_object'})
MAX_SHAPE_OPS=32
MAX_SEQUENCE_CHARS=MAX_SHAPE_OPS*(MAX_BUNDLE_OP_CHARS+1)-1
PARCEL_STATUSES=('not_linked','no_transaction_candidates','no_parcel_evidence','partial_evidence',
                 'match_candidates','mismatch_candidates')


def parcel_fields(sequence,token):
    if not isinstance(sequence,str) or not isinstance(token,str):
        raise ValueError('Invalid Parcel shape type')
    if not sequence and not token:return {}
    if len(sequence)>MAX_SEQUENCE_CHARS:raise ValueError('Parcel sequence too long')
    ops=[] if sequence=='-' else sequence.split(',')
    if (len(ops)>MAX_SHAPE_OPS or any(not valid_shape_op(op,VALUE_OPS|{'token'}) for op in ops)
            or ('token' in ops and (ops[0]!='token' or ops.count('token')!=1))
            or (bool(token)!=('token' in ops)) or (token and not re.fullmatch(r'[A-Za-z0-9_.$]{1,255}',token))):
        raise ValueError('Invalid Parcel shape')
    return {SEQUENCE:sequence,TOKEN:token}


def evidence(record):
    if SEQUENCE not in record and TOKEN not in record:return {}
    if SEQUENCE not in record or TOKEN not in record or not record[SEQUENCE]:
        raise ValueError('Incomplete Parcel shape')
    return parcel_fields(record[SEQUENCE],record[TOKEN])


def compare_parcel(site,raw,case,label):
    key='android_binder_parcel_status'
    if raw.get('analyzer') not in FRONTENDS or case.get('analyzer') not in FRONTENDS:
        return {key:'unsupported_frontend'}
    try:
        client=evidence(site);server=evidence(case)
        if client!=evidence(raw) or server!=evidence(label):raise ValueError('Parcel provenance mismatch')
    except ValueError:
        return {key:'unverified_evidence'}
    result={}
    for prefix,shape in (('client',client),('server',server)):
        if shape:
            result['android_binder_parcel_'+prefix+'_sequence']=shape[SEQUENCE]
            result['android_binder_parcel_'+prefix+'_token']=shape[TOKEN]
    if not client or not server:
        status='partial_evidence' if client or server else 'no_parcel_evidence'
    elif client[TOKEN]!=server[TOKEN]:status='token_mismatch'
    else:status=compare_shapes(client[SEQUENCE],server[SEQUENCE])
    return {key:status,**result}


def parcel_summary(transaction_status,comparisons):
    matched=sum(s=='matching_sequence' for s in comparisons)
    mismatched=sum(s in {'token_mismatch','sequence_mismatch'} for s in comparisons)
    if not comparisons:status='no_transaction_candidates'
    elif mismatched:status='mismatch_candidates'
    elif matched==len(comparisons) and transaction_status=='transaction_candidates':status='match_candidates'
    elif matched or any(s in {'partial_evidence','unverified_evidence'} for s in comparisons):status='partial_evidence'
    else:status='no_parcel_evidence'
    return dict(android_binder_parcel_status=status,android_binder_parcel_match_count=matched,
                android_binder_parcel_mismatch_count=mismatched)
