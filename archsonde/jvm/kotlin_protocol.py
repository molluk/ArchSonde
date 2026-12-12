# SPDX-License-Identifier: GPL-3.0-only
"""Строгий протокол вывода Kotlin-адаптеров (K1 и FIR/K2)."""
import base64

FIELDS = {'diagnostic': 4, 'coverage': 3, 'class': 7, 'method': 10, 'call': 11}
CALL_STATES = {'resolved', 'inferred', 'unresolved', 'unindexed_target',
               'resolved_external', 'inferred_external'}

def helper_records(stream, version, *, fir=False):
    """Диагностика, одна запись покрытия, объявления и вызовы — строго в этом порядке."""
    coverage = None
    has_errors = False
    for record in stream:
        values = [base64.b64decode(v, validate=True).decode('utf-8')
                  for v in record.rstrip('\n').split('\t')]
        kind = values[0]
        extended = fir and kind in {'class', 'method'} and len(values) == FIELDS[kind] + 1
        if kind not in FIELDS or (len(values) != FIELDS[kind] and not extended):
            raise ValueError('Invalid Kotlin helper record')
        if kind == 'diagnostic':
            if coverage is not None:
                raise ValueError('Late Kotlin helper diagnostic')
            has_errors = True
        elif kind == 'coverage':
            if coverage is not None or values[1] not in {'clean', 'partial'}:
                raise ValueError('Invalid Kotlin helper coverage')
            if values[2] != version:
                raise ValueError('Unexpected Kotlin helper version')
            coverage = values[1]
            if coverage == 'clean' and has_errors:
                raise ValueError('Contradictory Kotlin helper coverage')
        else:
            if coverage is None:
                raise ValueError('Missing Kotlin helper coverage')
            if kind == 'call':
                status = values[6]
                if status not in CALL_STATES:
                    raise ValueError('Invalid Kotlin call status')
                if status in {'resolved', 'resolved_external'} and coverage != 'clean':
                    raise ValueError('Resolved Kotlin call in partial compiler output')
                if fir and (status.endswith('_external') or any(values[8:])):
                    raise ValueError('Unexpected FIR JVM identity')
            elif fir and any(values[6:FIELDS[kind]]):
                raise ValueError('Unexpected FIR JVM identity')
        if extended:
            name = values[-1]
            if not name or len(name) > 4096 or any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
                raise ValueError('Invalid FIR qualified symbol name')
        yield values
    if coverage is None:
        raise ValueError('Missing Kotlin helper coverage')
