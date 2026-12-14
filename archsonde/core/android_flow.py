# SPDX-License-Identifier: GPL-3.0-only
"""Conservative straight-line Intent dispatch candidates; never retain payload values."""
from collections import Counter, defaultdict
import re
from archsonde.core.android_constants import argument
from archsonde.core.android_binding import BIND_SIGNATURE, UNBIND_SIGNATURE, binding_call, release_call

PACKAGE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\Z')
KEY = re.compile(r'[A-Za-z_][A-Za-z0-9_.-]{0,159}\Z')
FLAG = re.compile(r'FLAG_ACTIVITY_[A-Z_]{1,48}\Z')
LAUNCH = {'getLaunchIntentForPackage', 'getLeanbackLaunchIntentForPackage'}
MAX_STEPS = 64
DISPATCH_RETURNS = {'startActivity':'V', 'startService':'Landroid/content/ComponentName;',
                    'startForegroundService':'Landroid/content/ComponentName;', 'stopService':'Z', 'bindService':'Z', 'unbindService':'V'}
SERVICE_OPERATIONS = frozenset(DISPATCH_RETURNS) - {'startActivity','unbindService'}


def statements(tokens):
    """Only complete flat statements. Braces and malformed/multiline constructs reset flow."""
    buf, stack = [], []
    for t in tokens:
        if t.kind == 'symbol' and t.value in {'(', '['}:
            stack.append(t.value)
        elif t.kind == 'symbol' and t.value in {')', ']'}:
            if not stack or stack.pop() != {')':'(', ']':'['}[t.value]:
                yield None
                buf, stack = [], []
                continue
        if t.kind == 'symbol' and t.value in {'{','}'}:
            # Even braces inside argument expressions invalidate an in-flight candidate.
            yield None
            buf, stack = [], []
        elif not stack and (t.kind == 'newline' or (t.kind == 'symbol' and t.value == ';')):
            if buf:
                yield buf
                buf = []
        elif t.kind != 'newline':
            buf.append(t)
    if buf and not stack:
        yield buf


def split_args(ts):
    if not ts or ts[0].kind != 'symbol' or ts[-1].kind != 'symbol' or ts[0].value != '(' or ts[-1].value != ')':
        return None
    if len(ts) == 2:
        return []
    # No nested calls, expressions or lambda values; commas inside strings are tokens.
    result, start = [], 1
    for i in range(1,len(ts)-1):
        t = ts[i]
        if t.kind == 'symbol' and t.value in {'(',')','[',']','{','}'}:
            return None
        if t.kind == 'symbol' and t.value == ',':
            result.append(ts[start:i]);start=i+1
    result.append(ts[start:-1])
    return result if all(result) else None


def literal(ts,resolver,pattern):
    r = argument(ts,0,resolver)
    return r[0] if r and r[1] == len(ts) and pattern.fullmatch(r[0]) else None


def simple_payload(ts, name):
    # Never serialize the value. Restrict to one literal, number or simple name/path.
    if not ts or any(t.value == name or t.kind == 'opaque' for t in ts):
        return False
    if len(ts)==1 and ts[0].kind in {'identifier','string'}:
        return True
    if all(t.kind=='symbol' and t.value.isascii() and t.value.isdigit() for t in ts):
        return True
    return all((t.kind=='identifier' if i%2==0 else t.kind=='symbol' and t.value=='.') for i,t in enumerate(ts)) and len(ts)%2==1


def flag_names(ts):
    result, current = [], []
    for t in ts:
        if (t.kind=='symbol' and t.value=='|') or (t.kind=='identifier' and t.value=='or'):
            result.append(current);current=[]
        else:
            current.append(t)
    result.append(current)
    flags=set()
    for group in result:
        v=[t.value for t in group]
        if len(v)!=3 or group[0].kind!='identifier' or group[-1].kind!='identifier' or v[:2]!=['Intent','.'] or not FLAG.fullmatch(v[-1]):
            return None
        flags.add(v[-1])
    return flags


