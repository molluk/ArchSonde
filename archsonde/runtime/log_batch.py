# SPDX-License-Identifier: GPL-3.0-only
"""Пакетный импорт журналов и повторное открытие карты для того же графа."""
import hashlib
import json
from pathlib import Path

from archsonde.runtime.logs import inspect_logs

MAX_FILES = 8
MAX_ERRORS = 500
MAX_REPORT = 16 * 1024 * 1024


def graph_fingerprint(graph):
    """Порядок рёбер важен: индексы в отчёте относятся к конкретному снимку."""
    raw = json.dumps(graph, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode('ascii')
    return hashlib.sha256(raw).hexdigest()


def inspect_batch(graph, paths, include_messages=False):
    """Каждый файл разбирается отдельно; стеки разных файлов не объединяются."""
    paths = list(paths)
    if not 1 <= len(paths) <= MAX_FILES:
        raise ValueError('Expected 1–8 log files')
    errors, sources, total = [], [], 0
    truncated = False
    for i, path in enumerate(paths, 1):
        report = inspect_logs(graph, Path(path), include_messages)
        source = f'log:{i}'
        sources.append(dict(id=source, total_lines=report['total_lines'], truncated=report['truncated']))
        total += report['total_lines']
        truncated |= report['truncated']
        remaining = MAX_ERRORS - len(errors)
        if len(report['errors']) > remaining:
            truncated = True
        for e in report['errors'][:remaining]:
            errors.append(dict(e, source_id=source, id=source + '/' + e['id'] if len(paths)>1 else e['id']))
    result = dict(schema_version=1, analysis='log_inspection', graph_sha256=graph_fingerprint(graph),
                  sources=sources, errors=errors, total_lines=total, truncated=truncated,
                  includes_messages=include_messages,
                  limitations=['No verified build identity or causal proof', 'Sources are independent; no cross-file chronology', 'Symbols may be sensitive'])
    if len(json.dumps(result, ensure_ascii=True)) > MAX_REPORT:
        raise ValueError('Log report size limit exceeded; analyze fewer files')
    return result


def select_report(graph, report, error_ids=None, categories=None):
    """Открываем сохранённый отчёт только для того же графа, без угадывания индексов."""
    if report.get('schema_version') != 1 or report.get('analysis') != 'log_inspection' or report.get('graph_sha256') != graph_fingerprint(graph):
        raise ValueError('Log report does not match graph; reanalyze original logs')
    errors = report['errors']
    if not isinstance(errors, list) or len(errors) > MAX_ERRORS:
        raise ValueError('Invalid log report')
    known = {e['id'] for e in errors}
    if len(known) != len(errors) or (error_ids is not None and not set(error_ids) <= known):
        raise ValueError('Unknown or duplicate error ID')
    selected = [e for e in errors if (error_ids is None or e['id'] in error_ids) and (categories is None or e['category'] in categories)]
    return dict(report, errors=selected, original_error_count=len(errors))
