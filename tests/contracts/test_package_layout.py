# SPDX-License-Identifier: GPL-3.0-only
"""Регрессии структуры ядра и размещения ресурсов."""
import ast
import importlib
import unittest
from importlib.resources import files
from pathlib import Path

import archsonde


class PackageLayoutTests(unittest.TestCase):
    def test_all_subsystem_modules_import(self):
        root = Path(archsonde.__file__).parent
        packages = ('core', 'gradle', 'jvm', 'bytecode', 'runtime', 'integrations', 'ui', 'cli')
        self.assertEqual({p.name for p in root.glob('*.py')}, {'__init__.py', '__main__.py'})
        for name in packages:
            with self.subTest(package=name):
                package = importlib.import_module('archsonde.' + name)
                for path in (root / name).glob('*.py'):
                    if path.stem != '__init__':
                        importlib.import_module(package.__name__ + '.' + path.stem)

    def test_public_entrypoints_and_assets(self):
        from archsonde.cli import main
        from archsonde.gradle import gradle_graph
        from archsonde.ui.studio import WEB
        self.assertTrue(callable(main))
        self.assertTrue(callable(gradle_graph))
        root = files('archsonde')
        for path in ('locales/en.json', 'locales/ru.json', 'jvm/JavaGraph.java',
                     'jvm/KotlinGraph.java', 'ui/web/studio.js', 'ui/web/studio.css'):
            self.assertTrue(root.joinpath(*path.split('/')).is_file(), path)
        self.assertTrue((WEB / 'studio.js').is_file())

    def test_core_does_not_import_ui(self):
        root = Path(archsonde.__file__).parent / 'core'
        for path in root.glob('*.py'):
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(node, ast.ImportFrom):
                    self.assertFalse((node.module or '').startswith('archsonde.ui'), str(path))
                if isinstance(node, ast.Import):
                    self.assertFalse(any(n.name.startswith('archsonde.ui') for n in node.names), str(path))
