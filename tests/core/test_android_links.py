# SPDX-License-Identifier: GPL-3.0-only
"""Синтетические межпроектные Android-контракты."""
import unittest
from archsonde.core.android_links import link_android_requests
from archsonde.core.workspace import workspace_graph


def fixture():
    nodes, edges = [], []
    def add(key, kind, parent=None, project_id='tv', **meta):
        nodes.append(dict(id=key, kind=kind, project_id=project_id, **meta))
        if parent:
            edges.append(dict(source=parent,target=key,kind='contains'))
    add('m','android_manifest',source_set='main',module_id='app',android_application_id='demo.tv',
        android_namespace='demo.ns',android_manifest_package='demo.legacy')
    for key, category in [('tv','LEANBACK_LAUNCHER'),('phone','LAUNCHER'),('info','INFO')]:
        add(key,'android_component','m',android_component_type='activity',
            android_component_class='demo.ns.'+key,android_exported='true')
        add(key+'f','android_intent_filter',key)
        add(key+'a','android_filter_actions',key+'f',android_name='android.intent.action.MAIN')
        add(key+'c','android_filter_categories',key+'f',android_name='android.intent.category.'+category)
    for key,api,pkg,cls in [
        ('r1','getLeanbackLaunchIntentForPackage','demo.tv',''),
        ('r2','getLaunchIntentForPackage','demo.tv',''),
        ('r3','setClassName','demo.tv','demo.ns.phone'),
        ('r4','setPackage','demo.tv',''),
        ('r5','setPackage','demo.ns',''),
        ('r6','ComponentName','demo.tv','.phone')]:
        add(key,'android_package_request',project_id='launcher',android_api=api,
            android_target_package=pkg,android_target_component=cls)
    return dict(nodes=nodes,edges=edges,limitations=[])


class AndroidLinkTests(unittest.TestCase):
    def test_matches_and_no_namespace_guess(self):
        graph=fixture()
        result=link_android_requests(graph)
        links={e['source']:e['target'] for e in result['edges'] if e['kind']=='interaction_android_package'}
        self.assertEqual(links,{'r1':'tv','r2':'info','r3':'phone','r4':'m'})
        self.assertEqual(result['android_package_links']['unmatched_package'],1)
        self.assertEqual(result['android_package_links']['unmatched_component'],1)
        self.assertNotIn('android_link_status',graph['nodes'][-1])

    def test_access_and_missing_export(self):
        graph=fixture()
        next(n for n in graph['nodes'] if n['id']=='tv')['android_exported']='false'
        next(n for n in graph['nodes'] if n['id']=='info').pop('android_exported')
        result=link_android_requests(graph)
        statuses={n['id']:n.get('android_link_status') for n in result['nodes']}
        self.assertEqual(statuses['r1'],'blocked_declaration')
        self.assertEqual(statuses['r2'],'access_unverified')

    def test_filter_boundaries_and_non_main(self):
        graph=fixture()
        graph['edges'].remove(dict(source='tvf',target='tvc',kind='contains'))
        graph['edges'].append(dict(source='phonef',target='tvc',kind='contains'))
        graph['nodes'].append(dict(id='other',kind='android_manifest',project_id='other',
                                   source_set='debug',module_id='app',android_application_id='demo.tv'))
        result=link_android_requests(graph)
        self.assertEqual(next(e['target'] for e in result['edges'] if e['source']=='r1'),'phone')

    def test_ambiguous_package_even_when_hidden(self):
        graph=fixture()
        projects=[]
        for project in ('tv','launcher'):
            nodes=[n for n in graph['nodes'] if n['project_id']==project]
            ids={n['id'] for n in nodes}
            projects.append(dict(id=project,name=project,graph=dict(schema_version=1,nodes=nodes,
                edges=[e for e in graph['edges'] if e['source'] in ids and e['target'] in ids])))
        projects.append(dict(id='duplicate',name='duplicate',graph=dict(schema_version=1,
            nodes=[dict(id='m',kind='android_manifest',source_set='main',module_id='app',android_application_id='demo.tv')],edges=[])))
        session=dict(session_version=1,name='demo',projects=projects,links=[],view=dict(projects=['tv','launcher']))
        result=workspace_graph(session,link_android=True)
        self.assertEqual(next(n['android_link_status'] for n in result['nodes'] if n['id']=='launcher:r1'),'ambiguous_package')
        self.assertFalse(any(e['kind']=='interaction_android_package' for e in result['edges']))
        self.assertEqual(workspace_graph(session)['nodes'][-1].get('android_link_status'),None)

    def test_action_and_category_must_share_filter(self):
        graph=fixture()
        graph['nodes'].append(dict(id='second',kind='android_intent_filter'))
        graph['edges'].append(dict(source='tv',target='second',kind='contains'))
        next(e for e in graph['edges'] if e['target']=='tvc')['source']='second'
        r=link_android_requests(graph)
        self.assertEqual(next(n['android_link_status'] for n in r['nodes'] if n['id']=='r1'),'unmatched_component')

    def test_info_fallback_and_duplicate_component(self):
        graph=fixture()
        graph['nodes']=[n for n in graph['nodes'] if n['id']!='infoc']
        graph['edges']=[e for e in graph['edges'] if e['target']!='infoc']
        graph['nodes'].append(dict(id='duplicate',kind='android_component',android_component_class='demo.ns.phone',android_exported='true'))
        graph['edges'].append(dict(source='m',target='duplicate',kind='contains'))
        r=link_android_requests(graph)
        self.assertEqual(next(e['target'] for e in r['edges'] if e['source']=='r2'),'phone')
        self.assertEqual(next(n['android_link_status'] for n in r['nodes'] if n['id']=='r3'),'ambiguous_component')
