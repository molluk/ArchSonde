# SPDX-License-Identifier: GPL-3.0-only
"""Контракт MCP, изоляция снимка и ограничение выдачи."""
import io
import json
import unittest
from archsonde.integrations.mcp_server import SnapshotTools, serve, PROTOCOL, MAX_MESSAGE


def fixture():
    g = dict(schema_version=1, analysis='java_source', complete=False, nodes=[dict(id='a', name='play', kind='method', secret='hidden'), dict(id='b', name='run', kind='method')], edges=[dict(source='a', target='b', kind='calls', evidence='resolved'), dict(source='b', target='a', kind='candidate_call', evidence='inferred')])
    report = dict(schema_version=1, analysis='log_inspection', graph_sha256=SnapshotTools(g).hash, errors=[dict(id='error:1', category='player', node_ids=['a'], candidate_ids=[], ancestor_ids=[], edge_indices=[0], excerpts=[dict(text='SECRET')])])
    return g, report


def req(id, method, params=None):
    return dict(jsonrpc='2.0', id=id, method=method, params=params or {})


def exchange(snapshot, requests):
    incoming = io.BytesIO(b'\n'.join(json.dumps(r).encode() for r in requests)+b'\n')
    outgoing = io.BytesIO()
    serve(snapshot, incoming, outgoing, 'test')
    return [json.loads(line) for line in outgoing.getvalue().splitlines()]


