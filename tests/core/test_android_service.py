# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.core.android_service import attach_service_handlers


def fixture(op='startService'):
    path='app/src/main/java/demo/PlaybackService.java'
    nodes=[dict(id='d',kind='android_intent_dispatch',project_id='launcher',path='Main.kt',android_dispatch_operation=op,android_flow_status='dispatch_candidate',android_flow_step_status='linked_steps',android_flow_origin='Intent',android_target_package='demo.tv',android_target_component='demo.PlaybackService'),
           dict(id='r',kind='android_package_request',project_id='launcher',path='Main.kt',android_api='setClassName',android_target_package='demo.tv',android_target_component='demo.PlaybackService',android_link_status='component_candidate'),
           dict(id='manifest',kind='android_manifest',project_id='tv',path='app/src/main/AndroidManifest.xml',source_set='main',module_id='app'),
           dict(id='c',kind='android_component',project_id='tv',android_component_type='service',android_component_class='demo.PlaybackService'),
           dict(id='k',kind='class',project_id='tv',path=path,jvm_descriptor='Ldemo/PlaybackService;')]
    edges=[dict(source='d',target='r',kind='interaction_android_flow_step',android_flow_role='route'),dict(source='r',target='c',kind='interaction_android_package',analyzer='workspace_android_literals'),dict(source='manifest',target='c',kind='contains')]
    for name,sig in [('onCreate','()V'),('onStartCommand','(Landroid/content/Intent;II)I'),('onDestroy','()V'),('onBind','(Landroid/content/Intent;)Landroid/os/IBinder;')]:
        nodes.append(dict(id=name,name=name,kind='method',project_id='tv',path=path,jvm_signature=sig))
        edges.append(dict(source='k',target=name,kind='contains'))
    return dict(nodes=nodes,edges=edges)


def outcome(g,**kwargs):
    r=attach_service_handlers(g,**kwargs)
    return r['nodes'][0].get('android_service_status'), {e['target'] for e in r['edges'] if e['kind']=='interaction_android_service_handler'}


class ServiceTests(unittest.TestCase):
    def test_start(self):
        g=fixture();self.assertEqual(outcome(g),('handler_candidates',{'onCreate','onStartCommand'}));self.assertNotIn('android_service_status',g['nodes'][0])
    def test_foreground(self):
        self.assertEqual(outcome(fixture('startForegroundService')),('handler_candidates',{'onCreate','onStartCommand'}))
    def test_stop(self):
        self.assertEqual(outcome(fixture('stopService')),('handler_candidates',{'onDestroy'}))
    def test_activity(self):
        self.assertEqual(outcome(fixture('startActivity')),(None,set()))
    def test_wrong_component(self):
        g=fixture();g['nodes'][3]['android_component_type']='activity';self.assertEqual(outcome(g),('wrong_component_type',set()))
    def test_unverified_and_package_only(self):
        g=fixture();g['nodes'][0]['android_flow_status']='unmatched_dispatch';self.assertEqual(outcome(g),('unverified_dispatch',set()))
        g=fixture();g['nodes'][0]['android_target_component']='';self.assertEqual(outcome(g),('unsupported_route',set()))
    def test_ambiguous_route(self):
        g=fixture();g['edges'].append(dict(g['edges'][0]));self.assertEqual(outcome(g),('unresolved_service',set()))
    def test_class_isolation(self):
        g=fixture();g['nodes'][4]['path']='app/src/debug/java/demo/PlaybackService.java';self.assertEqual(outcome(g),('unmatched_class',set()))
        g=fixture();g['nodes'].append(dict(g['nodes'][4],id='duplicate'));self.assertEqual(outcome(g),('ambiguous_class',set()))
    def test_duplicate_handler(self):
        g=fixture();g['nodes'].append(dict(g['nodes'][5],id='duplicate'));g['edges'].append(dict(source='k',target='duplicate',kind='contains'));self.assertEqual(outcome(g),('ambiguous_handler',set()))
    def test_fir_and_wrong_signature(self):
        g=fixture();g['nodes'][4].pop('jvm_descriptor');g['nodes'][4].update(kotlin_class_shape='reference',kotlin_class_id='demo/PlaybackService');g['nodes'][5]['jvm_signature']='(I)V';g['nodes'][6]['jvm_signature_candidate']=g['nodes'][6].pop('jvm_signature');self.assertEqual(outcome(g),('handler_candidates',{'onStartCommand'}))
    def test_budget(self):
        g=fixture();self.assertEqual(outcome(g,max_edges=len(g['edges'])+1),('budget_exceeded',set()))
    def test_renamed(self):
        g=fixture();g['nodes'][5]['kotlin_is_suspend']=True;g['nodes'][6]['kotlin_jvm_name_annotation']='different';self.assertEqual(outcome(g),('no_direct_handler',set()))

    def test_binding_does_not_mix_started_handlers(self):
        g=fixture('bindService');g['nodes'][0]['android_binding_flags']='BIND_AUTO_CREATE'
        self.assertEqual(outcome(g),('handler_candidates',{'onBind','onCreate'}))
        g['nodes'][0]['android_binding_flags']='0'
        self.assertEqual(outcome(g),('handler_candidates',{'onBind'}))
        g['nodes'][-1]['jvm_signature']='(Landroid/content/Intent;)V'
        self.assertEqual(outcome(g),('no_direct_handler',set()))

    def test_binding_ambiguous_or_wrong_component(self):
        g=fixture('bindService')
        g['nodes'].append(dict(g['nodes'][-1],id='secondBind'))
        g['edges'].append(dict(source='k',target='secondBind',kind='contains'))
        self.assertEqual(outcome(g),('ambiguous_handler',set()))
        g=fixture('bindService');g['nodes'][3]['android_component_type']='activity'
        self.assertEqual(outcome(g),('wrong_component_type',set()))

    def test_fir_exact_service_handler_evidence_without_jvm_projection(self):
        g=fixture('bindService')
        m=g['nodes'][-1]
        m.pop('jvm_signature')
        m.update(analyzer='kotlin_fir_1_9_experimental',kotlin_symbol_evidence='fir_qualified_name',
                 android_binder_handler_evidence='fir_direct_service_override')
        self.assertEqual(outcome(g),('handler_candidates',{'onBind'}))
        m.pop('android_binder_handler_evidence')
        self.assertEqual(outcome(g),('no_direct_handler',set()))
