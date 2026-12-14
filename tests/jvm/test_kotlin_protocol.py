# SPDX-License-Identifier: GPL-3.0-only
import base64
import unittest
from archsonde.jvm.kotlin_protocol import helper_records, fir_type_metadata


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

    def test_function_shape_and_legacy(self):
        base = (*METHOD, 'demo.run', 'kotlin/Unit')
        shape = (*base, 'suspend', 'function_kind', 'kotlin/String?', 'extension_receiver',
                 'demo/Logger', 'context_parameter', 'kotlin/Int', 'value')
        values = self.parse(CLEAN, shape)[-1]
        meta = fir_type_metadata(values, '2.2.20')
        self.assertTrue(meta['kotlin_is_suspend'])
        self.assertEqual(meta['kotlin_extension_receiver'], 'kotlin/String?')
        self.assertEqual(meta['kotlin_context_types'], ['demo/Logger'])
        self.assertEqual(meta['kotlin_context_kind'], 'parameter')
        self.assertEqual(meta['kotlin_value_parameters'], [{'type':'kotlin/Int','vararg':False}])
        self.assertNotIn('kotlin_is_suspend', fir_type_metadata(list(base), '2.2.20'))
        regular = (*base, 'regular', 'function_kind')
        meta = fir_type_metadata(self.parse(CLEAN, regular)[-1], '2.2.20')
        self.assertFalse(meta['kotlin_is_suspend'])
        self.assertIsNone(meta['kotlin_extension_receiver'])
        self.assertEqual(meta['kotlin_context_types'], [])

    def test_version_specific_context(self):
        base = (*METHOD, 'demo.run', 'Unit', 'regular', 'function_kind')
        receiver = (*base, 'Logger', 'context_receiver', 'Logger', 'context_receiver')
        values = self.parse(('coverage','clean','1.9.0'), receiver, version='1.9.0')[-1]
        self.assertEqual(fir_type_metadata(values, '1.9.0')['kotlin_context_types'], ['Logger','Logger'])
        with self.assertRaises(ValueError): self.parse(CLEAN, receiver)
        with self.assertRaises(ValueError):
            self.parse(('coverage','clean','1.9.0'), (*base,'Logger','context_parameter'), version='1.9.0')

    def test_shape_validation(self):
        base = (*METHOD, 'demo.run', 'Unit')
        for extra in (('invalid','function_kind'), ('String','extension_receiver'),
                      ('regular','function_kind','String','extension_receiver','Int','extension_receiver'),
                      ('regular','function_kind','Int','value','Logger','context_parameter'),
                      ('regular','function_kind','suspend','function_kind'),
                      ('regular','function_kind','Logger','context_parameter','String','extension_receiver'),
                      ('regular','function_kind')+('Int','value')*256):
            with self.subTest(extra=extra[:8]), self.assertRaises(ValueError):
                self.parse(CLEAN, (*base,*extra))
        with self.assertRaises(ValueError):
            self.parse(PARTIAL, (*base,'suspend','function_kind'))

    def test_fir_class_shape(self):
        base = ('class','kt:A.kt:0','Nested','A.kt','1','file:A.kt','','demo.Outer.Nested')
        for shape in ('reference','unsupported'):
            record = (*base,'demo/Outer.Nested',shape)
            self.assertEqual(self.parse(CLEAN, record)[-1], list(record))
        for extra in (('', 'reference'), ('demo/Outer.Nested','unknown'), ('demo\nBroken','reference')):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.parse(CLEAN, (*base,*extra))
        with self.assertRaises(ValueError): self.parse(PARTIAL, (*base,'demo/Outer.Nested','reference'))
        with self.assertRaises(ValueError): self.parse(CLEAN, (*base,'demo/Outer.Nested','reference'), fir=False)

    def test_value_class_shape(self):
        base = ('class','kt:A.kt:0','Id','A.kt','1','file:A.kt','','demo.Id','demo/Id','value_class')
        valid = (*base,'0','kotlin/Int','value_underlying')
        self.assertEqual(self.parse(CLEAN,valid)[-1], list(valid))
        for tail in (('0',), ('1','kotlin/Int','value_underlying'),
                     ('0','','value_underlying'), ('0','bad\n','value_underlying'),
                     ('0','kotlin/Int','type_parameter:T')):
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                self.parse(CLEAN,(*base,*tail))
        with self.assertRaises(ValueError): self.parse(PARTIAL,valid)
        with self.assertRaises(ValueError): self.parse(CLEAN,valid,fir=False)

    def test_mangling_scope(self):
        base = (*METHOD, 'demo.run', 'kotlin/Unit', 'regular', 'function_kind')
        marker = ('public_top_level_unannotated', 'mangling_scope')
        meta = fir_type_metadata(self.parse(CLEAN, (*base,*marker))[-1], '2.2.20')
        self.assertEqual(meta['kotlin_mangling_scope'], marker[0])
        for tail in (('unknown','mangling_scope'), (*marker,*marker),
                     (*marker,'kotlin/Any?','type_parameter:T'),
                     (*marker,'demo/Logger','context_parameter'),
                     ('kotlin/Int','value',*marker)):
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                self.parse(CLEAN, (*base,*tail))
        with self.assertRaises(ValueError): self.parse(PARTIAL, (*base,*marker))

    def test_owner_and_explicit_name(self):
        base = (*METHOD, 'demo.run', 'kotlin/Unit', 'regular', 'function_kind')
        row = (*base,'Ldemo/MediaApi;','owner_hint','playNative','explicit_jvm_name')
        meta = fir_type_metadata(self.parse(CLEAN,row)[-1],'2.2.20')
        self.assertEqual(meta['kotlin_jvm_owner_hint'],'Ldemo/MediaApi;')
        self.assertEqual(meta['kotlin_jvm_name_annotation'],'playNative')
        for extra in (('demo/Api','owner_hint'),('Ldemo/Api;','owner_hint','bad/name','explicit_jvm_name'),
                      ('Ldemo/Api;','owner_hint','Ldemo/Other;','owner_hint'),
                      ('public_top_level_unannotated','mangling_scope','nativeName','explicit_jvm_name'),
                      ('nativeName','explicit_jvm_name','Ldemo/Api;','owner_hint')):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.parse(CLEAN,(*base,*extra))
        with self.assertRaises(ValueError): self.parse(PARTIAL,row)

    def test_extended_mangling_scopes(self):
        base = (*METHOD, 'demo.run', 'kotlin/Unit', 'regular', 'function_kind')
        for scope in ('public_member_unannotated','internal_top_level_unannotated','internal_member_unannotated',
                      'published_internal_member','published_internal_top_level'):
            row = (*base,scope,'mangling_scope')
            self.assertEqual(fir_type_metadata(self.parse(CLEAN,row)[-1],'2.2.20')['kotlin_mangling_scope'],scope)
            with self.assertRaises(ValueError):
                self.parse(CLEAN,(*row,'other','explicit_jvm_name'))
            with self.assertRaises(ValueError):
                self.parse(PARTIAL,row)

    def test_fir_connection_protocol(self):
        record=('connection','kt:A.kt:0','kt:A.kt:20','A.kt','1','2','bindService','kt:A.kt:50','onServiceConnected')
        self.assertEqual(self.parse(CLEAN,record)[-1],list(record))
        for bad in (record[:-1], (*record[:-1],'invalid'), (*record,'kt:A.kt:50','onServiceDisconnected'),
                    (*record,'kt:A.kt:60','onServiceConnected'), (*record[:6],'unbindService',*record[7:]),
                    (*record[:4],'0',*record[5:])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.parse(CLEAN,bad)
        with self.assertRaises(ValueError):
            self.parse(PARTIAL,record)
        with self.assertRaises(ValueError):
            self.parse(('coverage','clean','1.9.0'),record,fir=False,version='1.9.0')

    def test_anonymous_connection_class_protocol(self):
        record=('connection_class','kt-anonymous:A.kt:10','ServiceConnection (anonymous)','A.kt','1','file:A.kt','')
        self.assertEqual(self.parse(CLEAN,record)[-1],list(record))
        for bad in ((*record[:-1],'Ldemo/Fake;'),(*record[:2],'Fake',*record[3:]),
                    (*record[:1],'kt:A.kt:10',*record[2:]),(*record[:4],'0',*record[5:])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.parse(CLEAN,bad)
        with self.assertRaises(ValueError):
            self.parse(PARTIAL,record)
        with self.assertRaises(ValueError):
            self.parse(('coverage','clean','1.9.0'),record,fir=False,version='1.9.0')

    def test_connection_scope_protocol(self):
        record=('connection_scope','kt:A.kt:1','kt:A.kt:0','A.kt','2','30','bindService','10')
        self.assertEqual(self.parse(CLEAN,record)[-1],list(record))
        for bad in (record[:-1],(*record[:-1],'-1'),(*record[:-1],'010'),
                    (*record[:6],'invalid',record[7]),(*record[:4],'0',*record[5:])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.parse(CLEAN,bad)
        with self.assertRaises(ValueError):
            self.parse(PARTIAL,record)
        with self.assertRaises(ValueError):
            self.parse(('coverage','clean','1.9.0'),record,fir=False,version='1.9.0')

    def test_binder_protocol(self):
        handler=('binder_handler','kt:A.kt:1','A.kt','2')
        value=('binder_return','kt:A.kt:1','kt:A.kt:20','A.kt','3','50','direct_new')
        null=(*value[:2],'',*value[3:6],'null_literal')
        self.assertEqual(self.parse(CLEAN,handler,value)[-2:],[list(handler),list(value)])
        self.assertEqual(self.parse(CLEAN,handler,null)[-1],list(null))
        for bad in (handler[:-1],(*handler[:-1],'0'),(*value[:-1],'unknown'),(*value[:2],'',*value[3:]),(*value[:-1],'null_literal'),(*value[:5],'-1',value[6])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.parse(CLEAN,bad)
        for row in (handler,value):
            with self.assertRaises(ValueError):self.parse(PARTIAL,row)
            with self.assertRaises(ValueError):self.parse(('coverage','clean','1.9.0'),row,fir=False,version='1.9.0')

    def test_binder_client_protocol(self):
        api=('binder_client','kt:A.kt:0','','A.kt','3','50','parameter_api','')
        cast=('binder_client','kt:A.kt:0','kt:A.kt:20','A.kt','3','51','direct_cast','demo/Outer.Inner')
        self.assertEqual(self.parse(CLEAN,api,cast)[-2:],[list(api),list(cast)])
        for bad in (api[:-1],(*api[:2],'kt:A.kt:20',*api[3:]),(*api[:-1],'demo/B'),(*cast[:-1],'Ldemo/B;'),
                    (*cast[:-1],'demo/B?'),(*cast[:2],'',*cast[3:]),(*cast[:5],'-1',*cast[6:]),(*cast[:6],'safe_cast',cast[7])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.parse(CLEAN,bad)
        for row in (api,cast):
            with self.assertRaises(ValueError):self.parse(PARTIAL,row)
            with self.assertRaises(ValueError):self.parse(('coverage','clean','1.9.0'),row,fir=False,version='1.9.0')

    def test_binder_transaction_protocol(self):
        handler=('binder_transaction_handler','kt:A.kt:0','A.kt','2')
        case=('binder_case','kt:A.kt:0','A.kt','3','50','3')
        api=('binder_client','kt:A.kt:10','','A.kt','4','80','parameter_api','','3')
        self.assertEqual(self.parse(CLEAN,handler,case,api)[-3:],[list(handler),list(case),list(api)])
        for bad in (handler[:-1],(*handler[:-1],'0'),case[:-1],(*case[:-1],'0'),(*case[:-1],'16777216'),
                    (*case[:-1],'03'),(*case[:4],'-1',case[5]),(*api[:-1],'0'),(*api[:-1],'16777216'),
                    (*api[:2],'kt:A.kt:20',*api[3:6],'direct_cast','demo/B','3')):
            with self.subTest(bad=bad),self.assertRaises(ValueError):self.parse(CLEAN,bad)
        for row in (handler,case,api):
            with self.assertRaises(ValueError):self.parse(PARTIAL,row)
            with self.assertRaises(ValueError):self.parse(('coverage','clean','1.9.0'),row,fir=False,version='1.9.0')

    def test_binder_parcel_protocol(self):
        case=('binder_case','kt:A.kt:0','A.kt','3','50','3','token,int,string','demo.I')
        api=('binder_client','kt:A.kt:10','','A.kt','4','80','parameter_api','','3','token,int,string','demo.I')
        empty=(*case[:6],'-','')
        unknown=(*api[:9],'','')
        self.assertEqual(self.parse(CLEAN,case,api,empty,unknown)[-4:],[list(r) for r in (case,api,empty,unknown)])
        for bad in (case[:-1],api[:-1],(*case[:6],'token',''),(*case[:6],'int,token','demo.I'),
                    (*api[:9],'int','demo.I'),(*api[:8],'','-',''),(*api[:9],'parcelable',''),
                    (*case[:5],'0',*case[6:])):
            with self.subTest(bad=bad),self.assertRaises(ValueError):self.parse(CLEAN,bad)
        for row in (case,api):
            with self.assertRaises(ValueError):self.parse(PARTIAL,row)
            with self.assertRaises(ValueError):self.parse(('coverage','clean','1.9.0'),row,fir=False,version='1.9.0')

    def test_extended_binder_protocol(self):
        seq='long,float,double,boolean,int_array,long_array,float_array,double_array,boolean_array,byte_array,char_array,string_array,bundle'
        case=('binder_case','kt:A.kt:0','A.kt','3','50','3',seq,'','exception,'+seq)
        api=('binder_client','kt:A.kt:10','','A.kt','4','80','parameter_api','','3',seq,'','exception,'+seq)
        max_seq=','.join(['boolean_array']*32)
        rows=(case,api,(*case[:6],max_seq,'',max_seq))
        self.assertEqual(self.parse(CLEAN,*rows)[-len(rows):],[list(r) for r in rows])
        for bad in ((*case[:6],max_seq+',int','',seq),(*api[:-1],max_seq+',int'),(*api[:-1],'parcelable'),(*case[:6],'object_array','',seq)):
            with self.subTest(bad=bad),self.assertRaises(ValueError):self.parse(CLEAN,bad)

    def test_flat_bundle_protocol(self):
        case=('binder_case','kt:A.kt:0','A.kt','3','50','3','bundle[id:long]','','bundle[count:int;extra:string]')
        api=('binder_client','kt:A.kt:10','','A.kt','4','80','parameter_api','','3','bundle[id:long;name:string]','','bundle[count:int]')
        self.assertEqual(self.parse(CLEAN,case,api)[-2:],[list(case),list(api)])
        for bad in ((*case[:6],'bundle[id:int;id:long]','',case[-1]),
                    (*api[:-1],'bundle[z:int;a:string]'),(*api[:-1],'bundle[id:bundle]')):
            with self.subTest(bad=bad),self.assertRaises(ValueError):self.parse(CLEAN,bad)
        for row in (case,api):
            with self.assertRaises(ValueError):self.parse(PARTIAL,row)

    def test_binder_reply_protocol(self):
        case=('binder_case','kt:A.kt:0','A.kt','3','50','3','token,int','demo.I','exception,int,string')
        api=('binder_client','kt:A.kt:10','','A.kt','4','80','parameter_api','','3','token,int','demo.I','exception,int,string')
        rows=(case,api,(*case[:-1],'-'),(*api[:-1],'none'),(*api[:-1],''),case[:-1],api[:-1])
        self.assertEqual(self.parse(CLEAN,*rows)[-len(rows):],[list(r) for r in rows])
        for bad in ((*case[:-1],'none'),(*case[:-1],'int,exception'),(*api[:-1],'token'),(*api[:-1],'exception,exception'),
                    (*case[:6],'','','-'),(*api[:9],'','','none'),(*api[:8],'','-','','-'),(*api[:-1],'parcelable'),(*case,'extra')):
            with self.subTest(bad=bad),self.assertRaises(ValueError):self.parse(CLEAN,bad)
        for row in (case,api):
            with self.assertRaises(ValueError):self.parse(PARTIAL,row)
            with self.assertRaises(ValueError):self.parse(('coverage','clean','1.9.0'),row,fir=False,version='1.9.0')
