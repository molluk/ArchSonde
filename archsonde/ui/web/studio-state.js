/* SPDX-License-Identifier: GPL-3.0-only */
/* Versioned local presentation state. Never imports graph data or executable code. */
'use strict';
const STUDIO_STATE_LIMIT=1024*1024;
function parseStudioState(raw,fingerprint,visibility){
    if(typeof raw!=='string'||raw.length>STUDIO_STATE_LIMIT)return null;
    let s;try{s=JSON.parse(raw);}catch{return null;}
    if(!s||s.version!==1||s.fingerprint!==fingerprint||s.visibility!==visibility||typeof s.focus!=='string')return null;
    if(!['tree','network','space-tree','space','overview','neighbors'].includes(s.mode)||!['1','2','3','4','8','16','32'].includes(s.depth)||!['contains','calls','screens','navigation'].includes(s.relation)||typeof s.inline!=='boolean')return null;
    const number=x=>typeof x==='number'&&Number.isFinite(x)&&Math.abs(x)<=1e8;
    const rect=r=>Array.isArray(r)&&r.length===4&&r.every(number)&&r[2]>=.001&&r[3]>=.001;
    if(!rect(s.base)||!rect(s.view)||!number(s.yaw)||!number(s.pitch)||Math.abs(s.pitch)>1.45)return null;
    const dims=['space','space-tree','overview'].includes(s.mode)?3:2;
    const budget=s.budget===undefined?80:s.budget;
    if(![80,320].includes(budget)||(dims===2&&budget!==80))return null;
    if(!Array.isArray(s.positions)||s.positions.length>budget)return null;
    const seen=new Set();
    for(const entry of s.positions){
        if(!Array.isArray(entry)||entry.length!==2||typeof entry[0]!=='string'||seen.has(entry[0])||!Array.isArray(entry[1])||entry[1].length!==dims||!entry[1].every(number))return null;
        seen.add(entry[0]);
    }
    if(s.mode==='overview'){
        if(!s.overview||typeof s.overview.scope!=='string'||!Array.isArray(s.overview.expanded)||s.overview.expanded.length>budget||s.overview.expanded.some(id=>typeof id!=='string'))return null;
    }else if(s.overview!==null)return null;
    return {...s,budget};
}
function createStudioStateControls({labels,fingerprint,visibility,snapshot,restore}){
    const $=id=>document.getElementById(id), key=()=> 'archsonde.studio.v1:'+fingerprint+':'+visibility();
    const status=k=>{$('layout-state-status').textContent=labels[k];};
    const area=$('layout-state-json');
    function serialize(){
        const state=snapshot();if(!state)return null;
        const raw=JSON.stringify({...state,version:1,fingerprint,visibility:visibility()});
        return parseStudioState(raw,fingerprint,visibility())?raw:null;
    }
    function apply(raw){
        const state=parseStudioState(raw,fingerprint,visibility());
        if(!state||!restore(state)){status('layout_state_invalid');return false;}
        status('layout_state_restored');return true;
    }
    function read(auto=false){
        let raw;
        try{raw=localStorage.getItem(key());}
        catch{if(!auto)status('layout_state_unavailable');return;}
        if(raw===null){if(!auto)status('layout_state_missing');return;}
        apply(raw);
    }
    $('layout-state-save').addEventListener('click',()=>{
        const raw=serialize();if(raw===null){status('layout_state_invalid');return;}
        try{localStorage.setItem(key(),raw);status('layout_state_saved');}
        catch{area.value=raw;status('layout_state_unavailable');}
    });
    $('layout-state-restore').addEventListener('click',()=>read());
    $('layout-state-forget').addEventListener('click',()=>{
        try{localStorage.removeItem(key());status('layout_state_forgotten');}
        catch{status('layout_state_unavailable');}
    });
    $('layout-state-export').addEventListener('click',()=>{
        const raw=serialize();if(raw===null){status('layout_state_invalid');return;}
        $('layout-state-details').open=true;area.value=raw;area.focus();area.select();status('layout_state_exported');
    });
    $('layout-state-import').addEventListener('click',()=>apply(area.value));
    return {autoRestore:()=>read(true)};
}
