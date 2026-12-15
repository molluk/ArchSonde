# SPDX-License-Identifier: GPL-3.0-only
"""Bounded, static Android Navigation XML graph; not a runtime back stack."""
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
import re
import xml.etree.ElementTree as ET

ANDROID='{http://schemas.android.com/apk/res/android}'
APP='{http://schemas.android.com/apk/res-auto}'
ANALYZER='android_navigation_xml'
MAX_FILE=1024*1024
MAX_READ=16*1024*1024
MAX_DEPTH=128
MAX_NODES=50000
MAX_EDGES=100000
MAX_VARIANTS=32
RESOURCE=re.compile(r'[a-z][a-z0-9_]{0,127}\Z')
ID=re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,127}\Z')
CLASS=re.compile(r'[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)+\Z')
KINDS={'navigation':'android_navigation_graph','fragment':'android_navigation_destination',
       'activity':'android_navigation_destination','dialog':'android_navigation_destination',
       'action':'android_navigation_action','include':'android_navigation_include'}


def reference(value,prefix,pattern):
    return value[len(prefix):] if isinstance(value,str) and value.startswith(prefix) and pattern.fullmatch(value[len(prefix):]) else None


def local_id(value):
    return reference(value,'@id/',ID) or reference(value,'@+id/',ID)


def scope(rel,modules):
    p=PurePosixPath(rel)
    if p.suffix!='.xml' or not RESOURCE.fullmatch(p.stem) or not re.fullmatch(r'navigation(?:-[A-Za-z0-9-]+)?',p.parent.name):
        return None
    if p.parent.parent.name!='res' or p.parent.parent.parent.parent.name!='src':
        return None
    module=p.parent.parent.parent.parent.parent.as_posix()
    return (modules[module],p.parent.parent.parent.name,p.parent.name) if module in modules else None


