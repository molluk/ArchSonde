# SPDX-License-Identifier: GPL-3.0-only
"""Сверка внешнего заявления о сборке; не проверка подписи или аттестации."""
import json
import re
from pathlib import Path
from archsonde.core.correlation_provenance import _valid_hash, _digest

MAX_BYTES = 16 * 1024
MODULE = re.compile(r'(?::|(?::[A-Za-z0-9_.-]+)+)\Z')
VARIANT = re.compile(r'[a-z][A-Za-z0-9_]{0,511}\Z')
REQUIRED = {'schema_version', 'kind', 'source_graph_sha256', 'artifact_sha256', 'module', 'variant'}
OPTIONAL = {'classpath_sha256', 'gradle_observation'}


def observation_tasks(module, variant):
    prefix = '' if module == ':' else module
    suffix = variant[0].upper() + variant[1:]
    return (prefix + ':compile' + suffix + 'Kotlin', prefix + ':package' + suffix,
            prefix + ':assemble' + suffix)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate build evidence key')
        result[key] = value
    return result


def validate_evidence(claim):
    if (not isinstance(claim, dict) or not REQUIRED <= claim.keys() <= REQUIRED | OPTIONAL
            or type(claim['schema_version']) is not int or claim['schema_version'] != 1
            or claim['kind'] != 'archsonde_build_evidence'):
        raise ValueError('Unsupported build evidence schema')
    for key in ('source_graph_sha256', 'artifact_sha256', 'classpath_sha256'):
        if key in claim and not _valid_hash(claim[key]):
            raise ValueError('Invalid build evidence hash: ' + key)
    for key, pattern in (('module', MODULE), ('variant', VARIANT)):
        value = claim[key]
        if not isinstance(value, str) or len(value) > 512 or not pattern.fullmatch(value):
            raise ValueError('Invalid build evidence scope: ' + key)
    if 'gradle_observation' in claim:
        obs = claim['gradle_observation']
        compile_task, package_task, _ = observation_tasks(claim['module'], claim['variant'])
        if (not isinstance(obs, dict) or set(obs) != {'kind','baseline_sha256','compile_task','package_task'}
                or obs['kind'] != 'reported_task_work' or not _valid_hash(obs['baseline_sha256'])
                or obs['compile_task'] != compile_task or obs['package_task'] != package_task):
            raise ValueError('Invalid Gradle task observation')
    return dict(claim)


def load_build_evidence(path):
    """Читаем только явно выбранный ограниченный JSON без ссылок на другие файлы."""
    with Path(path).open('rb') as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Build evidence size budget exceeded')
    return validate_evidence(json.loads(raw.decode('utf-8'), object_pairs_hook=_unique))


def assess_build_evidence(claim, source, provenance):
    """Сравниваем заявление со снимками, не повышая доверие к их содержимому."""
    claim = validate_evidence(claim)
    scope = source.get('source_scope') or {}
    cp = source.get('classpath_snapshot') or {}
    if not isinstance(scope, dict) or not isinstance(cp, dict):
        raise ValueError('Invalid source scope or classpath metadata')
    observed = dict(source_graph_sha256=provenance['source_graph_sha256'],
                    artifact_sha256=provenance['binary_artifact_sha256'],
                    module=scope.get('module'), variant=scope.get('variant'),
                    classpath_sha256=cp.get('sha256'))
    # A classpath from a different compilation is not suitable evidence.
    if cp and (cp.get('module') != scope.get('module') or
               cp.get('configuration') != str(scope.get('variant')) + 'CompileClasspath'):
        observed['classpath_sha256'] = None
    checks = {}
    for key, actual in observed.items():
        if key not in claim:
            status = 'not_claimed'
        elif not isinstance(actual, str) or not actual or (key.endswith('sha256') and not _valid_hash(actual)):
            status = 'missing_observation'
        elif claim[key] == actual:
            status = 'match'
        else:
            status = 'mismatch'
        checks[key] = status
    status = ('conflict' if 'mismatch' in checks.values() else
              'insufficient' if 'missing_observation' in checks.values() else 'consistent_claim')
    return dict(status=status, checks=checks, claim=claim, claim_sha256=_digest(claim),
                attestation_verified=False, source_build_verified=False)
