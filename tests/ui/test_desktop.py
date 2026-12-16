# SPDX-License-Identifier: GPL-3.0-only
"""Проверки соответствия настольных форм реальным аргументам CLI."""
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import patch
from archsonde.cli.commands import COMMANDS, build_parser, parse_args
from archsonde.ui.desktop import operations, specs, argv_for, execute, launch


class DesktopTests(unittest.TestCase):
    def test_every_command_has_form_and_roundtrip(self):
        self.assertEqual({c[0] for c in operations()}, {c[0] for c in COMMANDS} - {'gui-launch'})
        parser = build_parser(str, 'test')
        for op in operations():
            with self.subTest(command=op[0]):
                values = {}
                for f in specs(op[0]):
                    name = f['name']
                    if name.startswith('--') and not f.get('required'):
                        continue
                    val = (f.get('choices') or ['fixture with spaces'])[0]
                    values[name] = [val] if f.get('nargs') == '+' or f.get('action') == 'append' else val
                self.assertEqual(parse_args(parser, argv_for(op, values)).command, op[0])

    def test_quickstart_forms(self):
        from archsonde.ui.desktop import is_html_operation
        parser = build_parser(str, 'test')
        for command in ('demo', 'explore'):
            op = next(c for c in operations() if c[0] == command)
            values = {'--output':'preview.html'}
            if command == 'explore':
                values.update(path='project dir', **{'--analyzer':'gradle'})
            args = parse_args(parser, argv_for(op, values))
            self.assertEqual(args.command, command)
            self.assertEqual(args.output, Path('preview.html'))
            self.assertTrue(is_html_operation(command, values))
            if command == 'explore':
                self.assertEqual((args.path,args.analyzer),(Path('project dir'),'gradle'))

    def test_observe_build_form(self):
        op = next(c for c in operations() if c[0] == 'observe-build')
        values = {'path':'project dir', 'source':'source graph.json', 'metadata':'output-metadata.json',
                  '--gradle-executable':'local gradle', '--output':'build evidence.json', '--trust-build':True}
        parser = build_parser(str, 'test')
        args = parse_args(parser, argv_for(op, values))
        self.assertEqual(args.command, 'observe-build')
        self.assertTrue(args.trust_build)
        self.assertEqual(args.gradle_executable, Path('local gradle'))
        self.assertEqual(args.output, Path('build evidence.json'))
        del values['--trust-build']
        self.assertFalse(parse_args(parser, argv_for(op, values)).trust_build)

    def test_build_window_forms(self):
        parser = build_parser(str, 'test')
        values = {'path':'project dir', 'source':'source graph.json',
                  'metadata':'future/output-metadata.json', '--output':'baseline.json'}
        prepare = next(c for c in operations() if c[0] == 'prepare-build-evidence')
        args = parse_args(parser, argv_for(prepare, values))
        self.assertEqual(args.command, 'prepare-build-evidence')
        self.assertEqual(args.metadata, Path('future/output-metadata.json'))
        capture = next(c for c in operations() if c[0] == 'capture-build-evidence')
        args = parse_args(parser, argv_for(capture, dict(values, **{'--baseline':'baseline.json'})))
        self.assertEqual(args.baseline, Path('baseline.json'))
        self.assertIsNone(parse_args(parser, argv_for(capture, values)).baseline)

    def test_capture_build_evidence_form(self):
        op = next(c for c in operations() if c[0] == 'capture-build-evidence')
        values = {'path':'project dir', 'source':'source graph.json', 'metadata':'output-metadata.json',
                  '--output':'build evidence.json'}
        args = parse_args(build_parser(str, 'test'), argv_for(op, values))
        self.assertEqual(args.command, 'capture-build-evidence')
        self.assertEqual(args.path, Path('project dir'))
        self.assertEqual(args.source, Path('source graph.json'))
        self.assertEqual(args.metadata, Path('output-metadata.json'))
        self.assertEqual(args.output, Path('build evidence.json'))

    def test_compare_build_evidence_field(self):
        op = next(c for c in operations() if c[0] == 'compare')
        field = next(f for f in specs('compare') if f['name'] == '--build-evidence')
        self.assertIs(field['type'], Path)
        values = {'left':'source.json', 'right':'binary.json', '--build-evidence':'build evidence.json'}
        parser = build_parser(str, 'test')
        args = parse_args(parser, argv_for(op, values))
        self.assertEqual(args.build_evidence, Path('build evidence.json'))
        del values['--build-evidence']
        self.assertIsNone(parse_args(parser, argv_for(op, values)).build_evidence)

    def test_lists_and_flags(self):
        op = next(c for c in operations() if c[0]=='logs-analyze')
        args = argv_for(op, {'graph':'a.json','log':['a b.log','c.log'],'--include-messages':True})
        r = parse_args(build_parser(str,'test'),args)
        self.assertEqual(r.log,[Path('a b.log'),Path('c.log')])
        self.assertTrue(r.include_messages)

    def test_empty_selection(self):
        op = next(c for c in operations() if c[0]=='workspace-view')
        r = parse_args(build_parser(str,'test'),argv_for(op, {'session':'s.json','--projects':[]}))
        self.assertEqual(r.projects,[])

    def test_invalid_required_and_injection(self):
        op = next(c for c in operations() if c[0]=='mirror')
        with self.assertRaises(ValueError): argv_for(op,{})
        op = next(c for c in operations() if c[0]=='scan')
        with self.assertRaises(ValueError): argv_for(op,{'path':'--control'})

    @patch('archsonde.ui.desktop.subprocess.run')
    def test_no_shell(self, run):
        run.return_value.returncode=0
        self.assertEqual(execute(['project','scan','a; b'])[0],0)
        self.assertFalse(run.call_args.kwargs['shell'])
        self.assertEqual(run.call_args.args[0][-1],'a; b')

    def test_tk_window(self):
        try:
            import tkinter as tk
            from tkinter import ttk
            root=tk.Tk()
        except Exception:
            self.skipTest('Tk display unavailable')
        try:
            def children(w):
                for c in w.winfo_children():
                    yield c
                    yield from children(c)
            def inspect():
                root.update_idletasks()
                tree=next(w for w in children(root) if isinstance(w,ttk.Treeview))
                for op in operations():
                    self.assertTrue(tree.exists(op[0]))
                tree.selection_set('mcp-serve')
                tree.event_generate('<<TreeviewSelect>>')
                root.update()
                self.assertTrue(any(isinstance(w,ttk.Button) and w.cget('text')=='gui_config' for w in children(root)))
            with patch('tkinter.Tk',return_value=root), patch.object(root,'mainloop',side_effect=inspect):
                launch(str,'en','ru')
        finally:
            root.destroy()

    def test_list_json_roundtrip(self):
        from archsonde.ui.desktop import parse_list
        self.assertEqual(parse_list('["a;b.log", " b.log"]'), ['a;b.log', ' b.log'])
        self.assertEqual(parse_list('a; b'), ['a', 'b'])
        self.assertEqual(parse_list('-', True), [])
        with self.assertRaises(ValueError): parse_list('[1]')

    def test_all_buttons_dispatch_and_help(self):
        """Нажимаем реальные кнопки каждой формы; опасные обработчики заменены имитацией."""
        import json
        import tempfile
        import time
        from unittest.mock import Mock
        try:
            import tkinter as tk
            from tkinter import ttk
            root = tk.Tk()
        except Exception:
            self.skipTest('Tk display unavailable')
        try:
            def children(w):
                for c in w.winfo_children():
                    yield c
                    yield from children(c)

            def button(key):
                return next(w for w in children(root) if isinstance(w, ttk.Button) and w.cget('text') == key)

            def wait_enabled(b):
                deadline = time.monotonic() + 3
                while b.instate(['disabled']) and time.monotonic() < deadline:
                    root.update()
                    time.sleep(.01)
                self.assertFalse(b.instate(['disabled']))

            parser = build_parser(str, 'test')
            with tempfile.TemporaryDirectory() as temp:
                html = Path(temp) / 'report.html'
                def execute_fake(argv):
                    if '--help' not in argv:
                        args = parse_args(parser, argv)
                        if getattr(args, 'output', None) == html:
                            html.write_text('<html></html>', encoding='utf-8')
                    return (0, 'fixture', '', False)

                fake = Mock(side_effect=execute_fake)
                def inspect():
                    root.update()
                    tree = next(w for w in children(root) if isinstance(w, ttk.Treeview))
                    for op in operations():
                        with self.subTest(command=op[0]):
                            tree.selection_set(op[0]); root.update()
                            widgets = {w.winfo_name(): w for w in children(root) if w.winfo_name().startswith('arg_')}
                            self.assertEqual(len(widgets), len(specs(op[0])))
                            for field in specs(op[0]):
                                name = field['name']
                                if name.startswith('--') and not field.get('required'):
                                    continue
                                value = (field.get('choices') or ['fixture with spaces'])[0]
                                if name == '--attachment': value = 'f2=fixture.png'
                                if field.get('nargs') == '+': value = json.dumps([value])
                                widget = widgets['arg_' + name.lstrip('-').replace('-', '_')]
                                root.setvar(widget.cget('textvariable'), value)
                            b = button('gui_help'); b.invoke(); wait_enabled(b)
                            self.assertEqual(fake.call_args.args[0][-3:], [op[1], op[2], '--help'])
                            calls = fake.call_count
                            b = button('gui_config' if op[0] == 'mcp-serve' else 'gui_run')
                            b.invoke(); wait_enabled(b)
                            if op[0] == 'mcp-serve':
                                self.assertEqual(fake.call_count, calls)
                                result = next(w for w in children(root) if isinstance(w, tk.Text))
                                self.assertEqual(json.loads(result.get('1.0', 'end'))['args'][-3:-1], ['mcp', 'serve'])
                                observation = Path(temp) / 'runtime observation.json'
                                runtime_widget = widgets['arg_runtime_snapshot']
                                root.setvar(runtime_widget.cget('textvariable'), str(observation))
                                b.invoke(); wait_enabled(b)
                                config = json.loads(result.get('1.0', 'end'))
                                self.assertEqual(config['args'][-1], '--runtime-snapshot=' + str(observation.resolve()))
                                bundle = Path(temp) / 'screenshots.json'
                                root.setvar(widgets['arg_runtime_images'].cget('textvariable'), str(bundle))
                                b.invoke(); wait_enabled(b)
                                config = json.loads(result.get('1.0', 'end'))
                                self.assertIn('--runtime-images=' + str(bundle.resolve()), config['args'])
                                self.assertIn('--runtime-snapshot=' + str(observation.resolve()), config['args'])
                                self.assertEqual(fake.call_count, calls)
                            else:
                                self.assertEqual(fake.call_count, calls+1)
                                self.assertEqual(parse_args(parser, fake.call_args.args[0]).command, op[0])
                                if op[0] in {'studio', 'workspace-studio', 'logs-studio', 'demo', 'explore'}:
                                    self.assertFalse(button('gui_open_report').instate(['disabled']))
                    # Проверяем HTML-варианты сравнения и отчёта об ошибках.
                    for opid in ('compare', 'logs-report'):
                        tree.selection_set(opid); root.update()
                        widgets = {w.winfo_name(): w for w in children(root) if w.winfo_name().startswith('arg_')}
                        for field in specs(opid):
                            if not field['name'].startswith('--'):
                                root.setvar(widgets['arg_' + field['name']].cget('textvariable'), 'fixture')
                        widgets['arg_html'].invoke()
                        b = button('gui_run'); b.invoke(); wait_enabled(b)
                        self.assertTrue(parse_args(parser, fake.call_args.args[0]).html)
                        self.assertFalse(button('gui_open_report').instate(['disabled']))
                    # Отмена выбора выходного файла не запускает операцию.
                    tree.selection_set('studio'); root.update()
                    widget = next(w for w in children(root) if w.winfo_name() == 'arg_graph')
                    root.setvar(widget.cget('textvariable'), 'fixture')
                    calls = fake.call_count
                    with patch('tkinter.filedialog.asksaveasfilename', return_value=''):
                        button('gui_run').invoke()
                    self.assertEqual(fake.call_count, calls)
                    # Во время выполнения нельзя переключить форму на другой обработчик.
                    tree.selection_set('devices'); root.update()
                    b = button('gui_run'); b.invoke()
                    tree.selection_set('mirror')
                    tree.event_generate('<<TreeviewSelect>>', when='now')
                    self.assertEqual(tree.selection(), ('devices',))
                    wait_enabled(b)
                    # Отказ подтверждения не запускает обработчик.
                    tree.selection_set('devices'); root.update()
                    calls = fake.call_count
                    with patch('tkinter.messagebox.askyesno', return_value=False):
                        button('gui_run').invoke()
                    self.assertEqual(fake.call_count, calls)
                with patch('tkinter.Tk', return_value=root), patch.object(root, 'mainloop', side_effect=inspect), patch('archsonde.ui.desktop.execute', fake), patch('tkinter.messagebox.askyesno', return_value=True), patch('tkinter.filedialog.asksaveasfilename', return_value=str(html)), patch('tkinter.messagebox.showerror') as error:
                    launch(str, 'en', 'ru')
                    error.assert_not_called()
        finally:
            root.destroy()

    def test_class_dir_picker_and_link_checkbox(self):
        """Несколько каталогов классов и флажок связей доступны в реальных формах."""
        import json
        try:
            import tkinter as tk
            from tkinter import ttk
            root = tk.Tk()
        except Exception:
            self.skipTest('Tk display unavailable')
        try:
            def children(w):
                for c in w.winfo_children():
                    yield c
                    yield from children(c)
            def inspect():
                root.update()
                tree = next(w for w in children(root) if isinstance(w, ttk.Treeview))
                tree.selection_set('java'); root.update()
                entry = next(w for w in children(root) if w.winfo_name() == 'arg_class_dir')
                row = entry.grid_info()['row']
                browse = next(w for w in entry.master.grid_slaves(row=row) if isinstance(w, ttk.Button))
                with patch('tkinter.filedialog.askdirectory', side_effect=['/classes one', '/classes;two', '']):
                    browse.invoke(); browse.invoke(); browse.invoke()
                self.assertEqual(json.loads(entry.get()), ['/classes one', '/classes;two'])
                for op in ('workspace-view', 'workspace-studio'):
                    tree.selection_set(op); root.update()
                    check = next(w for w in children(root) if w.winfo_name() == 'arg_link_calls')
                    check.invoke()
                    self.assertTrue(root.getboolean(root.getvar(check.cget('variable'))))
            with patch('tkinter.Tk', return_value=root), patch.object(root, 'mainloop', side_effect=inspect):
                launch(str, 'en', 'ru')
        finally:
            root.destroy()

    def test_library_picker_and_cli_roundtrip(self):
        """Выбор нескольких JAR/AAR, накопление списка и отмена диалога."""
        import json
        try:
            import tkinter as tk
            from tkinter import ttk
            root = tk.Tk()
        except Exception:
            self.skipTest('Tk display unavailable')
        try:
            def children(w):
                for c in w.winfo_children():
                    yield c
                    yield from children(c)
            def inspect():
                root.update()
                tree = next(w for w in children(root) if isinstance(w, ttk.Treeview))
                for opid in ('java', 'build'):
                    tree.selection_set(opid); root.update()
                    entry = next(w for w in children(root) if w.winfo_name() == 'arg_library')
                    browse = next(w for w in entry.master.grid_slaves(row=entry.grid_info()['row']) if isinstance(w, ttk.Button))
                    with patch('tkinter.filedialog.askopenfilenames', side_effect=[('/sdk a.jar',), ('/adv;b.aar','/sdk a.jar'), ()]):
                        browse.invoke(); browse.invoke(); browse.invoke()
                    paths = json.loads(entry.get())
                    self.assertEqual(paths, ['/sdk a.jar', '/adv;b.aar'])
                    op = next(c for c in operations() if c[0] == opid)
                    values = {'path':'fixture','--library':paths}
                    if opid == 'build': values['--analyzer']='java'
                    args = parse_args(build_parser(str, 'test'), argv_for(op, values))
                    self.assertEqual(args.library, list(map(Path,paths)))
            with patch('tkinter.Tk', return_value=root), patch.object(root, 'mainloop', side_effect=inspect):
                launch(str, 'en', 'ru')
        finally:
            root.destroy()

    def test_jvm_picker(self):
        """Кнопка выбора артефакта JVM и передача пути в общий CLI."""
        try:
            import tkinter as tk
            from tkinter import ttk
            root = tk.Tk()
        except Exception:
            self.skipTest('Tk display unavailable')
        try:
            def children(w):
                for c in w.winfo_children():
                    yield c
                    yield from children(c)
            def inspect():
                root.update()
                tree = next(w for w in children(root) if isinstance(w, ttk.Treeview))
                tree.selection_set('jvm'); root.update()
                entry = next(w for w in children(root) if w.winfo_name() == 'arg_path')
                browse = next(w for w in entry.master.grid_slaves(row=entry.grid_info()['row']) if isinstance(w, ttk.Button))
                with patch('tkinter.filedialog.askopenfilename', side_effect=['/my SDK.aar', '']):
                    browse.invoke(); browse.invoke()
                self.assertEqual(entry.get(), '/my SDK.aar')
                op = next(c for c in operations() if c[0] == 'jvm')
                args = parse_args(build_parser(str, 'test'), argv_for(op, {'path':entry.get()}))
                self.assertEqual(args.path, Path('/my SDK.aar'))
                self.assertEqual(args.command, 'jvm')
            with patch('tkinter.Tk', return_value=root), patch.object(root, 'mainloop', side_effect=inspect):
                launch(str, 'en', 'ru')
        finally:
            root.destroy()

    def test_dex_call_checkbox(self):
        """Флажок анализа DEX-вызовов формирует тот же аргумент, что CLI."""
        try:
            import tkinter as tk
            from tkinter import ttk
            root = tk.Tk()
        except Exception:
            self.skipTest('Tk display unavailable')
        try:
            def children(w):
                for c in w.winfo_children():
                    yield c
                    yield from children(c)
            def inspect():
                root.update()
                tree = next(w for w in children(root) if isinstance(w, ttk.Treeview))
                for opid in ('binary', 'build'):
                    tree.selection_set(opid); root.update()
                    check = next(w for w in children(root) if w.winfo_name() == 'arg_calls')
                    self.assertFalse(root.getboolean(root.getvar(check.cget('variable'))))
                    check.invoke()
                    op = next(c for c in operations() if c[0] == opid)
                    values = {'path':'fixture.apk', '--calls':root.getboolean(root.getvar(check.cget('variable')))}
                    if opid == 'build': values['--analyzer']='binary'
                    self.assertTrue(parse_args(build_parser(str, 'test'), argv_for(op, values)).calls)
            with patch('tkinter.Tk', return_value=root), patch.object(root, 'mainloop', side_effect=inspect):
                launch(str, 'en', 'ru')
        finally:
            root.destroy()

    def test_mapping_picker(self):
        """Выбор mapping.txt и передача его пути через общий реестр."""
        try:
            import tkinter as tk
            from tkinter import ttk
            root = tk.Tk()
        except Exception:
            self.skipTest('Tk display unavailable')
        try:
            def children(w):
                for c in w.winfo_children():
                    yield c
                    yield from children(c)
            def inspect():
                root.update()
                tree = next(w for w in children(root) if isinstance(w, ttk.Treeview))
                tree.selection_set('mapping'); root.update()
                entry = next(w for w in children(root) if w.winfo_name() == 'arg_mapping')
                browse = next(w for w in entry.master.grid_slaves(row=entry.grid_info()['row']) if isinstance(w, ttk.Button))
                with patch('tkinter.filedialog.askopenfilename', side_effect=['/release build/mapping.txt', '']):
                    browse.invoke(); browse.invoke()
                self.assertEqual(entry.get(), '/release build/mapping.txt')
                op = next(c for c in operations() if c[0] == 'mapping')
                args = parse_args(build_parser(str, 'test'), argv_for(op, {'graph':'fixture.json', 'mapping':entry.get(), '--output':'mapped.json'}))
                self.assertEqual(args.command, 'mapping')
                self.assertEqual(args.mapping, Path('/release build/mapping.txt'))
                self.assertEqual(args.output, Path('mapped.json'))
            with patch('tkinter.Tk', return_value=root), patch.object(root, 'mainloop', side_effect=inspect):
                launch(str, 'en', 'ru')
        finally:
            root.destroy()

    def test_kotlin_home_picker(self):
        """Выбор локальной дистрибуции Kotlin в обеих формах."""
        try:
            import tkinter as tk
            from tkinter import ttk
            root = tk.Tk()
        except Exception:
            self.skipTest('Tk display unavailable')
        try:
            def children(w):
                for c in w.winfo_children():
                    yield c
                    yield from children(c)
            def inspect():
                root.update()
                tree = next(w for w in children(root) if isinstance(w, ttk.Treeview))
                for opid in ('kotlin', 'build'):
                    tree.selection_set(opid); root.update()
                    entry = next(w for w in children(root) if w.winfo_name() == 'arg_kotlin_home')
                    browse = next(w for w in entry.master.grid_slaves(row=entry.grid_info()['row']) if isinstance(w, ttk.Button))
                    with patch('tkinter.filedialog.askdirectory', side_effect=['/Kotlin 1.9.0', '']):
                        browse.invoke(); browse.invoke()
                    self.assertEqual(entry.get(), '/Kotlin 1.9.0')
                    op = next(c for c in operations() if c[0] == opid)
                    values = {'path':'fixture', '--kotlin-home':entry.get(), '--class-dir':['/classes one']}
                    if opid == 'build': values['--analyzer']='kotlin'
                    args = parse_args(build_parser(str, 'test'), argv_for(op, values))
                    self.assertEqual(args.kotlin_home, Path('/Kotlin 1.9.0'))
                    self.assertEqual(args.class_dir, [Path('/classes one')])
            with patch('tkinter.Tk', return_value=root), patch.object(root, 'mainloop', side_effect=inspect):
                launch(str, 'en', 'ru')
        finally:
            root.destroy()

    def test_merge_picker(self):
        """Выбор структурного графа и нескольких снимков исходников."""
        import json
        try:
            import tkinter as tk
            from tkinter import ttk
            root=tk.Tk()
        except Exception:
            self.skipTest('Tk display unavailable')
        try:
            def children(w):
                for c in w.winfo_children():
                    yield c
                    yield from children(c)
            def inspect():
                root.update()
                tree=next(w for w in children(root) if isinstance(w,ttk.Treeview))
                tree.selection_set('merge');root.update()
                entry=next(w for w in children(root) if w.winfo_name()=='arg_sources')
                browse=next(w for w in entry.master.grid_slaves(row=entry.grid_info()['row']) if isinstance(w,ttk.Button))
                with patch('tkinter.filedialog.askopenfilenames',return_value=('/java graph.json','/kotlin;graph.json')):
                    browse.invoke()
                values=json.loads(entry.get())
                self.assertEqual(values,['/java graph.json','/kotlin;graph.json'])
                op=next(c for c in operations() if c[0]=='merge')
                args=parse_args(build_parser(str,'test'),argv_for(op,{'structure':'gradle.json','sources':values,'--output':'unified.json'}))
                self.assertEqual(args.sources,list(map(Path,values)))
            with patch('tkinter.Tk',return_value=root),patch.object(root,'mainloop',side_effect=inspect):
                launch(str,'en','ru')
        finally:
            root.destroy()

