# SPDX-License-Identifier: GPL-3.0-only
"""Семантический анализ Kotlin 1.9.0: K1 и явно выбранный экспериментальный FIR."""
import hashlib
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile

from archsonde.jvm.classpath import prepare_classpath
from archsonde.jvm.source_scope import prepare_source_scope, source_walk, check_classpath_scope
from archsonde.jvm.kotlin_toolchain import K1_JARS as JARS, require_k1, require_k2
from archsonde.jvm.kotlin_protocol import helper_records, fir_type_metadata
from archsonde.jvm.kotlin_binder import apply_binder_record
from archsonde.core.android_binder_parcel import parcel_fields
from archsonde.core.android_binder_reply import reply_fields
from archsonde.core.android_screen_protocol import screen_fields
from archsonde.core.android_transaction_chain import transaction_record
from archsonde.jvm.kotlin_type_mapper import signature_candidate, source_class_index
from archsonde.jvm.kotlin_generic import generic_class_index, class_parameter_bounds, scoped_methods
from archsonde.jvm.kotlin_runner import run_k2_helper
from archsonde.jvm.kotlin_value import value_class_index
from archsonde.jvm.kotlin_mangling import mangled_name_candidate, internal_member_base_candidate, ordinary_name_candidate
from archsonde.jvm.kotlin_owner import owner_index
from archsonde.jvm.kotlin_module_name import module_name_candidate

MAX_FILES = 1500
MAX_FILE = 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
MAX_OUTPUT = 16 * 1024 * 1024
MAX_VISITED = 100000
IGNORED = {'.git', '.gradle', '.idea', 'build', 'target', 'node_modules', 'dist', 'venv', '__pycache__'}


def compiler_jars(home=None):
    """Совместимый вход адаптера K1; проверка общая с инвентаризацией."""
    return require_k1(home)


