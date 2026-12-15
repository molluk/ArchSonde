# SPDX-License-Identifier: GPL-3.0-only
"""Validate direct transaction-chain records against individual attributed operations."""
import re

FAMILIES={'Landroid/app/FragmentTransaction;':'Landroid/app/',
          'Landroidx/fragment/app/FragmentTransaction;':'Landroidx/fragment/app/'}
COMMITS={'commit','commitAllowingStateLoss','commitNow','commitNowAllowingStateLoss'}


def number(value):
    if not re.fullmatch(r'0|[1-9][0-9]{0,8}',value):
        raise ValueError('Invalid transaction source range')
    return int(value)


def transaction_record(fields, method_node, operations, *, fir=False):
    if len(fields)!=14 or fields[0] not in ({'screen_transaction','screen_fir_local_transaction'} if fir else {'screen_transaction','screen_local_transaction'}):
        raise ValueError('Invalid transaction record size')
    local=fields[0] in {'screen_local_transaction','screen_fir_local_transaction'}
    _,source,path,line,start,end,begin_end,tx,owner,getter,receiver,commit,back,steps=fields
    line,start,end,begin_end=map(number,(line,start,end,begin_end))
    if (method_node.get('kind')!='method' or method_node.get('path')!=path
            or line<method_node.get('line',1) or not start<begin_end<end
            or tx not in FAMILIES or commit not in COMMITS or back not in {'requested','not_in_chain'}):
        raise ValueError('Invalid transaction chain')
    prefix=FAMILIES[tx]; platform=prefix=='Landroid/app/'
    getters={(prefix+'Fragment;', 'getChildFragmentManager'),(prefix+'Fragment;', 'getFragmentManager')}
    if platform:
        getters.add(('Landroid/app/Activity;','getFragmentManager'))
    else:
        getters.update({(prefix+'Fragment;','getParentFragmentManager'),(prefix+'Fragment;','requireFragmentManager'),
                        (prefix+'FragmentActivity;','getSupportFragmentManager')})
    if not ((owner,getter)==('','') and receiver=='unknown' or (owner,getter) in getters and receiver in {'this','other_or_implicit'}):
        raise ValueError('Invalid transaction manager origin')
    if len(steps)>(640 if fir or local else 320):
        raise ValueError('Transaction chain too long')
    if fir or local:
        pairs=[v.split(':') for v in steps.split(',')]
        if any(len(p)!=2 for p in pairs):
            raise ValueError('Invalid transaction step range pair')
        ranges=[tuple(map(number,p)) for p in pairs]
        if (not 1<=len(ranges)<=32 or any(not begin_end<=a<b<end for a,b in ranges)
                or any(a<prev_b for (_,prev_b),(a,_) in zip(ranges,ranges[1:]))):
            raise ValueError('Invalid transaction step range pairs')
    else:
        positions=[number(v) for v in steps.split(',')]
        if not 1<=len(positions)<=32 or positions!=sorted(set(positions)) or not begin_end<positions[0]<=positions[-1]<end:
            raise ValueError('Invalid transaction step ranges')
        ranges=[(start,p) for p in positions]
    targets=[]
    for a,b in ranges:
        n=operations.get((source,path,a,b),{})
        if n.get('kind')!='android_fragment_operation' or n.get('android_screen_api_owner')!=tx:
            raise ValueError('Transaction step does not match attributed call')
        targets.append(n['id'])
    extra=dict(line=line,offset=start,end_offset=end,offset_unit='utf16_source',android_tx_begin_end=begin_end,
               android_tx_commit=commit,android_tx_back_stack=back,android_tx_receiver=receiver,
               android_tx_step_count=len(targets),android_screen_api_owner=tx,
               android_screen_symbol_evidence=('fir_local_transaction_chain' if local else 'fir_direct_transaction_chain') if fir else (
                   'javac_local_transaction_chain' if local else 'javac_exact_transaction_chain'))
    if getter:
        extra.update(android_tx_manager_owner=owner,android_tx_manager_getter=getter)
    return f'{"kt-" if fir else ""}screen-transaction:{path}:{start}:{end}',extra,targets
