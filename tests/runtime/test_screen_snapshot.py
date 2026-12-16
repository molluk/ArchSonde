# SPDX-License-Identifier: GPL-3.0-only
import unittest

from archsonde.runtime.screen_snapshot import normalize_snapshot, query_snapshot, MAX_DEPTH, MAX_INSTANCES


def row(key, parent=None, cls='com.example.Screen'):
    return dict(id=key, parent_id=parent, class_name=cls,
                kind='activity' if parent is None else 'fragment')


def capture(*rows):
    return dict(schema_version=1, capture_id='capture-1', package='com.example',
                pid=42, captured_at_ms=100, instances=list(rows))


class ScreenSnapshotTests(unittest.TestCase):
    def test_deep_branch_and_repeated_classes(self):
        rows = [row('a'), row('other'), row('sibling', 'a')]
        parent = 'a'
        for i in range(25):
            key = 'f'+str(i)
            rows.append(row(key, parent))
            parent = key
        raw = capture(*reversed(rows))
        result = query_snapshot(raw, root='f0', limit=10)
        self.assertEqual(result['total'], 25)
        self.assertEqual(result['next_offset'], 10)
        tail = query_snapshot(raw, root='f0', offset=20)
        self.assertEqual(tail['items'][-1]['depth'], 25)
        self.assertEqual(tail['items'][-1]['id'], 'f24')
        self.assertIsNone(tail['next_offset'])
        self.assertNotIn('depth', raw['instances'][0])
        self.assertFalse(result['complete'])

    def test_order_and_empty(self):
        a, b, c = row('a'), row('b', 'a'), row('c', 'a')
        self.assertEqual(normalize_snapshot(capture(a,b,c)), normalize_snapshot(capture(c,b,a)))
        self.assertEqual(query_snapshot(capture())['total'], 0)

    def test_duplicate_or_missing_parent(self):
        for rows in [(row('a'), row('a')), (row('f', 'missing'),)]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                normalize_snapshot(capture(*rows))

    def test_cycles(self):
        for rows in [(row('f','f'),), (row('a'),row('f','g'),row('g','f'))]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                normalize_snapshot(capture(*rows))

    def test_limits(self):
        rows = [row('a')]
        for i in range(MAX_DEPTH+1):
            rows.append(row('f'+str(i), rows[-1]['id']))
        with self.assertRaises(ValueError):
            normalize_snapshot(capture(*rows))
        with self.assertRaises(ValueError):
            normalize_snapshot(capture(*([row('a')]*(MAX_INSTANCES+1))))

    def test_invalid_fields(self):
        for change in [{'pid': True}, {'schema_version': True}, {'capture_id': '../bad'},
                       {'package': 'bad/path'}, {'captured_at_ms': -1}, {'screenshot': '/tmp/x'}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                normalize_snapshot({**capture(row('a')), **change})
        for change in [{'kind': 'activity', 'parent_id': 'a'}, {'kind': 'fragment'},
                       {'class_name': '<script>'}, {'path': '/tmp/x'}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                normalize_snapshot(capture({**row('a'), **change}))

    def test_query_validation(self):
        for opts in [{'root': 'missing'}, {'limit': True}, {'offset': -1}, {'limit': 101}]:
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                query_snapshot(capture(row('a')), **opts)

    def test_canonical_hash_and_page_identity(self):
        a, b, c = row('a'), row('b','a'), row('c','a')
        whole = query_snapshot(capture(a,b,c))
        branch = query_snapshot(capture(c,a,b), root='b', limit=1)
        self.assertEqual(whole['observation_sha256'], branch['observation_sha256'])
        self.assertRegex(whole['observation_sha256'], r'^[0-9a-f]{64}$')
        changed = query_snapshot({**capture(a,b,c), 'captured_at_ms':101})
        self.assertNotEqual(whole['observation_sha256'], changed['observation_sha256'])