def kotlin_graph(root, kotlin_home=None, java_executable=None, class_dirs=(), *, manifest=None, manifest_root=None, allowed_roots=(), source_module=None, source_variant=None, experimental_fir=False, k2_preview=False):
    """Читаем только .kt из ограниченного снимка; без скриптов, Gradle и генерации классов."""
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError('Expected a project directory')
    selected, source_scope = prepare_source_scope(root, source_module, source_variant)
    if experimental_fir and k2_preview:
        raise ValueError('Select only one Kotlin frontend')
    jars = require_k2(kotlin_home) if k2_preview else compiler_jars(kotlin_home)
    if java_executable is not None:
        java_executable = Path(java_executable)
        if not java_executable.is_absolute() or not java_executable.is_file():
            raise ValueError('JDK executable must be an absolute file path')
    java = str(java_executable) if java_executable is not None else shutil.which('java')
    if not java:
        raise ValueError('JDK 17+ required')
    frontend = 'k2_2_2_20_preview' if k2_preview else 'fir_1_9_experimental' if experimental_fir else 'k1'
    analyzer = 'kotlin_' + frontend
    helper = Path(__file__).parent / ('KotlinK2Graph.java' if k2_preview else 'KotlinFirGraph.java' if experimental_fir else 'KotlinGraph.java')
    nodes = [dict(id='project', kind='project', name=root.name, path='.', evidence='declared', compiler_frontend=frontend)]
    edges, diagnostics, paths, java_paths, java_roots = [], [], [], [], set()
    java_roots_skipped = 0
    seen = {'project'}
    by_id = {'project':nodes[0]}
    screen_transactions, screen_operations = [], {}
    total = visited = 0
    clean = False
    version = '2.2.20' if k2_preview else '1.9.0'

    def add(key, kind, name, path, evidence='declared', **extra):
        if key in seen:
            raise ValueError('Duplicate Kotlin graph node')
        seen.add(key)
        nodes.append(dict(id=key, kind=kind, name=name, path=path, evidence=evidence, analyzer=analyzer, **extra))
        by_id[key]=nodes[-1]

    def edge(source, target, kind, path, evidence='declared', **extra):
        if source not in seen or target not in seen:
            raise ValueError('Dangling Kotlin graph edge')
        edges.append(dict(source=source, target=target, kind=kind, path=path, evidence=evidence, analyzer=analyzer, **extra))

    with tempfile.TemporaryDirectory(prefix='archsonde-kotlin-') as tmp:
        work = Path(tmp)
        deps, dir_count, library_records, classpath_meta = prepare_classpath(root, work / 'libraries', class_dirs,
            manifest=manifest, manifest_root=manifest_root, allowed_roots=allowed_roots)
        check_classpath_scope(source_scope, classpath_meta)
        sources = work / 'sources'; sources.mkdir()
        for folder, dirs, names in source_walk(root, selected):
            here = Path(folder)
            visited += len(dirs) + len(names)
            if visited > MAX_VISITED:
                diagnostics.append(dict(kind='walk_budget_exceeded', path='.'))
                break
            dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d not in IGNORED and not (here/d).is_symlink() and not getattr(here/d,'is_junction',lambda:False)())
            for name in sorted(names):
                path = here/name
                if path.suffix not in {'.kt', '.java'} or path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
                    continue
                rel = path.relative_to(root).as_posix()
                if any(ord(c)<32 for c in rel) or len(paths)+len(java_paths)>=MAX_FILES:
                    diagnostics.append(dict(kind='source_skipped', path=rel))
                    continue
                with path.open('rb') as stream:
                    data=stream.read(MAX_FILE+1)
                if len(data)>MAX_FILE or total+len(data)>MAX_TOTAL:
                    diagnostics.append(dict(kind='source_budget_exceeded', path=rel))
                    continue
                total+=len(data)
                dest=sources/rel;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
                if path.suffix == '.kt':
                    paths.append(rel)
                    add('file:'+rel,'file',name,rel,sha256=hashlib.sha256(data).hexdigest())
                    edge('project','file:'+rel,'contains',rel)
                else:
                    java_paths.append(rel)
                    # Выводим source root из package declaration и фактического пути файла.
                    source_text = data.decode('utf-8', errors='replace')
                    package = re.search(r'(?m)^\s*package\s+([A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*)\s*;', source_text)
                    parent_parts = Path(rel).parent.parts
                    package_parts = tuple(package.group(1).split('.')) if package else ()
                    if package_parts and len(parent_parts) >= len(package_parts) and parent_parts[-len(package_parts):] == package_parts:
                        root_parts = parent_parts[:-len(package_parts)]
                        java_roots.add(Path(*root_parts).as_posix() if root_parts else '.')
                    elif not package:
                        java_roots.add(Path(rel).parent.as_posix())
                    else:
                        java_roots_skipped += 1
        if paths:
            manifest=work/'files.txt';manifest.write_text('\n'.join(paths),encoding='utf-8')
            cp=work/'classpath.txt';cp.write_text('\n'.join(map(str,[jars[1],*deps])),encoding='utf-8')
            java_manifest=work/'java-roots.txt';java_manifest.write_text('\n'.join(sorted(java_roots)),encoding='utf-8')
            output=work/'output.txt'
            env={k:v for k,v in os.environ.items() if k not in {'JDK_JAVA_OPTIONS','JDK_JAVAC_OPTIONS','JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','CLASSPATH','KOTLIN_HOME'}}
            if k2_preview:
                run_k2_helper(java, jars, helper, [sources, manifest, cp, java_manifest, jars[0].parent.parent],
                              work, output)
            else:
                with output.open('wb') as stream:
                    subprocess.run([java,'-Xmx512m','--class-path',os.pathsep.join(map(str,jars)),str(helper),str(sources),str(manifest),str(cp),str(java_manifest)],cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.DEVNULL,timeout=120,check=True)
            if output.stat().st_size>MAX_OUTPUT:
                raise ValueError('Kotlin output budget exceeded')
            allowed=set(paths)
            with output.open('r',encoding='ascii') as stream:
                for values in helper_records(stream, version, fir=experimental_fir or k2_preview):
                    kind=values[0]
                    if kind=='coverage':
                        clean=values[1]=='clean'
                        continue
                    if kind=='diagnostic':
                        _,path,line,code=values
                        if path not in allowed: raise ValueError('Unknown Kotlin source path')
                        diagnostics.append(dict(kind='compiler_error',path=path,line=int(line),code=code))
                    elif kind == 'connection_class':
                        _,key,name,path,line,parent,_=values
                        if path not in allowed: raise ValueError('Unknown Kotlin source path')
                        add(key,'class',name,path,line=int(line),language='kotlin',android_connection_anonymous=True)
                        edge(parent,key,'contains',path,line=int(line))
                    elif kind == 'class':
                        _,key,name,path,line,parent,jvm_descriptor=values[:7]
                        if path not in allowed: raise ValueError('Unknown Kotlin source path')
                        extra = {'line':int(line),'language':'kotlin'}
                        if len(values) >= 8:
                            extra.update(kotlin_symbol_name=values[7], kotlin_symbol_evidence='fir_qualified_name')
                        if len(values) >= 10:
                            extra.update(kotlin_class_id=values[8], kotlin_class_shape=values[9])
                        if len(values) >= 11:
                            extra['kotlin_type_parameter_count'] = int(values[10])
                            if values[9] == 'value_class':
                                extra['kotlin_value_underlying_type'] = values[11]
                            else:
                                bounds = class_parameter_bounds(values)
                                if bounds is not None:
                                    extra['kotlin_class_type_parameter_bounds'] = bounds
                        if jvm_descriptor: extra.update(jvm_descriptor=jvm_descriptor,jvm_identity_evidence='k1_conservative')
                        add(key,kind,name,path,**extra)
                        edge(parent,key,'contains',path,line=int(line))
                    elif kind == 'method':
                        _,key,name,path,line,parent,jvm_descriptor,jvm_name,jvm_signature,log_owner_candidate=values[:10]
                        if path not in allowed: raise ValueError('Unknown Kotlin source path')
                        extra = {'line':int(line),'language':'kotlin'}
                        if len(values) >= 11:
                            extra.update(kotlin_symbol_name=values[10], kotlin_symbol_evidence='fir_qualified_name')
                        if len(values) >= 12:
                            extra.update(fir_type_metadata(values, version))
                        if jvm_descriptor: extra['jvm_descriptor'] = jvm_descriptor
                        if jvm_name: extra['jvm_name'] = jvm_name
                        if jvm_signature: extra.update(jvm_signature=jvm_signature,jvm_identity_evidence='k1_conservative')
                        if log_owner_candidate: extra['log_owner_candidate'] = log_owner_candidate
                        add(key,kind,name,path,**extra)
                        edge(parent,key,'contains',path,line=int(line))
                    elif kind in {'screen_transaction','screen_fir_local_transaction'}:
                        screen_transactions.append(values)
                    elif kind=='screen_call':
                        _,source,path,line,offset,end_offset,*fields=values
                        method=by_id.get(source,{})
                        if (path not in allowed or method.get('kind')!='method' or method.get('path')!=path
                                or method.get('analyzer')!=analyzer or int(line)<method.get('line',1)):
                            raise ValueError('Invalid FIR screen call method')
                        node_kind,extra=screen_fields(*fields,fir=True)
                        key=f'kt-screen-call:{path}:{offset}:{end_offset}'
                        if key in by_id:
                            raise ValueError('Duplicate FIR screen call')
                        if clean and not diagnostics:
                            add(key,node_kind,fields[1]+(' · '+fields[5] if fields[5] else ''),path,'inferred',
                                line=int(line),offset=int(offset),end_offset=int(end_offset),offset_unit='utf16_source',**extra)
                            edge(source,key,'contains',path,'inferred',line=int(line),offset=int(offset),
                                 resolution='fir_android_api_shape')
                            if node_kind=='android_fragment_operation':
                                screen_operations[(source,path,int(offset),int(end_offset))]=by_id[key]
                    elif kind in {'binder_transaction_handler','binder_case'}:
                        _,source,path,line=values[:4]
                        method=by_id.get(source,{})
                        if (path not in allowed or method.get('kind')!='method' or method.get('name')!='onTransact'
                                or method.get('path')!=path or method.get('analyzer')!=analyzer
                                or method.get('kotlin_symbol_evidence')!='fir_qualified_name' or method.get('jvm_identity_evidence')):
                            raise ValueError('Invalid FIR Binder transaction method')
                        if kind=='binder_transaction_handler':
                            if method.get('line')!=int(line) or method.get('android_binder_transaction_handler_evidence'):
                                raise ValueError('Invalid FIR Binder transaction handler')
                            method['android_binder_transaction_handler_evidence']='fir_direct_binder_override'
                        else:
                            offset,number=values[4:6]
                            shape=parcel_fields(*values[6:8]) if len(values)>=8 else {}
                            reply=reply_fields(values[8]) if len(values)==9 else {}
                            if reply and not shape:
                                raise ValueError('Reply shape requires request shape')
                            if (method.get('android_binder_transaction_handler_evidence')!='fir_direct_binder_override'
                                    or int(line)<method['line']):
                                raise ValueError('Invalid FIR Binder transaction case')
                            key=f'kt-binder-case:{path}:{offset}'
                            if key in by_id:
                                raise ValueError('Duplicate FIR Binder transaction case')
                            extra=dict(line=int(line),offset=int(offset),offset_unit='utf16_source',
                                       android_binder_transaction_code=int(number),**shape,**reply)
                            add(key,'android_binder_transaction_case',f'case {number}',path,'inferred',**extra)
                            edge(source,key,'contains',path,'inferred',resolution='fir_transaction_case_label',**extra)
                    elif kind == 'binder_client':
                        _,source,target,path,line,offset,mode,cast=values[:8]
                        number=values[8] if len(values)>=9 else ''
                        shape=parcel_fields(*values[9:11]) if len(values)>=11 else {}
                        reply=reply_fields(values[11],client=True) if len(values)==12 else {}
                        if reply and not shape:
                            raise ValueError('Reply shape requires request shape')
                        if mode=='parameter_api':
                            target=f'kt-ref:{path}:{offset}'
                        method,callee=by_id.get(source,{}),by_id.get(target,{})
                        if (path not in allowed or method.get('path')!=path or method.get('kind')!='method'
                                or method.get('name')!='onServiceConnected' or method.get('analyzer')!=analyzer
                                or callee.get('analyzer')!=analyzer or callee.get('jvm_identity_evidence')
                                or callee.get('kind')!=('method_reference' if mode=='parameter_api' else 'method')):
                            raise ValueError('Invalid FIR Binder client nodes')
                        extra={}
                        if number:
                            if mode!='parameter_api' or callee.get('name')!='android.os.IBinder.transact':
                                raise ValueError('Invalid FIR Binder transaction target')
                            extra['android_binder_transaction_code']=int(number)
                        if not diagnostics:
                            edge(source,target,'android_binder_client_call',path,'inferred',line=int(line),offset=int(offset),
                                 offset_unit='utf16_source',android_binder_client_mode=mode,android_binder_cast_class_id=cast,**extra,**shape,**reply)
                    elif kind in {'binder_handler','binder_return'}:
                        if not diagnostics:
                            apply_binder_record(values, by_id, allowed, edge)
                    elif kind=='connection_scope':
                        _,source,target,path,line,offset,operation,slot_offset=values
                        if path not in allowed: raise ValueError('Unknown Kotlin source path')
                        edge(source,target,'android_connection_scope',path,'inferred',line=int(line),offset=int(offset),
                             offset_unit='utf16_source',android_connection_operation=operation,
                             android_connection_slot=f'{path}#{int(slot_offset)}')
                    elif kind=='connection':
                        _,source,target,path,line,offset,operation=values[:7]
                        if path not in allowed: raise ValueError('Unknown Kotlin source path')
                        extra=dict(line=int(line),offset=int(offset),offset_unit='utf16_source',android_connection_operation=operation)
                        edge(source,target,'android_connection_type',path,'inferred',**extra)
                        for callback,name in zip(values[7::2],values[8::2]):
                            edge(source,callback,'android_connection_callback_type',path,'inferred',android_connection_callback_name=name,**extra)
                    elif kind=='call':
                        _,source,target,path,line,offset,status,label,jvm_descriptor,jvm_name,jvm_signature=values
                        if path not in allowed: raise ValueError('Unknown Kotlin source path')
                        if not target:
                            target=f'kt-ref:{path}:{offset}'
                            extra = {}
                            if jvm_descriptor and jvm_name and jvm_signature:
                                extra.update(jvm_descriptor=jvm_descriptor,jvm_name=jvm_name,jvm_signature=jvm_signature,
                                             external_identity=f'{jvm_descriptor}->{jvm_name}{jvm_signature}',jvm_identity_evidence='k1_conservative')
                            add(target,'method_reference',label or 'Unresolved call',path,'inferred' if label else 'unresolved',**extra)
                        evidence='resolved' if status=='resolved' and not diagnostics else 'unresolved' if status=='unresolved' else 'inferred'
                        edge(source,target,'calls' if evidence=='resolved' else 'candidate_call' if evidence=='inferred' else 'unresolved_call',path,evidence,line=int(line),offset=int(offset),offset_unit='utf16_source',resolution=status)
                    else:
                        raise ValueError('Unknown Kotlin helper record')
    if clean and not diagnostics:
        for record in screen_transactions:
            source,path=record[1:3]
            if path not in allowed:
                raise ValueError('Unknown FIR transaction source')
            key,extra,targets=transaction_record(record,by_id.get(source,{}),screen_operations,fir=True)
            if key in by_id:
                raise ValueError('Duplicate FIR transaction chain')
            add(key,'android_fragment_transaction','FragmentTransaction · '+extra['android_tx_commit'],path,'inferred',**extra)
            edge(source,key,'contains',path,'inferred',resolution=extra['android_screen_symbol_evidence'],line=extra['line'])
            for order,target in enumerate(targets,1):
                edge(key,target,'screen_transaction_step',path,'inferred',resolution=('fir_local_symbol_chain' if record[0]=='screen_fir_local_transaction' else 'fir_direct_receiver_chain'),android_tx_order=order)
    if clean and not diagnostics and (experimental_fir or k2_preview):
        classes = source_class_index(nodes)
        generics = generic_class_index(nodes)
        value_classes = value_class_index(nodes)
        owners = owner_index(nodes, edges)
        for node, effective, inherited in scoped_methods(nodes, edges):
            if inherited is not None:
                node['kotlin_inherited_type_parameter_bounds'] = {
                    name: bound for name, bound in inherited.items()
                    if name not in node.get('kotlin_type_parameter_bounds', {})
                }
            if 'kotlin_type_parameter_bounds' in effective:
                candidate = signature_candidate(effective, classes=classes, generic_classes=generics, use_bounds=True)
                evidence = 'fir_generic_erasure_projection'
            else:
                candidate = signature_candidate(node)
                evidence = 'fir_builtin_projection'
                if candidate is None:
                    candidate = signature_candidate(node, classes=classes)
                    evidence = 'fir_source_class_projection'
                if candidate is None:
                    candidate = signature_candidate(node, classes=classes, generic_classes=generics)
                    evidence = 'fir_generic_erasure_projection'
            if candidate is None:
                candidate = signature_candidate(effective, classes=classes, generic_classes=generics,
                                                use_bounds=True, values=value_classes)
                evidence = 'fir_value_class_projection'
            if candidate is not None:
                node.update(jvm_signature_candidate=candidate, jvm_signature_candidate_evidence=evidence)
                if owner := owners.get(node['id']):
                    node.update(jvm_owner_candidate=owner, jvm_owner_candidate_evidence='fir_declared_owner_projection')
                if explicit := node.get('kotlin_jvm_name_annotation'):
                    node.update(jvm_name_candidate=explicit, jvm_name_candidate_evidence='fir_explicit_jvm_name')
                else:
                    scope = node.get('kotlin_mangling_scope')
                    if scope in {'public_member_unannotated', 'internal_member_unannotated', 'published_internal_member'} and not owners.get(node['id']):
                        continue
                    name_candidate = mangled_name_candidate(node, values=value_classes, classes=classes,
                                                            generic_classes=generics)
                    if name_candidate is not None:
                        name_evidence = {'public_member_unannotated': 'fir_member_value_mangling',
                                         'internal_top_level_unannotated': 'fir_internal_top_level_name',
                                         'published_internal_member': 'fir_published_api_name',
                                         'published_internal_top_level': 'fir_published_api_name'}.get(
                                             scope, 'fir_top_level_value_mangling')
                        node.update(jvm_name_candidate=name_candidate, jvm_name_candidate_evidence=name_evidence)
                    elif owner and (ordinary := ordinary_name_candidate(node, values=value_classes, classes=classes,
                                                                        generic_classes=generics)) is not None:
                        node.update(jvm_name_candidate=ordinary, jvm_name_candidate_evidence='fir_ordinary_public_name')
                    base_name = internal_member_base_candidate(node, values=value_classes, classes=classes,
                                                               generic_classes=generics)
                    if base_name is not None:
                        node.update(jvm_name_base_candidate=base_name,
                                    jvm_name_base_candidate_evidence='fir_internal_member_base',
                                    kotlin_module_suffix_required=True)
                        hint = (source_scope or {}).get('kotlin_module_name_hint')
                        full_name = module_name_candidate(base_name, hint)
                        if full_name is not None:
                            node.update(jvm_name_candidate=full_name,
                                        jvm_name_candidate_evidence='fir_internal_gradle_literal_module',
                                        kotlin_module_name_hint=hint,
                                        kotlin_module_suffix_verified=False)
    return dict(schema_version=1,analysis='kotlin_source',nodes=nodes,edges=edges,diagnostics=diagnostics,complete=False,compiler_clean=clean and not diagnostics,compiler_version=version,compiler_frontend=frontend,explicit_class_dirs=dir_count,libraries=library_records,classpath_snapshot=classpath_meta, source_scope=source_scope,java_source_roots=len(java_roots),java_source_roots_skipped=java_roots_skipped,limitations=[('Kotlin 2.2.20 K2; language/API 2.2; accepted baseline dfc1eb3 (14/14 on JDK 17); no project build or code generation' if k2_preview else 'Experimental FIR in Kotlin 1.9.0; language 2.0 preview, API 1.9; no project build or code generation' if experimental_fir else 'Kotlin K1 1.9.0 only; no project build or code generation'), 'Named top-level/member declarations and explicit calls; no lambda/local/constructor/initializer/accessor bodies', 'Compiler-selected targets, not runtime dispatch; manual or imported compile classpath, compiler stdlib first; optional static variant source selection', ('FIR emits no exact JVM identities; builtin, unique source class and limited generic erasure and value-class projections and restricted top-level/member mangled names, internal member bases, explicit names and declared owners are candidates only, not links; direct class-level type variables are scoped; conflicting same-name bounds and nested generic scopes are excluded; compiler-rendered value parameter/return types are display metadata only, extension/context types and suspend flag when present; language feature settings not inferred; local declaration initializers, non-regular calls and generated symbols are omitted' if (experimental_fir or k2_preview) else 'JVM identities are conservative: member functions only; suspend, value-class and @JvmName cases are excluded'), 'Java source roots are inferred from package/path; mismatches are skipped. Java-to-Kotlin needs explicit compiled Kotlin classes', ('Only pinned Kotlin 2.2.20; project language settings not applied' if k2_preview else 'Kotlin 2.x not analyzed')])
