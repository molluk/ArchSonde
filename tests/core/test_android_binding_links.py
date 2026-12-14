# SPDX-License-Identifier: GPL-3.0-only
import unittest
from archsonde.gradle.analyzer import tokens
from archsonde.core.android_binding import BIND_SIGNATURE, UNBIND_SIGNATURE
from archsonde.core.android_binding_links import attach_binding_releases
from archsonde.core.android_flow import intent_dispatches, attach_dispatch_senders
from archsonde.core.android_service import attach_service_handlers


def scan(source):
    return [n for n,_ in intent_dispatches(tokens(source,source=True))]


PAIR = 'val i = Intent()\nctx.bindService(i, this.connection, Context.BIND_AUTO_CREATE)\nctx.unbindService(this.connection)'


def fixture(source=PAIR):
    nodes=[dict(id='m',kind='method',project_id='p',path='Main.kt')]
    edges=[]
    for i,n in enumerate(scan(source)):
        op=n['android_dispatch_operation']
        nodes.append(dict(n,id=f'd{i}',kind='android_intent_dispatch',project_id='p',path='Main.kt',android_flow_step_status='linked_steps'))
        nodes.append(dict(id=f'a{i}',kind='method_reference',project_id='p',jvm_descriptor='Landroid/content/Context;',jvm_name=op,jvm_signature=BIND_SIGNATURE if op=='bindService' else UNBIND_SIGNATURE))
        edges.append(dict(source='m',target=f'a{i}',kind='candidate_call',path='Main.kt',line=n['line']))
    return dict(nodes=nodes,edges=edges)


def outcome(graph, **kwargs):
    result=attach_binding_releases(attach_dispatch_senders(graph),**kwargs)
    return ([n['android_binding_status'] for n in result['nodes'] if n.get('android_dispatch_operation')=='unbindService'],
            [(e['source'],e['target']) for e in result['edges'] if e['kind']=='interaction_android_binding_release'])


class BindingReleaseTests(unittest.TestCase):
    def test_standalone(self):
        [n]=scan('ctx.unbindService(connection)')
        self.assertEqual((n['android_dispatch_operation'],n['android_flow_origin'],n['android_flow_step_count']),('unbindService','ServiceConnection',0))
        self.assertEqual(n['android_target_package'],'')
        self.assertNotIn('android_binding_previous_line',n)
        self.assertEqual(outcome(fixture('ctx.unbindService(connection)')),(['no_adjacent_bind'],[]))

    def test_adjacent(self):
        for source in (PAIR, 'Intent i = new Intent(); bindService(i, connection, 0); unbindService(connection);'):
            b,u=scan(source)
            self.assertEqual(u['android_binding_previous_line'],b['line'])
            self.assertEqual(outcome(fixture(source)),(['release_candidate'],[('d0','d1')]))

    def test_intervening_or_different_expression(self):
        head,release=PAIR.rsplit('\n',1)
        for suffix in ('\nother()\n'+release,'\nif (ready) {\n'+release+'\n}','\nother.unbindService(this.connection)','\nctx.unbindService(connection)','\nctx.unbindService(otherConnection)'):
            with self.subTest(suffix=suffix):
                b,u=scan(head+suffix)
                self.assertNotIn('android_binding_previous_line',u)
                self.assertEqual(outcome(fixture(head+suffix)),(['no_adjacent_bind'],[]))

    def test_reject_unsupported_release(self):
        for source in ('unbindService(null)','unbindService("connection")','unbindService(makeConnection())','unbindService(connection, flags)','ctx?.unbindService(connection)','if (ready) unbindService(connection)'):
            self.assertEqual(scan(source),[],source)

    def test_wrong_api(self):
        for change in (dict(jvm_descriptor='Ldemo/Context;'),dict(jvm_signature='(Landroid/content/Intent;)V')):
            graph=fixture()
            graph['nodes'][-1].update(change)
            self.assertEqual(outcome(graph),(['unverified_dispatch'],[]))

    def test_fir_qualified(self):
        graph=fixture()
        for node in graph['nodes']:
            if node['kind']=='method_reference':
                node.pop('jvm_descriptor')
                node['name']='android.content.Context.'+node['jvm_name']
        for edge in graph['edges']:
            edge['resolution']='unindexed_target'
        self.assertEqual(outcome(graph),(['release_candidate'],[('d0','d1')]))

    def test_cross_method(self):
        graph=fixture()
        graph['nodes'].append(dict(graph['nodes'][0],id='other'))
        graph['edges'][-1]['source']='other'
        self.assertEqual(outcome(graph),(['unverified_bind'],[]))

    def test_duplicate_bind_or_release(self):
        for index in (1,3):
            graph=fixture()
            graph['nodes'].append(dict(graph['nodes'][index],id='duplicate'))
            result=attach_binding_releases(attach_dispatch_senders(graph))
            self.assertFalse(any(e['kind']=='interaction_android_binding_release' for e in result['edges']))
        graph=attach_dispatch_senders(fixture())
        graph['nodes'].append(dict(graph['nodes'][1],id='duplicate'))
        result=attach_binding_releases(graph)
        self.assertEqual(result['android_binding_releases'],{'ambiguous_bind':1})

    def test_budget_and_input_immutability(self):
        graph=attach_dispatch_senders(fixture())
        result=attach_binding_releases(graph,max_edges=len(graph['edges']))
        self.assertEqual(result['android_binding_releases'],{'budget_exceeded':1})
        self.assertNotIn('android_binding_status',graph['nodes'][3])
        self.assertEqual(len(result['edges']),len(graph['edges']))

    def test_unbind_is_not_service_handler(self):
        result=attach_service_handlers(attach_dispatch_senders(fixture()))
        self.assertNotIn('android_service_status',result['nodes'][3])
        self.assertFalse(any(e['kind']=='interaction_android_service_handler' for e in result['edges']))
