# SPDX-License-Identifier: GPL-3.0-only
import base64
import unittest
from archsonde.jvm.kotlin_protocol import helper_records


def encode(*records):
    return ['\t'.join(base64.b64encode(v.encode()).decode() for v in row)+'\n' for row in records]


CLEAN = ('coverage', 'clean', '2.2.20')
PARTIAL = ('coverage', 'partial', '2.2.20')
ERROR = ('diagnostic', 'A.kt', '1', 'UNRESOLVED_REFERENCE')
METHOD = ('method', 'kt:A.kt:0', 'run', 'A.kt', '1', 'file:A.kt', '', '', '', '')
CALL = ('call', 'kt:A.kt:0', 'kt:A.kt:1', 'A.kt', '1', '2', 'resolved', '', '', '', '')


class KotlinProtocolTests(unittest.TestCase):
    def parse(self, *records, fir=True, version='2.2.20'):
        return list(helper_records(encode(*records), version, fir=fir))

    def test_valid_clean(self):
        self.assertEqual(self.parse(CLEAN, METHOD, CALL), [list(r) for r in (CLEAN, METHOD, CALL)])

    def test_valid_partial(self):
        call = (*CALL[:6], 'inferred', *CALL[7:])
        self.assertEqual(len(self.parse(ERROR, PARTIAL, METHOD, call)), 4)

    def test_missing_duplicate_late_coverage(self):
        for records in ((), (ERROR,), (METHOD, CLEAN), (CLEAN, CLEAN), (CLEAN, ERROR)):
            with self.subTest(records=records), self.assertRaises(ValueError):
                self.parse(*records)

    def test_invalid_coverage(self):
        for records in ((ERROR, CLEAN), (('coverage', 'unknown', '2.2.20'),),
                        (('coverage', 'clean', '1.9.0'),), (('coverage', 'clean'),)):
            with self.subTest(records=records), self.assertRaises(ValueError):
                self.parse(*records)

    def test_partial_cannot_assert_resolved(self):
        with self.assertRaises(ValueError):
            self.parse(PARTIAL, METHOD, CALL)

    def test_unknown_or_malformed_record(self):
        for record in (('other',), METHOD[:-1], (*CALL[:6], 'typo', *CALL[7:])):
            with self.subTest(record=record), self.assertRaises(ValueError):
                self.parse(CLEAN, record)

    def test_fir_cannot_emit_k1_identity(self):
        method = (*METHOD[:6], 'LA;', 'run', '()V', '')
        call = (*CALL[:8], 'LA;', 'run', '()V')
        for record in (method, call, (*CALL[:6], 'resolved_external', *CALL[7:])):
            with self.subTest(record=record), self.assertRaises(ValueError):
                self.parse(CLEAN, record)
        self.assertEqual(len(self.parse(('coverage', 'clean', '1.9.0'), method, call,
                                        fir=False, version='1.9.0')), 3)

    def test_invalid_base64(self):
        with self.assertRaises(ValueError):
            list(helper_records(['!\n'], '2.2.20'))

    def test_fir_qualified_names(self):
        klass = ('class', 'kt:A.kt:0', 'Nested', 'A.kt', '1', 'file:A.kt', '', 'demo.Outer.Nested')
        method = (*METHOD, 'demo.Outer.Nested.run')
        self.assertEqual(self.parse(CLEAN, klass, method)[-2:], [list(klass), list(method)])
        # Names are not overload identities: equal names are allowed for distinct declarations.
        overload = (method[0], 'kt:A.kt:20', *method[2:])
        self.assertEqual(len(self.parse(CLEAN, method, overload)), 3)

    def test_fir_qualified_name_validation(self):
        for name in ('', 'x'*4097, 'a\nb', 'a\x7f'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.parse(CLEAN, (*METHOD, name))
        with self.assertRaises(ValueError):
            self.parse(CLEAN, (*METHOD, 'demo.run'), fir=False)
        with self.assertRaises(ValueError):
            self.parse(CLEAN, (*METHOD[:6], 'LA;', 'run', '()V', '', 'demo.run'))

    def test_fir_typed_methods(self):
        base = (*METHOD, 'demo.run')
        zero = (*base, 'kotlin/Unit')
        typed = (*base, 'kotlin/String?', 'kotlin/Int', 'value', 'kotlin/LongArray', 'vararg')
        self.assertEqual(self.parse(CLEAN, zero, typed)[-2:], [list(zero), list(typed)])

    def test_fir_type_validation(self):
        base = (*METHOD, 'demo.run')
        for extra in (('',), ('x'*4097,), ('a\nb',), ('Unit', 'Int'),
                      ('Unit', '', 'value'), ('Unit', 'Int', 'unknown'),
                      ('Unit', 'Int', 'value') + ('Int', 'value')*255):
            with self.subTest(length=len(extra)), self.assertRaises(ValueError):
                self.parse(CLEAN, (*base, *extra))
        with self.assertRaises(ValueError):
            self.parse(PARTIAL, (*base, 'Unit'))
        with self.assertRaises(ValueError):
            self.parse(CLEAN, (*base, 'Unit'), fir=False)
        with self.assertRaises(ValueError):
            self.parse(CLEAN, (*METHOD[:6], 'LA;', 'run', '()V', '', 'demo.run', 'Unit'))