def origin(ts,resolver):
    v=[t.value for t in ts]
    if v and v[0]=='final':
        ts,v=ts[1:],v[1:]
    if len(v)<5 or ts[0].kind!='identifier' or ts[1].kind!='identifier' or v[0] not in {'val','var','Intent'}:
        return None
    name=v[1];i=2
    if v[0] in {'val','var'} and v[i:i+2]==[':', 'Intent']:
        i+=2
    if v[i:i+1]!=['=']:
        return None
    i+=1
    if v[i:i+1]==['new']:
        i+=1
    rest=ts[i:];rv=v[i:]
    if len(rest)<3:
        return None
    state=dict(name=name,android_flow_origin_line=ts[0].line,android_flow_origin='',
               android_flow_action='',android_target_package='',android_target_component='',android_flow_flag_mode='not_recorded',flags=set(),steps=[])
    if rest[0].kind=='identifier' and rv[0]=='Intent':
        args=split_args(rest[1:])
        if args is None or len(args)>1:
            return None
        state['android_flow_origin']='Intent'
        if args:
            action=literal(args[0],resolver,KEY)
            if action is None:return None
            state['android_flow_action']=action
            state['steps'].append(('Intent',rest[0].line,action,'action'))
    elif len(rest)>=5 and rest[0].kind=='identifier' and rv[1]=='.' and rv[2] in LAUNCH:
        args=split_args(rest[3:])
        if args is None or len(args)!=1:return None
        pkg=literal(args[0],resolver,PACKAGE)
        if pkg is None:return None
        state.update(android_flow_origin=rv[2],android_target_package=pkg)
        state['steps'].append((rv[2],rest[2].line,pkg,'route'))
    else:
        return None
    return state


def dispatch_call(ts,name):
    """Recognize one-argument dispatch, not overloads or expression chains."""
    v=[t.value for t in ts]
    if len(v)==4 and v[0] in DISPATCH_RETURNS and v[0] not in {'bindService','unbindService'} and v[1:]==['(',name,')'] and ts[0].kind==ts[2].kind=='identifier':
        return v[0],ts[0].line
    if len(v)==6 and ts[0].kind=='identifier' and v[1]=='.' and v[2] in DISPATCH_RETURNS and v[2] not in {'bindService','unbindService'} and v[3:]==['(',name,')'] and ts[2].kind==ts[4].kind=='identifier':
        return v[2],ts[2].line
    return None


def mutate(state,ts,resolver):
    v=[t.value for t in ts]
    if len(v)<5 or ts[0].kind!='identifier' or ts[2].kind!='identifier' or v[:2]!=[state['name'],'.']:
        return False
    api=v[2]
    args=split_args(ts[3:])
    if args is None or not args:
        return False
    if api in {'setFlags','addFlags'} and len(args)==1:
        flags=flag_names(args[0])
        if flags is None:return False
        if api=='setFlags':
            state['flags'].clear();state['android_flow_flag_mode']='set'
        elif state['android_flow_flag_mode']=='not_recorded':
            state['android_flow_flag_mode']='added'
        state['flags'].update(flags)
        return len(state['flags']) <= 32
    if api in {'setPackage','setClassName'}:
        if state['android_target_package'] or len(args)!=(2 if api=='setClassName' else 1):return False
        pkg=literal(args[0],resolver,PACKAGE)
        cls=literal(args[1],resolver,PACKAGE) if api=='setClassName' else ''
        if pkg is None or cls is None:return False
        state.update(android_target_package=pkg,android_target_component=cls)
        step=(api,ts[2].line,pkg,'route')
    elif api in {'setAction','addCategory','putExtra','removeExtra'}:
        if len(args)!=(2 if api=='putExtra' else 1):return False
        key=literal(args[0],resolver,KEY)
        if key is None or (api=='putExtra' and not simple_payload(args[1],state['name'])):return False
        op={'setAction':'action','addCategory':'category','putExtra':'write','removeExtra':'remove'}[api]
        if op=='action':state['android_flow_action']=key
        step=(api,ts[2].line,key,op)
    else:
        return False
    state['steps'].append(step)
    return len(state['steps'])<=MAX_STEPS


def intent_dispatches(tokens,resolver=None):
    state=None
    previous_binding=None
    for ts in statements(tokens):
        adjacent,previous_binding=previous_binding,None
        if ts is None:
            state=None;continue
        release=release_call(ts,split_args)
        if release is not None:
            # Даже совпадение соседних выражений не устанавливает идентичность объекта.
            if (adjacent is not None and all(adjacent[k]==release[k] for k in
                    ('android_binding_connection','android_binding_receiver'))):
                release['android_binding_previous_line']=adjacent['line']
            yield dict(release,android_flow_origin='ServiceConnection',
                       android_flow_origin_line=release['line'],android_flow_action='',
                       android_target_package='',android_target_component='',
                       android_flow_flags='',android_flow_flag_mode='not_recorded',
                       android_flow_step_count=0),[]
            state=None;continue
        if state:
            dispatch=dispatch_call(ts,state['name'])
            binding=binding_call(ts,state['name'],split_args) if dispatch is None else None
            if dispatch or binding:
                details = binding if binding is not None else dict(android_dispatch_operation=dispatch[0],line=dispatch[1])
                previous_binding=binding
                steps=state.pop('steps');flags=state.pop('flags');state.pop('name')
                yield dict(state,**details,android_flow_flags=' | '.join(sorted(flags)),android_flow_step_count=len(steps)),steps
                state=None;continue
            if mutate(state,ts,resolver):
                continue
        state=origin(ts,resolver)


