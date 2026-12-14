import unittest
from collections import defaultdict
from archsonde.core.android_contract_review import review_dispatch


def fixture():
    nodes={};out=defaultdict(list);inc=defaultdict(list)
    def n(id,kind,p='sender',**meta):
        nodes[id]=dict(id=id,kind=kind,project_id=p,path=p+'.kt',**meta)
    def e(a,b,k,**meta):
        edge=dict(source=a,target=b,kind=k,**meta);out[a].append(edge);inc[b].append(edge)
    n('s','method');n('d','android_intent_dispatch',android_flow_status='dispatch_candidate',android_flow_step_status='linked_steps',android_flow_step_count=5,android_target_package='demo.tv')
    e('s','d','interaction_android_dispatch')
    n('r','android_package_request',android_target_package='demo.tv',android_link_status='component_candidate')
    e('s','r','interaction_android_request');e('d','r','interaction_android_flow_step',android_flow_order=1,android_flow_role='route')
    for i,(id,key,op,typ) in enumerate([('w1','film_id','write','int'),('w2','film_id','write','long'),('w3','old','remove','unknown'),('w4','unused','write','string')],2):
        n(id,'android_intent_field',android_intent_key=key,android_intent_operation=op,android_intent_status='api_candidate',android_intent_type=typ)
        e('s',id,'interaction_android_intent_field');e('d',id,'interaction_android_flow_step',android_flow_order=i,android_flow_role=op)
    n('c','android_component','receiver',android_component_type='activity',android_class_status='class_candidate',android_lifecycle_status='lifecycle_candidates',android_lifecycle_count=2)
    n('k','class','receiver');n('create','method','receiver');n('new','method','receiver');n('helper','method','receiver');n('other','method','third');n('unreachable','method','receiver')
    e('r','c','interaction_android_package');e('c','k','interaction_android_component');e('k','create','interaction_android_lifecycle');e('k','new','interaction_android_lifecycle');e('create','helper','calls');e('new','helper','candidate_call');e('helper','create','calls');e('helper','other','calls')
    for id,key,typ,method,p in [('a','film_id','int','helper','receiver'),('b','old','string','create','receiver'),('f','missing','long','new','receiver'),('g','unused','string','other','third'),('h','unused','string','unreachable','receiver')]:
        n(id,'android_intent_field',p,android_intent_key=key,android_intent_operation='read',android_intent_status='api_candidate',android_intent_type=typ);e(method,id,'interaction_android_intent_field')
    return nodes,out,inc

class Tests(unittest.TestCase):
    def test_review(self):
        n,o,i=fixture();r=review_dispatch(n,o,i,'d');self.assertEqual(r['status'],'review_candidates');self.assertEqual(r['visited_methods'],3);self.assertEqual(r['counts'],{'read_not_written_in_sequence':1,'removed_before_dispatch':1,'type_candidate_mismatch':1,'write_not_read_in_reachable_methods':1});self.assertEqual(next(x for x in r['items'] if x['key']=='film_id')['writer'],'w2')
    def test_type_match(self):
        n,o,i=fixture();n['a']['android_intent_type']='long';self.assertEqual(review_dispatch(n,o,i,'d')['counts']['type_candidate_match'],1)
    def test_unknown(self):
        n,o,i=fixture();n['w2']['android_intent_type']='parcelable';self.assertEqual(review_dispatch(n,o,i,'d')['counts']['type_unknown'],1)
    def test_presence(self):
        n,o,i=fixture();n['a']['android_intent_type']='presence';self.assertEqual(review_dispatch(n,o,i,'d')['counts']['presence_check'],1)
    def test_package_only(self):
        n,o,i=fixture();n['r']['android_link_status']='package_candidate';self.assertEqual(review_dispatch(n,o,i,'d')['status'],'unresolved_receiver')
    def test_partial_lifecycle(self):
        n,o,i=fixture();n['c']['android_lifecycle_status']='partial_ambiguity';self.assertEqual(review_dispatch(n,o,i,'d')['status'],'unresolved_lifecycle')
    def test_order(self):
        n,o,i=fixture();o['d'].reverse();self.assertEqual(review_dispatch(n,o,i,'d')['counts']['type_candidate_mismatch'],1);o['d'][0]['android_flow_order']=2;self.assertEqual(review_dispatch(n,o,i,'d')['status'],'unverified_steps')
    def test_sender(self):
        n,o,i=fixture();i['w2'].clear();self.assertEqual(review_dispatch(n,o,i,'d')['status'],'unverified_steps')
    def test_budget(self):
        for kw in [dict(max_methods=2),dict(max_edges=1),dict(max_rows=1)]:
            n,o,i=fixture();r=review_dispatch(n,o,i,'d',**kw);self.assertTrue(r['truncated']);self.assertEqual(r['status'],'partial');self.assertNotIn('write_not_read_in_reachable_methods',r['counts'])
    def test_ambiguity(self):
        n,o,i=fixture();o['r'].append(dict(o['r'][0]));self.assertEqual(review_dispatch(n,o,i,'d')['status'],'unresolved_receiver')
    def test_bad_id(self):
        n,o,i=fixture();self.assertRaises(ValueError,review_dispatch,n,o,i,'unknown')
    def test_no_cross_project_read(self):
        n,o,i=fixture();r=review_dispatch(n,o,i,'d');self.assertNotIn('g',[row.get('reader') for row in r['items']]);self.assertNotIn('h',[row.get('reader') for row in r['items']])

    def test_service_not_activity_review(self):
        n,o,i=fixture();n['d']['android_dispatch_operation']='startService'
        self.assertEqual(review_dispatch(n,o,i,'d')['status'],'unsupported_dispatch_operation')