class McpTests(unittest.TestCase):
    def setUp(self):
        g,r = fixture()
        self.snapshot = SnapshotTools(g,r)

    def test_search_and_pagination(self):
        r = self.snapshot.invoke('find_nodes', {'query':'method','limit':1})
        self.assertEqual(r['next_offset'],1)
        self.assertNotIn('secret', str(r))
        self.assertEqual(self.snapshot.invoke('find_nodes', {'query':'method','offset':1})['items'][0]['id'],'b')


    def test_jvm_identity_and_cross_language_metadata(self):
        graph, _ = fixture()
        graph['nodes'][0].update(jvm_descriptor='Ldemo/Api;',jvm_name='play',jvm_signature='(I)V',
                                 jvm_identity_evidence='k1_conservative',external_identity='Ldemo/Api;->play(I)V',source_set='main',source_root_kind='kotlin',module_id='module:app')
        graph['edges'][0].update(analyzer='mixed_source_identity',external_reference='ref:1',
                                 original_resolution='resolved_external')
        graph['cross_language_links']=dict(matched=1,ambiguous=0,unmatched=0,dependency_blocked=0,budget_exceeded=0)
        snapshot=SnapshotTools(graph)
        summary=snapshot.invoke('graph_summary',{})
        self.assertEqual(summary['cross_language_links']['matched'],1)
        found=snapshot.invoke('find_nodes',{'query':'Ldemo/Api'})
        self.assertTrue(any(n.get('jvm_identity_evidence')=='k1_conservative' and n.get('source_set')=='main' for n in found['items']))
        neighbors=snapshot.invoke('get_neighbors',{'node':'a'})
        self.assertTrue(any(e.get('analyzer')=='mixed_source_identity' for e in neighbors['outgoing']['items']))

    def test_gradle_artifact_metadata(self):
        graph, _ = fixture()
        graph['nodes'].append(dict(id='artifact', kind='gradle_artifact', name='demo:core:1.0',
                                   artifact_group='demo', artifact_name='core', requested_version='1.0'))
        graph['edges'].append(dict(source='a', target='artifact', kind='declares_artifact',
                                   evidence='declared', configuration='implementation',
                                   path='build.gradle.kts', line=4, catalog_alias='libs.core',
                                   catalog_path='gradle/libs.versions.toml', catalog_key='core'))
        snapshot = SnapshotTools(graph)
        result = snapshot.invoke('find_nodes', {'query':'demo:core'})
        self.assertEqual(result['items'][0]['requested_version'], '1.0')
        self.assertEqual(result['items'][0]['artifact_group'], 'demo')
        edges = snapshot.invoke('get_neighbors', {'node':'artifact'})['incoming']['items']
        self.assertEqual(edges[0]['configuration'], 'implementation')
        self.assertEqual(edges[0]['line'], 4)
        self.assertEqual(edges[0]['catalog_alias'], 'libs.core')

    def test_version_groups_metadata(self):
        graph, _ = fixture()
        graph['nodes'][0].update(kind='gradle_artifact_family', requested_version_count=2)
        graph['edges'][0].update(kind='requested_artifact_version', request_count=3)
        graph['artifact_version_group_count'] = 1
        snapshot = SnapshotTools(graph)
        self.assertEqual(snapshot.invoke('graph_summary', {})['artifact_version_group_count'], 1)
        self.assertEqual(snapshot.invoke('find_nodes', {'query':'gradle_artifact_family'})['items'][0]['requested_version_count'], 2)
        self.assertEqual(snapshot.invoke('get_neighbors', {'node':'a'})['outgoing']['items'][0]['request_count'], 3)

    def test_calls_and_cycle(self):
        r = self.snapshot.invoke('call_hierarchy', {'node':'a','depth':10})
        self.assertEqual(len(r['nodes']),2)
        self.assertEqual(len(r['edges']),2)
        self.assertEqual(r['edges'][1]['evidence'],'inferred')
        self.assertTrue(self.snapshot.invoke('call_hierarchy', {'node':'a','limit':1})['truncated'])

    def test_report_and_no_raw_messages(self):
        r = self.snapshot.invoke('get_error', {'error':'error:1'})
        self.assertNotIn('SECRET',str(r))
        self.assertEqual(r['related_edges'][0]['source'],'a')
        self.assertEqual(self.snapshot.invoke('list_errors', {'category':'network'})['total'],0)

    def test_report_mismatch(self):
        g,r = fixture()
        g['edges'].reverse()
        with self.assertRaises(ValueError): SnapshotTools(g,r)

    def test_reject_arbitrary_paths_and_bool(self):
        for name,args in [('read_file',{'path':'/etc/passwd'}),('find_nodes',{'query':'a','path':'/etc/passwd'}),('find_nodes',{'query':'a','limit':True})]:
            with self.assertRaises(ValueError): self.snapshot.invoke(name,args)

    def test_handshake_and_calls(self):
        r = exchange(self.snapshot,[req(0,'tools/list'),req(1,'initialize',{'protocolVersion':PROTOCOL}),dict(jsonrpc='2.0',method='notifications/initialized'),req(2,'tools/list'),req(3,'tools/call',{'name':'graph_summary'}),req(4,'tools/call',{'name':'read_file'}),req(5,'ping')])
        self.assertEqual([x['id'] for x in r],list(range(6)))
        self.assertEqual(r[0]['error']['code'],-32002)
        self.assertEqual(r[1]['result']['protocolVersion'],PROTOCOL)
        self.assertEqual(len(r[2]['result']['tools']),22)
        self.assertIn('get_runtime_source_candidates', {t['name'] for t in r[2]['result']['tools']})
        self.assertIn('list_runtime_screens', {t['name'] for t in r[2]['result']['tools']})
        self.assertIn('get_source_location', {t['name'] for t in r[2]['result']['tools']})
        self.assertIn('list_screen_nodes', {t['name'] for t in r[2]['result']['tools']})
        self.assertEqual(json.loads(r[3]['result']['content'][0]['text'])['nodes'],2)
        self.assertTrue(r[4]['result']['isError'])

    def test_parse_and_message_limit(self):
        out = io.BytesIO()
        serve(self.snapshot,io.BytesIO(b'not-json\n'+b'x'*(MAX_MESSAGE+1)+b'\n'),out,'test')
        self.assertEqual([json.loads(l)['error']['code'] for l in out.getvalue().splitlines()],[-32700,-32600])


    def test_full_call_chain_across_projects_and_pagination(self):
        graph,_=fixture()
        graph['nodes']=[dict(id=str(i),kind='method',project_id='app' if i<20 else 'sdk') for i in range(45)]
        graph['edges']=[dict(source=str(i),target=str(i+1),kind='calls',evidence='resolved') for i in range(44)]
        graph['edges'][19].update(kind='interaction_android_intent',evidence='user_declared',contract='open_item')
        graph['edges'][30].update(kind='unresolved_call',evidence='unresolved')
        graph['edges'].append(dict(source='44',target='44',kind='calls',evidence='resolved'))
        snap=SnapshotTools(graph)
        r=snap.invoke('audit_call_chain',{'node':'0','limit':1})
        self.assertEqual((r['reachable_nodes'],r['reachable_edges'],r['max_distance']), (45,45,44))
        self.assertEqual(r['cross_project_edges'],1)
        self.assertEqual((r['cyclic_groups'],r['cyclic_nodes']), (1,1))
        self.assertEqual(r['issue_counts']['cyclic_dependency'],1)
        self.assertTrue(r['traversal_complete'])
        self.assertEqual(r['issue_counts']['unverified_interaction_contract'],1)
        self.assertEqual(r['items'][0]['edge']['contract'],'open_item')
        self.assertEqual(r['next_offset'],1)
        next_page=snap.invoke('audit_call_chain',{'node':'0','section':'edges','offset':44,'limit':1})
        self.assertEqual(next_page['items'][0]['target'],'44')
        self.assertIsNone(next_page['next_offset'])
        self.assertEqual(snap.invoke('audit_call_chain',{'node':'0','scope':'calls'})['reachable_nodes'],20)
        self.assertEqual(snap.invoke('audit_call_chain',{'node':'44','direction':'incoming'})['reachable_nodes'],45)
        with self.assertRaises(ValueError): snap.invoke('audit_call_chain',{'node':'missing'})

    def test_audit_only_selected_snapshot_fields(self):
        g,_=fixture()
        g['edges'][0]['secret']='PRIVATE'
        r=SnapshotTools(g).invoke('audit_call_chain',{'node':'a','section':'edges'})
        self.assertNotIn('PRIVATE',str(r))
        with self.assertRaises(ValueError):
            self.snapshot.invoke('audit_call_chain',{'node':'a','path':'/etc/passwd'})


    def test_android_requests_status_and_audit(self):
        graph,_=fixture()
        graph['nodes'] += [
            dict(id='request',kind='android_package_request',android_target_package='demo.target',android_link_status='component_candidate'),
            dict(id='unknown',kind='android_package_request',android_target_package='demo.other'),
            dict(id='target',kind='android_component')]
        graph['edges'].append(dict(source='request',target='target',kind='interaction_android_package',evidence='inferred'))
        snap=SnapshotTools(graph)
        r=snap.invoke('list_android_requests',{'package':'demo.target','status':'component_candidate'})
        self.assertEqual(r['total'],1)
        self.assertEqual(r['items'][0]['id'],'request')
        self.assertEqual(snap.invoke('list_android_requests',{'status':'not_linked'})['total'],1)
        self.assertEqual(snap.invoke('audit_call_chain',{'node':'request'})['reachable_nodes'],2)


    def test_android_sender_filter_and_bridge_audit(self):
        graph,_=fixture()
        graph['nodes'] += [
            dict(id='r',kind='android_package_request',android_sender_status='sender_candidate'),
            dict(id='u',kind='android_package_request',android_sender_status='unmatched_sender'),
            dict(id='component',kind='android_component',android_class_status='class_candidate'),
            dict(id='klass',kind='class'),dict(id='handler',kind='method')]
        graph['edges'] += [dict(source=a,target=b,kind=k,evidence='inferred') for a,b,k in [
            ('a','r','interaction_android_request'),('r','component','interaction_android_package'),
            ('component','klass','interaction_android_component'),('klass','handler','interaction_android_lifecycle')]]
        snap=SnapshotTools(graph)
        self.assertEqual(snap.invoke('list_android_requests',{'sender_status':'unmatched_sender'})['items'][0]['id'],'u')
        r=snap.invoke('audit_call_chain',{'node':'a','section':'nodes'})
        self.assertIn('handler',[n['id'] for n in r['items']])
        r=snap.invoke('audit_call_chain',{'node':'a','scope':'calls','section':'nodes'})
        self.assertNotIn('handler',[n['id'] for n in r['items']])

    def test_intent_fields_filter(self):
        graph,_=fixture()
        graph['nodes'] += [dict(id='f',kind='android_intent_field',project_id='launcher',android_intent_operation='write',android_intent_key='film_id',android_intent_type='long',android_intent_status='api_candidate'), dict(id='r',kind='android_intent_field',project_id='peers',android_intent_operation='read',android_intent_key='film_id',android_intent_type='int',payload='NOT_EXPORTED')]
        snap=SnapshotTools(graph)
        r=snap.invoke('list_android_intent_fields',{'key':'film_id','project':'peers','operation':'read','status':'not_linked'})
        self.assertEqual(r['total'],1)
        self.assertEqual(r['items'][0]['android_intent_type'],'int')
        self.assertNotIn('NOT_EXPORTED',str(r))


    def test_dispatch_query_ordered_neighbors(self):
        graph,_=fixture()
        graph['nodes'] += [
            dict(id='dispatch',kind='android_intent_dispatch',project_id='launcher',android_target_package='demo.peers',android_flow_status='dispatch_candidate',android_flow_step_count=2),
            dict(id='route',kind='android_package_request',project_id='launcher'),
            dict(id='field',kind='android_intent_field',project_id='launcher',android_intent_key='film_id')]
        graph['edges'] += [dict(source='dispatch',target=target,kind='interaction_android_flow_step',evidence='inferred',android_flow_order=i,android_flow_role=role) for i,(target,role) in enumerate([('route','route'),('field','write')],1)]
        snap=SnapshotTools(graph)
        r=snap.invoke('list_android_dispatches',{'project':'launcher','package':'demo.peers','status':'dispatch_candidate'})
        self.assertEqual(r['total'],1)
        self.assertEqual(r['items'][0]['id'],'dispatch')
        edges=snap.invoke('get_neighbors',{'node':'dispatch'})['outgoing']['items']
        self.assertEqual([e['android_flow_order'] for e in edges],[1,2])
        self.assertEqual(snap.invoke('audit_call_chain',{'node':'dispatch','scope':'calls_and_interactions'})['reachable_nodes'],3)
        self.assertEqual(snap.invoke('audit_call_chain',{'node':'dispatch','scope':'calls'})['reachable_nodes'],1)


    def test_review_android_dispatch_pagination(self):
        from tests.core.test_android_contract_review import fixture as contract_fixture
        nodes, outgoing, _ = contract_fixture()
        graph = dict(schema_version=1, analysis='workspace', complete=False,
                     nodes=list(nodes.values()), edges=[e for es in outgoing.values() for e in es])
        snap = SnapshotTools(graph)
        r = snap.invoke('review_android_dispatch', {'dispatch':'d','limit':1})
        self.assertEqual(r['status'],'review_candidates')
        self.assertEqual(r['counts']['type_candidate_mismatch'],1)
        self.assertEqual(r['total'],4)
        self.assertEqual(r['next_offset'],1)
        r2 = snap.invoke('review_android_dispatch', {'dispatch':'d','limit':3,'offset':1})
        self.assertEqual(r2['graph_sha256'],r['graph_sha256'])
        self.assertEqual(r2['counts'],r['counts'])
        self.assertIsNone(r2['next_offset'])
        self.assertEqual(len(r2['items']),3)
        self.assertRaises(ValueError,snap.invoke,'review_android_dispatch',{'dispatch':'unknown'})


    def test_provider_requests_filter(self):
        from tests.core.test_android_providers import fixture
        from archsonde.core.android_providers import attach_provider_links
        snap=SnapshotTools(attach_provider_links(fixture()))
        r=snap.invoke('list_android_provider_requests',{'authority':'demo.catalog','project':'launcher','status':'provider_candidate'})
        self.assertEqual(r['total'],1)
        self.assertEqual(r['items'][0]['android_provider_match_count'],1)
        self.assertEqual(snap.invoke('audit_call_chain',{'node':'m','scope':'calls_and_interactions'})['reachable_nodes'],5)
        self.assertEqual(snap.invoke('list_android_provider_requests',{'authority':'other'})['total'],0)


    def test_provider_handler_query_and_audit(self):
        from tests.core.test_android_provider_handlers import fixture
        from archsonde.core.android_provider_handlers import attach_provider_handlers
        graph=attach_provider_handlers(dict(fixture(),schema_version=1,analysis='workspace'))
        snap=SnapshotTools(graph)
        r=snap.invoke('list_android_provider_requests',{'handler_status':'handler_candidates'})
        self.assertEqual(r['total'],1)
        self.assertEqual(r['items'][0]['android_provider_handler_count'],3)
        self.assertEqual(r['handler_counts'],{'handler_candidates':1})
        self.assertEqual(snap.invoke('list_android_provider_requests',{'handler_status':'ambiguous_handler'})['total'],0)
        self.assertEqual(snap.invoke('find_nodes',{'query':'handler_candidates'})['total'],1)
        audit=snap.invoke('audit_call_chain',{'node':'r','section':'nodes'})
        self.assertEqual({n['id'] for n in audit['items']},{'r','p','q0','q1','q2'})
        self.assertEqual(snap.invoke('audit_call_chain',{'node':'r','scope':'calls'})['reachable_nodes'],1)


    def test_service_dispatch_query_and_audit(self):
        from tests.core.test_android_service import fixture as service_fixture
        from archsonde.core.android_service import attach_service_handlers
        graph=attach_service_handlers(dict(service_fixture(),schema_version=1,analysis='workspace'))
        graph['nodes'].append(dict(id='old',kind='android_intent_dispatch'))
        snap=SnapshotTools(graph)
        r=snap.invoke('list_android_dispatches',{'operation':'startService','service_status':'handler_candidates'})
        self.assertEqual(r['total'],1)
        self.assertEqual(r['items'][0]['android_service_handler_count'],2)
        self.assertEqual(r['service_counts'],{'handler_candidates':1})
        self.assertEqual(snap.invoke('list_android_dispatches',{'operation':'startActivity'})['items'][0]['id'],'old')
        bound = dict(id='bound',kind='android_intent_dispatch',name='bindService',android_dispatch_operation='bindService',android_binding_connection='connection',android_binding_flags='BIND_AUTO_CREATE',android_service_status='handler_candidates')
        bound.update(android_binder_reply_status='mismatch_candidates',android_binder_reply_match_count=1,android_binder_reply_mismatch_count=1,android_binder_parcel_status='mismatch_candidates',android_binder_parcel_match_count=1,android_binder_parcel_mismatch_count=1,android_binder_transaction_status='partial_candidates',android_binder_transaction_count=2,android_binder_client_status='client_call_candidates',android_binder_client_call_count=3,android_binder_client_cast_count=1,android_binder_status='binder_class_candidate',android_binder_descriptor='Ldemo/B;',android_binding_field_status='field_release_candidate',android_connection_receiver_scope='same_class_this',android_connection_status='callback_candidates',android_connection_callback_count=2,android_connection_descriptor='Ldemo/Conn;')
        bound_snap=SnapshotTools(dict(schema_version=1,analysis='workspace',nodes=[bound],edges=[]))
        typed=bound_snap.invoke('list_android_dispatches',{'connection_status':'callback_candidates'})
        self.assertEqual(typed['connection_counts'],{'callback_candidates':1})
        self.assertEqual(typed['items'][0]['android_connection_descriptor'],'Ldemo/Conn;')
        paired=bound_snap.invoke('list_android_dispatches',{'field_binding_status':'field_release_candidate'})
        self.assertEqual(paired['field_binding_counts'],{'field_release_candidate':1})
        self.assertEqual(paired['items'][0]['android_connection_receiver_scope'],'same_class_this')
        binder=bound_snap.invoke('list_android_dispatches',{'binder_status':'binder_class_candidate'})
        self.assertEqual(binder['binder_counts'],{'binder_class_candidate':1})
        self.assertEqual(binder['items'][0]['android_binder_descriptor'],'Ldemo/B;')
        client=bound_snap.invoke('list_android_dispatches',{'binder_client_status':'client_call_candidates'})
        self.assertEqual(client['binder_client_counts'],{'client_call_candidates':1})
        self.assertEqual(client['items'][0]['android_binder_client_call_count'],3)
        self.assertEqual(client['items'][0]['android_binder_client_cast_count'],1)
        tx=bound_snap.invoke('list_android_dispatches',{'binder_transaction_status':'partial_candidates'})
        self.assertEqual(tx['binder_transaction_counts'],{'partial_candidates':1})
        self.assertEqual(tx['items'][0]['android_binder_transaction_count'],2)
        parcel=bound_snap.invoke('list_android_dispatches',{'binder_parcel_status':'mismatch_candidates'})
        self.assertEqual(parcel['binder_parcel_counts'],{'mismatch_candidates':1})
        self.assertEqual(parcel['items'][0]['android_binder_parcel_match_count'],1)
        self.assertEqual(parcel['items'][0]['android_binder_parcel_mismatch_count'],1)
        reply=bound_snap.invoke('list_android_dispatches',{'binder_reply_status':'mismatch_candidates'})
        self.assertEqual(reply['binder_reply_counts'],{'mismatch_candidates':1})
        self.assertEqual(reply['items'][0]['android_binder_reply_match_count'],1)
        self.assertEqual(reply['items'][0]['android_binder_reply_mismatch_count'],1)
        item=bound_snap.invoke('list_android_dispatches',{'operation':'bindService'})['items'][0]
        self.assertEqual((item['android_binding_connection'],item['android_binding_flags']),('connection','BIND_AUTO_CREATE'))
        released=dict(id='release',kind='android_intent_dispatch',android_dispatch_operation='unbindService',android_binding_status='release_candidate',android_binding_connection='connection')
        release_snap=SnapshotTools(dict(schema_version=1,analysis='workspace',nodes=[bound,released],edges=[]))
        r=release_snap.invoke('list_android_dispatches',{'operation':'unbindService','binding_status':'release_candidate'})
        self.assertEqual(r['total'],1)
        self.assertEqual(r['binding_counts'],{'release_candidate':1})
        self.assertEqual(r['service_counts'],{})
        self.assertEqual(release_snap.invoke('list_android_dispatches',{'binding_status':'not_linked'})['total'],0)
        self.assertEqual(snap.invoke('list_android_dispatches',{'service_status':'not_linked'})['total'],0)
        result=snap.invoke('audit_call_chain',{'node':'d','section':'nodes'})
        self.assertEqual({n['id'] for n in result['items']},{'d','r','c','onCreate','onStartCommand'})
        self.assertEqual(snap.invoke('audit_call_chain',{'node':'d','scope':'calls'})['reachable_nodes'],1)

    def test_history_snapshot_query(self):
        from archsonde.integrations.mcp_server import SnapshotTools
        graph=dict(schema_version=1,analysis='git_file_history',revision='b'*40,history_path='src/Main.kt',complete=False,
                   nodes=[dict(id=c*40,kind='git_commit',name='change',git_commit=c*40,git_order=i+1,git_subject='change '+c,git_author='Author',git_body='details') for i,c in enumerate('ba')],
                   edges=[dict(source='b'*40,target='a'*40,kind='git_history_parent',evidence='inferred')])
        snap=SnapshotTools(graph)
        r=snap.invoke('list_file_commits',{'author':'Author','query':'change','limit':1})
        self.assertEqual(r['total'],2)
        self.assertEqual(r['items'][0]['git_commit'],'b'*40)
        self.assertNotIn('git_body',r['items'][0])
        self.assertEqual(r['next_offset'],1)
        r2=snap.invoke('list_file_commits',{'offset':1})
        self.assertEqual(r2['items'][0]['id'],'a'*40)
        self.assertIsNone(r2['next_offset'])
        self.assertEqual(r['graph_sha256'],r2['graph_sha256'])

    def test_history_rename_query(self):
        graph=dict(schema_version=1,analysis='git_file_history',revision='b'*40,history_scope='first_parent_renames',history_roots=[dict(ref='main',revision='b'*40)],complete=True,nodes=[dict(id='b'*40,kind='git_commit',git_commit='b'*40,git_order=1,git_subject='rename',path='new.kt',git_previous_path='old.kt',git_change_status='R100')],edges=[])
        r=SnapshotTools(graph).invoke('list_file_commits',{'query':'old.kt'})
        self.assertEqual(r['total'],1)
        self.assertEqual(r['history_scope'],'first_parent_renames')
        self.assertEqual(r['items'][0]['git_previous_path'],'old.kt')
        self.assertEqual(r['history_root_count'],1)

    def test_file_diff_hunks_private_rows(self):
        graph=dict(schema_version=1,analysis='git_file_diff',complete=True,revision='b'*40,git_diff_before='a'*40,git_diff_after='b'*40,git_diff_status='changed',git_diff_text=True,git_diff_content=True,git_diff_added=2,git_diff_deleted=0,nodes=[dict(id='hunk:'+str(i),kind='git_diff_hunk',name='Hunk',git_diff_order=i,git_diff_added=1,git_diff_deleted=0,git_diff_rows=[dict(text='private line')]) for i in (2,1)],edges=[])
        snap=SnapshotTools(graph)
        r=snap.invoke('list_file_diff_hunks',{'limit':1})
        self.assertEqual(r['total'],2)
        self.assertEqual(r['items'][0]['id'],'hunk:1')
        self.assertEqual(r['next_offset'],1)
        self.assertFalse(r['git_diff_rows_exposed'])
        self.assertNotIn('private line',str(r))
        self.assertEqual(snap.invoke('list_file_diff_hunks',{'offset':1})['items'][0]['id'],'hunk:2')
        self.assertNotIn('private line',str(snap.invoke('get_neighbors',{'node':'hunk:1'})))

    def test_file_blame_ranges_private_lines(self):
        graph=dict(schema_version=1,analysis='git_file_blame',complete=True,revision='b'*40,git_blame_path='new.kt',git_blame_total_lines=5,git_blame_content=True,nodes=[
            dict(id='blame:3',kind='git_blame_range',name='Change',git_commit='b'*40,git_author='Second',git_blame_start=3,git_blame_end=5,git_blame_count=3,git_blame_origin_line=4,git_blame_origin_path='old.kt',git_blame_lines=['PRIVATE SOURCE']*3),
            dict(id='blame:1',kind='git_blame_range',name='Base',git_commit='a'*40,git_author='First',git_blame_start=1,git_blame_end=2,git_blame_count=2)],edges=[])
        snap=SnapshotTools(graph)
        r=snap.invoke('list_file_blame_ranges',{'line':4})
        self.assertEqual(r['total'],1)
        self.assertEqual(r['items'][0]['git_commit'],'b'*40)
        self.assertEqual(r['items'][0]['git_blame_origin_path'],'old.kt')
        self.assertFalse(r['git_blame_lines_exposed'])
        self.assertNotIn('PRIVATE SOURCE',str(r))
        self.assertNotIn('PRIVATE SOURCE',str(snap.invoke('get_neighbors',{'node':'blame:3'})))
        self.assertEqual(snap.invoke('list_file_blame_ranges',{'author':'First'})['total'],1)
        p=snap.invoke('list_file_blame_ranges',{'limit':1})
        self.assertEqual(p['items'][0]['id'],'blame:1')
        self.assertEqual(p['next_offset'],1)
        self.assertEqual(snap.invoke('list_file_blame_ranges',{'offset':1})['items'][0]['id'],'blame:3')

    def test_commit_files_query(self):
        graph=dict(schema_version=1,analysis='git_commit_files',complete=True,revision='b'*40,git_commit_parent='a'*40,git_commit_parent_index=1,git_commit_parents=['a'*40],git_commit_file_count=2,nodes=[dict(id='change:1',kind='git_commit_file',git_order=1,git_change_status='R100',git_file_old_path='old.kt',git_file_new_path='new.kt',git_file_diff_candidate=True),dict(id='change:2',kind='git_commit_file',git_order=2,git_change_status='A',git_file_new_path='add.kt')],edges=[])
        snap=SnapshotTools(graph)
        r=snap.invoke('list_commit_files',{'status':'R','query':'OLD'})
        self.assertEqual(r['total'],1)
        self.assertEqual(r['items'][0]['git_file_new_path'],'new.kt')
        self.assertEqual(r['git_commit_parent'],'a'*40)
        self.assertEqual(snap.invoke('list_commit_files',{'limit':1})['next_offset'],1)
        self.assertEqual(snap.invoke('graph_summary',{})['git_commit_parents'],['a'*40])


    def test_screen_queries_share_evidence_and_filter_private_data(self):
        from tests.core.test_screen_map import fixture as screen_fixture
        g = screen_fixture()
        tx = next(n for n in g['nodes'] if n['id'] == 'tx')
        tx.update(android_tx_commit='commit', android_screen_symbol_evidence='fir_local_transaction_chain',
                  private_payload='SECRET')
        step = next(e for e in g['edges'] if e['kind'] == 'screen_transaction_step')
        step.update(android_tx_order=1, private_payload='SECRET')
        snap = SnapshotTools(g)
        roots = snap.invoke('list_screen_nodes', {'limit':1})
        self.assertEqual(roots['graph_sha256'], snap.hash)
        self.assertEqual(roots['next_offset'],1)
        result = snap.invoke('list_screen_nodes', {'root':'activity','section':'nodes'})
        self.assertEqual(next(n for n in result['items'] if n['id']=='tx')['android_tx_commit'],'commit')
        self.assertNotIn('SECRET',str(result))
        edges = snap.invoke('list_screen_nodes', {'root':'activity','section':'edges'})
        self.assertEqual(next(e for e in edges['items'] if e['kind']=='screen_transaction_step')['android_tx_order'],1)
        self.assertNotIn('SECRET',str(edges))
        self.assertFalse(result['complete'])
        for args in ({'path':'/tmp/private'}, {'root':'other','section':'nodes'}, {'limit':True}):
            with self.assertRaises(ValueError):
                snap.invoke('list_screen_nodes',args)


    def test_source_location_is_snapshot_only(self):
        from tests.core.test_source_location import fixture as source_fixture
        g = source_fixture(b'class Main')
        g['nodes'][1]['text'] = 'PRIVATE SOURCE'
        snap = SnapshotTools(g)
        result = snap.invoke('get_source_location', {'node':'m'})
        self.assertEqual(result['path'], 'app/Main.kt')
        self.assertEqual(result['status'], 'hash_available')
        self.assertEqual(result['graph_sha256'], snap.hash)
        self.assertNotIn('PRIVATE SOURCE', str(result))
        with self.assertRaises(ValueError):
            snap.invoke('get_source_location', {'node':'m','root':'/tmp'})


