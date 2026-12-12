# SPDX-License-Identifier: GPL-3.0-only
"""Инвентаризация инструментов без установки, обновления и запуска кода проекта."""
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from archsonde.jvm.kotlin_toolchain import inspect_distribution

TOOLS = {'java': ['-version'], 'javac': ['-version'], 'kotlinc': ['-version'],
         'clang++': ['--version'], 'g++': ['--version'], 'dotnet': ['--version'],
         'node': ['--version'], 'git': ['--version'], 'adb': ['version'],
         'scrcpy': ['--version'], 'nvidia-smi': ['--query-gpu=driver_version', '--format=csv,noheader']}


def inventory(probe=False, overrides=None, kotlin_home=None):
    """Явный probe запускает только выбранные доверенные executable с фиксированными аргументами."""
    overrides = overrides or {}
    if not set(overrides) <= TOOLS.keys():
        raise ValueError('Unknown tool override')
    items = {}
    for name, args in TOOLS.items():
        path = overrides.get(name) or shutil.which(name)
        if name in overrides:
            p = Path(path)
            if not p.is_absolute() or not p.is_file():
                raise ValueError('Tool override must be an absolute executable file')
        item = dict(path=path, status='available' if path else 'missing')
        if path and probe:
            try:
                env = {k:v for k,v in os.environ.items() if k not in {'JDK_JAVA_OPTIONS','JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','CLASSPATH'}}
                with tempfile.TemporaryDirectory(prefix='archsonde-probe-') as tmp:
                    with tempfile.TemporaryFile() as out:
                        r = subprocess.run([path, *args], cwd=tmp, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, timeout=10, check=False)
                        out.seek(0)
                        data = out.read(4097)
                item.update(status='probed' if r.returncode == 0 else 'probe_failed', version_output=data[:4096].decode('utf-8','replace').strip(), truncated=len(data)>4096)
            except (OSError, subprocess.SubprocessError):
                item['status'] = 'probe_failed'
        items[name] = item
    return dict(os=platform.system(), architecture=platform.machine(), python=sys.version.split()[0], tools=items,
                kotlin_analysis=inspect_distribution(kotlin_home, executable=items['kotlinc']['path'] or ''),
                limitations=['Availability/version is not compatibility certification', 'No automatic install or upgrade; driver probes optional'])
