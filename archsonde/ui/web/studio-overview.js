/* SPDX-License-Identifier: GPL-3.0-only */
/* Bounded global display partitions; aggregate only original edges. */
'use strict';
function createStudioOverview({nodes,outgoing,shown,name,labels,affected,limit=80,edgeLimit=240,expansionLimit=limit,accept=()=>true,pathEdge=()=>false,cycleEdge=()=>false}){
    // A display partition, never a modification of the analyzed graph.
    const cmp=(a,b)=>a<b?-1:a>b?1:0;
    const visible=[...nodes.values()].filter(shown).sort((a,b)=>cmp(a.id,b.id));
    const real=new Set(visible.map(n=>n.id)), groups=new Map(), parents=new Map(), moduleOf=new Map();
    const moduleKinds=new Set(['module_candidate','gradle_project_path']);
    const queue=visible.filter(n=>moduleKinds.has(n.kind)).map(n=>n.id);
    for(const id of queue)moduleOf.set(id,id);
    for(let i=0;i<queue.length;i++){
        const id=queue[i];
        for(const e of outgoing.get(id)||[]){
            if(e.kind!=='contains'||!real.has(e.target)||moduleOf.has(e.target))continue;
            if(nodes.get(id).project_id!==nodes.get(e.target).project_id)continue;
            moduleOf.set(e.target,moduleOf.get(id));queue.push(e.target);
        }
    }
    let serial=0;
    function makeGroup(title,parent){
        let id;
        do{id='@overview:'+serial++;}while(nodes.has(id));
        const g={id,name:title,kind:'cluster',members:[],children:[],keys:new Map()};
        groups.set(id,g);if(parent){parent.children.push(id);parents.set(id,parent.id);}return g;
    }
    const root=makeGroup(labels.layout_overview,null);
    function group(parent,key,title){
        if(!parent.keys.has(key))parent.keys.set(key,makeGroup(title,parent));
        return parent.keys.get(key);
    }
    const projectNames=new Map(visible.filter(n=>n.kind==='workspace_project').map(n=>[n.project_id,name(n)]));
    const hasProjects=visible.some(n=>n.project_id!==undefined);
    for(const n of visible){
        let parent=root;parent.members.push(n.id);
        if(hasProjects){const p=n.project_id??'';parent=group(parent,'p:'+p,projectNames.get(p)||p||labels.layout_other);parent.members.push(n.id);}
        if(n.kind==='project'||n.kind==='workspace_project'){parent.children.push(n.id);parents.set(n.id,parent.id);continue;}
        const module=moduleOf.get(n.id)||n.module_id;
        parent=group(parent,module?'m:'+module:'other',module?(nodes.has(module)&&real.has(module)?name(nodes.get(module)):String(module)):labels.layout_other);
        parent.members.push(n.id);
        const path=typeof n.path==='string'?n.path.replaceAll('\\','/').replace(/\/+$/,''):'';
        const dir=n.kind==='directory'?path:path.includes('/')?path.slice(0,path.lastIndexOf('/')):'';
        if(dir&&dir!=='.'&&!moduleKinds.has(n.kind)){
            parent=group(parent,'d:'+dir,dir);parent.members.push(n.id);
        }
        parent.children.push(n.id);parents.set(n.id,parent.id);
    }
    // Recursively partition oversized sibling lists; every node remains reachable.
    function finish(g){
        g.children.sort((a,b)=>{const x=groups.get(a)||nodes.get(a),y=groups.get(b)||nodes.get(b);return Number(groups.has(b))-Number(groups.has(a))||cmp(name(x),name(y))||cmp(a,b);});
        for(const id of g.children)if(groups.has(id))finish(groups.get(id));
        if(g.children.length>limit){
            const children=g.children.slice(), size=Math.ceil(children.length/limit);
            g.children=[];
            for(let i=0;i<children.length;i+=size){
                const page=makeGroup(`${labels.layout_group} ${i+1}–${Math.min(i+size,children.length)}`,g);
                page.children=children.slice(i,i+size);
                for(const id of page.children){
                    if(groups.has(id)){parents.set(id,page.id);for(const member of groups.get(id).members)page.members.push(member);}
                    else {page.members.push(id);parents.set(id,page.id);}
                }
                // A page may itself exceed the limit for very large inputs.
                if(page.children.length>limit)finish(page);
            }
        }
        delete g.keys;
    }
    finish(root);
    let scope=root;
    const expanded=new Set();
    const lookup=id=>groups.get(id)||nodes.get(id);
    function frontier(inline){
        const ids=[], leaves=[], levels=new Map(), children=new Map(), visualParents=new Map();
        function visit(id,level,parent){
            ids.push(id);levels.set(id,level);
            if(parent)visualParents.set(id,parent);
            if(inline&&expanded.has(id)){
                const kids=groups.get(id).children;
                children.set(id,kids);
                for(const child of kids)visit(child,level+1,id);
            }else leaves.push(id);
        }
        for(const id of scope.children)visit(id,0,null);
        return {ids,leaves,levels,children,visualParents,scopeId:scope.id};
    }
    function toggle(id){
        const state=frontier(true);
        if(!groups.has(id)||!state.ids.includes(id))return false;
        if(expanded.has(id)){
            function collapse(key){
                expanded.delete(key);
                for(const child of state.children.get(key)||[])if(expanded.has(child))collapse(child);
            }
            collapse(id);return true;
        }
        if(state.ids.length+groups.get(id).children.length>expansionLimit)return false;
        expanded.add(id);return true;
    }
    function reveal(id,inline){
        if(!real.has(id)||!parents.has(id))return;
        if(inline){
            const chain=[];let parent=parents.get(id);
            while(parent&&parent!==scope.id){chain.push(parent);parent=parents.get(parent);}
            if(parent===scope.id){
                const before=new Set(expanded);
                let ok=true;
                for(const key of chain.reverse())if(!expanded.has(key)&&!toggle(key)){ok=false;break;}
                if(ok)return;
                expanded.clear();for(const key of before)expanded.add(key);
            }
        }
        scope=groups.get(parents.get(id));expanded.clear();
    }
    function restore(state,inline){
        if(!state||!groups.has(state.scope)||!Array.isArray(state.expanded)||state.expanded.length>expansionLimit||(!inline&&state.expanded.length))return false;
        if(new Set(state.expanded).size!==state.expanded.length)return false;
        const oldScope=scope, oldExpanded=[...expanded];
        scope=groups.get(state.scope);expanded.clear();
        for(const id of state.expanded){
            if(!toggle(id)){scope=oldScope;expanded.clear();for(const old of oldExpanded)expanded.add(old);return false;}
        }
        return true;
    }
    function view(inline=false){
        const state=frontier(inline), representative=new Map(), pairs=new Map();
        // Expanded anchors are controls, not endpoints: only the disjoint leaves own graph members.
        for(const id of state.leaves)for(const member of groups.get(id)?.members||[id])representative.set(member,id);
        let internal=0,cross=0;
        for(const member of scope.members){
            const source=representative.get(member);
            for(const e of outgoing.get(member)||[]){
                if(!accept(e))continue;
                const target=representative.get(e.target);
                if(!target)continue;
                if(source===target){internal++;continue;}
                cross++;
                const key=JSON.stringify([source,target]);
                let pair=pairs.get(key);
                if(!pair){pair={source,target,count:0,kinds:new Set(),evidence:'declared',highlight:false,path:false,cycle:false};pairs.set(key,pair);}
                pair.count++;pair.kinds.add(e.kind||'');
                if(!['resolved','declared'].includes(e.evidence))pair.evidence='candidate';
                if(affected(e))pair.highlight=true;
                if(pathEdge(e))pair.path=true;
                if(cycleEdge(e))pair.cycle=true;
            }
        }
        const links=[...pairs.values()].sort((a,b)=>Number(b.path)-Number(a.path)||Number(b.cycle)-Number(a.cycle)||Number(b.highlight)-Number(a.highlight)||b.count-a.count||a.source.localeCompare(b.source)||a.target.localeCompare(b.target)).slice(0,edgeLimit).map(e=>({...e,kind:[...e.kinds].sort().join(', ')}));
        return {...state,links,truncated:pairs.size>edgeLimit,edgePairs:pairs.size,internal,cross,total:scope.members.length,scopeName:scope.name};
    }
    return {view,restore,snapshot:()=>({scope:scope.id,expanded:[...expanded]}),lookup,isGroup:id=>groups.has(id),enter:id=>{if(!scope.children.includes(id)||!groups.has(id))return false;scope=groups.get(id);expanded.clear();return true;},
        up:()=>{if(scope===root)return false;scope=groups.get(parents.get(scope.id));expanded.clear();return true;},
        home:()=>{scope=root;expanded.clear();},reveal,toggle,collapseAll:()=>expanded.clear(),hasExpanded:()=>expanded.size>0,atRoot:()=>scope===root};
}
