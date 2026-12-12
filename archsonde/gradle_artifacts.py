# SPDX-License-Identifier: GPL-3.0-only
"""Ограниченный разбор буквальных внешних зависимостей Gradle."""
import re

PART = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\Z')
VERSION = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\Z')


def fixed_coordinate(value):
    """Строго ограниченная координата, общая для DSL и TOML."""
    if not isinstance(value, str):
        return False
    parts = value.split(':')
    return (len(parts) == 3 and bool(PART.fullmatch(parts[0]))
            and bool(PART.fullmatch(parts[1])) and bool(VERSION.fullmatch(parts[2]))
            and not parts[2].lower().startswith('latest.'))


def artifact_dependencies(ts, config, *, catalog=False, namespace=None):
    """Только отдельные прямые вызовы dependencies; не вычисляем выражения.

    Не принимаем classifier, BOM, диапазоны, динамические версии, вложенные
    блоки, условные вызовы и составные выражения за обычную GAV-декларацию.
    """
    if any(t.kind == 'symbol' and t.value == '/' for t in ts):
        return []
    if namespace not in {None, 'bundles', 'plugins'} or (namespace and not catalog):
        raise ValueError('Invalid catalog namespace')
    plugin_mode = namespace == 'plugins'
    block_name = 'plugins' if plugin_mode else 'dependencies'
    result = []
    stack = []
    statement_start = True
    pending_block = False
    parens = 0
    unsafe_block = False
    block_start = 0
    for i, tok in enumerate(ts):
        if tok.kind == 'newline':
            statement_start = parens == 0
            continue
        value = tok.value if tok.kind == 'symbol' else None
        if value == '{':
            direct = not stack and pending_block and parens == 0
            stack.append(direct)
            if direct:
                unsafe_block = False
                block_start = len(result)
            pending_block = False
            statement_start = True
        elif value == '}':
            if stack:
                direct = stack.pop()
                if direct and unsafe_block:
                    del result[block_start:]
            statement_start = False
        elif value == ';':
            pending_block = False
            statement_start = parens == 0
        else:
            pending_block = not stack and parens == 0 and statement_start and tok.kind == 'identifier' and tok.value == block_name
            if len(stack) == 1 and stack[0] and tok.kind == 'identifier' and tok.value in {'if', 'else', 'for', 'while', 'when', 'switch', 'try', 'catch', 'finally', 'do'}:
                # Даже условие на отдельной строке может управлять следующим вызовом.
                unsafe_block = True
            if value in {'(', '['}:
                parens += 1
            elif value in {')', ']'}:
                parens = max(0, parens - 1)
            if len(stack) == 1 and stack[0] and statement_start and parens == 0 and tok.kind == 'identifier' and config.fullmatch(tok.value):
                j = i + 1
                while j < len(ts) and ts[j].kind == 'newline':
                    j += 1
                paren = j < len(ts) and ts[j].kind == 'symbol' and ts[j].value == '('
                if paren:
                    j += 1
                    while j < len(ts) and ts[j].kind == 'newline':
                        j += 1
                coordinate = ''
                if not catalog and j < len(ts) and ts[j].kind == 'string':
                    coordinate = ts[j].value
                    j += 1
                elif catalog and j < len(ts) and ts[j].kind == 'identifier' and ts[j].value == 'libs':
                    parts = ['libs']
                    j += 1
                    while j + 1 < len(ts) and ts[j].kind == 'symbol' and ts[j].value == '.' and ts[j+1].kind == 'identifier':
                        parts.append(ts[j+1].value)
                        j += 2
                    matches = (len(parts) >= 3 and parts[1] == namespace) if namespace else (len(parts) >= 2 and parts[1] not in {'versions', 'plugins', 'bundles'})
                    if matches and len(parts) <= 32 and (not plugin_mode or paren):
                        coordinate = '.'.join(parts)
                if coordinate:
                    if paren:
                        while j < len(ts) and ts[j].kind == 'newline':
                            j += 1
                        if j >= len(ts) or ts[j].kind != 'symbol' or ts[j].value != ')':
                            coordinate = ''
                        else:
                            j += 1
                    apply_mode = 'default'
                    if plugin_mode and j < len(ts) and ts[j].kind == 'identifier' and ts[j].value == 'apply':
                        if j + 1 < len(ts) and ts[j+1].kind == 'identifier' and ts[j+1].value in {'true', 'false'}:
                            apply_mode = ts[j+1].value
                            j += 2
                        else:
                            coordinate = ''
                    valid_end = j == len(ts) or ts[j].kind == 'newline' or (ts[j].kind == 'symbol' and ts[j].value in {';', '}'})
                    while j < len(ts) and ts[j].kind == 'newline':
                        j += 1
                    if j < len(ts) and ts[j].kind == 'symbol' and ts[j].value in {'.', '+', '-', '*', '/', '{', '(', '[', '?', ':', ',', '='}:
                        valid_end = False
                    if plugin_mode and j < len(ts) and ts[j].kind == 'identifier' and ts[j].value in {'apply', 'version'}:
                        valid_end = False
                    if coordinate and valid_end and ((catalog and len(coordinate) <= 270) or (not catalog and fixed_coordinate(coordinate))):
                        result.append((apply_mode if plugin_mode else tok.value, coordinate, tok.line))
            statement_start = False
    if any(stack):
        del result[block_start:]
    return result


def plugin_requests(ts):
    """Только alias(libs.plugins.X) и буквальный apply true/false в верхнем plugins."""
    return artifact_dependencies(ts, re.compile('alias'), catalog=True, namespace='plugins')
