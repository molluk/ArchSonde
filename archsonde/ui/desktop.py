# SPDX-License-Identifier: GPL-3.0-only
"""Настольная панель операций: формы строятся из того же реестра, что и CLI."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import webbrowser

from archsonde.cli.commands import COMMANDS, arguments

MAX_PREVIEW = 256 * 1024


def operations():
    """Алиасы CLI не дублируем; запуск самой оболочки не является операцией."""
    entries = [c for c in COMMANDS if c[0] != 'gui-launch']
    return sorted(entries, key=lambda c: {'demo': 0, 'explore': 1}.get(c[0], 2))


def specs(command, tr=str):
    """Получаем описание полей без зависимости от внутренностей argparse."""
    result = []
    class Recorder:
        def add_argument(self, name, **kwargs):
            action, nargs = kwargs.get('action', 'store'), kwargs.get('nargs')
            if action not in {'store', 'store_true', 'append'} or nargs not in {None, '*', '+'}:
                raise ValueError('Unsupported GUI argument')
            result.append(dict(name=name, **kwargs))
    arguments(Recorder(), command, tr)
    return result


def argv_for(operation, values):
    """Строим argv, не shell-строку; списки задаются отдельными элементами."""
    command, group, action, _ = operation
    positional, optional = [], []
    for field in specs(command):
        name = field['name']
        flag = name.startswith('--')
        value = values.get(name)
        if field.get('action') == 'store_true':
            if value is True:
                optional.append(name)
            continue
        if value is None or value == '':
            if not flag or field.get('required'):
                raise ValueError(name)
            continue
        multiple = field.get('nargs') in {'*', '+'} or field.get('action') == 'append'
        parts = value if multiple else [value]
        if not isinstance(parts, list) or any(not isinstance(v, str) or not v or '\x00' in v for v in parts):
            raise ValueError(name)
        if not parts and (field.get('nargs') != '*' or not flag):
            raise ValueError(name)
        for v in parts:
            if field.get('choices') and v not in field['choices']:
                raise ValueError(name)
            if field.get('type') is int:
                int(v)
        if flag and field.get('nargs') is None:
            optional.extend(name + '=' + v for v in parts)
        else:
            if any(v.startswith('-') for v in parts):
                raise ValueError(name)
            (optional if flag else positional).extend(([name] if flag else []) + parts)
    return [group, action, *positional, *optional]


def parse_list(value, allow_empty=False):
    """Поддерживаем JSON-массивы для путей с точкой с запятой и пробелами."""
    if not value:
        return None
    if value == '-' and allow_empty:
        return []
    if value.lstrip().startswith('['):
        values = json.loads(value)
        if not isinstance(values, list) or any(not isinstance(v, str) or not v for v in values):
            raise ValueError('Invalid list')
        return values
    return [v.strip() for v in value.split(';') if v.strip()]


def is_html_operation(command, values):
    """Отчёт должен сохраняться в файл, а не теряться в предпросмотре HTML."""
    return command in {'studio', 'workspace-studio', 'logs-studio', 'demo', 'explore', 'catalog-open'} or (
        command in {'compare', 'logs-report', 'file-history', 'file-diff', 'file-blame', 'commit-files', 'revision-diff'} and values.get('--html') is True)


def execute(argv):
    """Запускаем общий обработчик CLI без оболочки; вывод читаем с ограничением."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        completed = subprocess.run([sys.executable, '-m', 'archsonde', *argv], stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=err, shell=False,
                                   env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
        def read(stream):
            stream.seek(0)
            data = stream.read(MAX_PREVIEW + 1)
            return data[:MAX_PREVIEW].decode('utf-8', 'replace'), len(data) > MAX_PREVIEW
        stdout, a = read(out)
        stderr, b = read(err)
        return completed.returncode, stdout, stderr, a or b


