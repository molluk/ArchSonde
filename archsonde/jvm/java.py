# SPDX-License-Identifier: GPL-3.0-only
"""Анализ Java через официальный компилятор JDK, без сборки проекта."""
import base64
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from archsonde.jvm.classpath import prepare_classpath
from archsonde.core.android_binder_parcel import parcel_fields
from archsonde.core.android_binder_reply import reply_fields
from archsonde.core.android_screen_protocol import screen_fields
from archsonde.core.android_transaction_chain import transaction_record
from archsonde.jvm.source_scope import prepare_source_scope, source_walk, check_classpath_scope

MAX_FILES = 1500
MAX_FILE = 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
MAX_OUTPUT = 32 * 1024 * 1024
IGNORED = {'.git', '.gradle', '.idea', 'build', 'target', 'node_modules', 'dist', 'venv', '__pycache__'}


def java_graph(root: Path, java_executable: Path | None = None, class_dirs=(), libraries=(), *, manifest=None, manifest_root=None, allowed_roots=(), source_module=None, source_variant=None) -> dict:
    """Копируем ограниченный набор исходников во временную область и анализируем его."""
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError('Expected a project directory')
    selected, source_scope = prepare_source_scope(root, source_module, source_variant)
    if java_executable is not None and (not java_executable.is_absolute() or not java_executable.is_file()):
        raise ValueError('JDK executable must be an absolute file path')
    java = str(java_executable) if java_executable is not None else shutil.which('java')
    if not java:
        raise ValueError('JDK 17+ required')
    helper = Path(__file__).parent / 'JavaGraph.java'
    diagnostics, paths, total = [], [], 0
    nodes = [{'id': 'project', 'kind': 'project', 'name': root.name, 'path': '.', 'evidence': 'declared'}]
    edges = []
    seen = {'project'}
    by_id = {'project':nodes[0]}
    screen_transactions, screen_operations = [], {}

    def add(key, kind, name, path, evidence='declared', **extra):
        if key not in seen:
            seen.add(key)
            nodes.append(dict(id=key, kind=kind, name=name, path=path, evidence=evidence, analyzer='javac', **extra))
            by_id[key]=nodes[-1]

    def edge(source, target, kind, path, evidence='declared', **extra):
        edges.append(dict(source=source, target=target, kind=kind, path=path, evidence=evidence, analyzer='javac', **extra))

    with tempfile.TemporaryDirectory(prefix='archsonde-java-') as tmp:
        work = Path(tmp)
        deps, dir_count, library_records, classpath_meta = prepare_classpath(root, work / 'libraries', class_dirs, libraries,
            manifest=manifest, manifest_root=manifest_root, allowed_roots=allowed_roots)
        check_classpath_scope(source_scope, classpath_meta)
        sources = work / 'sources'
        sources.mkdir()
        for folder, dirs, names in source_walk(root, selected):
            here = Path(folder)
            dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d not in IGNORED and not (here / d).is_symlink() and not getattr(here / d, 'is_junction', lambda: False)())
            for name in sorted(names):
                path = here / name
                if not name.endswith('.java') or path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
                    continue
                rel = path.relative_to(root).as_posix()
                if name == 'module-info.java' or any(ord(c) < 32 for c in rel):
                    diagnostics.append(dict(kind='source_skipped', path=rel))
                    continue
                with path.open('rb') as stream:
                    data = stream.read(MAX_FILE + 1)
                if len(data) > MAX_FILE or total + len(data) > MAX_TOTAL or len(paths) >= MAX_FILES:
                    diagnostics.append(dict(kind='source_budget_exceeded', path=rel))
                    continue
                total += len(data)
                dest = sources / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                paths.append(rel)
                add('file:' + rel, 'file', name, rel)
                edge('project', 'file:' + rel, 'contains', rel)
        if paths:
            manifest = work / 'files.txt'
            manifest.write_text('\n'.join(paths), encoding='utf-8')
            classpath = work / 'class-dirs.txt'
            classpath.write_text('\n'.join(map(str, deps)), encoding='utf-8')
            # Не наследуем опции запуска JVM, classpath и плагины из окружения.
            env = {k: v for k, v in os.environ.items() if k not in {'JDK_JAVA_OPTIONS', 'JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'CLASSPATH'}}
            output = work / 'output.txt'
            with output.open('wb') as stream:
                subprocess.run([java, '-Xmx512m', '--class-path', str(work), str(helper), str(sources), str(manifest), str(work), str(classpath)], cwd=work, env=env, stdout=stream, stderr=subprocess.DEVNULL, timeout=120, check=True)
            if output.stat().st_size > MAX_OUTPUT:
                raise ValueError('Java graph output budget exceeded')
            clean = False
            with output.open('r', encoding='ascii') as stream:
                for record in stream:
                    fields = [base64.b64decode(x, validate=True).decode('utf-8') for x in record.rstrip('\n').split('\t')]
                    kind = fields[0]
                    if kind == 'coverage':
                        clean = fields[1] == 'complete'
                    elif kind == 'diagnostic':
                        diagnostics.append(dict(kind='compiler_error', path=fields[1], line=int(fields[2]), code=fields[3]))
                    elif kind in {'class', 'method', 'connection_class'}:
                        _, key, name, path, line, signature, parent = fields
                        extra = {'line': int(line)}
                        if kind=='connection_class':
                            if signature or not clean or name!='ServiceConnection (anonymous)':
                                raise ValueError('Invalid Java anonymous connection class')
                            kind='class'
                            extra['android_connection_anonymous']=True
                        if signature:
                            if kind == 'class':
                                extra.update(jvm_descriptor=signature,jvm_identity_evidence='javac_exact')
                            else:
                                extra.update(jvm_name=name, jvm_signature=signature,jvm_identity_evidence='javac_exact')
                        add(key, kind, name, path, **extra)
                        edge(parent or 'file:' + path, key, 'contains', path, line=int(line))
                    elif kind in {'screen_transaction','screen_local_transaction'}:
                        if not clean or len(fields)!=14:
                            raise ValueError('Invalid Java transaction record')
                        screen_transactions.append(fields)
                    elif kind == 'screen_call':
                        if len(fields)!=14:
                            raise ValueError('Invalid screen call record size')
                        _,source,path,line,offset,end_offset,*values=fields
                        method_node=by_id.get(source,{})
                        if (not clean or method_node.get('kind')!='method' or method_node.get('path')!=path
                                or int(line)<method_node.get('line',1) or int(offset)<0 or int(end_offset)<=int(offset)):
                            raise ValueError('Invalid screen call location')
                        node_kind,extra=screen_fields(*values)
                        if not diagnostics:
                            key=f'screen-call:{path}:{offset}:{end_offset}'
                            if key in by_id:
                                raise ValueError('Duplicate screen call')
                            add(key,node_kind,values[1]+(' · '+values[5] if values[5] else ''),path,'resolved',
                                line=int(line),offset=int(offset),end_offset=int(end_offset),offset_unit='utf16_source',**extra)
                            edge(source,key,'contains',path,'resolved',line=int(line),offset=int(offset),
                                 resolution='javac_exact_screen_call')
                            if node_kind=='android_fragment_operation':
                                screen_operations[(source,path,int(offset),int(end_offset))]=by_id[key]
                    elif kind == 'binder_case':
                        if len(fields) not in {6,8,9}:
                            raise ValueError('Invalid Java Binder case record size')
                        _,source,path,line,offset,number=fields[:6]
                        shape=parcel_fields(*fields[6:8]) if len(fields)>=8 else {}
                        reply=reply_fields(fields[8]) if len(fields)==9 else {}
                        if reply and not shape:
                            raise ValueError('Reply shape requires request shape')
                        m=by_id.get(source,{})
                        if (not clean or m.get('kind')!='method' or m.get('name')!='onTransact'
                                or m.get('path')!=path or m.get('jvm_signature')!='(ILandroid/os/Parcel;Landroid/os/Parcel;I)Z'
                                or int(line)<m.get('line',1) or int(offset)<0
                                or not number.isascii() or not number.isdecimal() or len(number)>8
                                or str(int(number))!=number or not 1<=int(number)<=0x00ffffff):
                            raise ValueError('Invalid Java Binder transaction case')
                        key=f'binder-case:{path}:{offset}'
                        if key in by_id:
                            raise ValueError('Duplicate Java Binder transaction case')
                        extra=dict(line=int(line),offset=int(offset),android_binder_transaction_code=int(number),**shape,**reply)
                        add(key,'android_binder_transaction_case',f'case {number}',path,'resolved',**extra)
                        edge(source,key,'contains',path,'resolved',resolution='javac_transaction_case_label',**extra)
                    elif kind == 'binder_client':
                        if len(fields) not in {9,11,12}:
                            raise ValueError('Invalid Java Binder client record size')
                        _,source,target,path,line,offset,mode,cast,number=fields[:9]
                        shape=parcel_fields(*fields[9:11]) if len(fields)>=11 else {}
                        reply=reply_fields(fields[11],client=True) if len(fields)==12 else {}
                        if reply and not shape:
                            raise ValueError('Reply shape requires request shape')
                        if shape and not number:
                            raise ValueError('Parcel shape requires transaction code')
                        m=by_id.get(source,{})
                        if (not clean or m.get('kind')!='method' or m.get('path')!=path
                                or m.get('name')!='onServiceConnected'
                                or m.get('jvm_signature')!='(Landroid/content/ComponentName;Landroid/os/IBinder;)V'
                                or by_id.get(target,{}).get('kind') not in {'method','method_reference'}
                                or int(line)<=0 or int(offset)<0 or mode not in {'parameter_api','direct_cast','final_local_cast'}
                                or (mode=='parameter_api' and cast)
                                or (mode!='parameter_api' and (not cast.startswith('L') or not cast.endswith(';')))):
                            raise ValueError('Invalid Java Binder client record')
                        extra={}
                        if number:
                            callee=by_id[target]
                            if (mode!='parameter_api' or not number.isascii() or not number.isdecimal() or len(number)>8
                                    or str(int(number))!=number or not 1<=int(number)<=0x00ffffff
                                    or callee.get('jvm_descriptor')!='Landroid/os/IBinder;' or callee.get('jvm_name')!='transact'
                                    or callee.get('jvm_signature')!='(ILandroid/os/Parcel;Landroid/os/Parcel;I)Z'):
                                raise ValueError('Invalid Java Binder transaction code')
                            extra['android_binder_transaction_code']=int(number)
                        if not diagnostics:
                            edge(source,target,'android_binder_client_call',path,'resolved',line=int(line),offset=int(offset),
                                 android_binder_client_mode=mode,android_binder_cast_descriptor=cast,**extra,**shape,**reply)
                    elif kind == 'binder_return':
                        _,source,target,path,line,offset,value=fields
                        m=by_id.get(source,{})
                        if (not clean or m.get('kind')!='method' or m.get('path')!=path
                                or m.get('name')!='onBind' or m.get('jvm_signature')!='(Landroid/content/Intent;)Landroid/os/IBinder;'
                                or 'android_binder_return_evidence' in m or int(line)<=0 or int(offset)<0
                                or value not in {'null_literal','direct_new','final_field_new'}
                                or (value=='null_literal' and target)
                                or (value!='null_literal' and by_id.get(target,{}).get('kind')!='class')):
                            raise ValueError('Invalid Java binder return record')
                        m.update(android_binder_return_evidence=value,android_binder_return_line=int(line))
                        if target:
                            edge(source,target,'android_binder_return_type',path,'resolved',line=int(line),offset=int(offset),
                                 android_binder_return_evidence=value)
                    elif kind == 'connection_scope':
                        _, source, target, path, line, offset, operation, slot_offset = fields
                        if not clean or operation not in {'bindService','unbindService'} or int(slot_offset)<0:
                            raise ValueError('Invalid Java connection scope')
                        edge(source,target,'android_connection_scope',path,'resolved',line=int(line),offset=int(offset),
                             android_connection_operation=operation,android_connection_slot=f'{path}#{int(slot_offset)}')
                    elif kind == 'connection':
                        _, source, target, path, line, offset, operation, slot, slot_kind = fields
                        extra = dict(android_connection_operation=operation, line=int(line), offset=int(offset))
                        if slot:
                            extra.update(android_connection_slot=slot, android_connection_slot_kind=slot_kind)
                        edge(source,target,'android_connection_type',path,'resolved',**extra)
                    elif kind == 'call':
                        _, source, target, path, line, offset, status, external, label = fields
                        if not target:
                            target = 'external:' + external if external else f'unresolved:{path}:{offset}'
                            extra = {}
                            if external and '->' in external:
                                owner, member = external.split('->', 1)
                                split = member.find('(')
                                if split > 0 and owner.startswith('L') and owner.endswith(';'):
                                    extra.update(jvm_descriptor=owner, jvm_name=member[:split],
                                                 jvm_signature=member[split:], external_identity=external,
                                                 jvm_identity_evidence='javac_exact')
                            add(target, 'method_reference', external or label, path, 'unresolved' if not external else 'inferred', **extra)
                        evidence = 'resolved' if status.startswith('resolved') and not diagnostics else 'unresolved' if status == 'unresolved' else 'inferred'
                        edge(source, target, 'calls' if evidence == 'resolved' else 'candidate_call' if evidence == 'inferred' else 'unresolved_call', path, evidence, line=int(line), offset=int(offset), resolution=status)
                    else:
                        raise ValueError('Unknown Java helper record')
        else:
            clean = False
    if clean and not diagnostics:
        for record in screen_transactions:
            source,path=record[1:3]
            key,extra,targets=transaction_record(record,by_id.get(source,{}),screen_operations)
            if key in by_id:
                raise ValueError('Duplicate Java transaction chain')
            add(key,'android_fragment_transaction','FragmentTransaction · '+extra['android_tx_commit'],path,'resolved',**extra)
            edge(source,key,'contains',path,'resolved',resolution=extra['android_screen_symbol_evidence'],line=extra['line'])
            for order,target in enumerate(targets,1):
                edge(key,target,'screen_transaction_step',path,'resolved',resolution='javac_local_receiver_chain' if record[0]=='screen_local_transaction' else 'javac_direct_receiver_chain',android_tx_order=order)
    return dict(schema_version=1, analysis='java_source', nodes=nodes, edges=edges, diagnostics=diagnostics,
                complete=False, compiler_clean=clean and not diagnostics, explicit_class_dirs=dir_count, libraries=library_records, classpath_snapshot=classpath_meta, source_scope=source_scope,
                limitations=['Java only; manual or imported compile classpath; optional static variant source selection; no Kotlin analysis',
                             'Compiler-selected static targets, not runtime dispatch; lambdas, initializers and implicit constructors omitted',
                             'No project execution; incomplete compiler context may yield candidate calls',
                             'JVM identities exclude constructors; coverage is partial'])
