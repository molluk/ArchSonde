/* SPDX-License-Identifier: GPL-3.0-only */
'use strict';
function createStudioWorkspace({labels}){
    const $=id=>document.getElementById(id), body=document.body, root=document.documentElement;
    const panels=[['layout-panel-nodes','studio-nodes','nodes-closed'],['layout-panel-details','studio-details','details-closed'],['layout-panel-relations','studio-relations','relations-closed']];
    const focus=$('layout-focus'), fullscreen=$('layout-fullscreen'), status=$('layout-workspace-status');
    function sync(){
        const focused=body.classList.contains('studio-focus');
        focus.setAttribute('aria-pressed',String(focused));
        for(const [button,panel,cls] of panels){
            const closed=body.classList.contains(cls);
            $(panel).hidden=closed;
            $(button).setAttribute('aria-pressed',String(!closed&&!focused));
            $(button).disabled=focused;
        }
        fullscreen.setAttribute('aria-pressed',String(document.fullscreenElement===root));
    }
    for(const [button,panel,cls] of panels)$(button).addEventListener('click',()=>{body.classList.toggle(cls);sync();});
    focus.addEventListener('click',()=>{body.classList.toggle('studio-focus');sync();});
    fullscreen.addEventListener('click',async()=>{
        status.textContent='';
        try{
            if(document.fullscreenElement)await document.exitFullscreen();
            else if(root.requestFullscreen)await root.requestFullscreen();
            else throw Error('Fullscreen unavailable');
        }catch{
            body.classList.add('studio-focus');sync();status.textContent=labels.layout_fullscreen_fallback;
        }
    });
    document.addEventListener('fullscreenchange',()=>{status.textContent='';sync();});
    document.addEventListener('keydown',e=>{
        if(e.key==='Escape'&&!document.fullscreenElement&&body.classList.contains('studio-focus')){
            body.classList.remove('studio-focus');sync();focus.focus();
        }
    });
    sync();
}
