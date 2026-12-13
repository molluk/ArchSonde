# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.jvm.kotlin_owner import owner_index


def file(key):
    return dict(id=key,kind='file')


def klass(key, class_id):
    return dict(id=key,kind='class',kotlin_class_id=class_id)


def method(key, owner):
    return dict(id=key,kind='method',kotlin_jvm_owner_hint=owner)


def owners(nodes, pairs):
    return owner_index(nodes,[dict(source=p,target=c,kind='contains') for p,c in pairs])


class OwnerTests(unittest.TestCase):
    def test_distinct_owners_and_multiple_methods(self):
        nodes=[file('a'),klass('c','demo/Outer.Nested'),method('one','Ldemo/AKt;'),
               method('two','Ldemo/AKt;'),method('three','Ldemo/Outer$Nested;')]
        self.assertEqual(owners(nodes,[('a','one'),('a','two'),('c','three')]),
                         {'one':'Ldemo/AKt;','two':'Ldemo/AKt;','three':'Ldemo/Outer$Nested;'})

    def test_file_collisions(self):
        nodes=[file('a'),file('b'),method('one','Ldemo/Api;'),method('two','Ldemo/Api;')]
        self.assertEqual(owners(nodes,[('a','one'),('b','two')]),{})

    def test_class_file_collision(self):
        nodes=[file('a'),klass('c','demo/Api'),method('one','Ldemo/Api;'),method('two','Ldemo/Api;')]
        self.assertEqual(owners(nodes,[('a','one'),('c','two')]),{})

    def test_mismatched_or_missing_parent(self):
        nodes=[klass('c','demo/Api'),method('one','Ldemo/Other;'),method('two','Ldemo/Api;')]
        self.assertEqual(owners(nodes,[('c','one')]),{})
