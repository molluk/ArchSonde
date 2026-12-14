# SPDX-License-Identifier: GPL-3.0-only
"""Literal Intent contract candidates; never export payload values."""
import re
from urllib.parse import urlsplit
from archsonde.core.android_constants import argument

KEY = re.compile(r'[A-Za-z_][A-Za-z0-9_.-]{0,159}\Z')
READ = {
    'getStringExtra': 'string', 'getBooleanExtra': 'boolean',
    'getByteExtra': 'byte', 'getShortExtra': 'short', 'getCharExtra': 'char',
    'getIntExtra': 'int', 'getLongExtra': 'long', 'getFloatExtra': 'float',
    'getDoubleExtra': 'double', 'getStringArrayExtra': 'string[]',
    'getIntArrayExtra': 'int[]', 'getLongArrayExtra': 'long[]',
    'getParcelableExtra': 'parcelable', 'getSerializableExtra': 'serializable',
    'getBundleExtra': 'bundle', 'hasExtra': 'presence',
}
APIS = frozenset(READ) | {'putExtra', 'removeExtra', 'setAction', 'Intent', 'addCategory', 'parse'}
WRITE_TYPES = {
    'Z': 'boolean', 'B': 'byte', 'S': 'short', 'C': 'char', 'I': 'int',
    'J': 'long', 'F': 'float', 'D': 'double', 'Ljava/lang/String;': 'string',
    '[Ljava/lang/String;': 'string[]', '[I': 'int[]', '[J': 'long[]',
    'Landroid/os/Parcelable;': 'parcelable', 'Ljava/io/Serializable;': 'serializable',
    'Landroid/os/Bundle;': 'bundle',
}


def intent_fields(tokens, resolver=None):
    """First literal argument only; API names are lexical, not receiver types."""
    ts = [t for t in tokens if t.kind != 'newline']
    for i, t in enumerate(ts[:-3]):
        if t.kind != 'identifier' or t.value not in APIS:
            continue
        if ts[i+1].value != '(':
            continue
        arg = argument(ts,i+2,resolver)
        if arg is None:
            continue
        value, j, meta = arg
        if j >= len(ts) or ts[j].value not in {',', ')'}:
            continue
        end = ts[j]
        api = t.value
        if api == 'parse':
            if i < 2 or ts[i-1].value != '.' or ts[i-2].value != 'Uri' or end.value != ')':
                continue
            try:
                uri = urlsplit(value)
                if not uri.scheme or uri.username or uri.password:
                    continue
                scheme = uri.scheme
                if not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9+.-]{0,31}', scheme):
                    continue
            except ValueError:
                continue
            yield dict(android_api=api, android_intent_operation='uri', android_intent_key=scheme,
                       android_intent_type='uri_scheme', line=t.line, **meta)
            continue
        if not KEY.fullmatch(value):
            continue
        if api == 'putExtra':
            if end.value != ',':
                continue
            op, kind = 'write', 'unknown'
        elif api in READ:
            op, kind = 'read', READ[api]
        elif api == 'removeExtra':
            if end.value != ')':
                continue
            op, kind = 'remove', 'unknown'
        elif api in {'setAction', 'Intent'}:
            if api == 'setAction' and end.value != ')':
                continue
            op, kind = 'action', 'string'
        else:
            if end.value != ')':
                continue
            op, kind = 'category', 'string'
        yield dict(android_api=api, android_intent_operation=op, android_intent_key=value,
                   android_intent_type=kind, line=t.line, **meta)


def intent_api(node):
    """Qualified Android identity only; no short-name fallback."""
    if node.get('kind') != 'method_reference':
        return None
    for api in APIS:
        owner = 'android.net.Uri' if api == 'parse' else 'android.content.Intent'
        member = '<init>' if api == 'Intent' else api
        if node.get('jvm_descriptor') == 'L' + owner.replace('.', '/') + ';' and node.get('jvm_name') == member:
            return api
        if not node.get('jvm_descriptor') and api != 'Intent' and node.get('name') == owner + '.' + member:
            return api
    return None


def write_type(signature):
    """An overload signature is evidence of parameter type, not payload contents."""
    if not isinstance(signature, str) or not signature.startswith('(Ljava/lang/String;') or not signature.endswith(')Landroid/content/Intent;'):
        return 'unknown'
    return WRITE_TYPES.get(signature[len('(Ljava/lang/String;'):-len(')Landroid/content/Intent;')], 'unknown')


def attach_android_fields(graph, max_edges=100000):
    """Attach only unique same-line semantic API candidates; no Intent object flow."""
    from collections import Counter, defaultdict
    nodes = {n['id']: dict(n) for n in graph['nodes']}
    edges = list(graph['edges'])
    calls, fields = defaultdict(list), defaultdict(list)
    for e in edges:
        if e['kind'] not in {'calls', 'candidate_call', 'unresolved_call'}:
            continue
        source, target = nodes[e['source']], nodes[e['target']]
        api = intent_api(target)
        if (api and source.get('kind') == 'method' and source.get('project_id') == target.get('project_id')
                and source.get('path') == e.get('path') and type(e.get('line')) is int and e['line'] > 0):
            calls[(source.get('project_id'), e['path'], e['line'], api)].append(e)
    for node in nodes.values():
        if node.get('kind') == 'android_intent_field':
            fields[(node.get('project_id'), node.get('path'), node.get('line'), node.get('android_api'))].append(node)
    counts = Counter()
    for key, group in fields.items():
        matches = calls.get(key, [])
        status = 'unmatched_api'
        if len(group) != 1 or len(matches) > 1:
            status = 'ambiguous_api'
        elif len(matches) == 1:
            e = matches[0]
            if len(edges) >= max_edges:
                status = 'budget_exceeded'
            else:
                status = 'api_candidate'
                edges.append(dict(source=e['source'], target=group[0]['id'], kind='interaction_android_intent_field',
                                  evidence='inferred', analyzer='workspace_android_intent', path=e['path'], line=e['line'],
                                  resolution='same_line_android_api', **{k:e[k] for k in ('offset','offset_unit') if k in e}))
                if group[0].get('android_intent_operation') == 'write':
                    group[0]['android_intent_type'] = write_type(nodes[e['target']].get('jvm_signature'))
        for node in group:
            node['android_intent_status'] = status
            counts[status] += 1
    return dict(graph, nodes=list(nodes.values()), edges=edges, android_intent_links=dict(sorted(counts.items())),
                limitations=[*graph.get('limitations', []),
                             'Literal Intent field candidates do not establish object identity, data flow, delivery or required extras'])
