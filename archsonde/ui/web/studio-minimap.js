/* SPDX-License-Identifier: GPL-3.0-only */
/* Current projected scene, not a second graph analysis. */
'use strict';
function studioMiniBounds(points,view){
    let l=view[0],t=view[1],r=l+view[2],b=t+view[3];
    for(const p of points){l=Math.min(l,p[0]-24);t=Math.min(t,p[1]-24);r=Math.max(r,p[0]+24);b=Math.max(b,p[1]+24);}
    const pad=Math.max(10,Math.max(r-l,b-t)*.04);
    return [l-pad,t-pad,r-l+2*pad,b-t+2*pad];
}
function createStudioMinimap({svg,getView,setView}){
    const map=document.getElementById('layout-minimap'), container=document.getElementById('layout-minimap-wrap'),toggle=document.getElementById('layout-minimap-toggle');
    let points=[],available=false,bounds=null,drag=null,raf=0;
    const dots=svg('path',{class:'mini-dots','aria-hidden':'true'}),selected=svg('circle',{class:'mini-selected','aria-hidden':'true'}),camera=svg('rect',{class:'mini-camera','aria-hidden':'true'});
    map.append(dots,selected,camera);
    function sync(){
        toggle.disabled=!available;container.hidden=!available||!toggle.checked;
        if(container.hidden)drag=null;
    }
    function draw(){
        if(container.hidden)return;
        const view=getView();
        if(drag===null)bounds=studioMiniBounds(points.map(p=>p.p),view);
        map.setAttribute('viewBox',bounds.join(' '));
        const radius=Math.max(bounds[2],bounds[3])*.009;
        dots.setAttribute('d',points.map(({p:[x,y]})=>'M'+(x-radius)+' '+y+'a'+radius+' '+radius+' 0 1 0 '+(radius*2)+' 0a'+radius+' '+radius+' 0 1 0 '+(-radius*2)+' 0').join(' '));
        const focus=points.find(p=>p.selected);
        selected.setAttribute('visibility',focus?'visible':'hidden');
        if(focus){selected.setAttribute('cx',focus.p[0]);selected.setAttribute('cy',focus.p[1]);selected.setAttribute('r',radius*1.8);}
        for(const [k,v] of Object.entries({x:view[0],y:view[1],width:view[2],height:view[3]}))camera.setAttribute(k,v);
    }
    function schedule(){if(!raf)raf=requestAnimationFrame(()=>{raf=0;draw();});}
    function update(p){points=p;available=points.length>0;sync();schedule();}
    toggle.addEventListener('change',()=>{sync();schedule();});
    function pan(x,y){const v=getView();setView([x-v[2]/2,y-v[3]/2,v[2],v[3]]);}
    function world(e){const m=map.getScreenCTM();return m?new DOMPoint(e.clientX,e.clientY).matrixTransform(m.inverse()):null;}
    map.addEventListener('pointerdown',e=>{
        if(e.button!==0||!available||drag!==null||!bounds)return;
        const p=world(e);if(!p)return;
        e.preventDefault();drag=e.pointerId;map.setPointerCapture(e.pointerId);pan(p.x,p.y);schedule();
    });
    map.addEventListener('pointermove',e=>{if(drag!==e.pointerId)return;const p=world(e);if(p)pan(p.x,p.y);});
    function end(e){if(drag===e.pointerId){drag=null;schedule();}}
    for(const type of ['pointerup','pointercancel','lostpointercapture'])map.addEventListener(type,end);
    map.addEventListener('keydown',e=>{
        if(!available||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key))return;
        e.preventDefault();const v=getView(),dx=e.key==='ArrowLeft'?-1:e.key==='ArrowRight'?1:0,dy=e.key==='ArrowUp'?-1:e.key==='ArrowDown'?1:0;
        setView([v[0]+dx*v[2]*.15,v[1]+dy*v[3]*.15,v[2],v[3]]);
    });
    sync();
    return {update,schedule};
}
