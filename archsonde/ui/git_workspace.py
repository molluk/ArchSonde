# SPDX-License-Identifier: GPL-3.0-only
"""Локальная Git-панель: история → настоящий родитель → файл → diff."""
from pathlib import Path
import queue
import threading
from archsonde.integrations.git_history import file_history
from archsonde.integrations.git_commit import commit_files
from archsonde.integrations.git_navigation import selected_commit, selected_diff


def launch_git_workspace(root, tr=str):
    import tkinter as tk
    from tkinter import ttk, filedialog

    win = tk.Toplevel(root)
    win.title('ArchSonde — ' + tr('git_workspace_title'))
    win.geometry('1150x800')
    win.minsize(760, 520)
    repo, path, ref = (tk.StringVar(master=win) for _ in range(3))
    ref.set('HEAD')
    mode = tk.StringVar(master=win, value='revision')
    parent_value = tk.StringVar(master=win)
    status = tk.StringVar(master=win)
    context = tk.StringVar(master=win)
    state = dict(repo=None, history=None, commit=None, parents=[], files=None, busy=False)
    done = queue.Queue()
    token = None
    closed = False
    buttons = []

    def button(owner, label, action):
        b = ttk.Button(owner, text=tr(label), command=action)
        buttons.append(b)
        return b

    controls = ttk.Frame(win, padding=8)
    controls.pack(fill='x')
    controls.columnconfigure(1, weight=1)
    for i, (key, var) in enumerate((('cli_history_repo',repo),('cli_history_file',path),('cli_history_ref',ref))):
        ttk.Label(controls,text=tr(key)).grid(row=i,column=0,sticky='w',padx=4)
        ttk.Entry(controls,textvariable=var).grid(row=i,column=1,sticky='ew',pady=2)

    def choose_repo():
        value=filedialog.askdirectory(parent=win)
        if value: repo.set(value)

    def choose_file():
        if not repo.get():
            status.set(tr('git_workspace_select_repo'));return
        value=filedialog.askopenfilename(parent=win,initialdir=repo.get())
        if value:
            try:path.set(Path(value).relative_to(Path(repo.get()).resolve()).as_posix())
            except ValueError:status.set(tr('cli_history_file'))

    button(controls,'gui_browse',choose_repo).grid(row=0,column=2,padx=4)
    button(controls,'gui_browse',choose_file).grid(row=1,column=2,padx=4)
    modes=ttk.Frame(controls);modes.grid(row=3,column=1,sticky='w')
    for value,key in (('revision','cli_history_ref'),('local_branches','cli_history_all_branches'),('first_parent_renames','cli_history_follow_renames')):
        ttk.Radiobutton(modes,text=tr(key),variable=mode,value=value).pack(side='left',padx=4)
    ttk.Label(win,textvariable=context,padding=5,wraplength=1050).pack(fill='x')
    panes=ttk.Panedwindow(win,orient='vertical');panes.pack(fill='both',expand=True,padx=8,pady=4)

    def table(owner, columns, widths):
        frame=ttk.Frame(owner);frame.pack(fill='both',expand=True)
        view=ttk.Treeview(frame,columns=columns,show='headings',selectmode='browse',height=8)
        y=ttk.Scrollbar(frame,orient='vertical',command=view.yview)
        x=ttk.Scrollbar(frame,orient='horizontal',command=view.xview)
        view.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        frame.rowconfigure(0,weight=1);frame.columnconfigure(0,weight=1)
        view.grid(row=0,column=0,sticky='nsew');y.grid(row=0,column=1,sticky='ns');x.grid(row=1,column=0,sticky='ew')
        for col,width in zip(columns,widths):view.heading(col,text=tr(col));view.column(col,width=width,minwidth=40,stretch=col in {'history_subject','commit_files_new_path'})
        return view

    top=ttk.Frame(panes);panes.add(top,weight=2)
    history=table(top,('history_number','history_commit','history_subject','history_author','history_date','history_refs'),(45,115,290,150,200,180))
    middle=ttk.Frame(panes);panes.add(middle,weight=2)
    parent_bar=ttk.Frame(middle);parent_bar.pack(fill='x')
    ttk.Label(parent_bar,text=tr('commit_files_before')).pack(side='left')
    parent_box=ttk.Combobox(parent_bar,textvariable=parent_value,state='readonly',width=52)
    parent_box.pack(side='left',padx=6)
    files=table(middle,('commit_files_status','commit_files_old_path','commit_files_new_path'),(65,340,420))
    bottom=ttk.Frame(panes);panes.add(bottom,weight=3)
    diff=tk.Text(bottom,wrap='none',height=10,state='disabled',font='TkFixedFont')
    dy=ttk.Scrollbar(bottom,orient='vertical',command=diff.yview);dx=ttk.Scrollbar(bottom,orient='horizontal',command=diff.xview)
    diff.configure(yscrollcommand=dy.set,xscrollcommand=dx.set)
    bottom.rowconfigure(0,weight=1);bottom.columnconfigure(0,weight=1)
    diff.grid(row=0,column=0,sticky='nsew');dy.grid(row=0,column=1,sticky='ns');dx.grid(row=1,column=0,sticky='ew')
    diff.tag_configure('add',background='#e2f4e7',foreground='#185b31')
    diff.tag_configure('delete',background='#fbe6e6',foreground='#8a2424')
    ttk.Label(win,textvariable=status,padding=8,wraplength=1050).pack(fill='x')

    def clear_table(view):
        children=view.get_children()
        if children:view.delete(*children)

    def show_diff(graph=None):
        diff.configure(state='normal');diff.delete('1.0','end')
        if graph:
            diff.insert('end',graph['git_diff_before']+' → '+graph['git_diff_after']+'\n')
            diff.insert('end',graph['git_diff_old_path']+' → '+graph['git_diff_path']+'\n')
            diff.insert('end',tr('diff_'+graph['git_diff_status'])+'\n')
            if not graph['git_diff_text']:diff.insert('end',tr('diff_binary')+'\n')
            for h in graph['nodes']:
                diff.insert('end',f"@@ -{h['git_diff_old_start']},{h['git_diff_old_count']} +{h['git_diff_new_start']},{h['git_diff_new_count']} @@\n")
                for r in h.get('git_diff_rows',[]):
                    mark={'add':'+','delete':'-','context':' '}[r['kind']]
                    diff.insert('end',f"{r['old_line'] or '':>5} {r['new_line'] or '':>5} {mark} {r['text']}\n",r['kind'])
                    if r.get('no_newline'):diff.insert('end',tr('diff_no_newline')+'\n')
        diff.configure(state='disabled')

    def clear_files():
        state['files']=None;clear_table(files);show_diff()

    def set_busy(value):
        state['busy']=value
        for b in buttons:b.configure(state='disabled' if value else 'normal')
        parent_box.configure(state='disabled' if value else 'readonly')

    def run(work, success):
        if state['busy'] or closed:return
        set_busy(True);status.set(tr('gui_running'))
        def worker():
            try:done.put((success,work(),None))
            except Exception as exc:done.put((success,None,str(exc)))
        threading.Thread(target=worker,daemon=True).start()

    def poll():
        nonlocal token
        if closed:return
        try:success,value,error=done.get_nowait()
        except queue.Empty:pass
        else:
            set_busy(False)
            if error is not None:status.set(error)
            else:
                try:success(value)
                except (ValueError,KeyError,TypeError,tk.TclError) as exc:status.set(str(exc))
        if not closed:token=win.after(100,poll)

    def loaded_history(value):
        selected_repo,graph=value
        state.update(repo=selected_repo,history=graph,commit=None,parents=[])
        parent_value.set('');parent_box.configure(values=());clear_table(history);clear_files()
        for n in graph['nodes']:
            history.insert('','end',iid=n['id'],values=(n['git_order'],n['id'][:12],n['git_subject'],n['git_author'],n['git_commit_date'],n['git_refs']))
        context.set(str(selected_repo)+' · '+graph['history_path']+' · '+graph['history_ref'])
        status.set(str(len(graph['nodes']))+(' · '+tr('history_partial') if not graph['complete'] else ''))

    def load_history():
        if state['busy']:return
        if not repo.get() or not path.get():status.set(tr('git_workspace_select_repo'));return
        r,p,revision,scope=repo.get(),path.get(),ref.get() or 'HEAD',mode.get()
        def work():
            root_path=Path(r).resolve(strict=True)
            return root_path,file_history(root_path,p,None if scope=='local_branches' else revision,all_branches=scope=='local_branches',follow_renames=scope=='first_parent_renames')
        run(work,loaded_history)

    def loaded_files(graph):
        state['files']=graph
        context.set(str(state['repo'])+' · '+state['history']['history_path']+' · '+graph['revision'][:12]+' ← '+(graph['git_commit_parent'] or tr('commit_files_root')))
        for n in graph['nodes']:files.insert('','end',iid=n['id'],values=(n['git_change_status'],n['git_file_old_path'] or '—',n['git_file_new_path'] or '—'))
        status.set(str(len(graph['nodes']))+' / '+str(graph['git_commit_file_count'])+(' · '+tr('commit_files_partial') if not graph['complete'] else ''))

    def load_files():
        if state['busy'] or not state['commit']:return
        parents=state['parents'];index=parent_box.current()+1 if parents else None
        if parents and not 1<=index<=len(parents):status.set(tr('git_workspace_select_parent'));return
        r,sha=state['repo'],state['commit'];clear_files()
        run(lambda:commit_files(r,sha,parent=index),loaded_files)

    def loaded_parents(value):
        sha,parents=value;state.update(commit=sha,parents=parents)
        context.set(str(state['repo'])+' · '+state['history']['history_path']+' · '+sha)
        parent_box.configure(values=tuple(f'{i}: {p}' for i,p in enumerate(parents,1)));parent_value.set('')
        if len(parents)==1:parent_box.current(0)
        if len(parents)<=1:load_files()
        else:status.set(tr('git_workspace_select_parent'))

    def open_commit(event=None):
        if state['busy'] or not history.selection() or not state['history']:return
        sha=history.selection()[0];r,g=state['repo'],state['history']
        state.update(commit=None,parents=[]);parent_value.set('');parent_box.configure(values=());clear_files()
        run(lambda:(sha,selected_commit(r,g,sha)),loaded_parents)

    def open_diff(event=None):
        if state['busy'] or not files.selection() or not state['files']:return
        r,g,node=state['repo'],state['files'],files.selection()[0]
        show_diff()
        def success(graph):show_diff(graph);status.set(tr('gui_finished'))
        run(lambda:selected_diff(r,g,node),success)

    button(controls,'git_workspace_load',load_history).grid(row=2,column=2,padx=4)
    button(parent_bar,'git_workspace_commit',open_commit).pack(side='left',padx=4)
    button(parent_bar,'git_workspace_files',load_files).pack(side='left',padx=4)
    button(parent_bar,'git_workspace_diff',open_diff).pack(side='left',padx=4)
    def parent_changed(event=None):
        if not state['busy']:
            clear_files();status.set(tr('git_workspace_files'))
    parent_box.bind('<<ComboboxSelected>>',parent_changed)
    history.bind('<Double-1>',open_commit);files.bind('<Double-1>',open_diff)

    def destroyed(event):
        nonlocal closed
        if event.widget is win:
            closed=True
            if token is not None:
                try:win.after_cancel(token)
                except tk.TclError:pass
    win.bind('<Destroy>',destroyed,add='+')
    win.protocol('WM_DELETE_WINDOW',win.destroy)
    token=win.after(100,poll)
    return win
