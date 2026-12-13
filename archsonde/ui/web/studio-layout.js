/* SPDX-License-Identifier: GPL-3.0-only */
/* Bounded, deterministic layouts over existing edges; no new graph facts. */
'use strict';
function createStudioLayout({canvas, nodes, incoming, outgoing, shown, select, name, svg, errorClass, affected, labels, rerender, logs}) {
    const $ = id => document.getElementById(id);
    const mode = $('layout-mode'), depth = $('layout-depth'), relation = $('layout-relation');
    const limit = 80, edgeLimit = 240;
    const palette = {project:'project', workspace_project:'project', module_candidate:'module', gradle_project_path:'module',
        file:'file', directory:'file', class:'class', method:'method', field:'method', gradle_artifact:'artifact',
        gradle_artifact_family:'artifact', gradle_artifact_request:'artifact'};
    let base = [0,0,780,480], view = base.slice(), drag = null;
    mode.value = logs ? 'neighbors' : 'tree';
    if(nodes.size>80)depth.value='1';
    function controls(){
        depth.disabled = mode.value === 'neighbors';
        relation.disabled = mode.value !== 'tree';
        $('layout-legend').hidden = mode.value === 'neighbors';
    }
    function apply(){canvas.setAttribute('viewBox',view.join(' '));}
    function fit(rect=base){base=rect.slice();view=rect.slice();apply();}
    function zoom(factor){
        const w=Math.max(base[2]/12,Math.min(base[2]*3,view[2]*factor)), h=w*base[3]/base[2];
        view=[view[0]+(view[2]-w)/2,view[1]+(view[3]-h)/2,w,h];apply();
    }
    $('layout-zoom-in').addEventListener('click',()=>zoom(.8));
    $('layout-zoom-out').addEventListener('click',()=>zoom(1.25));
    $('layout-fit').addEventListener('click',()=>fit());
    for(const control of [mode,depth,relation])control.addEventListener('change',()=>{controls();rerender();});
    canvas.addEventListener('wheel',e=>{if(!e.ctrlKey)return;e.preventDefault();zoom(e.deltaY<0?.8:1.25);},{passive:false});
    canvas.addEventListener('pointerdown',e=>{
        if(e.button!==0 || e.target.closest('g[data-id]'))return;
        drag={id:e.pointerId,x:e.clientX,y:e.clientY,view:view.slice()};canvas.setPointerCapture(e.pointerId);
    });
    canvas.addEventListener('pointermove',e=>{
        if(!drag||drag.id!==e.pointerId)return;
        const rect=canvas.getBoundingClientRect(), scale=Math.min(rect.width/view[2],rect.height/view[3]);
        if(scale>0){view=[drag.view[0]-(e.clientX-drag.x)/scale,drag.view[1]-(e.clientY-drag.y)/scale,view[2],view[3]];apply();}
    });
    for(const type of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(type,()=>{drag=null;});
    controls();
    const kind=n=>Object.hasOwn(palette,n.kind)?palette[n.kind]:'other';
    const usable=e=>nodes.has(e.source)&&nodes.has(e.target)&&shown(nodes.get(e.source))&&shown(nodes.get(e.target));
    const outgoingTree=e=>relation.value==='contains'?e.kind==='contains': ['calls','candidate_call','candidate_calls'].includes(e.kind);
    function collect(root,tree){
        const levels=new Map([[root.id,0]]), ids=[root.id], links=[], children=new Map();
        let truncated=false;
        for(let i=0;i<ids.length;i++){
            const id=ids[i], level=levels.get(id);
            if(level>=Number(depth.value))continue;
            const edges=tree?(outgoing.get(id)||[]).filter(outgoingTree):[...(outgoing.get(id)||[]),...(incoming.get(id)||[])];
            for(const e of edges){
                if(!usable(e))continue;
                const other=e.source===id?e.target:e.source;
                if(levels.has(other))continue;
                if(ids.length>=limit){truncated=true;continue;}
                levels.set(other,level+1);ids.push(other);
                if(tree){links.push(e);if(!children.has(id))children.set(id,[]);children.get(id).push(other);}
            }
        }
        if(!tree){
            for(const id of ids)for(const e of outgoing.get(id)||[]){
                if(!levels.has(e.target)||e.source===e.target)continue;
                if(links.length>=edgeLimit){truncated=true;break;}
                links.push(e);
            }
        }
        return {ids,levels,links,children,truncated};
    }
    function treePositions(root, graph){
        const pos=new Map();let leaf=0;
        function place(id){
            const kids=graph.children.get(id)||[];
            for(const child of kids)place(child);
            // Use the midpoint of first and last child; one-child chains keep their x.
            const center=kids.length?(pos.get(kids[0])[0]+pos.get(kids[kids.length-1])[0])/2:110+leaf++*205;
            pos.set(id,[center,65+graph.levels.get(id)*116]);return center;
        }
        place(root.id);
        const width=Math.max(780,leaf*205+20), shift=(width-(leaf*205+20))/2;
        for(const p of pos.values())p[0]+=shift;
        return {pos,rect:[0,0,width,Math.max(480,Math.max(...graph.levels.values())*116+140)]};
    }
    function networkPositions(root, graph){
        const pos=new Map([[root.id,[550,340]]]);
        const groups=new Map();
        for(const id of graph.ids.slice(1)){
            const level=graph.levels.get(id);if(!groups.has(level))groups.set(level,[]);groups.get(level).push(id);
        }
        for(const [level,ids] of groups){
            ids.sort((a,b)=>kind(nodes.get(a)).localeCompare(kind(nodes.get(b)))||a.localeCompare(b));
            const r=Math.min(285,100+level*60);
            ids.forEach((id,i)=>{const angle=2*Math.PI*i/ids.length;pos.set(id,[550+r*1.5*Math.cos(angle),340+r*Math.sin(angle)]);});
        }
        // Small deterministic force relaxation, bounded by node and edge limits.
        for(let step=0;step<65;step++){
            const force=new Map(graph.ids.map(id=>[id,[0,0]]));
            for(let i=0;i<graph.ids.length;i++)for(let j=i+1;j<graph.ids.length;j++){
                const a=graph.ids[i],b=graph.ids[j],p=pos.get(a),q=pos.get(b);
                const dx=p[0]-q[0]||.01,dy=p[1]-q[1],d=Math.max(1,Math.hypot(dx,dy)),f=Math.min(12,2600/(d*d));
                force.get(a)[0]+=dx/d*f;force.get(a)[1]+=dy/d*f;force.get(b)[0]-=dx/d*f;force.get(b)[1]-=dy/d*f;
            }
            for(const e of graph.links){
                const p=pos.get(e.source),q=pos.get(e.target),dx=q[0]-p[0],dy=q[1]-p[1],d=Math.max(1,Math.hypot(dx,dy)),f=(d-125)*.025;
                force.get(e.source)[0]+=dx/d*f;force.get(e.source)[1]+=dy/d*f;force.get(e.target)[0]-=dx/d*f;force.get(e.target)[1]-=dy/d*f;
            }
            for(const id of graph.ids.slice(1)){
                const p=pos.get(id),f=force.get(id);p[0]=Math.max(50,Math.min(1050,p[0]+Math.max(-15,Math.min(15,f[0]))));p[1]=Math.max(40,Math.min(640,p[1]+Math.max(-15,Math.min(15,f[1]))));
            }
        }
        const xs=[...pos.values()].map(p=>p[0]), ys=[...pos.values()].map(p=>p[1]);
        const left=Math.min(...xs)-110,right=Math.max(...xs)+110,top=Math.min(...ys)-65,bottom=Math.max(...ys)+65;
        const w=Math.max(580,right-left),h=Math.max(380,bottom-top);
        return {pos,rect:[(left+right-w)/2,(top+bottom-h)/2,w,h]};
    }
    function draw(root){
        controls();
        if(mode.value==='neighbors'){fit([0,0,780,480]);return false;}
        const tree=mode.value==='tree', graph=collect(root,tree), {pos,rect}=tree?treePositions(root,graph):networkPositions(root,graph);
        canvas.replaceChildren();fit(rect);
        const defs=svg('defs'),marker=svg('marker',{id:'layout-arrow',markerWidth:7,markerHeight:7,refX:6,refY:3,orient:'auto'});
        marker.append(svg('path',{d:'M0 0L6 3L0 6Z',fill:'currentColor'}));defs.append(marker);canvas.append(defs);
        for(const e of graph.links){
            const [x,y]=pos.get(e.source),[a,b]=pos.get(e.target);
            if(e.source===e.target)continue;
            const distance=Math.max(1,Math.hypot(a-x,b-y)), start=e.source===root.id?17:10, end=e.target===root.id?21:14;
            const d=tree?`M${x} ${y+22} C${x} ${y+62} ${a} ${b-62} ${a} ${b-22}`:`M${x+(a-x)*start/distance} ${y+(b-y)*start/distance} L${a-(a-x)*end/distance} ${b-(b-y)*end/distance}`;
            const path=svg('path',{d,class:'edge'+(['resolved','declared'].includes(e.evidence)?'':' candidate')+(affected(e)?' error-edge':''),'marker-end':'url(#layout-arrow)','data-source':e.source,'data-target':e.target});
            path.append(svg('title',{},e.kind+' · '+(e.evidence||'')));canvas.append(path);
        }
        for(const id of graph.ids){
            const n=nodes.get(id),[x,y]=pos.get(id),g=svg('g',{'data-id':id,tabindex:0,role:'button','aria-label':name(n),class:'layout-node kind-'+kind(n)});
            const cls='layout-shape '+(id===root.id?'layout-selected ':'')+errorClass(n);
            g.append(tree?svg('rect',{x:x-90,y:y-22,width:180,height:44,rx:9,class:cls}):svg('circle',{cx:x,cy:y,r:id===root.id?17:10,class:cls}));
            const title=name(n),label=title.length>23?title.slice(0,22)+'…':title;
            g.append(svg('title',{},title),svg('text',{x,y:tree?y+5:y+28,'text-anchor':'middle',class:'layout-label'},label));
            g.addEventListener('click',()=>select(id));g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select(id);}});canvas.append(g);
        }
        $('limit').textContent=labels.layout_shown+': '+graph.ids.length+' / '+graph.links.length+(graph.truncated?' · '+labels.limit:'')+(tree&&graph.ids.length===1?' · '+labels.layout_no_children:'');
        return true;
    }
    return {draw};
}
