# SPDX-License-Identifier: GPL-3.0-only
"""Client-side IBinder parameter-use candidates, not transaction dispatch."""
from collections import Counter, defaultdict

CALLBACK_SIGNATURE='(Landroid/content/ComponentName;Landroid/os/IBinder;)V'
API_SIGNATURES={
    'getInterfaceDescriptor()Ljava/lang/String;', 'pingBinder()Z', 'isBinderAlive()Z',
    'queryLocalInterface(Ljava/lang/String;)Landroid/os/IInterface;',
    'transact(ILandroid/os/Parcel;Landroid/os/Parcel;I)Z',
    'linkToDeath(Landroid/os/IBinder$DeathRecipient;I)V',
    'unlinkToDeath(Landroid/os/IBinder$DeathRecipient;I)Z',
}
CLIENT_MODES={'parameter_api','direct_cast','final_local_cast'}
FIR={'kotlin_fir_1_9_experimental','kotlin_k2_2_2_20_preview'}
FIR_API_NAMES={s.split('(',1)[0] for s in API_SIGNATURES}


def fir_call_valid(e,target,nodes,parents,site,project):
    mode=e.get('android_binder_client_mode')
    cast=e.get('android_binder_cast_class_id')
    if e.get('android_binder_cast_descriptor') or target.get('jvm_identity_evidence'):
        return False
    if mode=='parameter_api':
        return (not cast and target.get('kind')=='method_reference'
                and target.get('name') in {'android.os.IBinder.'+name for name in FIR_API_NAMES}
                and not target.get('jvm_descriptor') and site.get('kind')=='candidate_call'
                and site.get('resolution')=='unindexed_target' and site.get('evidence')=='inferred')
    owners=parents[target['id']]
    if target.get('kind')!='method' or len(owners)!=1:
        return False
    owner=nodes[owners[0]]
    return (isinstance(cast,str) and cast not in {'','android/os/Binder'}
            and owner.get('kind')=='class' and owner.get('project_id')==project
            and owner.get('analyzer')==e.get('analyzer') and owner.get('kotlin_class_shape')=='reference'
            and owner.get('kotlin_class_id')==cast and not owner.get('jvm_identity_evidence')
            and site.get('kind')=='calls' and site.get('resolution')=='resolved' and site.get('evidence')=='resolved')
CLIENT_STATUSES=('not_linked','unverified_callback','ambiguous_callback','no_client_evidence',
                 'unverified_call','ambiguous_call','budget_exceeded','client_call_candidates')


