# SPDX-License-Identifier: GPL-3.0-only
"""Буквальные Android-контракты: без AGP, разрешения ресурсов и исполнения кода."""
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from archsonde.core.android_intent import APIS as INTENT_APIS, intent_fields
from archsonde.core.android_constants import ConstantIndex, argument
from archsonde.core.android_flow import intent_dispatches, dispatch_step_edges, index_dispatch_steps, DISPATCH_RETURNS
from archsonde.core.android_providers import APIS as PROVIDER_APIS, provider_requests

ANDROID = '{http://schemas.android.com/apk/res/android}'
MAX_FILE = 1024 * 1024
MAX_READ = 32 * 1024 * 1024
MAX_NODES = 50000
MAX_EDGES = 100000
IDENTITY = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\Z')
# A namespace names a source package, not an Android application ID.
# Single-segment literal namespaces remain candidates; package routing retains IDENTITY.
NAMESPACE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*\Z')
CLASS = re.compile(r'[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*\Z')
COMPONENTS = {'activity', 'activity-alias', 'service', 'receiver', 'provider'}
PACKAGE_APIS = {'getLaunchIntentForPackage', 'getLeanbackLaunchIntentForPackage',
                'setPackage', 'setClassName', 'ComponentName'}


def literal_identity(tokens):
    """Только простые литералы android.namespace/defaultConfig.applicationId."""
    ts = list(tokens)
    stack, values = [], {}
    for i, t in enumerate(ts):
        if t.kind == 'symbol' and t.value == '{':
            prev = i - 1
            while prev >= 0 and ts[prev].kind == 'newline':
                prev -= 1
            stack.append(ts[prev].value if prev >= 0 and ts[prev].kind == 'identifier' else '')
        elif t.kind == 'symbol' and t.value == '}':
            if stack:
                stack.pop()
        elif t.kind == 'identifier' and ((t.value == 'namespace' and stack == ['android'])
                or (t.value == 'applicationId' and stack == ['android', 'defaultConfig'])):
            prev = i - 1
            while prev >= 0 and ts[prev].kind == 'newline':
                prev -= 1
            if prev >= 0 and ts[prev].value == '.':
                continue
            j = i + 1
            paren = j < len(ts) and ts[j].value == '('
            if j < len(ts) and ts[j].value in ('=', '('):
                j += 1
            while j < len(ts) and ts[j].kind == 'newline':
                j += 1
            value = None
            pattern = NAMESPACE if t.value == 'namespace' else IDENTITY
            if j < len(ts) and ts[j].kind == 'string' and pattern.fullmatch(ts[j].value):
                k = j + 1
                if paren:
                    if k < len(ts) and ts[k].value == ')':
                        k += 1
                    else:
                        values.setdefault(t.value, []).append(None)
                        continue
                if k == len(ts) or ts[k].kind == 'newline' or ts[k].value in (';', '}'):
                    value = (ts[j].value, t.line)
            values.setdefault(t.value, []).append(value)
    return {k: v[0] for k, v in values.items() if len(v) == 1 and v[0] is not None}


def package_requests(tokens, resolver=None, *, provenance=False):
    """Лексические кандидаты; разрешение констант не подтверждает получателя."""
    ts = [t for t in tokens if t.kind != 'newline']
    for i, t in enumerate(ts):
        if t.kind != 'identifier' or t.value not in PACKAGE_APIS:
            continue
        if i+1 >= len(ts) or ts[i+1].value != '(':
            continue
        first = argument(ts, i+2, resolver)
        if first is None:
            continue
        pkg, j, meta = first
        if not IDENTITY.fullmatch(pkg) or j >= len(ts):
            continue
        component = ''
        if t.value in {'setClassName', 'ComponentName'}:
            if ts[j].value != ',':
                continue
            second = argument(ts, j+1, resolver)
            if second is None:
                continue
            component, j, extra = second
            if not CLASS.fullmatch(component.removeprefix('.')):
                continue
            meta.update({k.replace('android_constant_', 'android_component_constant_'): v for k,v in extra.items()})
        if j >= len(ts) or ts[j].value != ')':
            continue
        row = (t.value, pkg, component, t.line)
        yield (*row, meta) if provenance else row


