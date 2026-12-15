/* SPDX-License-Identifier: GPL-3.0-only */
/* Bounded, deterministic layouts over existing edges; no new graph facts. */
'use strict';
function createStudioLayout({canvas, nodes, incoming, outgoing, shown, select, name, svg, errorClass, affected, labels, rerender, logs, visibilityKey, screenProjection=false, accept=()=>true, pathEdge=()=>false, cycleEdge=()=>false, cycleNode=()=>false}) {
    const $ = id => document.getElementById(id);
    const mode = $('layout-mode'), depth = $('layout-depth'), relation = $('layout-relation');
    const budget=$('layout-budget'), spatialMode=m=>['space','space-tree','overview'].includes(m);
    const nodeBudget=(m=mode.value)=>spatialMode(m)&&budget.value==='320'?320:80;
    const overviewIdentity=()=>visibilityKey()+'|'+nodeBudget();
    let moving=false,lastMotion=0,intervals=[],lastFPS=null;
    const setMetrics=ms=>{$('layout-metrics').textContent=labels.layout_frame_cpu+': '+ms.toFixed(1)+' ms'+(lastFPS===null?'':' · '+labels.layout_motion_fps+': '+lastFPS.toFixed(0));};
    const inline=$('layout-overview-inline');
    let overviewNotice='';
    const gpuToggle=$('layout-gpu');
    let gpuModel=null,gpuHover=null,gpuFrame=0;
    const gpu=createStudioWebGL($('graph-gpu'),canvas,()=>refreshGPU());
    function refreshGPU(){
        if(gpuFrame){cancelAnimationFrame(gpuFrame);gpuFrame=0;}
        const wanted=gpuToggle.checked&&scene?.spatial&&gpuModel;
        if(!wanted){gpu.hide();$('layout-gpu-status').textContent=labels.layout_gpu_svg;return;}
        $('layout-gpu-status').textContent=gpu.render(gpuModel,view,gpuHover)?labels.layout_gpu_active:labels.layout_gpu_fallback;
    }
    function scheduleGPU(){if(!gpuFrame)gpuFrame=requestAnimationFrame(()=>{gpuFrame=0;refreshGPU();});}
    gpuToggle.addEventListener('change',refreshGPU);
    if(typeof ResizeObserver!=='undefined')new ResizeObserver(scheduleGPU).observe(canvas);
    const palette = {project:'project', workspace_project:'project', module_candidate:'module', gradle_project_path:'module',
        file:'file', directory:'file', class:'class', method:'method', field:'method', gradle_artifact:'artifact',
        gradle_artifact_family:'artifact', gradle_artifact_request:'artifact'};
    let overview=null, overviewKey=null, pendingState=null;
    let base = [0,0,780,480], view = base.slice(), scene = null, yaw=.42, pitch=-.28, frame=0;
    mode.value = logs ? 'neighbors' : 'tree';
    if(nodes.size>80)depth.value='1';
    function controls(){
        depth.disabled = ['neighbors','overview'].includes(mode.value);
        gpuToggle.disabled=!spatialMode(mode.value);budget.disabled=!spatialMode(mode.value);
        $('layout-overview-controls').hidden=mode.value!=='overview';
        $('layout-cluster-legend').hidden=mode.value!=='overview';
        relation.disabled = !['tree','space-tree'].includes(mode.value);
        $('layout-isolate').disabled = !['network','space'].includes(mode.value);
        $('layout-legend').hidden = mode.value === 'neighbors';
    }
    const minimap=createStudioMinimap({svg,getView:()=>view.slice(),setView:v=>{view=v;apply();}});
    function apply(){canvas.setAttribute('viewBox',view.join(' '));scheduleGPU();minimap.schedule();}
    function fit(rect=base){base=rect.slice();view=rect.slice();apply();}
    function zoom(factor, anchor){
        const w=Math.max(base[2]/12,Math.min(base[2]*3,view[2]*factor)), h=w*base[3]/base[2];
        const p=anchor||{x:view[0]+view[2]/2,y:view[1]+view[3]/2};
        view=[p.x-(p.x-view[0])*w/view[2],p.y-(p.y-view[1])*h/view[3],w,h];apply();
    }
    $('layout-zoom-in').addEventListener('click',()=>zoom(.8));
    $('layout-zoom-out').addEventListener('click',()=>zoom(1.25));
    $('layout-isolate').addEventListener('click',()=>{mode.value=mode.value==='space'?'space-tree':'tree';relation.value='contains';controls();rerender();});
    $('layout-fit').addEventListener('click',()=>scene?fit(contentRect(projected(),scene.tree)):fit());
    for(const control of [mode,depth,relation,budget])control.addEventListener('change',()=>{controls();rerender();});
    inline.addEventListener('change',()=>{overviewNotice='';if(overview)overview.collapseAll();rerender();});
    $('layout-overview-collapse').addEventListener('click',()=>{overviewNotice='';if(overview){overview.collapseAll();rerender();}});
    for(const [id,action] of [['layout-overview-up','up'],['layout-overview-home','home']]){
        $(id).addEventListener('click',()=>{if(overview){overviewNotice='';overview[action]();rerender();}});
    }
    controls();
    const sceneNode=id=>scene?.overview?overview.lookup(id):nodes.get(id);
    const kind=n=>Object.hasOwn(palette,n.kind)?palette[n.kind]:'other';
    const usable=e=>accept(e)&&nodes.has(e.source)&&nodes.has(e.target)&&shown(nodes.get(e.source))&&shown(nodes.get(e.target));
    // Prefer the validated chain in the screen tree; keep all evidence in network/relations.
    const groupedOperation=e=>['contains','candidate_screen_use_owner'].includes(e.kind)&&
        nodes.get(e.target)?.kind==='android_fragment_operation'&&
        (incoming.get(e.target)||[]).some(step=>step.kind==='screen_transaction_step'&&usable(step)&&
            (incoming.get(step.source)||[]).some(parent=>parent.source===e.source&&parent.kind===e.kind&&usable(parent)));
    const outgoingTree=e=>relation.value==='navigation'?
        (['candidate_nav_start','candidate_nav_destination','candidate_nav_include','candidate_nav_host'].includes(e.kind)||
         (e.kind==='candidate_screen_class'&&nodes.get(e.source)?.kind==='android_navigation_destination')||
         (e.kind==='contains'&&['android_navigation_graph','android_navigation_destination','android_navigation_action','android_navigation_include'].includes(nodes.get(e.target)?.kind))):
        relation.value==='screens'?
        (!groupedOperation(e)&&(['candidate_screen_class','candidate_screen_use_owner','candidate_screen_layout_resource','candidate_layout_include','candidate_screen_container','candidate_screen_fragment_class','screen_transaction_step'].includes(e.kind)||
         (e.kind==='contains'&&screenProjection&&nodes.get(e.source)?.kind==='class'&&nodes.get(e.target)?.kind==='method')||
         (e.kind==='contains'&&['android_component','android_layout','android_layout_element','android_fragment_slot','android_layout_include','android_layout_use','android_semantic_layout_use','android_fragment_operation','android_fragment_transaction'].includes(nodes.get(e.target)?.kind)))):
        relation.value==='contains'?e.kind==='contains': ['calls','candidate_call','candidate_calls','unresolved_call','observed_call'].includes(e.kind)||e.kind.startsWith('interaction_');
    function collect(root,tree,limit=nodeBudget()){
        const edgeLimit=limit*3;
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
                if(tree)links.push(e);
                if(!children.has(id))children.set(id,[]);children.get(id).push(other);
            }
        }
        if(!tree){
            for(const id of ids)for(const e of outgoing.get(id)||[]){
                if(!usable(e)||!levels.has(e.target)||e.source===e.target)continue;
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
            const r=Math.min(285,100+level*60+Math.max(0,ids.length-8)*2);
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
        const left=Math.min(...xs)-210,right=Math.max(...xs)+210,top=Math.min(...ys)-65,bottom=Math.max(...ys)+65;
        const w=Math.max(580,right-left),h=Math.max(380,bottom-top);
        return {pos,rect:[(left+right-w)/2,(top+bottom-h)/2,w,h]};
    }
    function contentRect(pos,tree=false){
        const xs=[...pos.values()].map(p=>p[0]),ys=[...pos.values()].map(p=>p[1]);
        const left=Math.min(...xs)-210,right=Math.max(...xs)+210,top=Math.min(...ys)-65,bottom=Math.max(...ys)+65;
        const w=Math.max(tree?780:580,right-left),h=Math.max(tree?480:380,bottom-top);
        return [(left+right-w)/2,(top+bottom-h)/2,w,h];
    }
    function project(p){
        const [x,y,z=0]=p, a=x-550,b=y-340,c=Math.cos(yaw),s=Math.sin(yaw),u=Math.cos(pitch),v=Math.sin(pitch);
        const q=-a*s+z*c;
        return [550+a*c+z*s,340+b*u-q*v,b*v+q*u];
    }
    function projected(){return new Map([...scene.pos].map(([id,p])=>[id,scene.spatial?project(p):p]));}
    function schedule(){if(!frame)frame=requestAnimationFrame(now=>{
        frame=0;if(!scene)return;
        if(moving){if(lastMotion&&now-lastMotion>0&&now-lastMotion<250){intervals.push(now-lastMotion);if(intervals.length>12)intervals.shift();if(intervals.length>=2)lastFPS=1000*intervals.length/intervals.reduce((a,b)=>a+b,0);}lastMotion=now;}
        paint(moving);
    });}
    function move(id,dx,dy,branch){
        if(!scene||!scene.pos.has(id))return;
        const selected=new Set([id]), queue=[id];
        if(branch)for(let i=0;i<queue.length;i++){
            const children=scene.overview?(scene.graph.children.get(queue[i])||[]):scene.tree?(scene.graph.children.get(queue[i])||[]):(outgoing.get(queue[i])||[]).filter(e=>e.kind==='contains').map(e=>e.target);
            for(const child of children)if(scene.pos.has(child)&&!selected.has(child)){selected.add(child);queue.push(child);}
        }
        const c=Math.cos(yaw),s=Math.sin(yaw),u=Math.cos(pitch),v=Math.sin(pitch);
        const delta=scene.spatial?[c*dx+s*v*dy,u*dy,s*dx-c*v*dy]:[dx,dy,0];
        for(const key of selected){const p=scene.pos.get(key);p[0]+=delta[0];p[1]+=delta[1];if(scene.spatial)p[2]+=delta[2];}
        schedule();
    }
    const pointer=createStudioPointer({canvas,nodes,outgoing,incoming,shown,name,labels,getView:()=>view.slice(),setView:v=>{view=v;apply();},zoom,move,
        rotate:(dx,dy)=>{yaw+=dx*.009;pitch=Math.max(-1.45,Math.min(1.45,pitch+dy*.009));schedule();},is3d:()=>!!scene?.spatial,canMove:()=>!!scene,
        onGesture:active=>{
            if(active&&scene?.spatial){moving=true;lastMotion=0;intervals=[];lastFPS=null;}
            else if(!active&&moving){moving=false;lastMotion=0;schedule();}
        },accept,onHover:id=>{gpuHover=id;scheduleGPU();},overviewInfo:id=>scene?.overview&&scene.graph.ids.includes(id)?{node:overview.lookup(id),members:overview.isGroup(id)?overview.lookup(id).members:null,links:scene.graph.links,lookup:overview.lookup}:null});
    function overviewPositions(graph,previous){
        const pos=new Map(),rings=new Map();
        const roots=graph.ids.filter(id=>!graph.visualParents.has(id));
        const top=spatialPositions({ids:roots,levels:new Map(roots.map(id=>[id,0]))});
        for(const id of roots){
            pos.set(id,previous?.pos.get(id)?.slice()||top.pos.get(id));rings.set(id,top.rings.get(id));
        }
        // Parent anchors remain fixed; new children occupy local rings on the next layer.
        for(const [parent,kids] of graph.children){
            const anchor=pos.get(parent), local=spatialPositions({ids:kids,levels:new Map(kids.map(id=>[id,0]))});
            for(const id of kids){
                const [x,y,z]=local.pos.get(id);
                pos.set(id,previous?.pos.get(id)?.slice()||[anchor[0]+(x-550)*1.2,anchor[1]+210+y-340,anchor[2]+z*1.2]);
                rings.set(id,local.rings.get(id));
            }
        }
        return {pos,rings};
    }
    function snapshot(root){
        if(!root||(!scene&&mode.value!=='neighbors'))return null;
        return {focus:root.id,mode:mode.value,budget:nodeBudget(),depth:depth.value,relation:relation.value,inline:inline.checked,
            base:base.slice(),view:view.slice(),yaw,pitch,positions:scene?[...scene.pos].map(([id,p])=>[id,p.slice()]):[],
            overview:scene?.overview?overview.snapshot():null};
    }
    function restore(state,root){
        // Build the expected frontier before committing any controls or coordinates.
        if(!root||!shown(root))return false;
        let candidate=null,graph=null;
        const old=[depth.value,relation.value];
        const requested=state.budget||80;
        try{
            depth.value=state.depth;relation.value=state.relation;
            if(state.mode==='overview'){
                candidate=createStudioOverview({nodes,outgoing,shown,name,labels,affected,accept,pathEdge,cycleEdge,limit:80,edgeLimit:requested*3,expansionLimit:requested});
                if(!candidate.restore(state.overview,state.inline))return false;
                graph=candidate.view(state.inline);
            }else if(state.mode!=='neighbors'){
                graph=collect(root,['tree','space-tree'].includes(state.mode),requested);
            }
            const expected=new Set(graph?.ids||[]);
            if(state.positions.length!==expected.size||state.positions.some(([id])=>!expected.has(id)))return false;
        }finally{[depth.value,relation.value]=old;}
        mode.value=state.mode;budget.value=String(requested);depth.value=state.depth;relation.value=state.relation;inline.checked=state.inline;
        overview=candidate;overviewKey=overviewIdentity();overviewNotice='';scene=null;pendingState=state;
        return true;
    }
    function finishRestore(){
        if(!pendingState)return;
        const state=pendingState;pendingState=null;
        if(scene)scene.pos=new Map(state.positions.map(([id,p])=>[id,p.slice()]));
        base=state.base.slice();view=state.view.slice();yaw=state.yaw;pitch=state.pitch;apply();
    }
    function draw(root){
        controls();pointer.clear();gpuModel=null;moving=false;lastMotion=0;intervals=[];lastFPS=null;canvas.classList.remove('layout-moving');$('layout-metrics').textContent='';
        if(mode.value==='neighbors'){scene=null;minimap.update([]);gpu.hide();fit([0,0,780,480]);finishRestore();refreshGPU();return false;}
        if(mode.value==='overview'){
            const key=overviewIdentity();
            const changed=!overview||overviewKey!==key;
            if(changed){overview=createStudioOverview({nodes,outgoing,shown,name,labels,affected,accept,pathEdge,cycleEdge,limit:80,edgeLimit:nodeBudget()*3,expansionLimit:nodeBudget()});overviewKey=key;overviewNotice='';}
            const graph=overview.view(inline.checked);
            $('layout-overview-scope').textContent=graph.scopeName+' · '+labels.layout_overview_members+': '+graph.total;
            $('layout-overview-up').disabled=overview.atRoot();
            $('layout-overview-home').disabled=overview.atRoot()&&!overview.hasExpanded();
            $('layout-overview-collapse').disabled=!inline.checked||!overview.hasExpanded();
            $('layout-overview-notice').textContent=overviewNotice;
            if(!graph.ids.length){scene=null;minimap.update([]);gpu.hide();canvas.replaceChildren();fit([0,0,780,480]);refreshGPU();$('limit').textContent=labels.empty;return true;}
            const previous=!changed&&inline.checked&&scene?.overview&&scene.inline&&scene.graph.scopeId===graph.scopeId?scene:null;
            const {pos,rings}=inline.checked?overviewPositions(graph,previous):spatialPositions(graph);
            if(!previous){yaw=.42;pitch=-.65;}
            scene={root,tree:false,spatial:true,overview:true,inline:inline.checked,graph,pos,rings};
            if(!previous)fit(contentRect(projected()));finishRestore();paint();return true;
        }
        const tree=['tree','space-tree'].includes(mode.value), spatial=['space','space-tree'].includes(mode.value), graph=collect(root,tree);
        const {pos,rect,rings}=spatial?spatialPositions(graph):tree?treePositions(root,graph):networkPositions(root,graph);
        if(spatial){yaw=.42;pitch=-.65;}
        scene={root,tree,spatial,graph,pos,rings};
        fit(spatial?contentRect(projected()):rect);finishRestore();paint();return true;
    }
    function paint(motion=false){
        const started=performance.now();
        const {root,tree,spatial,graph}=scene,pos=projected(), flatTree=tree&&!spatial;
        const fast=motion&&spatial&&!!scene.elements;
        canvas.classList.toggle('layout-moving',fast);
        const elements=fast?scene.elements:{guides:new Map(),edges:[],nodes:new Map()};
        const radius=id=>(scene.overview&&overview.isGroup(id)?Math.min(24,12+Math.log2(sceneNode(id).members.length+1)*1.5):id===root.id?17:10)*(spatial?Math.max(.8,Math.min(1.25,1+pos.get(id)[2]*.0004)):1);
        gpuModel=spatial?{nodes:[],edges:[],guides:[]}:null;
        if(!fast){canvas.replaceChildren();
            const defs=svg('defs'),marker=svg('marker',{id:'layout-arrow',markerWidth:7,markerHeight:7,refX:6,refY:3,orient:'auto'});
            marker.append(svg('path',{d:'M0 0L6 3L0 6Z',fill:'currentColor'}));defs.append(marker);canvas.append(defs);
        }
        if(scene.overview&&scene.inline)for(const [child,parent] of graph.visualParents){
            const [x,y]=pos.get(parent),[a,b]=pos.get(child);
            if(gpuModel)gpuModel.guides.push({source:parent,target:child,a:[x,y],b:[a,b]});
            if(fast){const el=elements.guides.get(child);for(const [k,v] of Object.entries({x1:x,y1:y,x2:a,y2:b}))el.setAttribute(k,v);}
            else{const el=svg('line',{x1:x,y1:y,x2:a,y2:b,class:'cluster-guide','data-cluster-parent':parent,'aria-hidden':'true'});elements.guides.set(child,el);canvas.append(el);}
        }
        let edgeIndex=0;
        for(const e of graph.links){
            const [x,y]=pos.get(e.source),[a,b]=pos.get(e.target);
            if(e.source===e.target)continue;
            const distance=Math.max(1,Math.hypot(a-x,b-y)), start=radius(e.source), end=radius(e.target)+4;
            const d=flatTree?`M${x} ${y+22} C${x} ${y+62} ${a} ${b-62} ${a} ${b-22}`:`M${x+(a-x)*start/distance} ${y+(b-y)*start/distance} L${a-(a-x)*end/distance} ${b-(b-y)*end/distance}`;
            if(gpuModel)gpuModel.edges.push({source:e.source,target:e.target,a:[x+(a-x)*start/distance,y+(b-y)*start/distance],b:[a-(a-x)*end/distance,b-(b-y)*end/distance],candidate:!['resolved','declared'].includes(e.evidence),error:scene.overview?e.highlight:affected(e),path:scene.overview?e.path:pathEdge(e),cycle:scene.overview?e.cycle:cycleEdge(e),width:scene.overview?Math.min(5,1+Math.log2(e.count+1)):1.1});
            if(fast){elements.edges[edgeIndex++].setAttribute('d',d);continue;}
            const path=svg('path',{d,class:'edge'+(['resolved','declared'].includes(e.evidence)?'':' candidate')+((scene.overview?e.highlight:affected(e))?' error-edge':'')+((scene.overview?e.path:pathEdge(e))?' path-edge':'')+((scene.overview?e.cycle:cycleEdge(e))?' cycle-edge':''),'marker-end':'url(#layout-arrow)','data-source':e.source,'data-target':e.target});
            if(scene.overview){path.setAttribute('data-count',e.count);path.style.setProperty('--edge-weight',String(Math.min(5,1+Math.log2(e.count+1))));}
            path.append(svg('title',{},e.kind+' · '+(scene.overview?labels.layout_overview_cross+': '+e.count:e.evidence||'')));canvas.append(path);elements.edges.push(path);
        }
        const placed=[], circles=[...pos.values()];
        function labelPosition(x,y,label,r){
            const w=label.length*7.7+10,h=19;
            for(const [a,b] of [[x,y+r+18],[x,y-r-9],[x+w/2+r+7,y+5],[x-w/2-r-7,y+5]]){
                const box=[a-w/2,b-h,a+w/2,b+4];
                if(placed.some(p=>p[0]<box[2]&&p[2]>box[0]&&p[1]<box[3]&&p[3]>box[1])||circles.some(p=>p[0]>box[0]-10&&p[0]<box[2]+10&&p[1]>box[1]-10&&p[1]<box[3]+10))continue;
                placed.push(box);return [a,b];
            }
            return null;
        }
        const order=spatial?[...graph.ids].sort((a,b)=>pos.get(a)[2]-pos.get(b)[2]):graph.ids;
        for(const id of order){
            const n=sceneNode(id),cluster=scene.overview&&overview.isGroup(id),[x,y]=pos.get(id),r=radius(id);
            const cyclic=cluster?n.members.some(cycleNode):cycleNode(id);
            if(gpuModel){const mark=cluster?'':errorClass(n);gpuModel.nodes.push({id,p:[x,y],radius:r,kind:cluster?'cluster':kind(n),selected:id===root.id,cycle:cyclic,open:cluster&&graph.children.has(id),error:({'error-match':'#dc2626','error-candidate':'#d97706','error-ancestor':'#a855f7'})[mark]||null});}
            if(fast){const {g,halo,shape}=elements.nodes.get(id),[wx,wy,wz]=scene.pos.get(id);
                for(const [k,v] of Object.entries({'data-world-x':wx,'data-world-y':wy,'data-world-z':wz}))g.setAttribute(k,v);
                for(const [el,rr] of [[halo,r+6],[shape,r]]){el.setAttribute('cx',x);el.setAttribute('cy',y);el.setAttribute('r',rr);}
                continue;
            }
            const g=svg('g',{'data-id':id,'data-level':graph.levels.get(id),tabindex:0,role:'button','aria-label':name(n),class:'layout-node '+(cluster?'kind-cluster':'kind-'+kind(n))});
            if(cluster){g.setAttribute('data-cluster','true');g.setAttribute('data-members',n.members.length);g.setAttribute('aria-label',name(n)+' · '+n.members.length);
                if(scene.inline){const open=graph.children.has(id);g.setAttribute('aria-expanded',String(open));g.setAttribute('data-expanded',String(open));}
            }
            if(spatial){const [wx,wy,wz]=scene.pos.get(id);g.setAttribute('data-ring',scene.rings.get(id));g.setAttribute('data-world-x',wx);g.setAttribute('data-world-y',wy);g.setAttribute('data-world-z',wz);}
            const cls='layout-shape '+(id===root.id?'layout-selected ':'')+ (cluster?'':errorClass(n))+(cyclic?' cycle-node':'');
            const halo=flatTree?null:svg('circle',{cx:x,cy:y,r:r+6,class:'layout-halo'});
            if(halo)g.append(halo);
            const shape=flatTree?svg('rect',{x:x-90,y:y-22,width:180,height:44,rx:9,class:cls}):svg('circle',{cx:x,cy:y,r,class:cls});g.append(shape);
            elements.nodes.set(id,{g,halo,shape});
            const title=name(n),short=title.length>23?title.slice(0,22)+'…':title,label=cluster?(scene.inline?(graph.children.has(id)?'− ':'+ '):'')+short+' ('+n.members.length+')':short;
            g.append(svg('title',{},title+(cluster?' · '+n.members.length:'')));
            const labelAt=flatTree?[x,y+5]:labelPosition(x,y,label,r);
            if(labelAt)g.append(svg('text',{x:labelAt[0],y:labelAt[1],'text-anchor':'middle',class:'layout-label'},label));
            const activate=()=>{if(cluster){
                if(scene.inline){
                    overviewNotice=overview.toggle(id)?'':labels.layout_overview_budget.replace('{limit}',String(nodeBudget()));
                    rerender();
                }else if(overview.enter(id)){overviewNotice='';rerender();}
            }else select(id);};
            g.addEventListener('click',activate);g.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();activate();}});canvas.append(g);
        }
        scene.elements=elements;refreshGPU();
        minimap.update(graph.ids.map(id=>({p:pos.get(id),selected:id===root.id})));
        setMetrics(performance.now()-started);
        $('limit').textContent=labels.layout_shown+': '+graph.ids.length+' / '+graph.links.length+(scene.overview?' / '+graph.edgePairs+' · '+labels.layout_overview_cross+': '+graph.cross+' · '+labels.layout_overview_internal+': '+graph.internal:'')+(graph.truncated?' · '+labels.limit:'')+(tree&&graph.ids.length===1?' · '+labels.layout_no_children:'');
    }
    return {draw,snapshot,restore,clear:()=>{scene=null;minimap.update([]);overview=null;pendingState=null;overviewNotice='';gpuModel=null;moving=false;canvas.classList.remove('layout-moving');$('layout-metrics').textContent='';gpu.hide();pointer.clear();refreshGPU();},reveal:id=>{if(mode.value==='overview'&&overview&&overviewKey===overviewIdentity()){overviewNotice='';overview.reveal(id,inline.checked);}}};
}
