# SPDX-License-Identifier: GPL-3.0-only
import unittest
from collections import namedtuple
from archsonde.core.android_intent import intent_fields, intent_api, write_type, attach_android_fields
T=namedtuple('Token','kind value line')

def call(api,arg,ending=')',line=1,prefix=()):
    return [*(T('identifier' if v!='.' else 'symbol',v,line) for v in prefix),T('identifier',api,line),T('symbol','(',line),T('string',arg,line),T('symbol',ending,line)]

def fixture():
    return dict(nodes=[dict(id='m',kind='method',project_id='a',path='Main.kt'),dict(id='api',kind='method_reference',project_id='a',jvm_descriptor='Landroid/content/Intent;',jvm_name='putExtra',jvm_signature='(Ljava/lang/String;J)Landroid/content/Intent;'),dict(id='f',kind='android_intent_field',project_id='a',path='Main.kt',line=10,android_api='putExtra',android_intent_operation='write',android_intent_key='film_id',android_intent_type='unknown')],edges=[dict(source='m',target='api',kind='candidate_call',path='Main.kt',line=10)])

class IntentFieldTests(unittest.TestCase):
    def test_read_write_remove(self):
        r=list(intent_fields(call('putExtra','film_id',',')+call('getLongExtra','film_id',',')+call('removeExtra','film_id')))
        self.assertEqual([(x['android_intent_operation'],x['android_intent_type']) for x in r],[('write','unknown'),('read','long'),('remove','unknown')])
    def test_action_category(self):
        self.assertEqual([x['android_intent_operation'] for x in intent_fields(call('Intent','demo.OPEN',',')+call('addCategory','demo.CAT')+call('setAction','demo.OPEN'))],['action','category','action'])
    def test_uri_redaction(self):
        r=list(intent_fields(call('parse','demo://host/private?token=SECRET',prefix=('Uri','.'))))
        self.assertEqual(r[0]['android_intent_key'],'demo');self.assertNotIn('SECRET',str(r));self.assertNotIn('private',str(r))
        self.assertFalse(list(intent_fields(call('parse','demo://user:pass@host/',prefix=('Uri','.')))))
    def test_dynamic_and_invalid(self):
        self.assertFalse(list(intent_fields(call('putExtra','bad key',',')+call('putExtra','valid')+call('setAction','demo.ACTION',',')+call('parse','demo://host'))))
        t=call('getIntExtra','film_id');t[2]=T('identifier','KEY',1);self.assertFalse(list(intent_fields(t)))
    def test_owner_and_type(self):
        self.assertEqual(intent_api(dict(kind='method_reference',name='android.content.Intent.getIntExtra')),'getIntExtra')
        self.assertIsNone(intent_api(dict(kind='method_reference',name='demo.Intent.getIntExtra')))
        self.assertEqual(write_type('(Ljava/lang/String;J)Landroid/content/Intent;'),'long')
        self.assertEqual(write_type('(Ljava/lang/String;Ljava/lang/Object;)Landroid/content/Intent;'),'unknown')
    def test_bridge(self):
        g=fixture();r=attach_android_fields(g);self.assertEqual(r['nodes'][-1]['android_intent_type'],'long');self.assertEqual(r['nodes'][-1]['android_intent_status'],'api_candidate');self.assertEqual(r['edges'][-1]['target'],'f');self.assertEqual(g['nodes'][-1]['android_intent_type'],'unknown')
    def test_ambiguous_and_wrong_line(self):
        g=fixture();g['edges'].append(dict(g['edges'][0]));self.assertEqual(attach_android_fields(g)['nodes'][-1]['android_intent_status'],'ambiguous_api')
        g=fixture();g['edges'][0]['line']=11;self.assertEqual(attach_android_fields(g)['nodes'][-1]['android_intent_status'],'unmatched_api')
    def test_project_and_budget(self):
        g=fixture();g['nodes'][-1]['project_id']='b';self.assertEqual(attach_android_fields(g)['nodes'][-1]['android_intent_status'],'unmatched_api')
        g=fixture();self.assertEqual(attach_android_fields(g,max_edges=1)['nodes'][-1]['android_intent_status'],'budget_exceeded')
