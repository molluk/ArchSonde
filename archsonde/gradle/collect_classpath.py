# SPDX-License-Identifier: GPL-3.0-only
"""Явный экспорт локальной конфигурации через установленный Gradle."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from .classpath import CONFIG, MODULE, MAX_ENTRIES, MAX_MANIFEST, _object, _path
from .resolution import component_fields
from . import dependency_graph

TASK = 'archsondeExportClasspath'
TIMEOUT = 180
INIT = '''import groovy.json.JsonOutput
import org.gradle.api.artifacts.component.ModuleComponentIdentifier

gradle.projectsEvaluated { g ->
    if (g.parent != null) return
    def module = System.getenv('ARCHSONDE_EXPORT_MODULE')
    def config = System.getenv('ARCHSONDE_EXPORT_CONFIG')
    def target = g.rootProject.findProject(module)
    if (target == null) throw new GradleException('Unknown export module')
    def taskName = 'archsondeExportClasspath'
    if (target.tasks.names.contains(taskName)) throw new GradleException('Export task collision')
    def taskPath = (module == ':' ? '' : module) + ':' + taskName
    target.tasks.register(taskName) {
        doLast {
            def cfg = target.configurations.findByName(config)
            if (cfg == null || !cfg.canBeResolved) throw new GradleException('Configuration is not resolvable')
            // Preserve the file collection order; use the public artifact result API only for identity.
            def identities = [:].withDefault { [] as Set }
            cfg.incoming.artifacts.artifacts.each { artifact ->
                def id = artifact.id.componentIdentifier
                def coordinate = null
                if (id instanceof ModuleComponentIdentifier &&
                    [id.group, id.module, id.version].every { it ==~ /[A-Za-z0-9_][A-Za-z0-9_.+~-]{0,127}/ }) {
                    coordinate = [kind: 'module', group: id.group, name: id.module, version: id.version]
                }
                identities[artifact.file.canonicalPath].add(coordinate)
            }
            def entries = []
            cfg.files.each { file ->
                if (entries.size() >= 4096) throw new GradleException('Entry budget exceeded')
                def kind = file.isDirectory() ? 'class_dir' : file.name.toLowerCase(java.util.Locale.ROOT).endsWith('.jar') ? 'jar' : file.name.toLowerCase(java.util.Locale.ROOT).endsWith('.aar') ? 'aar' : null
                if (kind == null || !file.exists()) throw new GradleException('Unsupported or missing classpath entry')
                def entry = [kind: kind, path: file.canonicalPath]
                def matches = identities[entry.path]
                if (matches.size() == 1 && matches.first() != null) entry.component = matches.first()
                entries.add(entry)
            }
            def bytes = JsonOutput.toJson([schema_version: 2, module: module, configuration: config, entries: entries]).getBytes('UTF-8')
            if (bytes.length > 1048576) throw new GradleException('Manifest budget exceeded')
            new File(System.getenv('ARCHSONDE_EXPORT_FILE')).bytes = bytes
        }
    }
    g.taskGraph.whenReady { graph ->
        if (graph.allTasks.any { it.path != taskPath }) throw new GradleException('Unexpected additional project task')
    }
}
'''


def _validated_result(path, module, configuration):
    with path.open('rb') as stream:
        raw = stream.read(MAX_MANIFEST + 1)
    if len(raw) > MAX_MANIFEST:
        raise ValueError('Export manifest budget exceeded')
    data = json.loads(raw.decode('utf-8'), object_pairs_hook=_object)
    if (not isinstance(data, dict) or set(data) != {'schema_version', 'module', 'configuration', 'entries'}
            or type(data['schema_version']) is not int or data['schema_version'] not in (1, 2)
            or data['module'] != module or data['configuration'] != configuration):
        raise ValueError('Export manifest identity mismatch')
    items = data['entries']
    if not isinstance(items, list) or len(items) > MAX_ENTRIES:
        raise ValueError('Invalid export entries')
    seen = set()
    for item in items:
        component_fields(item, data['schema_version'])
        p = _path(item['path'])
        if not p.is_absolute() or p in seen:
            raise ValueError('Invalid or duplicate exported path')
        seen.add(p)
        if item['kind'] != 'class_dir' and p.suffix.lower() != '.' + item['kind']:
            raise ValueError('Invalid exported archive type')
    return raw, len(items)


def collect_classpath(root, gradle, module, configuration, output, *, trust_build=False, resolution_only=False):
    """Запускаем только явно доверенную сборку; offline не является песочницей."""
    if trust_build is not True:
        raise ValueError('Gradle export requires --trust-build')
    if not isinstance(module, str) or len(module) > 512 or not MODULE.fullmatch(module) or not isinstance(configuration, str) or not CONFIG.fullmatch(configuration):
        raise ValueError('Invalid module or configuration')
    root = Path(root).resolve(strict=True)
    executable = Path(gradle).resolve(strict=True)
    output = Path(output).absolute()
    if not root.is_dir() or not any((root / n).is_file() for n in ('settings.gradle', 'settings.gradle.kts')):
        raise ValueError('Expected Gradle root project with settings file')
    if not executable.is_file() or not os.access(executable, os.X_OK) or executable.name.lower() in ('gradlew', 'gradlew.bat', 'gradlew.cmd') or executable.suffix.lower() in ('.bat', '.cmd'):
        raise ValueError('Select a locally installed Gradle executable, not a wrapper')
    if output.exists() or output.is_symlink() or not output.parent.is_dir():
        raise ValueError('Export output must be a new file in an existing directory')
    with tempfile.TemporaryDirectory(prefix='archsonde-gradle-') as tmp:
        work = Path(tmp)
        init = work / 'export.gradle'
        manifest = work / 'snapshot.json'
        init.write_text(dependency_graph.INIT if resolution_only else INIT, encoding='utf-8')
        env = {**os.environ, 'ARCHSONDE_EXPORT_MODULE': module, 'ARCHSONDE_EXPORT_CONFIG': configuration,
               'ARCHSONDE_EXPORT_FILE': str(manifest)}
        task = ('' if module == ':' else module) + ':' + (dependency_graph.TASK if resolution_only else TASK)
        argv = [str(executable), '--offline', '--no-daemon', '--no-configuration-cache', '--no-build-cache',
                '--no-configure-on-demand', '--console=plain', '--project-dir', str(root), '--project-cache-dir',
                str(work / 'cache'), '--init-script', str(init), task]
        try:
            subprocess.run(argv, cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, shell=False, timeout=TIMEOUT, check=True)
        except subprocess.TimeoutExpired:
            raise ValueError('Gradle export timed out') from None
        except subprocess.CalledProcessError:
            raise ValueError('Gradle export failed; check local installation and offline cache') from None
        if not manifest.is_file() or manifest.is_symlink():
            raise ValueError('Gradle did not produce an export manifest')
        validator = dependency_graph.validated_resolution if resolution_only else _validated_result
        raw, count = validator(manifest, module, configuration)
        # Публикуем готовый приватный файл без перезаписи и частичного результата.
        with tempfile.NamedTemporaryFile(dir=output.parent, prefix='.archsonde-', delete=False) as stream:
            staging = Path(stream.name)
            try:
                stream.write(raw)
                stream.close()
                os.link(staging, output)
            finally:
                staging.unlink(missing_ok=True)
    return dict(saved=str(output), module=module, configuration=configuration, offline=True,
                **({'dependency_count': count} if resolution_only else {'entry_count': count}))