def parse_manifest(text):
    """Не допускаем DTD/сущности. Фильтры остаются отдельными группами."""
    if '\x00' in text or '<!DOCTYPE' in text or '<!ENTITY' in text:
        raise ValueError('DTD or unsupported XML encoding')
    root = ET.fromstring(text)
    if root.tag != 'manifest':
        raise ValueError('Expected manifest')
    result = {'package': root.get('package', ''), 'components': [], 'queries': []}
    def attrs(el, keys):
        return {k: el.get(ANDROID+k) for k in keys if el.get(ANDROID+k) is not None}
    for app in root.findall('application'):
        for el in app:
            if el.tag not in COMPONENTS:
                continue
            component = dict(type=el.tag, **attrs(el, ('name', 'exported', 'enabled', 'permission',
                'readPermission', 'writePermission', 'authorities', 'targetActivity')), filters=[])
            for filt in el.findall('intent-filter'):
                component['filters'].append(dict(**attrs(filt, ('autoVerify',)),
                    actions=[attrs(a, ('name',)) for a in filt.findall('action')],
                    categories=[attrs(a, ('name',)) for a in filt.findall('category')],
                    data=[attrs(a, ('scheme','host','port','path','pathPrefix','pathPattern',
                        'pathAdvancedPattern','pathSuffix','mimeType','schemeSpecificPart')) for a in filt.findall('data')]))
            result['components'].append(component)
    for queries in root.findall('queries'):
        result['queries'].extend(a.get(ANDROID+'name') for a in queries.findall('package') if a.get(ANDROID+'name'))
    return result


