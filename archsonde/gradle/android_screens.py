# SPDX-License-Identifier: GPL-3.0-only
"""Static screen inventory: XML declarations, not live fragment instances."""
from collections import defaultdict
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ANDROID='{http://schemas.android.com/apk/res/android}'
APP='{http://schemas.android.com/apk/res-auto}'
ANALYZER='android_screen_xml'
MAX_FILE=1024*1024
MAX_READ=16*1024*1024
MAX_NODES=50000
MAX_EDGES=100000
MAX_DEPTH=128
MAX_INCLUDE_CANDIDATES=32
RESOURCE=re.compile(r'[a-z][a-z0-9_]*\Z')
CLASS=re.compile(r'[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*\Z')


def layout_scope(rel,modules):
    path=Path(rel)
    if (path.suffix!='.xml' or not RESOURCE.fullmatch(path.stem)
            or not re.fullmatch(r'layout(?:-[A-Za-z0-9-]+)?',path.parent.name)
            or path.parent.parent.name!='res' or path.parent.parent.parent.parent.name!='src'):
        return None
    module=path.parent.parent.parent.parent.parent.as_posix()
    if module not in modules:
        return None
    return module,path.parent.parent.parent.name,path.parent.name


def attach_android_screens(graph,root):
    """Add bounded, deterministic XML trees; preserve resource variants separately."""
    root=Path(root).resolve(strict=True)
    nodes,edges=graph['nodes'],graph['edges']
    files=sorted((n for n in nodes if n.get('kind')=='file'),key=lambda n:n['path'])
    modules={n['path']:n['id'] for n in nodes if n.get('kind')=='module_candidate'}
    counts=dict(layouts=0,elements=0,fragments=0,includes=0,include_links=0,skipped=0)
    remaining=MAX_READ
    layouts=defaultdict(list)
    includes=[]

    def skipped(rel,reason):
        counts['skipped']+=1
        graph['diagnostics'].append(dict(kind='android_screen_partial',path=rel,reason=reason))

    def emit(key,parent,kind,name,rel,meta):
        if len(nodes)>=MAX_NODES or len(edges)>=MAX_EDGES:
            return False
        nodes.append(dict(id=key,kind=kind,name=name,path=rel,evidence='declared',
                          analyzer=ANALYZER,**meta))
        edges.append(dict(source=parent,target=key,kind='contains',path=rel,
                          evidence='declared',analyzer=ANALYZER))
        return True

    for file in files:
        rel=file['path']
        scope=layout_scope(rel,modules)
        if scope is None:
            continue
        if remaining<=0 or len(nodes)>=MAX_NODES or len(edges)>=MAX_EDGES:
            skipped(rel,'budget')
            break
        module,source_set,qualifier=scope
        path=root/rel
        try:
            if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file():
                raise ValueError('unsafe input')
            allowed=min(remaining,MAX_FILE)
            with path.open('rb') as stream:
                raw=stream.read(allowed+1)
            remaining=max(0,remaining-len(raw))
            if len(raw)>allowed:
                raise ValueError('input budget')
            text=raw.decode('utf-8-sig')
            if '<!DOCTYPE' in text or '<!ENTITY' in text:
                raise ValueError('DTD not supported')
            xml=ET.fromstring(text)
        except (OSError,ValueError,ET.ParseError,RecursionError):
            skipped(rel,'invalid_or_unreadable')
            continue
        base='android_layout:'+rel
        context=dict(module_id=modules[module],source_set=source_set,
                     android_layout_resource=path.stem,android_layout_qualifier=qualifier)
        if not emit(base,file['id'],'android_layout',path.stem,rel,context):
            skipped(rel,'budget')
            break
        counts['layouts']+=1
        layouts[(module,source_set,path.stem)].append(base)
        # Iterative preorder: deep XML is not expanded into recursive includes.
        stack=[(xml,base,0,0,'0')]
        while stack:
            element,parent,depth,order,position=stack.pop()
            if depth>=MAX_DEPTH or len(nodes)>=MAX_NODES or len(edges)>=MAX_EDGES:
                skipped(rel,'tree_budget')
                break
            tag=element.tag
            if not isinstance(tag,str):
                continue
            key=base+':element:'+position
            meta=dict(context,android_xml_tag=tag,android_xml_depth=depth,android_xml_order=order)
            raw_id=element.get(ANDROID+'id','')
            if raw_id.startswith(('@id/','@+id/')) and RESOURCE.fullmatch(raw_id.split('/',1)[1]):
                meta['android_view_id']=raw_id.split('/',1)[1]
            name=element.get(ANDROID+'name') or element.get('class') or ''
            is_fragment=tag=='fragment' or tag=='androidx.fragment.app.FragmentContainerView'
            kind='android_fragment_slot' if is_fragment else 'android_layout_element'
            if is_fragment and CLASS.fullmatch(name):
                meta['android_fragment_class']=name
                if name=='androidx.navigation.fragment.NavHostFragment':
                    nav=element.get(APP+'navGraph','')
                    if nav.startswith('@navigation/') and RESOURCE.fullmatch(nav[12:]):
                        meta['android_nav_graph_resource']=nav[12:]
            if tag=='include':
                kind='android_layout_include'
                reference=element.get('layout','')
                if reference.startswith('@layout/') and RESOURCE.fullmatch(reference[8:]):
                    meta['android_include_resource']=reference[8:]
            label=meta.get('android_fragment_class') or meta.get('android_include_resource') or tag
            if 'android_view_id' in meta:
                label+=' #'+meta['android_view_id']
            if not emit(key,parent,kind,label,rel,meta):
                skipped(rel,'budget')
                break
            counts['elements']+=1
            if is_fragment:
                counts['fragments']+=1
            if tag=='include':
                counts['includes']+=1
                if 'android_include_resource' in meta:
                    includes.append((key,rel,module,source_set,meta['android_include_resource']))
            children=list(element)
            for i in range(len(children)-1,-1,-1):
                stack.append((children[i],key,depth+1,i,position+'.'+str(i)))

    for key,rel,module,source_set,resource in includes:
        candidates=layouts[(module,source_set,resource)]
        if len(candidates)>MAX_INCLUDE_CANDIDATES or len(edges)+len(candidates)>MAX_EDGES:
            skipped(rel,'include_budget')
            continue
        for target in candidates:
            edges.append(dict(source=key,target=target,kind='candidate_layout_include',
                              path=rel,evidence='inferred',analyzer=ANALYZER,
                              resolution='same_module_source_set_resource_candidate'))
            counts['include_links']+=1
    if counts['layouts'] or counts['skipped']:
        graph['android_screen_inventory']=counts
        graph['limitations'].append('Android screen XML inventory: declaration order and nesting only; include candidates are same-module/source-set variants, not AGP resolution; fragment slots are not runtime instances; no Activity ownership, navigation, z-order or screenshots proven.')
    return graph
