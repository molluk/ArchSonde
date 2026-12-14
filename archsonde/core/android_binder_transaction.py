# SPDX-License-Identifier: GPL-3.0-only
"""Static user transaction-code candidates, not remote invocation proof."""
from collections import Counter, defaultdict
from archsonde.core.android_chain import class_descriptor
from archsonde.core.android_binder_parcel import compare_parcel, parcel_summary
from archsonde.core.android_binder_reply import compare_reply, reply_summary

FIR={'kotlin_fir_1_9_experimental','kotlin_k2_2_2_20_preview'}
TRANSACT_SIGNATURE='(ILandroid/os/Parcel;Landroid/os/Parcel;I)Z'
TRANSACTION_STATUSES=('not_linked','unverified_client','no_transaction_calls','no_constant_code',
                      'unverified_server','no_case_evidence','unverified_case','ambiguous_case',
                      'unmatched_code','budget_exceeded','partial_candidates','transaction_candidates')


def valid_code(value):
    return type(value) is int and 1<=value<=0x00ffffff


def valid_site(edge):
    return (isinstance(edge.get('path'),str) and bool(edge['path'])
            and type(edge.get('line')) is int and edge['line']>0
            and type(edge.get('offset')) is int and edge['offset']>=0)


def attach_binder_transactions(graph,max_edges=100000):
    nodes={n['id']:dict(n) for n in graph['nodes']}
    edges=list(graph['edges'])
    clients,servers,children,callbacks,raw=(defaultdict(list) for _ in range(5))
    for e in edges:
        kind=e['kind']
        if kind=='interaction_android_binder_client_call':clients[e['source']].append(e)
        elif kind=='interaction_android_binder_return':servers[e['source']].append(e)
        elif kind=='contains':children[e['source']].append(e)
        elif kind=='interaction_android_connection_callback' and nodes[e['target']].get('name')=='onServiceConnected':callbacks[e['source']].append(e)
        elif kind=='android_binder_client_call':
            raw[(e['source'],e['target'],e.get('path'),e.get('line'),e.get('offset'))].append(e)

    def transaction_api(target):
        if target.get('analyzer') in FIR:
            return (target.get('kind')=='method_reference' and target.get('name')=='android.os.IBinder.transact'
                    and not target.get('jvm_identity_evidence') and not target.get('jvm_descriptor'))
        return (target.get('kind')=='method_reference' and target.get('analyzer')=='javac'
                and target.get('jvm_identity_evidence')=='javac_exact' and target.get('jvm_descriptor')=='Landroid/os/IBinder;'
                and target.get('jvm_name')=='transact' and target.get('jvm_signature')==TRANSACT_SIGNATURE)

    def candidates(n):
        sites=clients[n['id']]
        if n.get('android_binder_client_status')!='client_call_candidates' or len(sites)!=n.get('android_binder_client_call_count'):
            return 'unverified_client',[]
        tx=[e for e in sites if e.get('android_binder_client_mode')=='parameter_api'
            and (transaction_api(nodes[e['target']]) or nodes[e['target']].get('name')=='android.os.IBinder.transact')]
        if not tx:return 'no_transaction_calls',[]
        cs=callbacks[n['id']]
        if len(cs)!=1:return 'unverified_client',[]
        cb=nodes[cs[0]['target']]
        analyzer=cb.get('analyzer');fir=analyzer in FIR
        if (analyzer not in FIR|{'javac'} or cb.get('project_id')!=n.get('project_id')
                or (fir and (cb.get('jvm_identity_evidence') or cs[0].get('resolution')!='fir_typed_connection_candidate'))
                or cs[0].get('analyzer')!='workspace_android_connection' or cs[0].get('evidence')!='inferred'):
            return 'unverified_client',[]
        seen=set();known=[]
        for e in tx:
            code=e.get('android_binder_transaction_code')
            key=(cb['id'],e['target'],e.get('path'),e.get('line'),e.get('offset'))
            rr=raw[key]
            if (not transaction_api(nodes[e['target']]) or nodes[e['target']].get('project_id')!=n.get('project_id')
                    or nodes[e['target']].get('analyzer')!=analyzer
                    or e.get('analyzer')!='workspace_android_binder_client' or e.get('evidence')!='inferred'
                    or e.get('resolution')!=('fir_callback_parameter_use_candidate' if fir else 'callback_parameter_use_candidate') or not valid_site(e)
                    or (fir and e.get('offset_unit')!='utf16_source')
                    or e['path']!=cb.get('path') or e['offset'] in seen or len(rr)!=1
                    or rr[0].get('analyzer')!=analyzer or rr[0].get('evidence')!=('inferred' if fir else 'resolved')
                    or (fir and rr[0].get('offset_unit')!='utf16_source')
                    or rr[0].get('android_binder_client_mode')!='parameter_api'
                    or rr[0].get('android_binder_transaction_code')!=code
                    or (code is not None and not valid_code(code))):return 'unverified_client',[]
            seen.add(e['offset'])
            if code is not None:known.append((e,rr[0]))
        if not known:return 'no_constant_code',[]
        rs=servers[n['id']]
        if (n.get('android_binder_status')!='binder_class_candidate' or len(rs)!=1 or rs[0].get('analyzer')!='workspace_android_binder' or rs[0].get('evidence')!='inferred'):
            return 'unverified_server',[]
        cls=nodes[rs[0]['target']];project=cls.get('project_id')
        server=cls.get('analyzer');server_fir=server in FIR
        identity=(cls.get('kotlin_class_shape')=='reference' and not cls.get('jvm_identity_evidence')
                  and not cls.get('jvm_descriptor') and n.get('android_binder_type_evidence')=='fir_class_id_projection'
                  and rs[0].get('resolution')=='fir_service_binder_return_candidate') if server_fir else (
                      server=='javac' and cls.get('jvm_identity_evidence')=='javac_exact'
                      and bool(cls.get('jvm_descriptor')) and n.get('android_binder_type_evidence')=='javac_exact')
        descriptor=class_descriptor(cls)
        if (not project or project==n.get('project_id') or cls.get('kind')!='class'
                or not identity or not descriptor or descriptor!=n.get('android_binder_descriptor')):
            return 'unverified_server',[]
        methods=[nodes[e['target']] for e in children[cls['id']] if nodes[e['target']].get('kind')=='method'
                 and nodes[e['target']].get('name')=='onTransact' and (
                     nodes[e['target']].get('android_binder_transaction_handler_evidence')=='fir_direct_binder_override'
                     if server_fir else nodes[e['target']].get('jvm_signature')==TRANSACT_SIGNATURE)]
        if not methods:return 'no_case_evidence',[]
        if len(methods)!=1:return 'ambiguous_case',[]
        m=methods[0]
        method_identity=(m.get('kotlin_symbol_evidence')=='fir_qualified_name' and not m.get('jvm_identity_evidence')
                         and not m.get('jvm_signature')) if server_fir else m.get('jvm_identity_evidence')=='javac_exact'
        if (m.get('analyzer')!=server or not method_identity
                or m.get('project_id')!=project or m.get('path')!=cls.get('path')):return 'unverified_case',[]
        groups=defaultdict(list)
        for e in children[m['id']]:
            case=nodes[e['target']]
            if case.get('kind')!='android_binder_transaction_case':continue
            code=case.get('android_binder_transaction_code')
            if (not valid_code(code) or not valid_site(case) or case.get('path')!=m.get('path')
                    or case.get('project_id')!=project or case.get('analyzer')!=server
                    or case.get('evidence')!=('inferred' if server_fir else 'resolved') or e.get('analyzer')!=server
                    or e.get('evidence')!=case.get('evidence')
                    or e.get('resolution')!=('fir_transaction_case_label' if server_fir else 'javac_transaction_case_label')
                    or (server_fir and (case.get('offset_unit')!='utf16_source' or e.get('offset_unit')!='utf16_source'))
                    or any(e.get(k)!=case.get(k) for k in ('path','line','offset','android_binder_transaction_code'))):
                return 'unverified_case',[]
            groups[code].append((case,e))
        if not groups:return 'no_case_evidence',[]
        pairs=[];ambiguous=False
        for e,raw_site in known:
            code=e['android_binder_transaction_code'];matches=groups[code]
            if len(matches)==1:pairs.append((e,matches[0][0],raw_site,matches[0][1]))
            elif len(matches)>1:ambiguous=True
        if not pairs:return ('ambiguous_case' if ambiguous else 'unmatched_code'),[]
        return ('transaction_candidates' if len(pairs)==len(tx) else 'partial_candidates'),pairs

    counts=Counter();parcel_counts=Counter();reply_counts=Counter()
    for n in nodes.values():
        if n.get('kind')!='android_intent_dispatch' or n.get('android_dispatch_operation')!='bindService':continue
        status,pairs=candidates(n)
        if len(edges)+len(pairs)>max_edges and pairs:status,pairs='budget_exceeded',[]
        comparisons=[];replies=[]
        for site,case,raw_site,label in pairs:
            parcel=compare_parcel(site,raw_site,case,label)
            comparisons.append(parcel['android_binder_parcel_status'])
            reply=compare_reply(site,raw_site,case,label)
            replies.append(reply['android_binder_reply_status'])
            edges.append(dict(source=n['id'],target=case['id'],kind='interaction_android_binder_transaction',
                              evidence='inferred',analyzer='workspace_android_binder_transaction',
                              resolution='same_returned_binder_constant_code_candidate',**parcel,**reply,
                              **{k:site[k] for k in ('path','line','offset','android_binder_transaction_code','offset_unit') if k in site}))
        n.update(android_binder_transaction_status=status,android_binder_transaction_count=len(pairs))
        n.update(parcel_summary(status,comparisons))
        parcel_counts[n['android_binder_parcel_status']]+=1
        n.update(reply_summary(status,replies))
        reply_counts[n['android_binder_reply_status']]+=1
        counts[status]+=1
    return dict(graph,nodes=list(nodes.values()),edges=edges,android_binder_transaction_links=dict(sorted(counts.items())),
                android_binder_parcel_links=dict(sorted(parcel_counts.items())),
                android_binder_reply_links=dict(sorted(reply_counts.items())),
                limitations=[*graph.get('limitations',[]),'Java/FIR transaction-code candidates: direct IBinder.transact with supported int literal/constant and direct switch/when on the code of an exact onTransact override on the returned Binder class; no runtime delivery, case execution, fallthrough, permission or Parcel compatibility proof; Java/FIR Parcel comparison is a bounded straight-line request shape candidate, not a full wire contract; Java/FIR reply comparison requires a closed response sequence, not exception delivery or full compatibility'])