class KotlinPreflightGuiTests(unittest.TestCase):
    def test_toolchain_selected_home_dispatch(self):
        op = next(c for c in operations() if c[0] == 'toolchains')
        argv = argv_for(op, {'--kotlin-home': '/selected kotlin'})
        self.assertEqual(argv, ['tools', 'list', '--kotlin-home=/selected kotlin'])
        self.assertEqual(parse_args(build_parser(str, 'test'), argv).kotlin_home,
                         Path('/selected kotlin'))

    def test_classpath_form_roundtrip(self):
        op = next(c for c in operations() if c[0]=='classpath')
        args = parse_args(build_parser(str,'test'),argv_for(op,{'path':'project root','manifest':'snapshot.json',
            '--allow-root':['cache one','cache two'],'--structure':'static.json','--output':'graph.json'}))
        self.assertEqual(args.command,'classpath')
        self.assertEqual(args.allow_root,[Path('cache one'),Path('cache two')])
        self.assertEqual(args.manifest,Path('snapshot.json'))
        self.assertEqual(args.structure,Path('static.json'))

    def test_collect_classpath_form_roundtrip(self):
        op = next(c for c in operations() if c[0]=='collect-classpath')
        values = {'path':'project root','module':':app','configuration':'debugCompileClasspath',
                  '--gradle-executable':'local gradle/bin/gradle','--output':'snapshot.json','--trust-build':True}
        args = parse_args(build_parser(str,'test'),argv_for(op,values))
        self.assertEqual(args.command,'collect-classpath')
        self.assertEqual(args.module,':app')
        self.assertTrue(args.trust_build)
        self.assertEqual(args.gradle_executable,Path('local gradle/bin/gradle'))

    def test_source_classpath_form_roundtrip(self):
        for name in ('java','kotlin','build'):
            op = next(c for c in operations() if c[0]==name)
            values = {'path':'module dir','--classpath-manifest':'cp file.json','--classpath-root':'project root','--allow-root':['cache one','cache two']}
            if name=='build': values['--analyzer']='java'
            args=parse_args(build_parser(str,'test'),argv_for(op,values))
            self.assertEqual(args.classpath_manifest,Path('cp file.json'))
            self.assertEqual(args.classpath_root,Path('project root'))
            self.assertEqual(args.allow_root,[Path('cache one'),Path('cache two')])

    def test_source_variant_form_roundtrip(self):
        for name in ('java','kotlin','build'):
            op=next(c for c in operations() if c[0]==name)
            values={'path':'project root','--source-module':':app','--source-variant':'freeDebug'}
            if name=='build': values['--analyzer']='java'
            args=parse_args(build_parser(str,'test'),argv_for(op,values))
            self.assertEqual((args.source_module,args.source_variant),(':app','freeDebug'))

    def test_collect_resolution_form_roundtrip(self):
        op=next(c for c in operations() if c[0]=='collect-resolution')
        args=parse_args(build_parser(str,'test'),argv_for(op,{'path':'project','module':':app',
            'configuration':'debugCompileClasspath','--gradle-executable':'gradle','--output':'graph.json','--trust-build':True}))
        self.assertEqual(args.command,'collect-resolution')
        self.assertTrue(args.trust_build)

    def test_classpath_resolution_form(self):
        op=next(c for c in operations() if c[0]=='classpath')
        args=parse_args(build_parser(str,'test'),argv_for(op,{'path':'project','manifest':'cp.json','--resolution':'resolved graph.json'}))
        self.assertEqual(args.resolution,Path('resolved graph.json'))

    def test_source_attribution_form(self):
        op=next(c for c in operations() if c[0]=='classpath')
        args=parse_args(build_parser(str,'test'),argv_for(op,{'path':'project','manifest':'cp.json','--source-graph':'java graph.json'}))
        self.assertEqual(args.source_graph,Path('java graph.json'))

    def test_experimental_fir_form(self):
        op=next(c for c in operations() if c[0]=='kotlin')
        args=parse_args(build_parser(str,'test'),argv_for(op,{'path':'project','--experimental-fir':True}))
        self.assertTrue(args.experimental_fir)

    def test_jni_form_roundtrip(self):
        op=next(c for c in operations() if c[0]=='jni')
        args=parse_args(build_parser(str,'test'),argv_for(op,{'graph':'jvm graph.json','--native-library':['lib one.so','lib two.so']}))
        self.assertEqual(args.command,'jni')
        self.assertEqual(args.native_library,[Path('lib one.so'),Path('lib two.so')])

    def test_android_jni_form(self):
        op=next(c for c in operations() if c[0]=='android-jni')
        args=parse_args(build_parser(str,'test'),argv_for(op,{'path':'app.apk','--abi':'arm64-v8a','--calls':True}))
        self.assertEqual((args.path,args.abi,args.calls),(Path('app.apk'),'arm64-v8a',True))

    def test_k2_preview_form(self):
        op=next(c for c in operations() if c[0]=='kotlin')
        args=parse_args(build_parser(str,'test'),argv_for(op,{'path':'project','--k2-preview':True,'--kotlin-home':'Kotlin 2.2.20'}))
        self.assertTrue(args.k2_preview)
        self.assertEqual(args.kotlin_home,Path('Kotlin 2.2.20'))


    def test_audit_form_arguments(self):
        op = next(c for c in operations() if c[0]=='audit')
        args = parse_args(build_parser(str,'test'), argv_for(op, {
            'graph':'ecosystem.json','node':'app:run','--direction':'incoming',
            '--scope':'calls_and_interactions','--section':'edges','--limit':'20','--offset':'40'}))
        self.assertEqual((args.command,args.node,args.direction,args.scope,args.section,args.limit,args.offset),
                         ('audit','app:run','incoming','calls_and_interactions','edges',20,40))


    def test_android_workspace_forms(self):
        parser=build_parser(str,'test')
        op=next(c for c in operations() if c[0]=='workspace-view')
        args=parse_args(parser,argv_for(op,{'session':'session.json','--link-android':True}))
        self.assertTrue(args.link_android)
        op=next(c for c in operations() if c[0]=='android-requests')
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--package':'demo.target','--status':'ambiguous_package'}))
        self.assertEqual((args.package,args.status),('demo.target','ambiguous_package'))

    def test_android_sender_status_form(self):
        parser=build_parser(str,'test')
        op=next(c for c in operations() if c[0]=='android-requests')
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--sender-status':'unmatched_sender'}))
        self.assertEqual(args.sender_status,'unmatched_sender')

    def test_android_intent_fields_form(self):
        parser=build_parser(str,'test')
        op=next(c for c in operations() if c[0]=='android-intent-fields')
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--operation':'read','--key':'film_id','--project':'peers'}))
        self.assertEqual((args.operation,args.key,args.project),('read','film_id','peers'))


    def test_android_dispatches_form(self):
        parser=build_parser(str,'test')
        op=next(c for c in operations() if c[0]=='android-dispatches')
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--project':'launcher','--package':'demo.peers','--status':'dispatch_candidate'}))
        self.assertEqual((args.project,args.package,args.status),('launcher','demo.peers','dispatch_candidate'))


    def test_android_contract_review_form(self):
        parser=build_parser(str,'test')
        op=next(c for c in operations() if c[0]=='android-contract-review')
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','dispatch':'launcher:d','--limit':'20','--offset':'20'}))
        self.assertEqual((args.dispatch,args.limit,args.offset),('launcher:d',20,20))


    def test_android_provider_requests_form(self):
        parser=build_parser(str,'test')
        op=next(c for c in operations() if c[0]=='android-provider-requests')
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--project':'launcher','--authority':'demo.catalog','--status':'provider_candidate'}))
        self.assertEqual((args.project,args.authority,args.status),('launcher','demo.catalog','provider_candidate'))


    def test_provider_handler_status_form(self):
        parser=build_parser(str,'test')
        op=next(c for c in operations() if c[0]=='android-provider-requests')
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--handler-status':'handler_candidates'}))
        self.assertEqual(args.handler_status,'handler_candidates')


    def test_service_dispatch_form(self):
        parser=build_parser(str,'test')
        op=next(c for c in operations() if c[0]=='android-dispatches')
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--operation':'startService','--service-status':'handler_candidates'}))
        self.assertEqual((args.operation,args.service_status),('startService','handler_candidates'))
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--operation':'bindService'}))
        self.assertEqual(args.operation,'bindService')
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--operation':'unbindService','--binding-status':'release_candidate'}))
        self.assertEqual((args.operation,args.binding_status),('unbindService','release_candidate'))
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--operation':'bindService','--connection-status':'callback_candidates'}))
        self.assertEqual((args.operation,args.connection_status),('bindService','callback_candidates'))
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--operation':'bindService','--field-binding-status':'field_release_candidate'}))
        self.assertEqual((args.operation,args.field_binding_status),('bindService','field_release_candidate'))
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--operation':'bindService','--binder-status':'binder_class_candidate'}))
        self.assertEqual((args.operation,args.binder_status),('bindService','binder_class_candidate'))
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--operation':'bindService','--binder-client-status':'client_call_candidates'}))
        self.assertEqual((args.operation,args.binder_client_status),('bindService','client_call_candidates'))
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--operation':'bindService','--binder-transaction-status':'partial_candidates'}))
        self.assertEqual((args.operation,args.binder_transaction_status),('bindService','partial_candidates'))
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--operation':'bindService','--binder-parcel-status':'mismatch_candidates'}))
        self.assertEqual((args.operation,args.binder_parcel_status),('bindService','mismatch_candidates'))
        args=parse_args(parser,argv_for(op,{'graph':'graph.json','--operation':'bindService','--binder-reply-status':'mismatch_candidates'}))
        self.assertEqual((args.operation,args.binder_reply_status),('bindService','mismatch_candidates'))

    def test_git_history_forms(self):
        from archsonde.ui.desktop import is_html_operation
        parser=build_parser(str,'test')
        op=next(c for c in operations() if c[0]=='file-history')
        values={'path':'repo','file':'src name.kt','--ref':'feature','--html':True}
        args=parse_args(parser,argv_for(op,values))
        self.assertEqual((args.file,args.ref,args.html),('src name.kt','feature',True))
        self.assertTrue(is_html_operation('file-history',values))
        op=next(c for c in operations() if c[0]=='file-commits')
        args=parse_args(parser,argv_for(op,{'graph':'history.json','--author':'Author','--limit':'10'}))
        self.assertEqual((args.author,args.limit),('Author',10))

    def test_history_scope_forms(self):
        parser=build_parser(str,'test')
        op=next(c for c in operations() if c[0]=='file-history')
        args=parse_args(parser,argv_for(op,{'path':'repo','file':'src.kt','--all-branches':True}))
        self.assertTrue(args.all_branches)
        self.assertIsNone(args.ref)
        args=parse_args(parser,argv_for(op,{'path':'repo','file':'src.kt','--ref':'main','--follow-renames':True}))
        self.assertTrue(args.follow_renames)
        self.assertEqual(args.ref,'main')

    def test_file_diff_forms(self):
        from archsonde.ui.desktop import is_html_operation
        parser=build_parser(str,'test')
        op=next(c for c in operations() if c[0]=='file-diff')
        values={'path':'repo','file':'new.kt','before':'main','after':'dev','--old-path':'old.kt','--html':True}
        args=parse_args(parser,argv_for(op,values))
        self.assertEqual((args.file,args.before,args.after,args.old_path),('new.kt','main','dev','old.kt'))
        self.assertTrue(is_html_operation('file-diff',values))
        op=next(c for c in operations() if c[0]=='file-diff-hunks')
        args=parse_args(parser,argv_for(op,{'graph':'diff.json','--limit':'10'}))
        self.assertEqual(args.limit,10)

    def test_file_blame_forms(self):
        from archsonde.ui.desktop import is_html_operation
        parser=build_parser(str,'test')
        op=next(c for c in operations() if c[0]=='file-blame')
        values={'path':'repo','file':'Main.kt','--ref':'dev','--html':True}
        args=parse_args(parser,argv_for(op,values))
        self.assertEqual((args.file,args.ref,args.html),('Main.kt','dev',True))
        self.assertTrue(is_html_operation('file-blame',values))
        op=next(c for c in operations() if c[0]=='file-blame-ranges')
        args=parse_args(parser,argv_for(op,{'graph':'blame.json','--line':'42','--author':'First'}))
        self.assertEqual((args.line,args.author),(42,'First'))

    def test_commit_files_forms(self):
        from archsonde.ui.desktop import is_html_operation
        parser=build_parser(str,'test')
        op=next(c for c in operations() if c[0]=='commit-files')
        values={'path':'repo','--ref':'main','--parent':'2','--html':True}
        args=parse_args(parser,argv_for(op,values))
        self.assertEqual((args.ref,args.parent),('main',2))
        self.assertTrue(is_html_operation('commit-files',values))
        op=next(c for c in operations() if c[0]=='commit-file-list')
        args=parse_args(parser,argv_for(op,{'graph':'commit.json','--status':'R','--query':'old.kt'}))
        self.assertEqual((args.status,args.query),('R','old.kt'))


    def test_workspace_refresh_form(self):
        op=next(c for c in operations() if c[0]=='workspace-refresh')
        values={'session':'old session.json','project_id':'app','path':'project dir',
                '--input-kind':'source','--output':'new session.json'}
        args=parse_args(build_parser(str,'test'),argv_for(op,values))
        self.assertEqual((args.command,args.project_id,args.path,args.output,args.input_kind),
                         ('workspace-refresh','app',Path('project dir'),Path('new session.json'),'source'))


    def test_catalog_profile_forms(self):
        parser=build_parser(str,'test')
        by_id={c[0]:c for c in operations()}
        values={'catalog':'local db.sqlite3','name':'demo','project_id':'app','path':'project dir',
                '--frontend':'k2_2_2_20_preview','--class-dir':['class dir']}
        args=parse_args(parser,argv_for(by_id['catalog-profile'],values))
        self.assertEqual(args.frontend,'k2_2_2_20_preview')
        self.assertEqual(args.class_dir,[Path('class dir')])
        args=parse_args(parser,argv_for(by_id['catalog-run'],{'catalog':'local db.sqlite3','name':'demo','project_id':'app','--trust-profile':True}))
        self.assertTrue(args.trust_profile)


    def test_tk_import_failure_preserves_cause(self):
        with patch.dict(sys.modules, {'tkinter': None}):
            with self.assertRaisesRegex(ValueError, 'gui_tk_import_failed: ModuleNotFoundError.*tkinter.*gui_tk_probe'):
                launch(str, 'en', 'en')

    def test_tk_window_failure_preserves_cause(self):
        fake = ModuleType('tkinter')
        class TclError(Exception):
            pass
        fake.TclError = TclError
        fake.ttk = fake.filedialog = fake.messagebox = object()
        def fail():
            raise TclError('no display name and no $DISPLAY environment variable')
        fake.Tk = fail
        with patch.dict(sys.modules, {'tkinter': fake}):
            with self.assertRaisesRegex(ValueError, r'gui_tk_init_failed: TclError.*DISPLAY.*gui_tk_probe'):
                launch(str, 'ru', 'en')
