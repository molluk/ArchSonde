# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.gradle.analyzer import tokens
from archsonde.core.android_flow import intent_dispatches, attach_dispatch_senders, dispatch_step_edges

def scan(s,resolver=None):
    return list(intent_dispatches(tokens(s,source=True),resolver))

def fixture():
    nodes=[dict(id='m',kind='method',project_id='p',path='Main.kt'),dict(id='api',kind='method_reference',project_id='p',jvm_descriptor='Landroid/app/Activity;',jvm_name='startActivity',jvm_signature='(Landroid/content/Intent;)V'),dict(id='r',kind='android_package_request',project_id='p',path='Main.kt'),dict(id='s',kind='android_intent_dispatch',project_id='p',path='Main.kt',line=10,android_flow_step_count=1)]
    edges=[dict(source='m',target='api',kind='candidate_call',path='Main.kt',line=10),dict(source='m',target='r',kind='interaction_android_request'),dict(source='s',target='r',kind='interaction_android_flow_step')]
    return dict(nodes=nodes,edges=edges)

class IntentFlowTests(unittest.TestCase):
    def test_kotlin(self):
        [(n,steps)]=scan('val i = Intent("demo.OPEN")\ni.setPackage("demo.tv")\ni.putExtra("film_id", filmId)\ni.removeExtra("film_id")\nstartActivity(i)')
        self.assertEqual(n['android_target_package'],'demo.tv')
        self.assertEqual(n['android_flow_action'],'demo.OPEN')
        self.assertEqual(n['android_flow_step_count'],4)
        self.assertEqual([x[-1] for x in steps],['action','route','write','remove'])
        self.assertNotIn('filmId',str((n,steps)))

    def test_java_flags(self):
        [(n,s)]=scan('final Intent i = new Intent(); i.setClassName("demo.tv", "demo.Player"); i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); i.setFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP); i.addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP); context.startActivity(i);')
        self.assertEqual(n['android_target_component'],'demo.Player')
        self.assertEqual(n['android_flow_flags'],'FLAG_ACTIVITY_CLEAR_TOP | FLAG_ACTIVITY_SINGLE_TOP')
        self.assertEqual(n['android_flow_flag_mode'],'set')

    def test_pm(self):
        [(n,s)]=scan('val i = pm.getLeanbackLaunchIntentForPackage("demo.tv")\ni.putExtra("film_id", 12)\nstartActivity(i)')
        self.assertEqual(n['android_flow_origin'],'getLeanbackLaunchIntentForPackage')
        self.assertEqual(s[0][-1],'route')

    def test_alias_escape_and_branch(self):
        for middle in ['val alias = i','helper(i)','if (ready) { i.putExtra("x",1) }','i = Intent()','i.putExtra("key", helper())','i.putExtra("key", i)','i.setData(uri)','i.setPackage("demo.b")','i.putExtra("x", 1); other.startActivity(i, opts)']:
            with self.subTest(middle=middle):
                self.assertEqual(scan('val i = Intent()\ni.setPackage("demo.a")\n'+middle+'\nstartActivity(i)'),[])

    def test_two_sequences(self):
        r=scan('val a = Intent(); a.putExtra("a",1); startActivity(a); val b = Intent(); b.putExtra("b",2); startActivity(b);')
        self.assertEqual([s[0][2] for n,s in r],['a','b'])

    def test_wrong_arg_and_comment(self):
        self.assertEqual(scan('val i=Intent(); startActivity("i");'),[])
        self.assertEqual(scan('// val i=Intent(); startActivity(i);'),[])

    def test_constant(self):
        [(n,s)]=scan('val i=Intent(); i.setPackage(C.PKG); startActivity(i);',lambda k:('demo.tv',{}) if k==('C','PKG') else None)
        self.assertEqual(n['android_target_package'],'demo.tv')

    def test_step_budget(self):
        self.assertEqual(scan('val i=Intent();'+'i.putExtra("a",1);'*65+'startActivity(i);'),[])

    def test_semantic(self):
        g=fixture();r=attach_dispatch_senders(g)
        self.assertEqual(r['nodes'][-1]['android_flow_status'],'dispatch_candidate')
        self.assertEqual(r['edges'][-1]['source'],'m')
        self.assertNotIn('android_flow_status',g['nodes'][-1])

    def test_semantic_reject(self):
        g=fixture();g['nodes'][1]['jvm_descriptor']='Ldemo/Activity;'
        self.assertEqual(attach_dispatch_senders(g)['nodes'][-1]['android_flow_status'],'unmatched_dispatch')
        g=fixture();g['edges'].pop(1)
        self.assertEqual(attach_dispatch_senders(g)['nodes'][-1]['android_flow_status'],'unverified_steps')
        g=fixture();g['edges'].append(dict(g['edges'][0]))
        self.assertEqual(attach_dispatch_senders(g)['nodes'][-1]['android_flow_status'],'ambiguous_dispatch')
        g=fixture()
        self.assertEqual(attach_dispatch_senders(g,3)['nodes'][-1]['android_flow_status'],'budget_exceeded')

    def test_order_and_atomic_steps(self):
        fields=[dict(id='r',kind='android_package_request',android_api='setPackage',line=1,android_target_package='demo.tv'),dict(id='f',kind='android_intent_field',android_api='putExtra',line=2,android_intent_key='film_id',android_intent_operation='write')]
        steps=[('setPackage',1,'demo.tv','route'),('putExtra',2,'film_id','write')]
        status,edges=dispatch_step_edges('s',steps,fields,'Main.kt')
        self.assertEqual(status,'linked_steps')
        self.assertEqual([e['android_flow_order'] for e in edges],[1,2])
        self.assertEqual(dispatch_step_edges('s',steps,fields[:1],'Main.kt'),('unmatched_step',[]))
        self.assertEqual(dispatch_step_edges('s',steps,fields+[dict(fields[1],id='f2')],'Main.kt'),('ambiguous_step',[]))

    def test_fir_dispatch(self):
        g=fixture();g['nodes'][1].pop('jvm_descriptor');g['nodes'][1]['name']='android.app.Activity.startActivity';g['edges'][0]['resolution']='unindexed_target'
        r=attach_dispatch_senders(g)
        self.assertEqual(r['nodes'][-1]['android_flow_status'],'dispatch_candidate')
        self.assertEqual(r['nodes'][-1]['android_dispatch_api_evidence'],'fir_qualified_name')

    def test_service_operations(self):
        for op, ret in [('startService','Landroid/content/ComponentName;'),('startForegroundService','Landroid/content/ComponentName;'),('stopService','Z')]:
            [(node,steps)]=scan('val i = Intent(); i.setClassName("demo.tv", "demo.PlaybackService"); '+op+'(i);')
            self.assertEqual(node['android_dispatch_operation'],op)
            self.assertEqual(node['android_target_component'],'demo.PlaybackService')
            g=fixture();g['nodes'][-1]['android_dispatch_operation']=op
            g['nodes'][1].update(jvm_name=op,jvm_signature='(Landroid/content/Intent;)'+ret)
            self.assertEqual(attach_dispatch_senders(g)['nodes'][-1]['android_flow_status'],'dispatch_candidate')
            g['nodes'][1]['jvm_name']='startActivity'
            self.assertEqual(attach_dispatch_senders(g)['nodes'][-1]['android_flow_status'],'unmatched_dispatch')

    def test_bound_service_classic_and_assignment(self):
        for call in ('bindService(i, connection, Context.BIND_AUTO_CREATE)',
                     'val bound = context.bindService(i, this.connection, Context.BIND_AUTO_CREATE or Context.BIND_IMPORTANT)',
                     'bound = bindService(i, connection, 0)'):
            [(n,steps)] = scan('val i = Intent(); i.setClassName("demo.tv", "demo.PlaybackService"); '+call+';')
            self.assertEqual(n['android_dispatch_operation'],'bindService')
            self.assertIn(n['android_binding_connection'], {'connection','this.connection'})
            self.assertEqual(n['android_flow_step_count'],1)
            self.assertEqual(n['android_target_component'],'demo.PlaybackService')
        for call in ('bindService(i)', 'bindService(i, connection, flags)',
                     'bindService(i, i, 0)', 'bindService(i, connection, 0, executor)',
                     'bindService("i", connection, 0)', 'bindService(i, null, 0)',
                     'bindService(i, createConnection(), 0)', 'if (ready) bindService(i, connection, 0)'):
            self.assertEqual(scan('val i = Intent(); '+call+';'),[],call)

    def test_bound_service_exact_signature_and_fir(self):
        g=fixture();g['nodes'][-1]['android_dispatch_operation']='bindService'
        g['nodes'][1].update(jvm_name='bindService',jvm_signature='(Landroid/content/Intent;Landroid/content/ServiceConnection;I)Z')
        self.assertEqual(attach_dispatch_senders(g)['nodes'][-1]['android_flow_status'],'dispatch_candidate')
        g['nodes'][1]['jvm_signature']='(Landroid/content/Intent;)Z'
        self.assertEqual(attach_dispatch_senders(g)['nodes'][-1]['android_flow_status'],'unmatched_dispatch')
        g['nodes'][1].pop('jvm_descriptor');g['nodes'][1]['name']='android.content.Context.bindService';g['edges'][0]['resolution']='unindexed_target'
        self.assertEqual(attach_dispatch_senders(g)['nodes'][-1]['android_dispatch_api_evidence'],'fir_qualified_name')