def attach_binder_client_calls(graph,max_edges=100000):
    nodes={n['id']:dict(n) for n in graph['nodes']}
    edges=list(graph['edges'])
    callbacks,classes,parents,raw,calls=(defaultdict(list) for _ in range(5))
    for e in edges:
        kind=e['kind']
        if kind=='interaction_android_connection_callback' and nodes[e['target']].get('name')=='onServiceConnected':
            callbacks[e['source']].append(e)
        elif kind=='interaction_android_connection':classes[e['source']].append(e)
        elif kind=='contains':parents[e['target']].append(e['source'])
        elif kind=='android_binder_client_call':raw[e['source']].append(e)
        elif (kind=='calls' and e.get('analyzer')=='javac' and e.get('evidence')=='resolved') or (kind in {'calls','candidate_call'} and e.get('analyzer') in FIR):
            calls[(e['source'],e['target'],e.get('path'),e.get('line'),e.get('offset'))].append(e)
    counts=Counter()
    for n in nodes.values():
        if n.get('kind')!='android_intent_dispatch' or n.get('android_dispatch_operation')!='bindService':continue
        status,count,casts='unverified_callback',0,0
        cs,ks=callbacks[n['id']],classes[n['id']]
        if len(cs)>1 or len(ks)>1:status='ambiguous_callback'
        elif n.get('android_connection_status')=='callback_candidates' and len(cs)==len(ks)==1:
            cb=nodes[cs[0]['target']];cls=nodes[ks[0]['target']];project=n.get('project_id')
            analyzer=cb.get('analyzer');fir=analyzer in FIR
            callback_valid=(cls.get('analyzer')==analyzer and (cls.get('kotlin_class_shape')=='reference' or cls.get('android_connection_anonymous') is True) and not cb.get('jvm_identity_evidence')) if fir else (analyzer=='javac' and cb.get('jvm_identity_evidence')=='javac_exact' and cb.get('jvm_signature')==CALLBACK_SIGNATURE)
            if (project and cb.get('project_id')==cls.get('project_id')==project
                    and cb.get('kind')=='method' and cls.get('kind')=='class'
                    and callback_valid and cb.get('path')==cls.get('path')
                    and parents[cb['id']]==[cls['id']]
                    and all(e.get('analyzer')=='workspace_android_connection' and e.get('evidence')=='inferred'
                            and e.get('resolution')==('fir_typed_connection_candidate' if fir else 'javac_typed_connection_candidate') for e in (*cs,*ks))):
                sites=raw[cb['id']];status='no_client_evidence';checked=[];offsets=set()
                for e in sites:
                    target=nodes[e['target']];mode=e.get('android_binder_client_mode');cast=e.get('android_binder_cast_descriptor')
                    key=(cb['id'],target['id'],e.get('path'),e.get('line'),e.get('offset'))
                    valid=(e.get('analyzer')==analyzer and e.get('evidence')==('inferred' if fir else 'resolved') and e.get('path')==cb.get('path')
                           and type(e.get('offset')) is int and e['offset']>=0 and type(e.get('line')) is int
                           and e['line']>0 and mode in CLIENT_MODES and target.get('project_id')==project
                           and target.get('analyzer')==analyzer and len(calls[key])==1 and calls[key][0].get('analyzer')==analyzer)
                    if fir:
                        valid=valid and fir_call_valid(e,target,nodes,parents,calls[key][0],project)
                    else:
                        valid=valid and target.get('jvm_identity_evidence')=='javac_exact' and target.get('jvm_signature')
                    if not fir and mode=='parameter_api':
                        valid=valid and not cast and target.get('kind')=='method_reference' and target.get('jvm_descriptor')=='Landroid/os/IBinder;' and (target.get('jvm_name','')+target.get('jvm_signature','')) in API_SIGNATURES
                    elif not fir:
                        owner=target.get('jvm_descriptor') if target.get('kind')=='method_reference' else (nodes[parents[target['id']][0]].get('jvm_descriptor') if target.get('kind')=='method' and len(parents[target['id']])==1 and nodes[parents[target['id']][0]].get('kind')=='class' and nodes[parents[target['id']][0]].get('project_id')==project else None)
                        valid=valid and isinstance(cast,str) and cast.startswith('L') and cast.endswith(';') and cast!='Landroid/os/Binder;' and cast==owner
                    if not valid:status='unverified_call';break
                    if e['offset'] in offsets:status='ambiguous_call';break
                    offsets.add(e['offset']);checked.append(e)
                else:
                    if checked:
                        if len(edges)+len(checked)>max_edges:status='budget_exceeded'
                        else:
                            status='client_call_candidates';count=len(checked)
                            for e in checked:
                                mode=e['android_binder_client_mode'];casts+=mode!='parameter_api'
                                extra={k:e[k] for k in ('path','line','offset','android_binder_client_mode','android_binder_cast_descriptor','android_binder_cast_class_id','offset_unit','android_binder_transaction_code','android_binder_parcel_sequence','android_binder_parcel_token','android_binder_reply_sequence') if k in e}
                                edges.append(dict(source=n['id'],target=e['target'],kind='interaction_android_binder_client_call',
                                                  evidence='inferred',analyzer='workspace_android_binder_client',
                                                  resolution='fir_callback_parameter_use_candidate' if fir else 'callback_parameter_use_candidate',**extra))
        n.update(android_binder_client_status=status,android_binder_client_call_count=count,android_binder_client_cast_count=casts)
        counts[status]+=1
    return dict(graph,nodes=list(nodes.values()),edges=edges,android_binder_client_links=dict(sorted(counts.items())),
                limitations=[*graph.get('limitations',[]),'Java/FIR client Binder call candidates from an unmodified callback parameter, direct cast or final local cast only; FIR cast ClassId is source identity, not exact JVM ABI; cast success, runtime delivery, transaction mapping and server invocation are not established'])