class RuntimeMcpTests(unittest.TestCase):
    def setUp(self):
        from tests.runtime.test_screen_snapshot import capture, row
        self.raw = capture(row('a'), row('f1','a'), row('f2','f1'), row('f3','f1'), row('other'))
        self.graph, _ = fixture()
        self.snapshot = SnapshotTools(self.graph, runtime_observation=self.raw)

    def test_branch_pages_and_immutable_selection(self):
        from archsonde.runtime.screen_snapshot import query_snapshot
        expected = query_snapshot(self.raw, root='f1', limit=2)
        expected['root_count'] = len(expected.pop('roots'))
        self.raw['instances'].clear()
        first = self.snapshot.invoke('list_runtime_screens', {'root':'f1','limit':2})
        self.assertEqual(first, expected)
        second = self.snapshot.invoke('list_runtime_screens', {'root':'f1','limit':2,'offset':2})
        self.assertEqual(first['observation_sha256'], second['observation_sha256'])
        self.assertEqual([r['id'] for r in first['items']+second['items']], ['f1','f2','f3'])
        self.assertEqual(second['items'][0]['depth'], 2)
        self.assertEqual(second['items'][0]['parent_id'], 'f1')
        self.assertFalse(second['complete'])
        self.assertEqual(second['evidence'], 'imported_runtime_observation')
        self.assertIsNone(second['next_offset'])
        summary = self.snapshot.invoke('graph_summary', {})
        self.assertTrue(summary['runtime_observation_loaded'])
        self.assertNotEqual(summary['graph_sha256'], first['observation_sha256'])
        self.assertEqual(summary['nodes'], 2)
        self.assertEqual(self.snapshot.invoke('find_nodes', {'query':'f1'})['total'], 0)

    def test_unselected_and_invalid_arguments(self):
        empty = SnapshotTools(self.graph)
        self.assertFalse(empty.invoke('graph_summary', {})['runtime_observation_loaded'])
        with self.assertRaisesRegex(ValueError, 'No runtime observation'):
            empty.invoke('list_runtime_screens', {})
        for args in ({'path':'/tmp/private'}, {'root':'missing'}, {'root':'../secret'},
                     {'limit':True}, {'limit':101}, {'offset':4097}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.snapshot.invoke('list_runtime_screens', args)
        with self.assertRaises(ValueError):
            SnapshotTools(self.graph, runtime_observation={})

    def test_large_forest_and_stdio(self):
        from tests.runtime.test_screen_snapshot import capture, row
        raw = capture(*(row('a'+str(i)+'x'*120, cls='A'*512) for i in range(4096)))
        snapshot = SnapshotTools(self.graph, runtime_observation=raw)
        responses = exchange(snapshot, [req(1,'initialize',{'protocolVersion':PROTOCOL}),
                             dict(jsonrpc='2.0',method='notifications/initialized'),
                             req(2,'tools/call',{'name':'list_runtime_screens'})])
        response = responses[1]['result']
        self.assertFalse(response['isError'])
        page = json.loads(response['content'][0]['text'])
        self.assertEqual(page['root_count'], 4096)
        self.assertNotIn('roots', page)
        self.assertEqual(page['next_offset'], 100)
        self.assertEqual(page['total'], 4096)
        self.assertEqual(len(page['items']), 100)


class RuntimeSourceMcpTests(unittest.TestCase):
    def test_source_candidates_match_cli_contract(self):
        from tests.runtime.test_screen_source import fixture
        from archsonde.runtime.screen_source import query_runtime_source
        graph, raw = fixture()
        # MCP indices expect declared edge evidence; raw graph hash must remain unchanged.
        for e in graph['edges']:
            e['evidence'] = 'declared'
        snap = SnapshotTools(graph, runtime_observation=raw)
        for instance in ('a','f1','f2','missing'):
            self.assertEqual(snap.invoke('get_runtime_source_candidates', {'instance':instance}),
                             query_runtime_source(graph, raw, instance))
        for args in ({'instance':'a','path':'/private'}, {'instance':'a','limit':11}, {'instance':'absent'}, {}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                snap.invoke('get_runtime_source_candidates', args)
        with self.assertRaises(ValueError):
            SnapshotTools(graph).invoke('get_runtime_source_candidates', {'instance':'a'})


class RuntimeScreenshotMcpTests(unittest.TestCase):
    def test_frozen_metadata_only_and_selection(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from tests.runtime.test_screen_image import capture, png
        from archsonde.runtime.screen_image import ScreenImageSet, bind_image
        from archsonde.runtime.screen_image_bundle import metadata
        graph, _ = fixture()
        raw = capture()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'private.png'
            path.write_bytes(png())
            store = ScreenImageSet(raw)
            store.put(bind_image(raw, 'f2', path))
            expected = metadata(store)
            snap = SnapshotTools(graph, runtime_observation=raw, runtime_images=store)
            self.assertTrue(snap.invoke('graph_summary', {})['runtime_images_loaded'])
            self.assertEqual(snap.invoke('list_runtime_screenshots', {}), expected)
            self.assertEqual(snap.invoke('list_runtime_screenshots', {'instance':'f1'})['attachments'], [])
            store.remove('f2')
            raw['instances'].clear()
            result = snap.invoke('list_runtime_screenshots', {'instance':'f2'})
            self.assertEqual(result, expected)
            result['attachments'][0]['width'] = 100
            self.assertEqual(snap.invoke('list_runtime_screenshots', {}), expected)
            self.assertNotIn('png_base64', str(result))
            self.assertNotIn(str(path), str(result))
            self.assertFalse(hasattr(snap._runtime_images, 'png'))
            for args in ({'path':'private.png'}, {'instance':'missing'}, {'instance':True}, {'limit':1}):
                with self.subTest(args=args), self.assertRaises(ValueError):
                    snap.invoke('list_runtime_screenshots', args)

    def test_missing_mismatched_and_empty_selection(self):
        from tests.runtime.test_screen_image import capture
        from archsonde.runtime.screen_image import ScreenImageSet
        graph, _ = fixture()
        raw = capture()
        store = ScreenImageSet(raw)
        with self.assertRaises(ValueError):
            SnapshotTools(graph, runtime_images=store)
        with self.assertRaises(ValueError):
            SnapshotTools(graph, runtime_observation=capture('other'), runtime_images=store)
        absent = SnapshotTools(graph, runtime_observation=raw)
        self.assertFalse(absent.invoke('graph_summary', {})['runtime_images_loaded'])
        with self.assertRaises(ValueError):
            absent.invoke('list_runtime_screenshots', {})
        empty = SnapshotTools(graph, runtime_observation=raw, runtime_images=store)
        self.assertTrue(empty.invoke('graph_summary', {})['runtime_images_loaded'])
        self.assertEqual(empty.invoke('list_runtime_screenshots', {})['attachments'], [])


    def test_sdk_transfer_metadata_only(self):
        from tests.runtime.test_fragment_transfer import envelope
        from archsonde.runtime.fragment_transfer import decode_transfer
        from archsonde.runtime.screen_image_bundle import metadata
        graph, _ = fixture()
        raw, store = decode_transfer(envelope())
        snapshot = SnapshotTools(graph, runtime_observation=raw, runtime_images=store)
        result = snapshot.invoke('list_runtime_screenshots', {'instance':'f2'})
        self.assertEqual(result, metadata(store, 'f2'))
        self.assertEqual(result['attachments'][0]['evidence'], 'imported_sdk_fragment_view')
        self.assertFalse(result['attachments'][0]['verified'])
        self.assertNotIn('png_base64', str(result))