def attach_android_contracts(graph, root, tokenize, identities):
    """Добавляем только прочитанные объявления и кандидаты, не меняя старые рёбра."""
    root = Path(root).resolve(strict=True)
    nodes, edges = graph['nodes'], graph['edges']
    files = [n for n in nodes if n.get('kind') == 'file']
    modules = {n['path']: n['id'] for n in nodes if n.get('kind') == 'module_candidate'}
    remaining = MAX_READ
    manifest_files = [n for n in files if Path(n['path']).name == 'AndroidManifest.xml']
    if not manifest_files:
        return graph
    counts = dict(manifests=0, components=0, filters=0, package_requests=0, intent_fields=0, intent_dispatches=0, provider_requests=0, constant_requests=0, skipped=0)
    def read(rel):
        nonlocal remaining
        path = root / rel
        try:
            if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file():
                raise ValueError('unsafe input')
            with path.open('rb') as stream:
                raw = stream.read(min(MAX_FILE, remaining)+1)
            allowed = min(MAX_FILE, remaining)
            remaining = max(0, remaining-len(raw))
            if len(raw) > allowed:
                raise ValueError('input budget')
            return raw.decode('utf-8-sig')
        except (OSError, ValueError, UnicodeError):
            counts['skipped'] += 1
            graph['diagnostics'].append(dict(kind='android_contract_input_skipped', path=rel))
            return None
    def emit(key, parent, kind, name, rel, evidence='declared', **meta):
        if len(nodes) >= MAX_NODES or len(edges) >= MAX_EDGES:
            counts['skipped'] += 1
            return None
        nodes.append(dict(id=key,kind=kind,name=name,path=rel,evidence=evidence,
                          analyzer='android_contract_literals',**meta))
        edges.append(dict(source=parent,target=key,kind='contains',path=rel,evidence=evidence,
                          analyzer='android_contract_literals'))
        return key
    for n in sorted(manifest_files,key=lambda n:n['path']):
        rel, path = n['path'], Path(n['path'])
        if remaining <= 0:
            counts['skipped'] += 1
            break
        # Не объединяем main, flavor, debug и test как один фактический manifest.
        module_path, source_set = None, 'unknown'
        if path.parent.parent.name == 'src':
            module_path = path.parent.parent.parent.as_posix()
            source_set = path.parent.name
        info = identities.get(module_path, {})
        text = read(rel)
        if text is None:
            continue
        try:
            parsed = parse_manifest(text)
        except (ET.ParseError, ValueError, RecursionError):
            counts['skipped'] += 1
            graph['diagnostics'].append(dict(kind='android_manifest_invalid',path=rel))
            continue
        namespace = info.get('namespace', ('', 0))[0]
        application_id = info.get('applicationId', ('', 0))[0]
        package = parsed['package']
        context = dict(source_set=source_set, module_id=modules.get(module_path, ''),
                       android_manifest_package=package, android_namespace=namespace,
                       android_application_id=application_id)
        if namespace or application_id:
            context['android_identity_source'] = info['path']
            if application_id:
                context['android_application_id_line'] = info['applicationId'][1]
            if namespace:
                context['android_namespace_line'] = info['namespace'][1]
        base = 'android_manifest:'+rel
        if not emit(base,n['id'],'android_manifest',path.name,rel,**context):
            break
        counts['manifests'] += 1
        for i, c in enumerate(parsed['components']):
            raw = c.get('name','')
            if not raw:
                counts['skipped'] += 1
                continue
            prefix = namespace or (package if IDENTITY.fullmatch(package) else '')
            qualified = raw if '.' in raw and not raw.startswith('.') and CLASS.fullmatch(raw) else ''
            if prefix and CLASS.fullmatch(raw.removeprefix('.')) and (raw.startswith('.') or '.' not in raw):
                qualified = prefix+'.'+raw.removeprefix('.')
            meta = dict(context,android_component_type=c['type'],android_component_name=raw,
                        android_component_class=qualified)
            for attr, field in [('exported','android_exported'),('enabled','android_enabled'),
                ('permission','android_permission'),('readPermission','android_read_permission'),
                ('writePermission','android_write_permission'),('authorities','android_authorities'),
                ('targetActivity','android_alias_target')]:
                if attr in c:
                    meta[field] = c[attr]
            key = emit(base+':component:'+str(i),base,'android_component',qualified or raw,rel,**meta)
            if not key:
                break
            counts['components'] += 1
            for j, filt in enumerate(c['filters']):
                fid = emit(key+':filter:'+str(j),key,'android_intent_filter','intent-filter '+str(j+1),rel,
                           android_auto_verify=filt.get('autoVerify',''),**context)
                if not fid:
                    break
                counts['filters'] += 1
                for kind in ('actions','categories','data'):
                    for k, attrs in enumerate(filt[kind]):
                        fields = {'android_'+a: v for a,v in attrs.items()}
                        label = attrs.get('name') or ' · '.join(attrs.values()) or 'data'
                        emit(fid+':'+kind+':'+str(k),fid,'android_filter_'+kind,label,rel,**fields)
        for i, value in enumerate(parsed['queries']):
            emit(base+':query:'+str(i),base,'android_package_query',value,rel,android_target_package=value)
    index, candidate_sources = ConstantIndex(), []
    source_partial = False
    for n in sorted(files,key=lambda n:n['path']):
        rel = n['path']
        if not rel.endswith(('.java','.kt')):
            continue
        if remaining <= 0 or len(nodes)>=MAX_NODES or len(edges)>=MAX_EDGES:
            counts['skipped'] += 1
            source_partial = True
            break
        text = read(rel)
        if text is None:
            source_partial = True
            continue
        ts = tokenize(text)
        index.add(rel, ts)
        if any(api in text for api in PACKAGE_APIS | INTENT_APIS | PROVIDER_APIS | DISPATCH_RETURNS.keys()):
            candidate_sources.append((n, text))
    # One bounded read pass; retain only candidate source texts, never arbitrary constant values in exports.
    for n, text in candidate_sources:
        rel = n['path']
        ts = tokenize(text)
        resolver = None if source_partial else index.resolver(rel, ts)
        file_start = len(nodes)
        for i,(api,pkg,component,line,meta) in enumerate(package_requests(ts,resolver,provenance=True)):
            if not emit('android_package_request:'+rel+':'+str(i),n['id'],'android_package_request',api+' → '+pkg,rel,
                        evidence='inferred',android_api=api,android_target_package=pkg,android_target_component=component,line=line,**meta):
                break
            counts['package_requests'] += 1
            counts['constant_requests'] += bool(meta)
        for i, field in enumerate(intent_fields(ts,resolver)):
            label = field['android_api'] + ' · ' + field['android_intent_key']
            if not emit('android_intent_field:'+rel+':'+str(i), n['id'], 'android_intent_field', label, rel,
                        evidence='inferred', **field):
                break
            counts['intent_fields'] += 1
            counts['constant_requests'] += 'android_constant_reference' in field
        for i, request in enumerate(provider_requests(ts,resolver)):
            label = request['android_api']+' · '+request['android_provider_authority']
            if not emit('android_provider_request:'+rel+':'+str(i),n['id'],'android_provider_request',label,rel,evidence='inferred',**request):
                break
            counts['provider_requests'] += 1
            counts['constant_requests'] += 'android_constant_reference' in request
        file_nodes = nodes[file_start:]
        step_index = index_dispatch_steps(file_nodes)
        for i,(flow,steps) in enumerate(intent_dispatches(ts,resolver)):
            key = 'android_intent_dispatch:'+rel+':'+str(i)
            if len(nodes) >= MAX_NODES or len(edges) >= MAX_EDGES:
                counts['skipped'] += 1
                break
            status, links = dispatch_step_edges(key, steps, file_nodes, rel, index=step_index)
            if len(edges)+1+len(links)>MAX_EDGES:
                status, links = 'budget_exceeded', []
            label = flow['android_dispatch_operation']+' · '+(flow['android_target_package'] or flow['android_flow_action'] or flow.get('android_binding_connection') or 'Intent')
            if not emit(key,n['id'],'android_intent_dispatch',label,rel,evidence='inferred',
                        android_flow_status='lexical_candidate',android_flow_step_status=status,**flow):
                break
            edges.extend(links)
            counts['intent_dispatches'] += 1
    graph['android_constant_index_partial'] = source_partial
    graph['android_contract_counts'] = counts
    graph['limitations'].append('Android contracts are literal unmerged manifests and lexical package API candidates; effective applicationId, component dispatch and runtime are unverified')
    graph['limitations'].append('Qualified or explicitly imported source string constants are lexical candidates in one module/source set; disabled on incomplete source reads; compiler binding and shadowing unverified')
    graph['limitations'].append('Straight-line Intent dispatch candidates do not establish runtime delivery or complete object flow')
    return graph