def index_dispatch_steps(file_nodes):
    """Build one index per source file, not per dispatch."""
    index=defaultdict(list)
    for n in file_nodes:
        if n.get('kind')=='android_package_request':
            key=(n.get('android_api'),n.get('line'),n.get('android_target_package'),'route')
        elif n.get('kind')=='android_intent_field':
            key=(n.get('android_api'),n.get('line'),n.get('android_intent_key'),n.get('android_intent_operation'))
        else:
            continue
        index[key].append(n['id'])
    return index


def dispatch_step_edges(dispatch_id, steps, file_nodes, path, *, index=None):
    """Return atomic ordered links to uniquely identified lexical request/field nodes."""
    if index is None:
        index=index_dispatch_steps(file_nodes)
    result=[]
    for i, step in enumerate(steps):
        matches=index.get(step,[])
        if len(matches)!=1:
            return ('ambiguous_step' if matches else 'unmatched_step'), []
        result.append(dict(source=dispatch_id,target=matches[0],kind='interaction_android_flow_step',
                           path=path,line=step[1],evidence='inferred',analyzer='android_flow_literals',
                           android_flow_order=i+1,android_flow_role=step[3]))
    if len({e['target'] for e in result})!=len(result):
        return 'ambiguous_step',[]
    return 'linked_steps',result


def attach_dispatch_senders(graph,max_edges=100000):
    """Link a dispatch to a method only with unique qualified startActivity and step attribution."""
    nodes={n['id']:dict(n) for n in graph['nodes']};edges=list(graph['edges'])
    starts, flows, owners, steps= (defaultdict(list) for _ in range(4))
    for e in edges:
        source,target=nodes[e['source']],nodes[e['target']]
        if e['kind']=='interaction_android_flow_step':steps[e['source']].append(e['target'])
        if e['kind'] in {'interaction_android_request','interaction_android_intent_field'}:
            owners[e['target']].append(e['source'])
        if e['kind'] not in {'calls','candidate_call','unresolved_call'} or source.get('kind')!='method' or target.get('kind')!='method_reference':continue
        if source.get('project_id')!=target.get('project_id') or source.get('path')!=e.get('path') or type(e.get('line')) is not int:continue
        d=target.get('jvm_descriptor');name=target.get('jvm_name')
        exact=(d in {'Landroid/content/Context;','Landroid/app/Activity;','Landroid/content/ContextWrapper;'}
               and name in DISPATCH_RETURNS and target.get('jvm_signature')==(BIND_SIGNATURE if name=='bindService' else UNBIND_SIGNATURE if name=='unbindService' else '(Landroid/content/Intent;)'+DISPATCH_RETURNS[name]))
        qualified_name=target.get('name','')
        owner,_,member=qualified_name.rpartition('.') if isinstance(qualified_name,str) else ('','','')
        qualified=(not d and e.get('resolution')=='unindexed_target' and owner in {
            'android.content.Context','android.app.Activity','android.content.ContextWrapper'} and member in DISPATCH_RETURNS)
        if exact or qualified:
            operation=name if exact else member
            starts[(source.get('project_id'),e['path'],e['line'],operation)].append((e['source'],'jvm_signature' if exact else 'fir_qualified_name'))
    for n in nodes.values():
        if n.get('kind')=='android_intent_dispatch':flows[(n.get('project_id'),n.get('path'),n.get('line'),n.get('android_dispatch_operation','startActivity'))].append(n)
    counts=Counter()
    for key,group in flows.items():
        matches=starts.get(key,[])
        for n in group:
            status='unmatched_dispatch'
            if len(group)!=1 or len(matches)>1:status='ambiguous_dispatch'
            elif len(matches)==1:
                method,api_evidence=matches[0];targets=steps[n['id']]
                if (len(targets)!=n.get('android_flow_step_count') or len(set(targets))!=len(targets)
                        or any(owners[t]!=[method] or nodes[t].get('project_id')!=n.get('project_id')
                               or nodes[t].get('path')!=n.get('path') for t in targets)):
                    status='unverified_steps'
                elif len(edges)>=max_edges:status='budget_exceeded'
                else:
                    status='dispatch_candidate'
                    n['android_dispatch_api_evidence']=api_evidence
                    edges.append(dict(source=method,target=n['id'],kind='interaction_android_dispatch',evidence='inferred',analyzer='workspace_android_flow',path=n.get('path'),line=n.get('line'),resolution='same_method_qualified_calls'))
            n['android_flow_status']=status;counts[status]+=1
    return dict(graph,nodes=list(nodes.values()),edges=edges,android_flow_links=dict(sorted(counts.items())),limitations=[*graph.get('limitations',[]),'Straight-line Activity/Service Intent dispatch candidates omit branches, aliases, escaping objects, unsupported statements and runtime delivery; bind/unbind connection and receiver expressions and binding flags are lexical only'])
