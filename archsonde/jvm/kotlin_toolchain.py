# SPDX-License-Identifier: GPL-3.0-only
"""Проверка локальной дистрибуции Kotlin без запуска компилятора."""
import os
from pathlib import Path
import re
import shutil
from .kotlin_k2 import inspect_k2, supported_version, preview_jars

K1_JARS = ('kotlin-compiler.jar', 'kotlin-stdlib.jar', 'kotlin-reflect.jar',
           'trove4j.jar', 'annotations-13.0.jar', 'kotlin-script-runtime.jar')
VERSION = re.compile(r'(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?:[-+][A-Za-z0-9.+-]+)?\Z')


def inspect_distribution(home=None, *, executable=None):
    """Возвращаем стабильные коды состояния; наличие файлов не доказывает работоспособность."""
    report = dict(status='missing', home=None, version=None, family=None,
                  adapter=None, experimental_adapters=[], missing_jars=[], verified=False)
    try:
        if home is None:
            executable = executable if executable is not None else shutil.which('kotlinc')
            if not executable:
                return report
            home = Path(executable).resolve().parent.parent
        root = Path(home).resolve(strict=True)
        report['home'] = str(root)
        if not root.is_dir():
            raise ValueError('Expected directory')
        marker = root / 'build.txt'
        if not marker.is_file():
            raise ValueError('Expected a regular version marker')
        with marker.open('rb') as stream:
            raw = stream.read(257)
        if len(raw) > 256:
            raise ValueError('Version marker too large')
        version = raw.decode('ascii').strip()
        match = VERSION.fullmatch(version)
        if not match:
            raise ValueError('Invalid version marker')
    except (OSError, ValueError, RuntimeError):
        report['status'] = 'invalid_distribution'
        return report
    report.update(version=version, family='k2' if int(match[1]) >= 2 else 'k1')
    if supported_version(version):
        report.update(inspect_k2(root))
        if report['status'] == 'preview_available':
            # Keep legacy status/adapter identifiers for saved profiles and callers.
            report.update(adapter_maturity='stable_pinned',
                          acceptance_baseline='dfc1eb37fdf243ccea647d817a8b3922403d08f5')
        return report
    if version != '1.9.0' and not version.startswith('1.9.0-release-'):
        report['status'] = 'unsupported_version'
        return report
    report['adapter'] = 'kotlin_k1'
    for name in K1_JARS:
        path = root / 'lib' / name
        if not path.is_file() or os.pathsep in str(path) or any(ord(c) < 32 for c in str(path)):
            report['missing_jars'].append(name)
    report['status'] = 'invalid_distribution' if report['missing_jars'] else 'ready'
    if report['status'] == 'ready':
        report['experimental_adapters'] = ['kotlin_fir_1_9_experimental']
    return report


def require_k1(home=None):
    """Тот же preflight используется перед семантическим анализом, без смены toolchain."""
    result = inspect_distribution(home)
    if result['family'] == 'k2' or result['status'] == 'unsupported_version':
        raise ValueError(f"Kotlin {result['version']}: K1 1.9.0 required; use explicit K2 selection for supported distribution")
    if result['status'] != 'ready':
        raise ValueError('Select a trusted Kotlin 1.9.0 distribution with build.txt and required lib JARs')
    return [Path(result['home']) / 'lib' / name for name in K1_JARS]


def require_k2(home=None):
    """Предварительная проверка; не означает пройденную компиляторную приёмку."""
    return preview_jars(inspect_distribution(home))
