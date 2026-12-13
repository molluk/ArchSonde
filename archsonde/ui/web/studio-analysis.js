/* SPDX-License-Identifier: GPL-3.0-only */
/* Directed unweighted BFS over the exported graph, preserving original edge objects. */
'use strict';
function studioShortestPath({start,end,nodes,outgoing,shown,accept}){
    if(!nodes.has(start)||!nodes.has(end)||!shown(nodes.get(start))||!shown(nodes.get(end)))return null;
    const parent=new Map([[start,null]]), queue=[start];
    for(let i=0;i<queue.length&&!parent.has(end);i++){
        for(const e of outgoing.get(queue[i])||[]){
            if(!accept(e)||parent.has(e.target)||!nodes.has(e.target)||!shown(nodes.get(e.target)))continue;
            parent.set(e.target,e);queue.push(e.target);
            if(e.target===end)break;
        }
    }
    if(!parent.has(end))return null;
    const edges=[];
    for(let id=end;id!==start;){const e=parent.get(id);edges.push(e);id=e.source;}
    edges.reverse();return {nodes:[start,...edges.map(e=>e.target)],edges,visited:parent.size};
}
function createStudioAnalysis({nodes,edges,outgoing,shown,name,labels,current,select,changed}){
    const $=id=>document.getElementById(id), kind=$('analysis-kind'), verified=$('analysis-verified');
    const kinds=[...new Set(edges.map(e=>String(e.kind||'')))].sort();
    for(let i=0;i<kinds.length;i++){const opt=document.createElement('option');opt.value=String(i);opt.textContent=kinds[i]||labels.analysis_unknown;kind.append(opt);}
    let start=null,end=null,marked=new Set(),result=null;
    const accept=e=>(kind.value==='all'||String(e.kind||'')===kinds[Number(kind.value)])&&(!verified.checked||['declared','resolved'].includes(e.evidence));
    const key=()=>JSON.stringify([kind.value==='all'?null:kinds[Number(kind.value)],verified.checked]);
    const text=(tag,value)=>{const el=document.createElement(tag);el.textContent=value;return el;};
    function sync(){
        for(const [id,target] of [['analysis-start',start],['analysis-end',end]])$(id).textContent=target===null?labels.empty:name(nodes.get(target));
        $('analysis-run').disabled=start===null||end===null;
        $('analysis-clear').disabled=!result&&start===null&&end===null;
    }
    function resetResult(){marked=new Set();result=null;$('analysis-result').replaceChildren();$('analysis-status').textContent='';}
    const cycles=createStudioCycles({nodes,edges,shown,accept,name,labels,select,changed});
    function invalidate(){
        cycles.clear();
        if(start!==null&&!shown(nodes.get(start)))start=null;
        if(end!==null&&!shown(nodes.get(end)))end=null;
        resetResult();sync();
    }
    for(const [button,isStart] of [['analysis-use-start',true],['analysis-use-end',false]])$(button).addEventListener('click',()=>{
        const id=current();if(id===null||!nodes.has(id)||!shown(nodes.get(id)))return;
        if(isStart)start=id;else end=id;
        resetResult();sync();changed();
    });
    $('analysis-swap').addEventListener('click',()=>{[start,end]=[end,start];resetResult();sync();changed();});
    for(const el of [kind,verified])el.addEventListener('change',()=>{invalidate();changed();});
    $('analysis-reset-filter').addEventListener('click',()=>{kind.value='all';verified.checked=false;invalidate();changed();});
    $('analysis-clear').addEventListener('click',()=>{start=null;end=null;resetResult();sync();changed();});
    $('analysis-run').addEventListener('click',()=>{
        resetResult();
        result=studioShortestPath({start,end,nodes,outgoing,shown,accept});
        if(!result){$('analysis-status').textContent=labels.analysis_no_path;sync();changed();return;}
        marked=new Set(result.edges);
        $('analysis-status').textContent=labels.analysis_steps+': '+result.edges.length+' · '+labels.analysis_visited+': '+result.visited;
        const list=$('analysis-result'), cap=150;
        for(let i=0;i<Math.min(result.nodes.length,cap);i++){
            const li=document.createElement('li'),b=text('button',name(nodes.get(result.nodes[i])));b.type='button';b.dataset.id=result.nodes[i];
            b.addEventListener('click',()=>select(result.nodes[i]));li.append(b);
            if(i){const e=result.edges[i-1];li.append(text('small',[e.kind,e.evidence,e.path,e.line].filter(v=>v!==undefined&&v!=='').join(' · ')));}
            list.append(li);
        }
        if(result.nodes.length>cap)list.append(text('li',labels.limit+' · '+result.nodes.length));
        sync();changed();
    });
    sync();
    return {accept,key,active:()=>kind.value!=='all'||verified.checked,marked:e=>marked.has(e),cycleEdge:cycles.edge,cycleNode:cycles.node,invalidate};
}
