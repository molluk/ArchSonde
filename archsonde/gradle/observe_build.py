# SPDX-License-Identifier: GPL-3.0-only
"""Явно доверенная сборка с наблюдением состояний задач Gradle."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from .build_window import prepare_build_baseline, finish_build_window
from .capture_build_evidence import _read
from archsonde.core.build_evidence import _unique, validate_evidence, observation_tasks
from archsonde.core.correlation_provenance import _digest

TIMEOUT = 900
INIT = '''import groovy.json.JsonOutput

def expected = [System.getenv('ARCHSONDE_COMPILE_TASK'), System.getenv('ARCHSONDE_PACKAGE_TASK')]
def output = new File(System.getenv('ARCHSONDE_OBSERVATION_FILE'))
gradle.taskGraph.whenReady { graph ->
    if (!expected.every { path -> graph.allTasks.any { it.path == path } })
        throw new GradleException('Expected Android tasks are missing')
}
gradle.taskGraph.afterTask { task, state ->
    if (expected.contains(task.path)) {
        synchronized (output) {
            output.append(JsonOutput.toJson([task: task.path, executed: state.executed,
                didWork: state.didWork, skipped: state.skipped, upToDate: state.upToDate,
                failed: state.failure != null]) + '\\n', 'UTF-8')
        }
    }
}
'''


def validate_events(raw, tasks):
    events = [json.loads(line, object_pairs_hook=_unique) for line in raw.decode('utf-8').splitlines()]
    expected = {'executed': True, 'didWork': True, 'skipped': False, 'upToDate': False, 'failed': False}
    if len(events) != len(tasks):
        raise ValueError('Missing or duplicate Gradle task observations')
    for event, task in zip(events, tasks):
        if (not isinstance(event, dict) or event.keys() != {'task', *expected}
                or event['task'] != task or any(event[k] is not v for k,v in expected.items())):
            raise ValueError('Required Gradle task did not report successful work')


def observe_build(root, source, metadata, gradle, output, *, trust_build=False):
    if trust_build is not True:
        raise ValueError('Observed Gradle build requires --trust-build')
    root = Path(root).resolve(strict=True)
    executable = Path(gradle).resolve(strict=True)
    output = Path(output).absolute()
    if not root.is_dir() or not any((root/n).is_file() for n in ('settings.gradle','settings.gradle.kts')):
        raise ValueError('Expected Gradle root project with settings file')
    if (not executable.is_file() or not os.access(executable, os.X_OK)
            or executable.name.lower() in {'gradlew','gradlew.bat','gradlew.cmd'}
            or executable.suffix.lower() in {'.bat','.cmd'}):
        raise ValueError('Select a locally installed Gradle executable, not a wrapper')
    if output.exists() or output.is_symlink() or not output.parent.is_dir():
        raise ValueError('Output must be a new file in an existing directory')
    baseline = prepare_build_baseline(root, source, metadata)
    compile_task, package_task, assemble_task = observation_tasks(baseline['module'], baseline['variant'])
    with tempfile.TemporaryDirectory(prefix='archsonde-observe-') as tmp:
        work = Path(tmp)
        init, events = work/'observe.gradle', work/'events.jsonl'
        init.write_text(INIT, encoding='utf-8')
        env = {**os.environ, 'ARCHSONDE_COMPILE_TASK':compile_task,
               'ARCHSONDE_PACKAGE_TASK':package_task, 'ARCHSONDE_OBSERVATION_FILE':str(events)}
        argv = [str(executable), '--offline', '--no-daemon', '--no-configuration-cache', '--no-build-cache',
                '--no-configure-on-demand', '--console=plain', '--project-dir', str(root),
                '--project-cache-dir', str(work/'cache'), '--init-script', str(init), assemble_task]
        try:
            subprocess.run(argv, cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, shell=False, timeout=TIMEOUT, check=True)
        except subprocess.TimeoutExpired:
            raise ValueError('Observed Gradle build timed out') from None
        except subprocess.CalledProcessError:
            raise ValueError('Observed Gradle build failed; check local offline build') from None
        if not events.is_file() or events.is_symlink():
            raise ValueError('Missing Gradle task observations')
        validate_events(_read(events, 16*1024), (compile_task, package_task))
        claim = finish_build_window(root, source, metadata, baseline)
        claim['gradle_observation'] = dict(kind='reported_task_work', baseline_sha256=_digest(baseline),
                                           compile_task=compile_task, package_task=package_task)
        return validate_evidence(claim)
