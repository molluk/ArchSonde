# SPDX-License-Identifier: GPL-3.0-only
"""Раздельная компиляция доверенного K2 helper и запуск анализа снимка."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

MAX_DIAGNOSTIC = 4096
BLOCKED_ENV = {'JDK_JAVA_OPTIONS', 'JDK_JAVAC_OPTIONS', 'JAVA_TOOL_OPTIONS',
               '_JAVA_OPTIONS', 'CLASSPATH', 'KOTLIN_HOME'}


def _stage(command, work, env, output, timeout, stage):
    with tempfile.TemporaryFile() as errors:
        try:
            result = subprocess.run(command, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                    stdout=output, stderr=errors, timeout=timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f'K2 helper {stage} timed out ({timeout}s)') from exc
        except OSError as exc:
            raise ValueError(f'K2 helper {stage} could not start') from exc
        if result.returncode == 0:
            return
        errors.seek(0)
        detail = errors.read(MAX_DIAGNOSTIC).decode('utf-8', errors='replace')
        if stage == 'compilation':
            # javac sees the shipped helper only, not the analyzed project sources.
            detail = ''.join(c for c in detail if c in '\n\t' or c.isprintable()).strip()
        else:
            # Compiler exception messages can contain project source text.
            match = re.search(r'(?m)^Exception in thread "main" ([\w.$]+)(?=[:\s]|$)', detail)
            detail = match.group(1) if match else ''
        suffix = f': {detail}' if detail else ''
        raise ValueError(f'K2 helper {stage} failed (exit {result.returncode}){suffix}')


def _compile_k2(java, jars, helper, work, compile_timeout):
    """Compile the shipped helper in the caller's isolated directory."""
    java = Path(java).resolve(strict=True)
    javac = java.with_name('javac.exe' if java.suffix.lower() == '.exe' else 'javac')
    if not javac.is_file():
        raise ValueError('K2 requires javac from the selected JDK (not a JRE)')
    work = Path(work).resolve(strict=True)
    helper = Path(helper).resolve(strict=True)
    classes = work / 'helper-classes'
    classes.mkdir()
    env = {k: v for k, v in os.environ.items() if k.upper() not in BLOCKED_ENV}
    cp = os.pathsep.join(map(str, jars))
    _stage([str(javac), '-J-Xmx512m', '-proc:none', '-encoding', 'UTF-8',
            '--class-path', cp, '-sourcepath', str(classes), '-d', str(classes), str(helper)],
           work, env, subprocess.DEVNULL, compile_timeout, 'compilation')
    return java, helper, work, classes, env, cp


def compile_k2_helper(java, jars, helper, *, compile_timeout=60):
    """Compile only; never read project sources or run the helper. Discard class files."""
    with tempfile.TemporaryDirectory(prefix='archsonde-k2-preflight-') as tmp:
        _compile_k2(java, jars, helper, tmp, compile_timeout)


def run_k2_helper(java, jars, helper, args, work, output, *, compile_timeout=60, run_timeout=120):
    """Компилируем только встроенный Java helper; class-файлы живут во временном каталоге."""
    java, helper, work, classes, env, cp = _compile_k2(java, jars, helper, work, compile_timeout)
    with Path(output).open('wb') as stream:
        _stage([str(java), '-Xmx512m', '--class-path', os.pathsep.join([str(classes), cp]),
                helper.stem, *map(str, args)], work, env, stream, run_timeout, 'analysis')
