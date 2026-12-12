# SPDX-License-Identifier: GPL-3.0-only
"""Проверки соответствия настольных форм реальным аргументам CLI."""
from pathlib import Path
import unittest
from unittest.mock import patch
from archsonde.cli_commands import COMMANDS, build_parser, parse_args
from archsonde.desktop import operations, specs, argv_for, execute, launch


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
                    values[name] = [val] if f.get('nargs') == '+' else val
                self.assertEqual(parse_args(parser, argv_for(op, values)).command, op[0])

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

    @patch('archsonde.desktop.subprocess.run')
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
