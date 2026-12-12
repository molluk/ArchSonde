# SPDX-License-Identifier: GPL-3.0-only
"""Семантический анализ Kotlin 1.9.0 K1 с Java source roots для разрешения символов."""
import base64
import hashlib
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile

from .class_dirs import validate_class_dirs

MAX_FILES = 1500
MAX_FILE = 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
MAX_OUTPUT = 16 * 1024 * 1024
MAX_VISITED = 100000
IGNORED = {'.git', '.gradle', '.idea', 'build', 'target', 'node_modules', 'dist', 'venv', '__pycache__'}
JARS = ('kotlin-compiler.jar', 'kotlin-stdlib.jar', 'kotlin-reflect.jar',
        'trove4j.jar', 'annotations-13.0.jar', 'kotlin-script-runtime.jar')


def compiler_jars(home=None):
    """Выбираем доверенную обычную CLI-дистрибуцию, не запускаем её shell-скрипт."""
    if home is None:
        executable = shutil.which('kotlinc')
        if not executable:
            raise ValueError('Select a local Kotlin 1.9.0 compiler distribution')
        home = Path(executable).resolve().parent.parent
    home = Path(home).resolve(strict=True)
    jars = [home / 'lib' / name for name in JARS]
    if any(not p.is_file() or os.pathsep in str(p) or any(ord(c)<32 for c in str(p)) for p in jars):
        raise ValueError('Expected a Kotlin compiler distribution with supported lib layout')
    # Версия дополнительно проверяется внутри JVM по KotlinCompilerVersion.
    with (home / 'build.txt').open('rb') as stream:
        version = stream.read(256).decode('ascii').strip()
    if version != '1.9.0' and not version.startswith('1.9.0-release-'):
        raise ValueError('Only Kotlin compiler 1.9.0 is supported by this K1 adapter')
    return jars


def kotlin_graph(root, kotlin_home=None, java_executable=None, class_dirs=()):
    """Читаем только .kt из ограниченного снимка; без скриптов, Gradle и генерации классов."""
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError('Expected a project directory')
    jars = compiler_jars(kotlin_home)
    deps = validate_class_dirs(class_dirs)
    if java_executable is not None:
        java_executable = Path(java_executable)
        if not java_executable.is_absolute() or not java_executable.is_file():
            raise ValueError('JDK executable must be an absolute file path')
    java = str(java_executable) if java_executable is not None else shutil.which('java')
    if not java:
        raise ValueError('JDK 17+ required')
    helper = Path(__file__).parent / 'jvm' / 'KotlinGraph.java'
    nodes = [dict(id='project', kind='project', name=root.name, path='.', evidence='declared')]
    edges, diagnostics, paths, java_paths, java_roots = [], [], [], [], set()
    java_roots_skipped = 0
    seen = {'project'}
    total = visited = 0
    clean = False
    version = '1.9.0'

    def add(key, kind, name, path, evidence='declared', **extra):
        if key in seen:
            raise ValueError('Duplicate Kotlin graph node')
        seen.add(key)
        nodes.append(dict(id=key, kind=kind, name=name, path=path, evidence=evidence, analyzer='kotlin_k1', **extra))

    def edge(source, target, kind, path, evidence='declared', **extra):
        if source not in seen or target not in seen:
            raise ValueError('Dangling Kotlin graph edge')
        edges.append(dict(source=source, target=target, kind=kind, path=path, evidence=evidence, analyzer='kotlin_k1', **extra))

    with tempfile.TemporaryDirectory(prefix='archsonde-kotlin-') as tmp:
        work = Path(tmp)
        sources = work / 'sources'; sources.mkdir()
        for folder, dirs, names in os.walk(root, followlinks=False):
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
            with output.open('wb') as stream:
                subprocess.run([java,'-Xmx512m','--class-path',os.pathsep.join(map(str,jars)),str(helper),str(sources),str(manifest),str(cp),str(java_manifest)],cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.DEVNULL,timeout=120,check=True)
            if output.stat().st_size>MAX_OUTPUT:
                raise ValueError('Kotlin output budget exceeded')
            allowed=set(paths)
            with output.open('r',encoding='ascii') as stream:
                for record in stream:
                    values=[base64.b64decode(v,validate=True).decode('utf-8') for v in record.rstrip('\n').split('\t')]
                    kind=values[0]
                    if kind=='coverage':
                        clean=values[1]=='clean';version=values[2]
                        continue
                    if kind=='diagnostic':
                        _,path,line,code=values
                        if path not in allowed: raise ValueError('Unknown Kotlin source path')
                        diagnostics.append(dict(kind='compiler_error',path=path,line=int(line),code=code))
                    elif kind == 'class':
                        _,key,name,path,line,parent,jvm_descriptor=values
                        if path not in allowed: raise ValueError('Unknown Kotlin source path')
                        extra = {'line':int(line),'language':'kotlin'}
                        if jvm_descriptor: extra.update(jvm_descriptor=jvm_descriptor,jvm_identity_evidence='k1_conservative')
                        add(key,kind,name,path,**extra)
                        edge(parent,key,'contains',path,line=int(line))
                    elif kind == 'method':
                        _,key,name,path,line,parent,jvm_descriptor,jvm_name,jvm_signature,log_owner_candidate=values
                        if path not in allowed: raise ValueError('Unknown Kotlin source path')
                        extra = {'line':int(line),'language':'kotlin'}
                        if jvm_descriptor: extra['jvm_descriptor'] = jvm_descriptor
                        if jvm_name: extra['jvm_name'] = jvm_name
                        if jvm_signature: extra.update(jvm_signature=jvm_signature,jvm_identity_evidence='k1_conservative')
                        if log_owner_candidate: extra['log_owner_candidate'] = log_owner_candidate
                        add(key,kind,name,path,**extra)
                        edge(parent,key,'contains',path,line=int(line))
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
    return dict(schema_version=1,analysis='kotlin_source',nodes=nodes,edges=edges,diagnostics=diagnostics,complete=False,compiler_clean=clean and not diagnostics,compiler_version=version,explicit_class_dirs=len(deps),java_source_roots=len(java_roots),java_source_roots_skipped=java_roots_skipped,limitations=['Kotlin K1 1.9.0 only; no project build or code generation', 'Named top-level/member declarations and explicit calls; no lambda/local/constructor/initializer/accessor bodies', 'Compiler-selected targets, not runtime dispatch; no automatic Gradle classpath', 'JVM identities are conservative: member functions only; suspend, value-class and @JvmName cases are excluded', 'Java source roots are inferred from package/path; mismatches are skipped. Java-to-Kotlin needs explicit compiled Kotlin classes', 'Kotlin 2.x not analyzed'])
