# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from archsonde.ui import linux_shortcut as shortcut


class LinuxShortcutTests(unittest.TestCase):
    def test_entry_quotes_and_locale(self):
        text = shortcut.entry(Path('/a b/python'), Path('/a b'), 'ru', 'en', '/a b/locale%dir')
        self.assertIn('Exec="/a\\sb/python"\\s"-m"\\s"archsonde"', text)
        self.assertIn('"--lang"\\s"ru"', text)
        self.assertIn('Path=/a\\sb\n', text)
        self.assertIn('locale%%dir', text)
        with self.assertRaises(ValueError):
            shortcut.entry(Path('/a%/python'), Path('/a'), 'ru', 'en')
        self.assertIn('Terminal=false\n', text)
        self.assertIn('Comment[ru]=', text)
        self.assertEqual(shortcut.exec_arg('a"b$c\\d'), '"a\\"b\\$c\\\\d"')
        with self.assertRaises(ValueError):
            shortcut.entry(Path('/a\nb'), Path('/a'), 'ru', 'en')

    def test_install_refresh_and_menu_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            desktop = home / 'Рабочий стол'
            data = home / 'xdg'
            with patch.object(shortcut.Path, 'home', return_value=home), \
                 patch.dict(os.environ, {'XDG_DATA_HOME': str(data)}), \
                 patch.object(shortcut, 'desktop_directory', return_value=desktop):
                result = shortcut.install_shortcut('ru', 'en')
                paths = [Path(p) for p in result['launchers']]
                self.assertEqual(paths, [data/'applications'/shortcut.NAME, desktop/shortcut.NAME])
                self.assertEqual(paths[0].read_bytes(), paths[1].read_bytes())
                self.assertTrue(paths[1].stat().st_mode & 0o100)
                shortcut.install_shortcut('en', 'ru', menu_only=True)
                self.assertIn('"--lang"\\s"en"', paths[0].read_text())
                self.assertIn('"--lang"\\s"ru"', paths[1].read_text())

    def test_refuses_foreign_and_symlink_without_menu_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            desktop = home/'Desktop'
            desktop.mkdir()
            path = desktop/shortcut.NAME
            path.write_text('foreign')
            data = home/'data'
            with patch.object(shortcut.Path, 'home', return_value=home), \
                 patch.dict(os.environ, {'XDG_DATA_HOME': str(data)}), \
                 patch.object(shortcut, 'desktop_directory', return_value=desktop):
                with self.assertRaises(ValueError):
                    shortcut.install_shortcut('ru', 'en')
                self.assertEqual(path.read_text(), 'foreign')
                self.assertFalse((data/'applications'/shortcut.NAME).exists())
                path.unlink()
                path.symlink_to(home/'absent')
                with self.assertRaises(ValueError):
                    shortcut.install_shortcut('ru', 'en')

    def test_xdg_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            with patch.object(shortcut.shutil, 'which', return_value='/bin/xdg-user-dir'), \
                 patch.object(shortcut.subprocess, 'run') as run:
                run.return_value.stdout = str(home/'Рабочий стол')+'\n'
                self.assertEqual(shortcut.desktop_directory(home), home/'Рабочий стол')
                self.assertEqual(run.call_args.args[0], ['/bin/xdg-user-dir', 'DESKTOP'])
                run.return_value.stdout = str(home)+'\n'
                with self.assertRaises(ValueError):
                    shortcut.desktop_directory(home)
            with patch.object(shortcut.shutil, 'which', return_value=None):
                with self.assertRaises(ValueError):
                    shortcut.desktop_directory(home)
                (home/'Desktop').mkdir()
                self.assertEqual(shortcut.desktop_directory(home), home/'Desktop')