def launch(tr, language, fallback, locale_dir=None, languages=()):
    """Неблокирующая настольная форма; HTML-результат открывается по явному действию."""
    try:
        import tkinter as tk
        from tkinter import ttk, filedialog, messagebox
    except (ImportError, OSError) as exc:
        raise ValueError(tr('gui_tk_import_failed') + f": {type(exc).__name__}: {exc}. "
                         + tr('gui_tk_probe')) from exc
    try:
        root = tk.Tk()
    except (tk.TclError, OSError, RuntimeError) as exc:
        raise ValueError(tr('gui_tk_init_failed') + f": {type(exc).__name__}: {exc}. "
                         + tr('gui_tk_probe')) from exc
    root.title('ArchSonde — ' + tr('gui_title'))
    root.geometry('1080x760')
    root.minsize(720, 540)
    root.columnconfigure(0, weight=1)
    root.rowconfigure(1, weight=1)
    bar = ttk.Frame(root, padding=8)
    bar.grid(row=0, column=0, sticky='ew')
    ttk.Label(bar, text=tr('language')).pack(side='left')
    lang = tk.StringVar(value=language)
    backup = tk.StringVar(value=fallback)
    codes = tuple(p['locale'] for p in languages) or ('en', 'ru')
    ttk.Combobox(bar, textvariable=lang, values=codes, state='readonly', width=9).pack(side='left', padx=5)
    ttk.Label(bar, text=tr('fallback')).pack(side='left')
    ttk.Combobox(bar, textvariable=backup, values=codes, state='readonly', width=9).pack(side='left', padx=5)
    ttk.Label(bar, text=tr('gui_language_note')).pack(side='left', padx=5)
    git_window = None
    def open_git_workspace():
        nonlocal git_window
        if git_window is not None and git_window.winfo_exists():
            git_window.lift()
            return
        from archsonde.ui.git_workspace import launch_git_workspace
        git_window = launch_git_workspace(root, tr)
    ttk.Button(bar, text=tr('git_workspace_title'), command=open_git_workspace).pack(side='right', padx=5)
    panes = ttk.Panedwindow(root, orient='horizontal')
    panes.grid(row=1, column=0, sticky='nsew', padx=8, pady=4)
    nav = ttk.Frame(panes, padding=6)
    body = ttk.Frame(panes, padding=6)
    panes.add(nav, weight=1)
    panes.add(body, weight=3)
    ttk.Label(nav, text=tr('gui_operations')).pack(anchor='w')
    navlist = ttk.Frame(nav)
    navlist.pack(fill='both', expand=True)
    navlist.columnconfigure(0, weight=1)
    navlist.rowconfigure(0, weight=1)
    tree = ttk.Treeview(navlist, show='tree', selectmode='browse', height=20)
    tree.grid(row=0, column=0, sticky='nsew')
    yscroll = ttk.Scrollbar(navlist, orient='vertical', command=tree.yview)
    yscroll.grid(row=0, column=1, sticky='ns')
    xscroll = ttk.Scrollbar(navlist, orient='horizontal', command=tree.xview)
    xscroll.grid(row=1, column=0, sticky='ew')
    tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
    tree.column('#0', width=360, stretch=False)
    table = {c[0]: c for c in operations()}
    for op in table.values():
        command, group, _, key = op
        if not tree.exists('group:' + group):
            tree.insert('', 'end', iid='group:' + group, text=tr('cli_group_' + group), open=True)
        tree.insert('group:' + group, 'end', iid=command, text=tr(key))
    heading = ttk.Label(body, wraplength=640)
    heading.pack(anchor='w', pady=4)
    form = ttk.Frame(body)
    form.pack(fill='x')
    form.columnconfigure(1, weight=1)
    actions = ttk.Frame(body)
    actions.pack(fill='x', pady=8)
    output_frame = ttk.Frame(body)
    output_frame.pack(fill='both', expand=True)
    result = tk.Text(output_frame, wrap='word', height=12)
    scrollbar = ttk.Scrollbar(output_frame, orient='vertical', command=result.yview)
    scrollbar.pack(side='right', fill='y')
    result.configure(yscrollcommand=scrollbar.set)
    result.pack(side='left', fill='both', expand=True)
    result.configure(state='disabled')
    status = tk.StringVar(value='')
    ttk.Label(root, textvariable=status, padding=8).grid(row=2, column=0, sticky='ew')
    fields, current, report = {}, None, None
    busy = False
    poll_token = None
    done = queue.Queue()

    def show(text):
        result.configure(state='normal')
        result.delete('1.0', 'end')
        result.insert('1.0', text)
        result.configure(state='disabled')

    def globals_():
        return ['--lang='+lang.get(), '--fallback-lang='+backup.get()] + (['--locale-dir='+str(Path(locale_dir).resolve())] if locale_dir else [])

    def select(event=None):
        nonlocal current, report
        selected = tree.selection()[0] if tree.selection() else None
        # Не оставляем заголовок одной операции над формой другой во время выполнения.
        if busy or selected not in table:
            if current and selected != current[0]:
                tree.selection_set(current[0])
            return
        if current and selected == current[0]:
            return
        current = table[selected]
        show('')
        report = None
        open_button.configure(state='disabled')
        heading.configure(text=tr(current[3]))
        for child in form.winfo_children():
            child.destroy()
        fields.clear()
        for i, field in enumerate(specs(current[0], tr)):
            name = field['name']
            flag = field.get('action') == 'store_true'
            multi = field.get('nargs') in {'*', '+'} or field.get('action') == 'append'
            ttk.Label(form, text=field.get('help', name), wraplength=240).grid(row=i, column=0, sticky='w', padx=4, pady=3)
            widget_name = 'arg_' + name.lstrip('-').replace('-', '_')
            if flag:
                var = tk.BooleanVar(value=False)
                ttk.Checkbutton(form, name=widget_name, variable=var).grid(row=i, column=1, sticky='w')
            else:
                var = tk.StringVar(value=str(field.get('default', '') or '') if not multi else '')
                widget = ttk.Combobox(form, name=widget_name, textvariable=var, values=field['choices'], state='readonly') if field.get('choices') and not multi else ttk.Entry(form, name=widget_name, textvariable=var)
                widget.grid(row=i, column=1, sticky='ew', pady=3)
                if field.get('type') is Path:
                    def browse(var=var, name=name, multi=multi):
                        if name == 'catalog' and current[0]=='catalog-save':
                            value = filedialog.asksaveasfilename(defaultextension='.sqlite3')
                        elif name in ('--output', 'destination'):
                            value = filedialog.asksaveasfilename()
                        elif name == 'metadata' and current[0] in {'prepare-build-evidence', 'observe-build'}:
                            value = filedialog.asksaveasfilename(initialfile='output-metadata.json', defaultextension='.json')
                        elif name in ('--kotlin-home', '--classpath-root'):
                            value = filedialog.askdirectory()
                        elif name in ('--library', '--native-library'):
                            filetypes = [('ELF .so', '*.so')] if name == '--native-library' else [('JAR / AAR', '*.jar *.aar'), ('JAR', '*.jar'), ('AAR', '*.aar')]
                            chosen = filedialog.askopenfilenames(filetypes=filetypes)
                            if not chosen:
                                return
                            try:
                                paths = parse_list(var.get()) or []
                                value = json.dumps(list(dict.fromkeys([*paths, *chosen])), ensure_ascii=False)
                            except ValueError:
                                messagebox.showerror('ArchSonde', tr('gui_invalid') + ': ' + name)
                                return
                        elif name in ('--class-dir', '--allow-root'):
                            directory = filedialog.askdirectory()
                            if not directory:
                                return
                            try:
                                paths = parse_list(var.get()) or []
                                if directory not in paths:
                                    paths.append(directory)
                                value = json.dumps(paths, ensure_ascii=False)
                            except ValueError:
                                messagebox.showerror('ArchSonde', tr('gui_invalid') + ': ' + name)
                                return
                        elif name == 'path' and current[0] in ('revision-diff', 'commit-files', 'file-history', 'file-diff', 'file-blame', 'classpath', 'collect-classpath', 'collect-resolution', 'capture-build-evidence', 'prepare-build-evidence', 'observe-build', 'explore', 'catalog-profile'):
                            value = filedialog.askdirectory()
                        elif name == 'path' and current[0] in {'workspace-refresh','catalog-refresh'}:
                            value = filedialog.askdirectory() if fields['--input-kind'][0].get() == 'source' else filedialog.askopenfilename(filetypes=[('JSON', '*.json')])
                        elif name == 'path' and current[0] == 'jvm':
                            value = filedialog.askopenfilename(filetypes=[('JVM', '*.class *.jar *.aar')])
                        elif name == 'path' and current[0] not in ('binary', 'android-jni'):
                            value = filedialog.askdirectory() if messagebox.askyesno('ArchSonde', tr('gui_choose_directory')) else filedialog.askopenfilename()
                        elif multi:
                            paths = filedialog.askopenfilenames()
                            value = json.dumps(list(paths), ensure_ascii=False) if paths else ''
                        else:
                            value = filedialog.askopenfilename()
                        if value:
                            var.set(value)
                    ttk.Button(form, text=tr('gui_browse'), command=browse).grid(row=i, column=2, padx=4)
            fields[name] = (var, field)
        run_button.configure(text=tr('gui_config' if current[0] == 'mcp-serve' else 'gui_refresh_analysis' if current[0] in {'workspace-refresh','catalog-refresh','catalog-run'} else 'gui_run'))
        status.set(tr('gui_multi_note'))

    def start(help_only=False):
        nonlocal busy, report
        if busy or current is None:
            return
        try:
            values = {}
            for name, (var, field) in fields.items():
                value = var.get()
                if field.get('nargs') in {'*', '+'} or field.get('action') == 'append':
                    value = parse_list(value, field.get('nargs') == '*') if not help_only else None
                values[name] = value
            if not help_only and current[0] == 'mcp-serve':
                if values.get('--runtime-images') and not values.get('--runtime-snapshot'):
                    raise ValueError(tr('cli_runtime_images_requires_snapshot'))
                for name in ('graph', '--report', '--runtime-snapshot', '--runtime-images'):
                    if values.get(name):
                        values[name] = str(Path(values[name]).resolve())
            # Проверяем обязательные поля до предложения сохранить отчёт.
            args = [current[1], current[2], '--help'] if help_only else argv_for(current, values)
            if not help_only and is_html_operation(current[0], values):
                output = values.get('--output')
                if not output:
                    output = filedialog.asksaveasfilename(defaultextension='.html', filetypes=[('HTML', '*.html *.htm')])
                    if not output:
                        return
                    fields['--output'][0].set(output)
                    values['--output'] = output
                if Path(output).suffix.lower() not in {'.html', '.htm'}:
                    raise ValueError(tr('gui_html_extension'))
                args = argv_for(current, values)
            if not help_only and current[0] == 'mcp-serve':
                show(json.dumps({'command': sys.executable, 'args': ['-m', 'archsonde', *globals_(), *args]}, ensure_ascii=False, indent=2))
                return
            if not help_only and not messagebox.askyesno('ArchSonde', tr('gui_observe_build_confirm' if current[0] == 'observe-build' else 'gui_collect_confirm' if current[0] in {'collect-classpath', 'collect-resolution'} else 'qt_runtime_capture_confirm' if current[0] == 'capture-screen' else 'qt_runtime_fragment_confirm' if current[0] == 'pull-fragment' else 'gui_confirm')):
                return
            report = None
            open_button.configure(state='disabled')
            output = values.get('--output')
            if not help_only and output and is_html_operation(current[0], values):
                report = Path(output).resolve()
            busy = True
            run_button.configure(state='disabled')
            help_button.configure(state='disabled')
            status.set(tr('gui_running'))
            invocation = globals_() + args
            def work():
                try:
                    done.put(execute(invocation))
                except Exception:
                    done.put((1, '', tr('gui_execution_failed'), False))
            threading.Thread(target=work, daemon=True).start()
        except (ValueError, TypeError) as exc:
            messagebox.showerror('ArchSonde', tr('gui_invalid') + ': ' + str(exc))

    def poll():
        nonlocal busy, report, poll_token
        try:
            code, out, err, truncated = done.get_nowait()
        except queue.Empty:
            pass
        else:
            busy = False
            run_button.configure(state='normal')
            help_button.configure(state='normal')
            status.set(tr('gui_finished') + ': ' + str(code))
            show(out + ('\n' + err if err else '') + ('\n' + tr('gui_truncated') if truncated else ''))
            if code == 0 and report and report.is_file():
                open_button.configure(state='normal')
        poll_token = root.after(100, poll)

    run_button = ttk.Button(actions, text=tr('gui_run'), command=start)
    run_button.pack(side='left', padx=3)
    help_button = ttk.Button(actions, text=tr('gui_help'), command=lambda: start(True))
    help_button.pack(side='left', padx=3)
    open_button = ttk.Button(actions, text=tr('gui_open_report'), state='disabled', command=lambda: webbrowser.open(report.as_uri()) if report else None)
    open_button.pack(side='left', padx=3)
    def close():
        if busy:
            messagebox.showinfo('ArchSonde', tr('gui_running'))
        else:
            root.destroy()
    root.protocol('WM_DELETE_WINDOW', close)
    tree.bind('<<TreeviewSelect>>', select)
    def open_refresh():
        if not busy:
            tree.selection_set('workspace-refresh')
            tree.see('workspace-refresh')
            select()
    ttk.Button(bar, text=tr('gui_refresh_analysis'), command=open_refresh).pack(side='right', padx=5)
    def open_catalog():
        if not busy:
            tree.selection_set('catalog-list')
            tree.see('catalog-list')
            select()
    ttk.Button(bar, text=tr('gui_project_catalog'), command=open_catalog).pack(side='right', padx=5)
    tree.selection_set('demo')
    select()
    poll_token = root.after(100, poll)
    try:
        root.mainloop()
    finally:
        # Убираем запланированный callback при закрытии окна и в оконных тестах.
        if poll_token is not None:
            try:
                root.after_cancel(poll_token)
            except tk.TclError:
                pass
