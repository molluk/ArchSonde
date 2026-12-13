# SPDX-License-Identifier: GPL-3.0-only
"""Литеральный кандидат имени Kotlin-модуля, без вычисления Gradle."""
import re

NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,127}\Z')


def literal_module_name(ts):
    """Только единственная прямая настройка kotlin.compilerOptions.moduleName.

    Отказываемся при повторных настройках, динамических значениях и неоднозначном
    контексте. Результат не доказывает эффективную настройку компилятора.
    """
    if any(t.kind == 'symbol' and t.value == '/' for t in ts):
        return None
    positions = [i for i,t in enumerate(ts) if t.kind == 'identifier' and t.value == 'moduleName']
    if len(positions) != 1:
        return None
    i = positions[0]
    stack = []
    for j,t in enumerate(ts[:i]):
        if t.kind == 'symbol' and t.value == '{':
            prev = ts[j-1] if j else None
            boundary = j >= 2 and (ts[j-2].kind == 'newline' or ts[j-2].value in {'{', ';', '}'})
            stack.append(prev.value if prev and prev.kind == 'identifier' and (j == 1 or boundary) else None)
        elif t.kind == 'symbol' and t.value == '}':
            if not stack:
                return None
            stack.pop()
    if stack != ['kotlin', 'compilerOptions']:
        return None
    if i == 0 or not (ts[i-1].kind == 'newline' or ts[i-1].value in {'{',';'}):
        return None
    tail = ts[i+1:]
    if len(tail) >= 2 and tail[0].value == '=':
        value, end = tail[1], 2
    elif len(tail) >= 5 and [t.value for t in tail[:3]] == ['.','set','('] and tail[4].value == ')':
        value, end = tail[3], 5
    else:
        return None
    if value.kind != 'string' or not NAME.fullmatch(value.value):
        return None
    if end >= len(tail) or not (tail[end].kind == 'newline' or tail[end].value in {';', '}'}):
        return None
    return dict(name=value.value, line=ts[i].line, evidence='gradle_literal_module_name')


def module_name_candidate(base, hint):
    """Статический кандидат полного имени; не подтверждённый результат Gradle."""
    if not isinstance(base, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_-]*', base):
        return None
    if not isinstance(hint, dict) or hint.get('evidence') != 'gradle_literal_module_name':
        return None
    name = hint.get('name')
    if not isinstance(name, str) or not NAME.fullmatch(name):
        return None
    return base+'$'+name
