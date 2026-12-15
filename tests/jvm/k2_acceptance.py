# SPDX-License-Identifier: GPL-3.0-only
"""Локальная приёмка K2: python -m tests.jvm.k2_acceptance <kotlinc-home>."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import unittest

MIN_TESTS = 25


def run_gate(suite, stream):
    """Пропуск, пустой или неполный набор не являются успешной приёмкой."""
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    passed = (result.wasSuccessful() and result.testsRun >= MIN_TESTS
              and not result.skipped and not result.expectedFailures)
    print(f'K2 acceptance: {"PASS" if passed else "FAIL"}; '
          f'tests={result.testsRun}, failures={len(result.failures)}, '
          f'errors={len(result.errors)}, skipped={len(result.skipped)}, '
          f'expected_failures={len(result.expectedFailures)}', file=stream)
    return 0 if passed else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kotlin_home', type=Path)
    parser.add_argument('--compile-only', action='store_true', help='Only check the shipped K2 helper; not full acceptance')
    args = parser.parse_args(argv)
    from archsonde.jvm.kotlin_toolchain import require_k2
    from archsonde.jvm.kotlin_runner import compile_k2_helper
    try:
        home = args.kotlin_home.resolve(strict=True)
        jars = require_k2(home)
        executable = shutil.which('java')
        if executable is None:
            raise ValueError('JDK 17+ required on PATH')
        java = Path(executable).resolve(strict=True)
        if not java.with_name('javac.exe' if java.suffix.lower() == '.exe' else 'javac').is_file():
            raise ValueError('javac from the selected JDK required')
    except (OSError, ValueError, RuntimeError) as exc:
        print(f'K2 preflight: FAIL: {exc}', file=sys.stderr)
        return 2
    print(f'K2 preflight: PASS; Kotlin home={home}; Java={java}', file=sys.stderr)
    helper = Path(__file__).resolve().parents[2] / 'archsonde/jvm/KotlinK2Graph.java'
    try:
        compile_k2_helper(java, jars, helper)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f'K2 helper compilation: FAIL: {exc}', file=sys.stderr)
        return 2
    print('K2 helper compilation: PASS', file=sys.stderr)
    if args.compile_only:
        print('K2 acceptance: NOT RUN (--compile-only)', file=sys.stderr)
        return 0
    # The suite evaluates its opt-in condition at import time.
    os.environ['ARCHSONDE_K2_HOME'] = str(home)
    suite = unittest.defaultTestLoader.loadTestsFromName('tests.jvm.test_k2_preview.K2PreviewAcceptanceTests')
    return run_gate(suite, sys.stderr)


if __name__ == '__main__':
    raise SystemExit(main())
