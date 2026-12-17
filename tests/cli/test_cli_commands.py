# SPDX-License-Identifier: GPL-3.0-only
"""Контракт групп, совместимости, локализации и ошибок CLI."""
import contextlib
import io
import unittest
from archsonde.cli.commands import COMMANDS, build_parser, parse_args


class CliCommandTests(unittest.TestCase):
    def parser(self):
        return build_parser(lambda key: {'cli_did_you_mean': 'Возможно, вы имели в виду:', 'cli_help_hint': 'Справка:'}.get(key, key), 'test')

    def capture(self, argv, code):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as exc:
            parse_args(self.parser(), argv)
        self.assertEqual(exc.exception.code, code)
        return out.getvalue(), err.getvalue()

    def test_group_help(self):
        for group in ('project', 'graph', 'tree', 'workspace', 'device', 'tools', 'settings'):
            with self.subTest(group=group):
                out, _ = self.capture([group, '--help'], 0)
                self.assertIn('archsonde ' + group, out)

    def test_all_leaf_help_and_legacy(self):
        for command, group, action, key in COMMANDS:
            with self.subTest(command=command):
                out, _ = self.capture([group, action, '--help'], 0)
                self.assertIn(key, out)
                if command != 'build':
                    self.capture([command, '--help'], 0)

    def test_group_only(self):
        args = parse_args(self.parser(), ['graph'])
        self.assertIsNone(args.command)
        self.assertEqual(args.active_parser.prog, 'archsonde graph')

    def test_legacy_equivalence(self):
        a = parse_args(self.parser(), ['hierarchy', 'graph.json', 'm', '--depth', '5'])
        b = parse_args(self.parser(), ['graph', 'hierarchy', 'graph.json', 'm', '--depth', '5'])
        c = parse_args(self.parser(), ['tree', 'hierarchy', 'graph.json', 'm', '--depth', '5'])
        self.assertEqual((a.command, a.graph, a.node, a.depth), (b.command, b.graph, b.node, b.depth))
        self.assertEqual((b.command, b.depth), (c.command, c.depth))

    def test_typo_group(self):
        _, err = self.capture(['grahp'], 2)
        self.assertIn('Возможно, вы имели в виду: graph?', err)

    def test_typo_action(self):
        _, err = self.capture(['project', 'scna'], 2)
        self.assertIn('Возможно, вы имели в виду: scan?', err)
        self.assertIn('archsonde project --help', err)

    def test_typo_flag(self):
        _, err = self.capture(['graph', 'hierarchy', 'g', 'm', '--deph', '3'], 2)
        self.assertIn('Возможно, вы имели в виду: --depth?', err)
        self.assertIn('archsonde graph hierarchy --help', err)

    def test_no_abbreviations(self):
        self.capture(['device', 'mirror', '--serial', 'abc', '--contr'], 2)

    def test_build_and_windows_path(self):
        path = r'C:\My Projects\app'
        for group in ('graph', 'tree'):
            args = parse_args(self.parser(), [group, 'build', path, '--analyzer', 'java'])
            self.assertEqual(str(args.path), path)
            self.assertEqual((args.command, args.analyzer), ('build', 'java'))

    def test_toolchain_kotlin_home(self):
        args = parse_args(self.parser(), ['tools', 'list', '--kotlin-home', '/selected/kotlin'])
        self.assertEqual(args.command, 'toolchains')
        self.assertEqual(str(args.kotlin_home), '/selected/kotlin')
        self.assertFalse(args.probe)


    def test_pull_screen_requires_explicit_selection(self):
        self.capture(['device', 'pull-screen'], 2)
        args = parse_args(self.parser(), ['device', 'pull-screen', '--serial', 'emulator-5554',
                                           '--package', 'com.example', '--name', 'archsonde-screen-test.json'])
        self.assertEqual((args.command, args.serial, args.package, args.name),
                         ('pull-screen', 'emulator-5554', 'com.example', 'archsonde-screen-test.json'))
        self.assertIsNone(args.output)


    def test_capture_screen_requires_observation_instance_serial_and_new_output(self):
        args = ['device','capture-screen','obs.json','a','--serial','emulator-5554','--output','new.json']
        parsed = parse_args(self.parser(), args)
        self.assertEqual((parsed.command, str(parsed.snapshot), parsed.instance, parsed.serial, str(parsed.output)),
                         ('capture-screen','obs.json','a','emulator-5554','new.json'))
        for missing in (args[:-2], args[:4]+args[6:], args[:2]+args[3:]):
            self.capture(missing, 2)

    def test_fragment_transfer_commands(self):
        args = parse_args(self.parser(), ['graph','runtime-fragment','data.asf','--section','observation','--output','obs.json'])
        self.assertEqual((args.command,str(args.transfer),args.section,str(args.output)), ('runtime-fragment','data.asf','observation','obs.json'))
        args = parse_args(self.parser(), ['device','pull-fragment','--serial','abc','--package','com.example','--name','archsonde-fragment-test.asf','--output','data.asf'])
        self.assertEqual((args.command,args.serial,args.package,str(args.output)), ('pull-fragment','abc','com.example','data.asf'))
        self.capture(['device','pull-fragment','--serial','abc','--package','com.example','--name','archsonde-fragment-test.asf'], 2)
