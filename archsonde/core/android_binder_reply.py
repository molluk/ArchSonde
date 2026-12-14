# SPDX-License-Identifier: GPL-3.0-only
"""Bounded reply sequence evidence, independent of the request shape."""

from archsonde.core.android_bundle_shape import valid_shape_op, compare_shapes
from archsonde.core.android_binder_parcel import FRONTENDS, VALUE_OPS, MAX_SHAPE_OPS, MAX_SEQUENCE_CHARS

REPLY='android_binder_reply_sequence'
REPLY_STATUSES=('not_linked','no_transaction_candidates','no_reply_evidence','partial_evidence',
                'not_requested','match_candidates','mismatch_candidates')


def reply_fields(sequence,*,client=False):
    if not isinstance(sequence,str):raise ValueError('Invalid reply shape type')
    if not sequence:return {}
    if sequence=='none' and client:return {REPLY:sequence}
    if len(sequence)>MAX_SEQUENCE_CHARS:raise ValueError('Reply sequence too long')
    ops=[] if sequence=='-' else sequence.split(',')
    if (len(ops)>MAX_SHAPE_OPS or any(not valid_shape_op(op,VALUE_OPS|{'exception'}) for op in ops)
            or ('exception' in ops and (ops[0]!='exception' or ops.count('exception')!=1))):
        raise ValueError('Invalid reply sequence')
    return {REPLY:sequence}


def evidence(record,client=False):
    if REPLY not in record:return {}
    if record.get('analyzer') not in FRONTENDS|{'workspace_android_binder_client'} or not record[REPLY]:
        raise ValueError('Invalid reply provenance')
    return reply_fields(record[REPLY],client=client)


def compare_reply(site,raw,case,label):
    key='android_binder_reply_status'
    try:
        if (raw.get('analyzer') not in FRONTENDS or case.get('analyzer') not in FRONTENDS
                or label.get('analyzer')!=case.get('analyzer') or site.get('analyzer')!='workspace_android_binder_client'):
            raise ValueError('Invalid reply endpoints')
        client=evidence(site,True);server=evidence(case)
        if client!=evidence(raw,True) or server!=evidence(label):raise ValueError('Reply provenance mismatch')
    except ValueError:return {key:'unverified_evidence'}
    c=client.get(REPLY);s=server.get(REPLY);result={}
    if c is not None:result['android_binder_reply_client_sequence']=c
    if s is not None:result['android_binder_reply_server_sequence']=s
    if c=='none':status='no_reply_requested'
    elif c is None or s is None:status='partial_evidence' if c is not None or s is not None else 'no_reply_evidence'
    else:status=compare_shapes(s,c)
    return {key:status,**result}


def reply_summary(transaction_status,comparisons):
    matched=comparisons.count('matching_sequence');mismatched=comparisons.count('sequence_mismatch')
    absent=comparisons.count('no_reply_requested')
    if not comparisons:status='no_transaction_candidates'
    elif mismatched:status='mismatch_candidates'
    elif transaction_status=='transaction_candidates' and absent==len(comparisons):status='not_requested'
    elif transaction_status=='transaction_candidates' and matched and matched+absent==len(comparisons):status='match_candidates'
    elif matched or absent or any(s in {'partial_evidence','unverified_evidence'} for s in comparisons):status='partial_evidence'
    else:status='no_reply_evidence'
    return dict(android_binder_reply_status=status,android_binder_reply_match_count=matched,
                android_binder_reply_mismatch_count=mismatched)
