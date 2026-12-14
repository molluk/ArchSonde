# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.gradle.analyzer import tokens
from archsonde.core.android_providers import provider_requests, attach_provider_links

def scan(s,resolver=None):
    return list(provider_requests(tokens(s,source=True),resolver))

def fixture():
    nodes=[
        dict(id='m',kind='method',project_id='launcher',path='Main.java'),
        dict(id='api',kind='method_reference',project_id='launcher',jvm_descriptor='Landroid/content/ContentResolver;',jvm_name='query',jvm_signature='(Landroid/net/Uri;[Ljava/lang/String;)Landroid/database/Cursor;'),
        dict(id='parse',kind='method_reference',project_id='launcher',jvm_descriptor='Landroid/net/Uri;',jvm_name='parse',jvm_signature='(Ljava/lang/String;)Landroid/net/Uri;'),
        dict(id='r',kind='android_provider_request',project_id='launcher',path='Main.java',line=10,android_api='query',android_provider_parse_line=11,android_provider_authority='demo.catalog'),
        dict(id='p',kind='android_component',project_id='peers',source_set='main',android_component_type='provider',android_authorities='demo.other;demo.catalog',android_exported='false')]
    edges=[dict(source='m',target='api',kind='candidate_call',path='Main.java',line=10),dict(source='m',target='parse',kind='candidate_call',path='Main.java',line=11)]
    return dict(schema_version=1,analysis='workspace',complete=False,nodes=nodes,edges=edges)

class ProviderTests(unittest.TestCase):
    def test_authority_only(self):
        [r]=scan('resolver.query(Uri.parse("content://demo.catalog/private?token=SECRET#hidden"), null);')
        self.assertEqual(r['android_provider_authority'],'demo.catalog')
        for s in ('private','SECRET','hidden'):
            self.assertNotIn(s,str(r))
    def test_dynamic_and_invalid(self):
        for x in ['uri','Uri.parse(variable)','Uri.parse("https://demo.catalog/path")','Uri.parse("content://user@demo.catalog/path")','Uri.parse("content://demo.catalog:123/path")','Uri.parse("content://demo.catalog/path" + x)']:
            self.assertEqual(scan('r.query('+x+',null)'),[])
    def test_constant_and_multiline(self):
        [r]=scan('r.query(\nUri.parse(C.URI), null)',lambda names:('content://demo.catalog/path?secret=X',{'android_constant_reference':'C.URI'}) if names==('C','URI') else None)
        self.assertEqual(r['android_provider_parse_line'],2)
        self.assertEqual(r['android_constant_reference'],'C.URI')
        self.assertNotIn('secret',str(r))
    def test_unique_link(self):
        g=fixture();r=attach_provider_links(g)
        self.assertEqual(r['nodes'][3]['android_provider_link_status'],'provider_candidate')
        self.assertEqual(r['edges'][-1]['target'],'p')
        self.assertNotIn('android_provider_link_status',g['nodes'][3])
    def test_duplicate_authority(self):
        g=fixture();g['nodes'].append(dict(g['nodes'][-1],id='p2',project_id='third'))
        r=attach_provider_links(g);self.assertEqual(r['nodes'][3]['android_provider_link_status'],'ambiguous_authority');self.assertEqual(r['nodes'][3]['android_provider_match_count'],2)
    def test_unverified_api(self):
        for key,value in [('jvm_descriptor','Ldemo/Resolver;'),('jvm_signature','(Ljava/lang/String;)V')]:
            g=fixture();g['nodes'][1][key]=value
            self.assertEqual(attach_provider_links(g)['nodes'][3]['android_provider_link_status'],'unverified_api')
        g=fixture();g['edges'].pop()
        self.assertEqual(attach_provider_links(g)['nodes'][3]['android_provider_api_status'],'unmatched_api')
    def test_fir(self):
        g=fixture()
        for i,name in [(1,'android.content.ContentResolver.query'),(2,'android.net.Uri.parse')]:
            g['nodes'][i].pop('jvm_descriptor');g['nodes'][i]['name']=name;g['edges'][i-1]['resolution']='unindexed_target'
        self.assertEqual(attach_provider_links(g)['nodes'][3]['android_provider_link_status'],'provider_candidate')
    def test_same_project_variant_budget(self):
        g=fixture();g['nodes'][4]['project_id']='launcher'
        self.assertEqual(attach_provider_links(g)['nodes'][3]['android_provider_link_status'],'same_project')
        g=fixture();g['nodes'][4]['source_set']='debug'
        self.assertEqual(attach_provider_links(g)['nodes'][3]['android_provider_link_status'],'unmatched_authority')
        g=fixture();self.assertEqual(attach_provider_links(g,max_edges=3)['nodes'][3]['android_provider_link_status'],'budget_exceeded')
