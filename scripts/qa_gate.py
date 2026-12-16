# SPDX-License-Identifier: GPL-3.0-only
"""Строгая локальная приёмка Python; отдельна от scripts/check.py."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import subprocess
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


def run_gate(suite, stream):
    """Неполный набор или пропуски не считаются успешной приёмкой."""
    discovered = suite.countTestCases()
    start = time.monotonic()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    counts = {
        'discovered': discovered,
        'executed': result.testsRun,
        'failures': len(result.failures),
        'errors': len(result.errors),
        'skipped': len(result.skipped),
        'expected_failures': len(result.expectedFailures),
        'unexpected_successes': len(result.unexpectedSuccesses),
    }
    if not result.wasSuccessful():
        status = 'FAIL'
    elif not discovered or result.testsRun != discovered or result.skipped or result.expectedFailures:
        status = 'INCOMPLETE'
    else:
        status = 'PASS'
    return {'status': status, **counts, 'duration_seconds': round(time.monotonic() - start, 3)}


def revision(root):
    """Сохраняем только SHA и признак изменений, без путей и diff."""
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=root, stderr=subprocess.DEVNULL,
                                       text=True, timeout=10).strip()
    try:
        sha = git('rev-parse', 'HEAD')
        dirty = bool(git('status', '--porcelain', '--untracked-files=normal'))
        return {'commit': sha, 'dirty': dirty}
    except (OSError, subprocess.SubprocessError):
        return {'commit': None, 'dirty': None}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, help='New JSON report path (never overwrite)')
    args = parser.parse_args(argv)
    if args.report is not None and (args.report.exists() or args.report.is_symlink()):
        parser.error('report already exists')
    sys.path.insert(0, str(ROOT))
    provenance = revision(ROOT)
    started = datetime.now(timezone.utc).isoformat()
    suite = unittest.TestLoader().discover(str(ROOT / 'tests'), top_level_dir=str(ROOT))
    report = {
        'schema_version': 1, 'scope': 'python-unittest-discovery', 'started_at': started,
        'python': platform.python_version(), 'platform': platform.system(),
        'machine': platform.machine(), **provenance, **run_gate(suite, sys.stderr),
    }
    if args.report is not None:
        try:
            with args.report.open('x', encoding='utf-8') as output:
                json.dump(report, output, indent=2, ensure_ascii=False)
                output.write('\n')
        except OSError as exc:
            print(f'Cannot write report: {exc}', file=sys.stderr)
            return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
