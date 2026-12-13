# SPDX-License-Identifier: GPL-3.0-only
import unittest
from collections import namedtuple
import re
from archsonde.jvm.kotlin_module_name import literal_module_name, module_name_candidate

Token = namedtuple('Token', 'kind value line')


def tokens(text):
    # Minimal fixture lexer for unit testing the token-level parser.
    result=[]
    for line, row in enumerate(text.splitlines(), 1):
        for v in re.findall(r'"[^"\n]*"|[A-Za-z_][A-Za-z0-9_]*|[^\s]', row):
            result.append(Token('string' if v.startswith('"') else 'identifier' if v[0].isalpha() or v[0]=='_' else 'symbol',v.strip('"'),line))
        result.append(Token('newline','\n',line))
    return result


class ModuleNameTests(unittest.TestCase):
    def test_literal_forms(self):
        for body in ('moduleName.set("player_debug")','moduleName = "player_debug"'):
            with self.subTest(body=body):
                hint=literal_module_name(tokens('kotlin {\n compilerOptions {\n'+body+'\n}\n}'))
                self.assertEqual(hint,dict(name='player_debug',line=3,evidence='gradle_literal_module_name'))
                self.assertEqual(module_name_candidate('internalId-ZtHG-uU',hint),'internalId-ZtHG-uU$player_debug')

    def test_refuse_ambiguous_and_dynamic(self):
        for body in ('moduleName.set(value)','moduleName.set("a-b")','moduleName = "a" + "b"',
                     'moduleName.set("a"); moduleName.set("b")','if (flag) { moduleName.set("a") }',
                     'other.moduleName.set("a")'):
            with self.subTest(body=body):
                self.assertIsNone(literal_module_name(tokens('kotlin { compilerOptions { '+body+' } }')))
        self.assertIsNone(literal_module_name(tokens('android { kotlinOptions { moduleName = "a" } }')))
        self.assertIsNone(module_name_candidate('internalPlain',dict(name='app',evidence='gradle_project_path')))
        self.assertIsNone(module_name_candidate('internalPlain',None))
