/* SPDX-License-Identifier: GPL-3.0-only */
/* Mouse gestures and safe previews for the existing graph canvas. */
'use strict';
function createStudioPointer({canvas, nodes, outgoing, incoming, shown, name, labels, getView, setView, zoom, move, rotate, is3d, canMove, overviewInfo, onHover, onGesture, accept=()=>true}) {
    const tip=document.getElementById('layout-preview');
    let drag=null, suppress=false, hovered=null;
    const nodeAt=e=>e.target.closest('g[data-id]')?.dataset.id;
    function point(x,y){
        const matrix=canvas.getScreenCTM();
        return matrix?new DOMPoint(x,y).matrixTransform(matrix.inverse()):null;
    }
    function clear(){
        const changed=hovered!==null;hovered=null;tip.hidden=true;if(!changed)return;onHover?.(null);
        for(const el of canvas.querySelectorAll('.layout-highlight,.layout-dim'))el.classList.remove('layout-highlight','layout-dim');
    }
    function preview(id,x,y){
        const info=overviewInfo?.(id);
        if((!info&&!nodes.has(id))||drag)return;
        if(hovered!==id){
            clear();hovered=id;onHover?.(id);
            if(info?.members){
                const text=(tag,value)=>{const el=document.createElement(tag);el.textContent=value;return el;};
                tip.replaceChildren(text('strong',name(info.node)),text('small',labels.layout_group),text('b',labels.layout_overview_members+': '+info.members.length));
                const list=document.createElement('ul');for(const child of info.members.slice(0,8))list.append(text('li',name(nodes.get(child))));tip.append(list);
                if(info.members.length>8)tip.append(text('small','+'+(info.members.length-8)));
                const linked=new Set([id]);for(const e of info.links){if(e.source===id)linked.add(e.target);if(e.target===id)linked.add(e.source);}
                for(const el of canvas.querySelectorAll('g[data-id]'))el.classList.add(linked.has(el.dataset.id)?'layout-highlight':'layout-dim');
                for(const el of canvas.querySelectorAll('path[data-source]'))el.classList.add(el.dataset.source===id||el.dataset.target===id?'layout-highlight':'layout-dim');
            }else{
            const n=nodes.get(id), outs=(outgoing.get(id)||[]).filter(e=>accept(e)&&shown(nodes.get(e.target))), ins=(incoming.get(id)||[]).filter(e=>accept(e)&&shown(nodes.get(e.source)));
            const children=[...new Set(outs.filter(e=>e.kind==='contains').map(e=>e.target))];
            const text=(tag,value)=>{const el=document.createElement(tag);el.textContent=value;return el;};
            tip.replaceChildren(text('strong',name(n)),text('small',n.kind||''));
            if(n.path)tip.append(text('small',n.path));
            tip.append(text('p',labels.incoming+': '+ins.length+' · '+labels.outgoing+': '+outs.length));
            tip.append(text('b',labels.layout_contents+': '+children.length));
            if(children.length){const list=document.createElement('ul');for(const child of children.slice(0,8))list.append(text('li',name(nodes.get(child))));tip.append(list);if(children.length>8)tip.append(text('small','+'+(children.length-8)));}
            if(!children.length&&outs.length){const related=[...new Set(outs.map(e=>e.target))];tip.append(text('b',labels.layout_related+': '+related.length));const list=document.createElement('ul');for(const child of related.slice(0,8))list.append(text('li',name(nodes.get(child))));tip.append(list);if(related.length>8)tip.append(text('small','+'+(related.length-8)));}
            const linked=new Set([id]);for(const e of (info?info.links.filter(e=>e.source===id||e.target===id):[...ins,...outs]))linked.add(e.source===id?e.target:e.source);
            for(const el of canvas.querySelectorAll('g[data-id]'))el.classList.add(linked.has(el.dataset.id)?'layout-highlight':'layout-dim');
            for(const el of canvas.querySelectorAll('path[data-source]'))el.classList.add(el.dataset.source===id||el.dataset.target===id?'layout-highlight':'layout-dim');
            }
        }
        tip.hidden=false;
        const w=tip.offsetWidth,h=tip.offsetHeight;
        tip.style.left=Math.max(8,Math.min(x+16,window.innerWidth-w-8))+'px';
        tip.style.top=Math.max(8,Math.min(y+16,window.innerHeight-h-8))+'px';
    }
    canvas.addEventListener('wheel',e=>{e.preventDefault();const p=point(e.clientX,e.clientY);zoom(e.deltaY<0?.8:1.25,p);},{passive:false});
    canvas.addEventListener('contextmenu',e=>e.preventDefault());
    canvas.addEventListener('pointerdown',e=>{
        suppress=false;if(![0,1,2].includes(e.button)||drag)return;
        if(e.button!==0)e.preventDefault();
        const id=nodeAt(e), p=point(e.clientX,e.clientY);if(!p)return;
        const action=e.button===0&&id&&canMove()?'node':e.button===0&&is3d()&&!e.shiftKey?'rotate':'pan';
        // Leave a plain click in the old neighbor mode to its existing handler.
        if(id&&e.button===0&&!canMove())return;
        drag={pointer:e.pointerId,action,id,branch:e.shiftKey,startX:e.clientX,startY:e.clientY,x:e.clientX,y:e.clientY,active:false};
        clear();
    });
    canvas.addEventListener('pointermove',e=>{
        if(!drag){const id=nodeAt(e);if(id)preview(id,e.clientX,e.clientY);else clear();return;}
        if(e.pointerId!==drag.pointer)return;
        if(!drag.active&&Math.hypot(e.clientX-drag.startX,e.clientY-drag.startY)<4)return;
        if(!drag.active){drag.active=true;suppress=true;canvas.setPointerCapture(e.pointerId);if(drag.action==='node'||drag.action==='rotate')onGesture?.(true);}
        const p=point(e.clientX,e.clientY),last=point(drag.x,drag.y);
        if(!p||!last)return;
        const dx=p.x-last.x,dy=p.y-last.y;
        if(drag.action==='node')move(drag.id,dx,dy,drag.branch);
        else if(drag.action==='rotate')rotate(e.clientX-drag.x,e.clientY-drag.y);
        else{const v=getView();setView([v[0]-dx,v[1]-dy,v[2],v[3]]);}
        drag.x=e.clientX;drag.y=e.clientY;
    });
    function finish(e){if(drag&&e.pointerId===drag.pointer){const active=drag.active;drag=null;clear();if(active)onGesture?.(false);}}
    for(const type of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(type,finish);
    window.addEventListener('pointerup',finish);window.addEventListener('pointercancel',finish);
    canvas.addEventListener('pointerleave',()=>{if(!drag)clear();});
    canvas.addEventListener('click',e=>{if(suppress){e.preventDefault();e.stopImmediatePropagation();suppress=false;}},true);
    canvas.addEventListener('focusin',e=>{const id=nodeAt(e);if(id){const r=e.target.getBoundingClientRect();preview(id,r.right,r.top);}});
    canvas.addEventListener('focusout',clear);
    return {clear};
}