def attach_navigation(graph,root):
    if 'android_navigation' in graph:
        return graph
    nodes,edges=graph['nodes'],graph['edges']
    files=sorted((n for n in nodes if n.get('kind')=='file'),key=lambda n:n['path'])
    modules={n['path']:n['id'] for n in nodes if n.get('kind')=='module_candidate'}
    hosts=[n for n in nodes if n.get('kind')=='android_fragment_slot' and n.get('android_nav_graph_resource')]
    root=Path(root).resolve(strict=True)
    remaining=MAX_READ
    counts=Counter()
    resources=defaultdict(list)
    pending=[]
    def skip(path,reason):
        counts['skipped']+=1
        graph['diagnostics'].append(dict(kind='android_navigation_partial',path=path,reason=reason))
    def edge(a,b,kind,resolution):
        if len(edges)>=MAX_EDGES:
            return False
        edges.append(dict(source=a['id'],target=b['id'],kind=kind,path=a['path'],
                          evidence='inferred',analyzer=ANALYZER,resolution=resolution))
        return True
    for file in files:
        rel=file['path'];ctx=scope(rel,modules)
        if ctx is None:
            continue
        if remaining<=0 or len(nodes)>=MAX_NODES or len(edges)>=MAX_EDGES:
            skip(rel,'budget');break
        path=root/rel
        try:
            if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file():
                raise ValueError('unsafe source')
            allowed=min(MAX_FILE,remaining)
            with path.open('rb') as stream:
                raw=stream.read(allowed+1)
            remaining=max(0,remaining-len(raw))
            if len(raw)>allowed:
                raise ValueError('input budget')
            text=raw.decode('utf-8-sig')
            if '<!DOCTYPE' in text or '<!ENTITY' in text:
                raise ValueError('DTD not supported')
            xml=ET.fromstring(text)
            if xml.tag!='navigation':
                raise ValueError('unexpected root')
        except (OSError,ValueError,ET.ParseError,RecursionError):
            skip(rel,'invalid_or_unreadable');continue
        module,source_set,qualifier=ctx
        ids=defaultdict(list);direct=defaultdict(list);links=[];includes=[]
        stack=[(xml,file,'0',0)];partial=False;first=None
        while stack:
            el,parent,pos,depth=stack.pop()
            if depth>=MAX_DEPTH or len(nodes)>=MAX_NODES or len(edges)>=MAX_EDGES:
                skip(rel,'tree_budget');partial=True;break
            if el.tag not in KINDS:
                # Custom navigators and arguments/deep links are not traversed.
                if el.tag not in {'argument','deepLink'}:
                    skip(rel,'unsupported_tag');partial=True
                continue
            kind=KINDS[el.tag]
            n=dict(id='android_navigation:'+rel+':'+pos,kind=kind,name=el.tag,path=rel,
                   module_id=module,source_set=source_set,android_nav_qualifier=qualifier,
                   android_nav_resource=path.stem,android_nav_tag=el.tag,evidence='declared',analyzer=ANALYZER)
            ident=local_id(el.get(ANDROID+'id'))
            if ident:
                n['android_nav_id']=ident;n['name']=el.tag+' #'+ident
            if kind in {'android_navigation_graph','android_navigation_destination'} and ident:
                ids[ident].append(n);direct[(parent['id'],ident)].append(n)
            name=el.get(ANDROID+'name','')
            if kind=='android_navigation_destination' and CLASS.fullmatch(name):
                n['android_nav_class']=name;n['name']=name+(' #'+ident if ident else '')
            attr=APP+('startDestination' if el.tag=='navigation' else 'destination')
            if el.tag in {'navigation','action'}:
                target=local_id(el.get(attr))
                if target:
                    n['android_nav_target']=target;links.append((n,target,el.tag))
                elif el.get(attr) is not None:
                    n['android_nav_status']='unsupported_reference'
            if el.tag=='include':
                resource=reference(el.get(APP+'graph'),'@navigation/',RESOURCE)
                if resource:
                    n['android_nav_target']=resource;includes.append((n,resource))
                else:
                    n['android_nav_status']='unsupported_reference'
            nodes.append(n);edges.append(dict(source=parent['id'],target=n['id'],kind='contains',path=rel,evidence='declared',analyzer=ANALYZER))
            counts[kind]+=1
            if first is None:
                first=n
            children=list(el)
            if el.tag in {'navigation','fragment','activity','dialog'}:
                for i in range(len(children)-1,-1,-1):
                    stack.append((children[i],n,pos+'.'+str(i),depth+1))
        if partial:
            for n,*_ in links+includes:
                n['android_nav_status']='partial_graph'
            continue
        if first:
            resources[(module,source_set,path.stem)].append(first)
        for n,target,tag in links:
            group=direct[(n['id'],target)] if tag=='navigation' else ids[target]
            status='ambiguous_target' if len(group)>1 else 'unmatched_target'
            if len(group)==1:
                status='target_candidate' if edge(n,group[0],'candidate_nav_start' if tag=='navigation' else 'candidate_nav_destination','unique_local_xml_id') else 'budget_exceeded'
            n['android_nav_status']=status;counts[status]+=1
        pending.extend((n,resource,'candidate_nav_include') for n,resource in includes)
    pending.extend((n,n['android_nav_graph_resource'],'candidate_nav_host') for n in hosts)
    for n,resource,kind in pending:
        group=resources.get((n.get('module_id'),n.get('source_set'),resource),[])
        status='resource_candidate' if group else 'unmatched_resource'
        if len(group)>MAX_VARIANTS or len(edges)+len(group)>MAX_EDGES:
            status='budget_exceeded'
        else:
            for target in group:
                edge(n,target,kind,'same_module_source_set_navigation_resource')
                counts[kind]+=1
        n['android_nav_status']=status;counts[status]+=1
    if counts or hosts:
        graph['android_navigation']=dict(counts)
        graph['limitations'].append('Navigation XML: local IDs and direct start targets only; includes/hosts resolve same-module/source-set variants, not AGP overlays. No global ID resolution across files, runtime navigation, back stack, deep links, custom navigators or z-order inferred.')
    return graph
