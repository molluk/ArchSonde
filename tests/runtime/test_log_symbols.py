# SPDX-License-Identifier: GPL-3.0-only
"""Синтетические JVM-имена Kotlin без запуска компилятора или приложения."""
import unittest
from archsonde.runtime.log_symbols import kotlin_stack_keys


class KotlinStackKeysTests(unittest.TestCase):
    def test_explicit_member_identity(self):
        node = dict(name='source', jvm_name='compiled', jvm_descriptor='Ldemo/Outer$Inner;',
                    jvm_signature='()V', jvm_identity_evidence='k1_conservative')
        self.assertEqual(kotlin_stack_keys(node, ['demo.Outer$Inner']),
                         ({('demo.Outer$Inner', 'compiled')}, set()))

    def test_missing_or_inconsistent_identity_is_candidate(self):
        for node in (dict(name='run'), dict(name='run', jvm_name='run', jvm_descriptor='Lother/Player;',
                     jvm_signature='()V', jvm_identity_evidence='k1_conservative')):
            with self.subTest(node=node):
                self.assertEqual(kotlin_stack_keys(node, ['demo.Player']),
                                 (set(), {('demo.Player', 'run')}))

    def test_top_level_owner_is_only_candidate(self):
        node = dict(name='run', log_owner_candidate='demo.PlayerKt')
        self.assertEqual(kotlin_stack_keys(node, []), (set(), {('demo.PlayerKt', 'run')}))
        self.assertEqual(kotlin_stack_keys(dict(name='run', path='Player.kt'), []), (set(), set()))
        self.assertEqual(kotlin_stack_keys(node, ['other.Player']),
                         (set(), {('other.Player', 'run')}))
