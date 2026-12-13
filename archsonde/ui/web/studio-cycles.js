/* SPDX-License-Identifier: GPL-3.0-only */
/* Iterative Kosaraju: O(V+E), no recursion even on a deep graph. */
'use strict';
function studioCyclicComponents({nodes,edges,shown,accept}){
    const forward=new Map(),reverse=new Map();
    for(const [id,n] of nodes)if(shown(n)){forward.set(id,[]);reverse.set(id,[]);}
    const accepted=[];
    for(const e of edges){
        if(!forward.has(e.source)||!forward.has(e.target)||!accept(e))continue;
        forward.get(e.source).push(e.target);reverse.get(e.target).push(e.source);accepted.push(e);
    }
    const visited=new Set(),order=[];
    for(const id of forward.keys()){
        if(visited.has(id))continue;
        visited.add(id);const stack=[[id,0]];
        while(stack.length){
            const top=stack[stack.length-1],adj=forward.get(top[0]);
            if(top[1]===adj.length){order.push(top[0]);stack.pop();continue;}
            const other=adj[top[1]++];
            if(!visited.has(other)){visited.add(other);stack.push([other,0]);}
        }
    }
    const owner=new Map(),groups=[];
    for(let i=order.length-1;i>=0;i--){
        const id=order[i];if(owner.has(id))continue;
        const group={nodes:[],edges:[],candidate:0,selfLoops:0};
        const stack=[id];owner.set(id,group);
        while(stack.length){
            const v=stack.pop();group.nodes.push(v);
            for(const u of reverse.get(v))if(!owner.has(u)){owner.set(u,group);stack.push(u);}
        }
        groups.push(group);
    }
    for(const e of accepted){
        const g=owner.get(e.source);if(g!==owner.get(e.target))continue;
        g.edges.push(e);if(!['resolved','declared'].includes(e.evidence))g.candidate++;
        if(e.source===e.target)g.selfLoops++;
    }
    const cyclic=groups.filter(g=>g.nodes.length>1||g.selfLoops);
    for(const g of cyclic)g.nodes.sort();
    cyclic.sort((a,b)=>b.nodes.length-a.nodes.length||b.edges.length-a.edges.length||(a.nodes[0]<b.nodes[0]?-1:1));
    return {groups:cyclic,scannedNodes:forward.size,scannedEdges:accepted.length};
}
function createStudioCycles({nodes,edges,shown,accept,name,labels,select,changed}){
    const $=id=>document.getElementById(id),pageSize=30,memberSize=50;
    let result=null,selected=-1,page=0,memberPage=0,edgeSet=new Set(),nodeSet=new Set();
    function text(tag,value){const el=document.createElement(tag);el.textContent=value;return el;}
    function button(value,action){const b=text('button',value);b.type='button';b.addEventListener('click',action);return b;}
    function sync(){
        const groups=result?.groups||[],g=groups[selected];
        $('cycles-clear').disabled=!result;
        $('cycles-prev').disabled=page===0;
        $('cycles-next').disabled=(page+1)*pageSize>=groups.length;
        $('cycles-page').textContent=groups.length?String(page+1)+' / '+Math.ceil(groups.length/pageSize):'';
        $('cycles-members-prev').disabled=!g||memberPage===0;
        $('cycles-members-next').disabled=!g||(memberPage+1)*memberSize>=g.nodes.length;
        $('cycles-members-page').textContent=g?String(memberPage+1)+' / '+Math.ceil(g.nodes.length/memberSize):'';
        const list=$('cycles-groups');list.replaceChildren();
        for(let i=page*pageSize;i<Math.min(groups.length,(page+1)*pageSize);i++){
            const group=groups[i],li=document.createElement('li');
            const b=button('#'+(i+1)+' · '+labels.cycles_nodes+': '+group.nodes.length+' · '+labels.cycles_edges+': '+group.edges.length,()=>choose(i));
            b.dataset.group=String(i);b.setAttribute('aria-pressed',String(i===selected));
            li.append(b,text('small',name(nodes.get(group.nodes[0]))));list.append(li);
        }
        const members=$('cycles-members');members.replaceChildren();
        $('cycles-detail').hidden=!g;
        if(!g)return;
        $('cycles-summary').textContent=labels.cycles_nodes+': '+g.nodes.length+' · '+labels.cycles_edges+': '+g.edges.length+' · '+labels.cycles_candidate+': '+g.candidate+' · '+labels.cycles_self+': '+g.selfLoops;
        for(const id of g.nodes.slice(memberPage*memberSize,(memberPage+1)*memberSize)){
            const li=document.createElement('li'),b=button(name(nodes.get(id)),()=>select(id));b.dataset.id=id;li.append(b);members.append(li);
        }
    }
    function choose(index){
        selected=index;memberPage=0;const g=result.groups[index];
        edgeSet=new Set(g.edges);nodeSet=new Set(g.nodes);sync();changed();
    }
    function clear(){
        result=null;selected=-1;page=0;memberPage=0;edgeSet=new Set();nodeSet=new Set();
        $('cycles-status').textContent='';sync();
    }
    $('cycles-run').addEventListener('click',()=>{
        clear();result=studioCyclicComponents({nodes,edges,shown,accept});
        $('cycles-status').textContent=(result.groups.length?labels.cycles_found+': '+result.groups.length:labels.cycles_none)+' · '+labels.cycles_scanned+': '+result.scannedNodes+' / '+result.scannedEdges;
        if(result.groups.length)choose(0);else{sync();changed();}
    });
    $('cycles-clear').addEventListener('click',()=>{clear();changed();});
    $('cycles-prev').addEventListener('click',()=>{if(page>0){page--;sync();}});
    $('cycles-next').addEventListener('click',()=>{if(result&&(page+1)*pageSize<result.groups.length){page++;sync();}});
    $('cycles-members-prev').addEventListener('click',()=>{if(memberPage>0){memberPage--;sync();}});
    $('cycles-members-next').addEventListener('click',()=>{if(result?.groups[selected]&&(memberPage+1)*memberSize<result.groups[selected].nodes.length){memberPage++;sync();}});
    sync();
    return {clear,edge:e=>edgeSet.has(e),node:id=>nodeSet.has(id)};
}
