# SPDX-License-Identifier: GPL-3.0-only
"""Проверка независимых специализаций и соответствия реестру MCP."""
import json
import re
import unittest
from pathlib import Path

from archsonde.integrations.mcp_server import TOOLS

ROOT = Path(__file__).resolve().parents[2] / 'skills'


class SkillCatalogTests(unittest.TestCase):
    def test_catalog_covers_registry(self):
        catalog=json.loads((ROOT/'catalog.json').read_text(encoding='utf-8'))
        self.assertEqual(catalog['schema_version'],1)
        self.assertEqual(catalog['entry'],'architecture-analysis')
        names=[entry['name'] for entry in catalog['skills']]
        self.assertEqual(len(names),len(set(names)))
        self.assertIn(catalog['entry'],names)
        self.assertEqual(set(names),{p.parent.name for p in ROOT.glob('*/SKILL.md')})
        mapped={tool for entry in catalog['skills'] for tool in entry['tools']}
        self.assertEqual(mapped,{tool['name'] for tool in TOOLS})
        for entry in catalog['skills']:
            self.assertEqual(entry['path'],entry['name']+'/SKILL.md')
            self.assertEqual(len(entry['tools']),len(set(entry['tools'])))

    def test_independent_skill_metadata_and_references(self):
        for skill in ROOT.glob('*/SKILL.md'):
            with self.subTest(skill=skill.parent.name):
                text=skill.read_text(encoding='utf-8')
                self.assertTrue(text.startswith('---\n'))
                front=text.split('---\n',2)[1]
                self.assertIn('name: '+skill.parent.name+'\n',front)
                self.assertRegex(front,r'(?m)^description: .+$')
                self.assertIn('license: Apache-2.0\n',front)
                for link in re.findall(r'\]\((references/[^)]+)\)',text):
                    target=(skill.parent/link).resolve()
                    self.assertTrue(target.is_relative_to(skill.parent.resolve()))
                    self.assertTrue(target.is_file(),link)
