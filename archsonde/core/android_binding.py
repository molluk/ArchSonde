# SPDX-License-Identifier: GPL-3.0-only
"""Лексическая форма классического bindService; не идентичность объекта соединения."""
import re

BIND_SIGNATURE = '(Landroid/content/Intent;Landroid/content/ServiceConnection;I)Z'
UNBIND_SIGNATURE = '(Landroid/content/ServiceConnection;)V'
BIND_FLAG = re.compile(r'BIND_[A-Z][A-Z_]{0,47}\Z')
IDENT = re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,127}\Z')


def binding_flags(tokens):
    """Только ноль и символические Context.BIND_*; числа и выражения не вычисляем."""
    if len(tokens) == 1 and tokens[0].kind == 'symbol' and tokens[0].value == '0':
        return '0'
    groups, current = [], []
    for token in tokens:
        if (token.kind, token.value) in {('symbol', '|'), ('identifier', 'or')}:
            groups.append(current)
            current = []
        else:
            current.append(token)
    groups.append(current)
    flags = set()
    for group in groups:
        if (len(group) != 3 or [t.kind for t in group] != ['identifier', 'symbol', 'identifier']
                or [t.value for t in group[:2]] != ['Context', '.']
                or not BIND_FLAG.fullmatch(group[2].value)):
            return None
        flags.add(group[2].value)
    return ' | '.join(sorted(flags)) if 0 < len(flags) <= 32 else None


def binding_call(tokens, intent, split_args):
    """Прямой вызов или простое присваивание результата, без ветвления и лямбд."""
    ts = tokens
    v = [t.value for t in ts]
    if (len(ts) >= 4 and ts[0].kind == 'identifier' and ts[1].kind == 'identifier'
            and v[0] in {'val', 'var', 'boolean'} and v[2] == '='):
        ts = ts[3:]
    elif len(ts) >= 3 and ts[0].kind == 'identifier' and v[1] == '=':
        ts = ts[2:]
    v = [t.value for t in ts]
    i = 0 if v[:1] == ['bindService'] else 2
    if i == 2 and (len(ts) < 3 or ts[0].kind != 'identifier' or v[1:3] != ['.', 'bindService']):
        return None
    if not ts or len(ts) <= i or ts[i].kind != 'identifier':
        return None
    args = split_args(ts[i+1:])
    if args is None or len(args) != 3:
        return None
    a, c, flags = args
    if len(a) != 1 or a[0].kind != 'identifier' or a[0].value != intent:
        return None
    connection = connection_expression(c)
    if connection is None or connection in {intent, 'this.'+intent}:
        return None
    recorded = binding_flags(flags)
    if recorded is None:
        return None
    return dict(android_dispatch_operation='bindService', line=ts[i].line,
                android_binding_connection=connection, android_binding_flags=recorded,
                android_binding_receiver=ts[0].value if i else '')


def service_binding_handlers(dispatch):
    """onCreate возможен при auto-create; onBind не обещает фактической доставки."""
    result = {'onBind': '(Landroid/content/Intent;)Landroid/os/IBinder;'}
    if 'BIND_AUTO_CREATE' in dispatch.get('android_binding_flags', '').split(' | '):
        result['onCreate'] = '()V'
    return result

def connection_expression(c):
    """Лексическая подсказка, не доказательство идентичности объекта."""
    if len(c) == 1 and c[0].kind == 'identifier' and IDENT.fullmatch(c[0].value) and c[0].value not in {'null', 'true', 'false', 'this', 'super'}:
        return c[0].value
    if (len(c) == 3 and [t.kind for t in c] == ['identifier', 'symbol', 'identifier']
            and [t.value for t in c[:2]] == ['this', '.'] and IDENT.fullmatch(c[2].value)):
        return 'this.' + c[2].value
    return None


def release_call(ts, split_args):
    """Только отдельный прямой вызов unbindService(connection)."""
    v = [t.value for t in ts]
    i = 0 if v[:1] == ['unbindService'] else 2
    if len(ts) <= i or ts[i].kind != 'identifier':
        return None
    if i and (ts[0].kind != 'identifier' or v[1:3] != ['.', 'unbindService']):
        return None
    args = split_args(ts[i+1:])
    if args is None or len(args) != 1:
        return None
    connection = connection_expression(args[0])
    if connection is None:
        return None
    return dict(android_dispatch_operation='unbindService', line=ts[i].line,
                android_binding_connection=connection,
                android_binding_receiver=ts[0].value if i else '')
