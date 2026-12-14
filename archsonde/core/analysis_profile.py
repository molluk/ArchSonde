# SPDX-License-Identifier: GPL-3.0-only
"""Explicit local analyzer profiles; data only, never an arbitrary command line."""
from pathlib import Path
from archsonde.core.unified import fingerprint
from archsonde.core.workspace_refresh import refresh_session

ANALYSES={'inventory','gradle_literals','java_source','kotlin_source'}
PATHS={'java_executable','kotlin_home','manifest','manifest_root'}
LISTS={'class_dirs','libraries','allowed_roots'}
SCOPES={'source_module','source_variant'}
FRONTENDS={'k1','fir_1_9_experimental','k2_2_2_20_preview'}


def absolute(value):
    if not isinstance(value,str) or not value or len(value)>4096 or any(ord(c)<32 for c in value):
        raise ValueError('Invalid profile path')
    path=Path(value)
    if not path.is_absolute():
        raise ValueError('Profile paths must be absolute')
    return path


def validate_profile(profile, graph):
    if not isinstance(profile,dict) or set(profile)!={'version','root','analysis','options'} or type(profile['version']) is not int or profile['version']!=1:
        raise ValueError('Invalid analysis profile')
    analysis=profile['analysis']
    if not isinstance(analysis,str) or analysis not in ANALYSES or analysis!=graph.get('analysis'):
        raise ValueError('Profile analysis must match saved graph')
    absolute(profile['root'])
    options=profile['options']
    if not isinstance(options,dict):
        raise ValueError('Invalid profile options')
    allowed=set()
    if analysis in {'java_source','kotlin_source'}:
        allowed={'java_executable','manifest','manifest_root','class_dirs','allowed_roots'}|SCOPES
    if analysis=='java_source':
        allowed.add('libraries')
    if analysis=='kotlin_source':
        allowed.update({'kotlin_home','frontend'})
    if not set(options)<=allowed:
        raise ValueError('Options do not match analyzer')
    for key,value in options.items():
        if key in PATHS:
            absolute(value)
        elif key in LISTS:
            if not isinstance(value,list) or len(value)>128:
                raise ValueError('Invalid profile path list')
            for item in value:
                absolute(item)
            if len(set(value))!=len(value):
                raise ValueError('Duplicate profile path')
        elif key in SCOPES:
            if not isinstance(value,str) or not value or len(value)>256 or any(ord(c)<32 for c in value):
                raise ValueError('Invalid source scope')
    if ('source_module' in options)!=('source_variant' in options):
        raise ValueError('Module and variant must be selected together')
    if ('manifest_root' in options or options.get('allowed_roots')) and 'manifest' not in options:
        raise ValueError('Classpath manifest required')
    if 'manifest' in options and (options.get('class_dirs') or options.get('libraries')):
        raise ValueError('Classpath manifest and manual classpath are exclusive')
    if analysis=='kotlin_source':
        frontend=options.get('frontend')
        if not isinstance(frontend,str) or frontend not in FRONTENDS or frontend!=graph.get('compiler_frontend'):
            raise ValueError('Profile Kotlin frontend must match saved graph')
    if analysis in {'java_source','kotlin_source'}:
        scope=graph.get('source_scope')
        if scope is not None and (not isinstance(scope,dict) or
                scope.get('module')!=options.get('source_module') or scope.get('variant')!=options.get('source_variant')):
            raise ValueError('Profile source scope must match saved graph')
        if scope is None and 'source_module' in options:
            raise ValueError('Profile source scope must match saved graph')
    return profile


def project(session,project_id):
    result=next((p for p in session['projects'] if p['id']==project_id),None)
    if result is None:
        raise ValueError('Unknown profile project')
    return result


def configure(session, project_id, root, options):
    old=project(session,project_id)
    root=Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError('Expected a project directory')
    graph=old['graph']
    if next((n.get('name') for n in graph['nodes'] if n['id']=='project'),None)!=root.name:
        raise ValueError('Profile project root name differs')
    profile=dict(version=1,root=str(root),analysis=graph.get('analysis'),options=options)
    validate_profile(profile,graph)
    return dict(session,projects=[dict(p,analysis_profile=profile) if p['id']==project_id else p
                                  for p in session['projects']])


def run(session, project_id, *, trust_profile=False):
    old=project(session,project_id)
    profile=validate_profile(old.get('analysis_profile'),old['graph'])
    analysis=profile['analysis']
    if analysis in {'java_source','kotlin_source'} and not trust_profile:
        raise ValueError('Explicit trust required for saved compiler profile')
    root=absolute(profile['root']).resolve(strict=True)
    if str(root)!=profile['root'] or not root.is_dir():
        raise ValueError('Saved project path changed; configure again')
    options=dict(profile['options'])
    frontend=options.pop('frontend',None)
    for key in PATHS&options.keys():
        options[key]=absolute(options[key])
    for key in LISTS&options.keys():
        options[key]=[absolute(p) for p in options[key]]
    if analysis=='inventory':
        from archsonde.core.graph import scan
        graph=scan(root)
    elif analysis=='gradle_literals':
        from archsonde.gradle import gradle_graph
        graph=gradle_graph(root)
    elif analysis=='java_source':
        from archsonde.jvm.java import java_graph
        graph=java_graph(root,**options)
    else:
        from archsonde.jvm.kotlin import kotlin_graph
        graph=kotlin_graph(root,experimental_fir=frontend=='fir_1_9_experimental',
                           k2_preview=frontend=='k2_2_2_20_preview',**options)
    validate_profile(profile,graph)
    if analysis in {'java_source','kotlin_source'} and graph.get('compiler_clean') is not True:
        raise ValueError('Compiler analysis incomplete; previous snapshot retained')
    updated=refresh_session(session,project_id,graph,input_kind='source')
    updated['analysis_refresh']['profile_sha256']=fingerprint(profile)
    return updated
