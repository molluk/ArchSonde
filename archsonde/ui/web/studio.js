/* Локальный граф соседей. Пользовательские данные вставляются только через textContent. */
'use strict';
const data=JSON.parse(document.getElementById('data').textContent);
const t=data.labels, $=id=>document.getElementById(id), nodes=new Map(data.nodes.map(n=>[n.id,n]));
const incoming=new Map(), outgoing=new Map();
for(const e of data.edges){if(!incoming.has(e.target))incoming.set(e.target,[]);incoming.get(e.target).push(e);if(!outgoing.has(e.source))outgoing.set(e.source,[]);outgoing.get(e.source).push(e);}
let current=null,history=[],cursor=-1;
// Видимость не изменяет исходный граф и не добавляет транзитивных рёбер.
const projectMode=data.projects.length>0, visible=new Set(data.view.projects||data.projects.map(p=>p.id));
const shown=n=>!projectMode||visible.has(n.project_id);
const first=()=>data.nodes.find(n=>shown(n)&&(n.kind==='workspace_project'||n.id==='project'))||data.nodes.find(shown);
const shownEdges=es=>es.filter(e=>shown(nodes.get(e.source))&&shown(nodes.get(e.target))&&analysis.accept(e));
// Подсветка — объединение выбранных ошибок; совпадение символов не доказывает причину.
const logReport=data.logReport, selectedErrors=new Set(), matched=new Set(), candidates=new Set(), ancestors=new Set(), affectedEdges=new Set();
const edgeIndex=new Map(data.edges.map((e,i)=>[e,i]));
const errorClass=n=>matched.has(n.id)?'error-match':candidates.has(n.id)?'error-candidate':ancestors.has(n.id)?'error-ancestor':'';
const name=n=>n.original_name&&n.original_name!==n.name?(n.name||n.id)+' → '+n.original_name+' (?)':n.name||n.id;
const ns='http://www.w3.org/2000/svg';
function svg(tag,attrs={},content){const el=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))el.setAttribute(k,String(v));if(content!==undefined)el.textContent=content;return el;}
function nodeButton(n,subtitle){const li=document.createElement('li'),b=document.createElement('button');b.type='button';b.dataset.id=n.id;b.textContent=name(n);const mark=errorClass(n);if(mark){b.classList.add(mark);const flag=document.createElement('small');flag.textContent=t[mark.replace('-','_')];b.append(flag);}b.setAttribute('aria-current',String(n.id===current));if(subtitle){const s=document.createElement('small');s.textContent=subtitle;b.append(s);}b.addEventListener('click',()=>select(n.id));li.append(b);return li;}
function renderAffected(){if(!$('affected-nodes'))return;const ids=[...new Set([...matched,...candidates,...ancestors])];const items=ids.filter(id=>nodes.has(id)&&shown(nodes.get(id)));$('affected-nodes').replaceChildren(...items.slice(0,150).map(id=>nodeButton(nodes.get(id),nodes.get(id).kind)));if(items.length>150){const li=document.createElement('li');li.textContent=t.limit;$('affected-nodes').append(li);}}
function list(){renderAffected();const query=$('search').value.toLocaleLowerCase().trim();const hits=data.nodes.filter(n=>shown(n)&&[name(n),n.id,n.path||'',n.kind||'',n.jvm_descriptor||'',n.jvm_name||'',n.jvm_signature||'',n.external_identity||'',n.source_set||'',n.source_root_kind||'',n.source_root_status||'',n.module_id||'',n.artifact_group||'',n.artifact_name||'',n.requested_version||'',n.language||'',n.android_application_id||'',n.android_namespace||'',n.android_manifest_package||'',n.android_target_package||'',n.android_component_class||'',n.android_target_component||'',n.android_link_status||'',n.android_sender_status||'',n.android_class_status||'',n.android_lifecycle_status||'',n.android_intent_operation||'',n.android_intent_key||'',n.android_intent_type||'',n.android_intent_status||'',n.android_constant_reference||'',n.android_component_constant_reference||'',n.android_flow_origin||'',n.android_flow_action||'',n.android_flow_flags||'',n.android_flow_status||'',n.android_flow_step_status||'',n.android_provider_authority||'',n.android_provider_api_status||'',n.android_provider_link_status||'',n.android_provider_handler_status||'',n.android_connection_anonymous?'ServiceConnection (anonymous)':'',n.android_connection_descriptor||'',n.android_connection_slot||'',n.android_connection_status||'',n.android_binder_status||'',n.android_binder_descriptor||'',n.android_binder_type_evidence||'',n.android_binder_handler_evidence||'',n.android_binder_return_evidence||'',n.android_binding_field_status||'',n.android_connection_receiver_scope||'',n.android_binding_connection||'',n.android_binding_flags||'',n.android_binding_receiver||'',n.android_binding_status||'',n.android_dispatch_operation||'',n.android_service_status||''].join(' ').toLocaleLowerCase().includes(query));$('nodes').replaceChildren(...hits.slice(0,150).map(n=>nodeButton(n,n.kind)));$('count').textContent=`${hits.length} / ${data.nodes.length}`+(hits.length>150?' · '+t.limit:'');}
function select(id,record=true){if(!nodes.has(id)||!shown(nodes.get(id)))return;current=id;layout.reveal(id);if(record){history=history.slice(0,cursor+1);if(history[cursor]!==id){history.push(id);cursor=history.length-1;}}render();}
function box(canvas,n,x,y,chosen=false){const g=svg('g',{'data-id':n.id});g.append(svg('rect',{x,y,width:220,height:42,rx:8,class:(chosen?'node selected':'node')+' '+errorClass(n)+(analysis.cycleNode(n.id)?' cycle-node':'')}));const title=svg('title',{},name(n));g.append(title,svg('text',{x:x+10,y:y+25},name(n).length>27?name(n).slice(0,26)+'…':name(n)));g.addEventListener('click',()=>select(n.id));canvas.append(g);}
function render(){const n=nodes.get(current);if(!n)return;const prioritize=es=>shownEdges(es).sort((a,b)=>Number(affectedEdges.has(edgeIndex.get(b)))-Number(affectedEdges.has(edgeIndex.get(a))));const ins=prioritize(incoming.get(current)||[]),outs=prioritize(outgoing.get(current)||[]);$('focus-name').textContent=name(n);$('focus-meta').textContent=[n.kind,n.source_set,n.source_root_kind,n.module_id,n.language,n.jvm_descriptor,n.jvm_name,n.jvm_signature||n.signature,n.path,n.line].filter(x=>x!==undefined&&x!=='').join(' · ');const cross=data.cross_language_links;const crossSummary=cross?`${t.cross_language_links}: ${cross.matched} ${t.cross_language_matched}, ${cross.ambiguous} ${t.cross_language_ambiguous}`:'';$('coverage').textContent=(data.complete===true?`${data.nodes.length} / ${data.edges.length}`:t.partial+' · '+`${data.nodes.length} / ${data.edges.length}`)+(crossSummary?' · '+crossSummary:'')+(data.source_set_count?' · '+data.source_set_count+' '+t.source_sets:'')+(data.artifact_version_group_count?' · '+t.artifact_version_groups+': '+data.artifact_version_group_count:'')+(data.android_variant_candidate_count?' · '+t.android_variant_candidates+': '+data.android_variant_candidate_count:'')+(data.android_variant_dependency_count?' · '+t.android_variant_dependencies+': '+data.android_variant_dependency_count:'')+(data.source_root_replacement_count?' · '+t.source_root_replacements+': '+data.source_root_replacement_count:'')+(data.classpath_entry_count===undefined||data.classpath_entry_count===null?'':' · '+t.classpath_entries+': '+data.classpath_entry_count)+(data.classpath_match_count==null?'':' · '+t.classpath_matches+': '+data.classpath_match_count+' · '+t.classpath_unmatched_requests+': '+data.classpath_unmatched_request_count+' · '+t.classpath_unmatched_entries+': '+data.classpath_unmatched_entry_count)+(data.jni_candidate_count==null?'':' · '+t.native_libraries+': '+data.native_library_count+' · '+t.native_exports+': '+data.native_export_count+' · '+t.native_methods+': '+data.native_method_count+' · '+t.jni_candidates+': '+data.jni_candidate_count+' · '+t.jni_ambiguous+': '+data.jni_ambiguous_count+' · '+t.jni_unmatched+': '+data.jni_unmatched_count)+(data.symbol_artifact_matches==null?'':' · '+t.symbol_artifact_matches+': '+data.symbol_artifact_matches+' · '+t.symbol_artifact_ambiguous+': '+data.symbol_artifact_ambiguous+' · '+t.symbol_artifact_unmatched+': '+data.symbol_artifact_unmatched+(data.symbol_archive_scan_partial?' · '+t.symbol_archive_scan_partial:''))+(data.resolution_artifact_matches==null?'':' · '+t.resolution_artifact_matches+': '+data.resolution_artifact_matches+' · '+t.resolution_artifact_ambiguous+': '+data.resolution_artifact_ambiguous+' · '+t.resolution_artifact_unmatched+': '+data.resolution_artifact_unmatched)+(data.resolved_component_count==null?'':' · '+t.resolved_components+': '+data.resolved_component_count+' · '+t.direct_dependencies+': '+data.direct_dependency_count+' · '+t.transitive_dependencies+': '+data.transitive_dependency_count+' · '+t.dependency_constraints+': '+data.dependency_constraint_count+' · '+t.unresolved_dependencies+': '+data.unresolved_dependency_count)+(data.source_scope?.variant?' · '+data.source_scope.module+' / '+data.source_scope.variant+' · '+t.nodes+': '+data.source_scope.selected_file_count:'');$('back').disabled=cursor<=0;$('forward').disabled=cursor>=history.length-1;
if(!layout.draw(n)){
const canvas=$('graph');canvas.replaceChildren();const defs=svg('defs'),marker=svg('marker',{id:'arrow',markerWidth:7,markerHeight:7,refX:6,refY:3,orient:'auto'});marker.append(svg('path',{d:'M0 0L6 3L0 6Z',fill:'currentColor'}));defs.append(marker);canvas.append(defs);
canvas.append(svg('text',{x:20,y:24},t.incoming+' ('+ins.length+')'),svg('text',{x:540,y:24},t.outgoing+' ('+outs.length+')'));
for(const [edges,left] of [[ins,true],[outs,false]]){edges.slice(0,8).forEach((e,i)=>{const other=nodes.get(left?e.source:e.target),y=42+i*53;const x=left?20:540;const d=left?`M240 ${y+21} C260 ${y+21} 260 240 280 240`:`M500 240 C520 240 520 ${y+21} 540 ${y+21}`;canvas.append(svg('path',{d,class:'edge'+(e.evidence==='resolved'||e.evidence==='declared'?'':' candidate')+(affectedEdges.has(edgeIndex.get(e))?' error-edge':'')+(analysis.marked(e)?' path-edge':'')+(analysis.cycleEdge(e)?' cycle-edge':''),'marker-end':'url(#arrow)'}));box(canvas,other,x,y);});}
box(canvas,n,280,219,true);$('limit').textContent=(ins.length>8||outs.length>8)?t.limit:'';}

for(const [id,edges,left] of [['incoming',ins,true],['outgoing',outs,false]]){const items=edges.slice(0,150).map(e=>nodeButton(nodes.get(left?e.source:e.target),[e.kind,e.evidence,e.configuration,e.classpath_index===undefined?undefined:t.classpath_index+'='+e.classpath_index,e.variant_scope===undefined?undefined:t.variant_scope+'='+e.variant_scope,e.dependency_bucket===undefined?undefined:t.dependency_bucket+'='+e.dependency_bucket,e.catalog_alias,e.catalog_key,e.catalog_path,e.catalog_bundle===undefined?undefined:t.catalog_bundle+'='+e.catalog_bundle,e.plugin_apply===undefined?undefined:t.plugin_apply+'='+e.plugin_apply,e.request_count===undefined?undefined:t.request_count+'='+e.request_count,e.requested_group===undefined?undefined:t.requested_group+'='+e.requested_group,e.requested_name===undefined?undefined:t.requested_name+'='+e.requested_name,e.requested_version===undefined?undefined:t.requested_version+'='+e.requested_version,e.dependency_origin===undefined?undefined:t.dependency_origin+'='+e.dependency_origin,e.resolution,e.link_status,e.path,e.line,e.offset===undefined?undefined:'offset='+e.offset+(e.offset_unit?' '+e.offset_unit:''),e.dex_offset===undefined?undefined:'DEX byte='+e.dex_offset,e.opcode===undefined?undefined:'opcode=0x'+e.opcode.toString(16),e.source_line===undefined?undefined:t.source_line+'='+e.source_line,e.source_file,e.line_evidence,e.source_analysis,e.source_edge_index===undefined?undefined:t.source_edge_index+'='+e.source_edge_index,e.analyzer,e.external_reference,e.original_resolution,e.contract===undefined?undefined:t.interaction_contract+'='+e.contract,e.android_flow_order===undefined?undefined:t.android_flow_order+'='+e.android_flow_order,e.android_flow_role===undefined?undefined:t.android_flow_role+'='+e.android_flow_role,e.android_connection_operation,e.android_connection_callback_name,e.android_binder_return_evidence,e.android_connection_slot,e.android_connection_slot_kind].filter(x=>x!==undefined&&x!=='').join(' · ')));if(!items.length){const li=document.createElement('li');li.textContent=t.empty;items.push(li);}if(edges.length>150){const li=document.createElement('li');li.textContent=t.limit+' · '+edges.length;items.push(li);}$(id).replaceChildren(...items);}
const details=$('details');details.replaceChildren();for(const k of ['id','kind','path','line','evidence','jvm_descriptor','jvm_name','jvm_signature','signature','jvm_identity_evidence','external_identity','source_set','source_root_kind','source_root_status','module_id','artifact_group','artifact_name','requested_version','requested_version_count','plugin_id','build_type','flavor_dimension','configuration','classpath_entry_kind','classpath_index','resolved_group','resolved_name','resolved_version','compiler_frontend','elf_machine','elf_bits','native_abi','access','language','project_id','sha256','class_major','class_minor','original_name','original_signature','original_descriptor','mapping_evidence','source_analysis','source_node_id','semantic_analysis','semantic_node_id','semantic_sha256','file_match','android_manifest_package','android_identity_source', 'android_application_id_line', 'android_namespace_line', 'android_namespace', 'android_application_id', 'android_component_type', 'android_component_name', 'android_component_class', 'android_exported', 'android_enabled', 'android_permission', 'android_read_permission', 'android_write_permission', 'android_authorities', 'android_alias_target', 'android_auto_verify', 'android_name', 'android_scheme', 'android_host', 'android_port', 'android_path', 'android_pathPrefix', 'android_pathPattern', 'android_pathAdvancedPattern', 'android_pathSuffix', 'android_mimeType', 'android_schemeSpecificPart', 'android_target_package', 'android_target_component', 'android_api', 'android_link_status', 'android_package_match_count', 'android_sender_status', 'android_class_status', 'android_lifecycle_status', 'android_lifecycle_count', 'android_lifecycle_ambiguous_count', 'android_intent_operation', 'android_intent_key', 'android_intent_type', 'android_intent_status', 'android_constant_reference', 'android_constant_path', 'android_constant_line', 'android_component_constant_reference', 'android_component_constant_path', 'android_component_constant_line', 'android_flow_origin', 'android_flow_origin_line', 'android_flow_action', 'android_flow_flags', 'android_flow_flag_mode', 'android_flow_step_count', 'android_flow_status', 'android_flow_step_status', 'android_dispatch_api_evidence', 'android_provider_authority', 'android_provider_parse_line', 'android_provider_api_status', 'android_provider_link_status', 'android_provider_match_count', 'android_provider_handler_status', 'android_provider_handler_count', 'android_binder_status', 'android_binder_descriptor', 'android_binder_type_evidence', 'android_binder_handler_evidence', 'android_binder_return_evidence', 'android_binder_return_line', 'android_binding_field_status', 'android_connection_receiver_scope', 'android_connection_anonymous', 'android_connection_type_evidence', 'android_connection_descriptor', 'android_connection_slot', 'android_connection_slot_kind', 'android_connection_status', 'android_connection_callback_count', 'android_binding_connection', 'android_binding_flags', 'android_binding_receiver', 'android_binding_previous_line', 'android_binding_status', 'android_dispatch_operation', 'android_service_status', 'android_service_handler_count']){if(n[k]===undefined)continue;const dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=t[k]||k;dd.textContent=String(n[k]);details.append(dt,dd);}list();}
$('search').addEventListener('input',list);$('home').addEventListener('click',()=>select(first()?.id));$('back').addEventListener('click',()=>{if(cursor>0){cursor--;select(history[cursor],false);}});$('forward').addEventListener('click',()=>{if(cursor<history.length-1){cursor++;select(history[cursor],false);}});
// При смене фильтра история скрытых узлов сбрасывается; выбранный видимый узел сохраняем.
function resetVisible(){
  analysis.invalidate();
  if(current&&shown(nodes.get(current))){history=[current];cursor=0;render();}
  else {current=null;history=[];cursor=-1;const n=first();if(n)select(n.id);else{
    layout.clear();$('layout-overview-collapse').disabled=true;$('layout-overview-notice').textContent='';$('focus-name').textContent=t.empty;$('focus-meta').textContent='';$('graph').replaceChildren();$('details').replaceChildren();$('incoming').replaceChildren();$('outgoing').replaceChildren();$('limit').textContent='';$('coverage').textContent=t.empty;$('layout-overview-scope').textContent=t.empty;$('layout-overview-up').disabled=true;$('layout-overview-home').disabled=true;$('back').disabled=true;$('forward').disabled=true;list();
  }}
  $('home').disabled=!first();
  if(projectMode){$('view-json').hidden=true;$('view-label').hidden=true;}
}
if(projectMode){
  $('search').value=data.view.search||'';
  const checks=[];
  for(const p of data.projects){
    const label=document.createElement('label'),check=document.createElement('input');
    check.type='checkbox';check.checked=visible.has(p.id);check.dataset.project=p.id;
    label.append(check,document.createTextNode(p.name));$('project-list').append(label);checks.push(check);
    check.addEventListener('change',()=>{if(check.checked)visible.add(p.id);else visible.delete(p.id);resetVisible();});
  }
  function all(on){visible.clear();for(const c of checks){c.checked=on;if(on)visible.add(c.dataset.project);}resetVisible();}
  $('select-all').addEventListener('click',()=>all(true));$('select-none').addEventListener('click',()=>all(false));
  $('export-view').addEventListener('click',()=>{
    const json=JSON.stringify({projects:data.projects.filter(p=>visible.has(p.id)).map(p=>p.id),focus:current,search:$('search').value},null,2);
    $('view-json').value=json;$('view-json').hidden=false;$('view-label').hidden=false;$('view-json').focus();$('view-json').select();
  });
}
if(logReport){
  const checks=[];
  function refreshErrors(focus){
    for(const set of [matched,candidates,ancestors,affectedEdges])set.clear();
    const excerpts=[];
    let unmatched=0;
    for(const e of logReport.errors){
      if(!selectedErrors.has(e.id))continue;
      for(const id of e.node_ids)matched.add(id);
      for(const id of e.candidate_ids)candidates.add(id);
      for(const id of e.ancestor_ids)ancestors.add(id);
      for(const i of e.edge_indices)affectedEdges.add(i);
      if(!e.node_ids.length&&!e.candidate_ids.length)unmatched++;
      excerpts.push(e.id+' · '+(e.source_id||'')+' · '+(t['error_'+e.category]||e.category));
      for(const line of e.excerpts)excerpts.push(line.line+': '+line.text);
    }
    $('log-excerpts').textContent=excerpts.join('\n');
    $('error-summary').textContent=selectedErrors.size+' / '+logReport.errors.length+' · '+t.error_unmatched+': '+unmatched+(logReport.truncated?' · '+t.error_truncated:'')+(logReport.includes_messages?' · '+t.error_messages:'');
    if(focus){const ordered=(focus.frames||[]).flatMap(f=>f.candidates.length===1&&focus.node_ids.includes(f.candidates[0])?f.candidates:[]);const target=[...ordered,...focus.node_ids,...focus.candidate_ids].find(id=>nodes.has(id)&&shown(nodes.get(id)));if(target){select(target);return;}}
    if(current)render();else list();
  }
  for(const e of logReport.errors){
    const row=document.createElement('div'),label=document.createElement('label'),check=document.createElement('input'),button=document.createElement('button');
    check.type='checkbox';check.dataset.error=e.id;label.append(check,document.createTextNode((t['error_'+e.category]||e.category)+' · '+t.line+' '+e.line));
    button.type='button';button.textContent=e.exception||e.id;button.dataset.errorFocus=e.id;
    row.append(label,button);if(e.source_id){const source=document.createElement('small');source.textContent=t.error_source+': '+e.source_id;row.append(source);}row.dataset.search=[e.id,e.source_id,e.exception,e.category,t['error_'+e.category],...(e.frames||[]).map(f=>f.class_name+'.'+f.method),...e.excerpts.map(l=>l.text)].filter(Boolean).join(' ').toLocaleLowerCase();$('error-list').append(row);checks.push(check);
    check.addEventListener('change',()=>{if(check.checked)selectedErrors.add(e.id);else selectedErrors.delete(e.id);refreshErrors(check.checked?e:null);});
    button.addEventListener('click',()=>{check.checked=true;selectedErrors.add(e.id);refreshErrors(e);});
  }
  $('error-search').addEventListener('input',()=>{const q=$('error-search').value.trim().toLocaleLowerCase();for(const row of $('error-list').children)row.hidden=!row.dataset.search.includes(q);});
  // Поиск фильтрует список, не сбрасывая выбор ошибок.
  function toggleAll(on){selectedErrors.clear();for(const c of checks){c.checked=on;if(on)selectedErrors.add(c.dataset.error);}refreshErrors(null);}
  $('errors-all').addEventListener('click',()=>toggleAll(true));$('errors-none').addEventListener('click',()=>toggleAll(false));
  refreshErrors(null);
}
const analysis=createStudioAnalysis({nodes,edges:data.edges,outgoing,shown,name,labels:t,current:()=>current,select,changed:()=>{if(current)render();}});
const layout=createStudioLayout({accept:analysis.accept,pathEdge:analysis.marked,cycleEdge:analysis.cycleEdge,cycleNode:analysis.cycleNode,canvas:$('graph'),nodes,incoming,outgoing,shown,select,name,svg,errorClass,affected:e=>affectedEdges.has(edgeIndex.get(e)),labels:t,visibilityKey:()=>JSON.stringify([...visible].sort()),rerender:()=>{if(current)render();},logs:!!logReport});
if(data.view.focus&&nodes.has(data.view.focus)&&shown(nodes.get(data.view.focus)))select(data.view.focus);
else if(first())select(first().id);
else resetVisible();

const savedLayout=createStudioStateControls({labels:t,fingerprint:data.layout_fingerprint,visibility:()=>JSON.stringify([...visible].sort())+(analysis.active()?'|'+analysis.key():''),
  snapshot:()=>layout.snapshot(nodes.get(current)),
  restore:state=>{
    const root=nodes.get(state.focus);
    if(!root||!shown(root)||!layout.restore(state,root))return false;
    // Restore the selected node without search-driven drill-down overriding the saved scope.
    current=root.id;history=[current];cursor=0;render();return true;
  }});
savedLayout.autoRestore();

createStudioWorkspace({labels:t});
