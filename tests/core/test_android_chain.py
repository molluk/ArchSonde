# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch
from archsonde.core.android_chain import attach_android_chain
from archsonde.core.callgraph import audit_chain
from collections import defaultdict


def fixture():
    sender = 'app/src/main/java/demo/Launcher.java'
    receiver = 'app/src/main/kotlin/demo/Main.kt'
    manifest = 'app/src/main/AndroidManifest.xml'
    nodes = [
        dict(id='sender',kind='method',project_id='launcher',path=sender),
        dict(id='api',kind='method_reference',project_id='launcher',jvm_descriptor='Landroid/content/pm/PackageManager;',jvm_name='getLeanbackLaunchIntentForPackage'),
        dict(id='request',kind='android_package_request',project_id='launcher',path=sender,line=20,android_api='getLeanbackLaunchIntentForPackage'),
        dict(id='manifest',kind='android_manifest',project_id='tv',path=manifest,source_set='main',module_id='module:app'),
        dict(id='component',kind='android_component',project_id='tv',android_component_type='activity',android_component_class='demo.Main'),
        dict(id='class',kind='class',project_id='tv',path=receiver,kotlin_class_shape='reference',kotlin_class_id='demo/Main'),
        dict(id='create',kind='method',project_id='tv',path=receiver,name='onCreate',jvm_signature_candidate='(Landroid/os/Bundle;)V'),
        dict(id='intent',kind='method',project_id='tv',path=receiver,name='onNewIntent',jvm_signature='(Landroid/content/Intent;)V'),
        dict(id='wrong',kind='method',project_id='tv',path=receiver,name='onCreate',jvm_signature='()V'),
        dict(id='play',kind='method',project_id='tv',path=receiver),
    ]
    edges = [dict(source='sender',target='api',kind='calls',path=sender,line=20,offset=90),
             dict(source='request',target='component',kind='interaction_android_package',evidence='inferred'),
             dict(source='manifest',target='component',kind='contains'),
             *[dict(source='class',target=n,kind='contains') for n in ('create','intent','wrong')],
             dict(source='create',target='play',kind='calls')]
    return dict(nodes=nodes,edges=edges)


class AndroidChainTests(unittest.TestCase):
    def test_chain_and_immutability(self):
        g=fixture();r=attach_android_chain(g)
        links={(e['source'],e['target']) for e in r['edges'] if e.get('analyzer')=='workspace_android_chain'}
        self.assertEqual(links,{('sender','request'),('component','class'),('class','create'),('class','intent')})
        self.assertNotIn('android_sender_status',g['nodes'][2])
        self.assertTrue(all(e['evidence']=='inferred' for e in r['edges'] if e.get('analyzer')=='workspace_android_chain'))
        self.assertEqual(r['nodes'][4]['android_lifecycle_count'],2)

    def test_fir_qualified_api(self):
        g=fixture();g['nodes'][1].pop('jvm_descriptor');g['nodes'][1]['name']='android.content.pm.PackageManager.getLeanbackLaunchIntentForPackage'
        self.assertEqual(attach_android_chain(g)['nodes'][2]['android_sender_status'],'sender_candidate')
        g['nodes'][1]['name']='demo.PackageManager.getLeanbackLaunchIntentForPackage'
        self.assertEqual(attach_android_chain(g)['nodes'][2]['android_sender_status'],'unmatched_sender')

    def test_ambiguous_same_line(self):
        g=fixture();g['edges'].append(dict(g['edges'][0],offset=100))
        self.assertEqual(attach_android_chain(g)['nodes'][2]['android_sender_status'],'ambiguous_sender')
        g=fixture();g['nodes'].append(dict(g['nodes'][2],id='second'))
        self.assertEqual(attach_android_chain(g)['nodes'][2]['android_sender_status'],'ambiguous_sender')

    def test_no_nearest_line(self):
        g=fixture();g['edges'][0]['line']=21
        self.assertEqual(attach_android_chain(g)['nodes'][2]['android_sender_status'],'unmatched_sender')

    def test_alias_and_unique_lifecycle_edges(self):
        g=fixture();g['nodes'].append(dict(id='alias',kind='android_component',project_id='tv',android_component_type='activity-alias',android_alias_target='.Main',android_namespace='demo'))
        g['edges'].append(dict(source='manifest',target='alias',kind='contains'))
        r=attach_android_chain(g)
        self.assertEqual(r['nodes'][-1]['android_lifecycle_count'],2)
        self.assertEqual(sum(e['kind']=='interaction_android_lifecycle' for e in r['edges']),2)
        g['nodes'][-1]['android_alias_target']='.Missing'
        self.assertEqual(attach_android_chain(g)['nodes'][-1]['android_class_status'],'unmatched_class')

    def test_wrong_project_and_source_set(self):
        g=fixture();g['nodes'][5]['path']='app/src/debug/kotlin/demo/Main.kt'
        self.assertEqual(attach_android_chain(g)['nodes'][4]['android_class_status'],'unmatched_class')
        g=fixture();g['nodes'][5]['project_id']='another'
        self.assertEqual(attach_android_chain(g)['nodes'][4]['android_class_status'],'unmatched_class')

    def test_duplicate_class_and_handler(self):
        g=fixture();g['nodes'].append(dict(g['nodes'][5],id='class2'))
        self.assertEqual(attach_android_chain(g)['nodes'][4]['android_class_status'],'ambiguous_class')
        g=fixture();g['nodes'].append(dict(g['nodes'][6],id='create2'))
        g['edges'].append(dict(source='class',target='create2',kind='contains'))
        self.assertEqual(attach_android_chain(g)['nodes'][4]['android_lifecycle_status'],'partial_ambiguity')

    def test_renamed_suspend_and_extension(self):
        for extra in (dict(kotlin_jvm_name_annotation='different'),dict(kotlin_is_suspend=True),dict(kotlin_extension_receiver='demo.Other')):
            g=fixture();g['nodes'][6].update(extra)
            self.assertEqual(attach_android_chain(g)['nodes'][4]['android_lifecycle_count'],1)

    def test_budget_reports_skipped_handlers(self):
        g=fixture()
        with patch('archsonde.core.android_chain.MAX_EDGES',len(g['edges'])+2):
            r=attach_android_chain(g)
        self.assertEqual(r['nodes'][4]['android_lifecycle_status'],'budget_exceeded')
        self.assertEqual(r['nodes'][4]['android_lifecycle_count'],0)

    def test_audit_crosses_chain_in_both_directions(self):
        g=attach_android_chain(fixture())
        nodes={n['id']:n for n in g['nodes']}
        incoming,outgoing=defaultdict(list),defaultdict(list)
        for e in g['edges']:
            incoming[e['target']].append(e)
            outgoing[e['source']].append(e)
        reachable,_=audit_chain(nodes,outgoing,'sender')
        self.assertEqual(reachable['play'],5)
        self.assertIn('intent',reachable)
        reachable,_=audit_chain(nodes,incoming,'play','incoming')
        self.assertEqual(reachable['sender'],5)
        reachable,_=audit_chain(nodes,outgoing,'sender',scope='calls')
        self.assertNotIn('request',reachable)
        self.assertNotIn('play',reachable)
