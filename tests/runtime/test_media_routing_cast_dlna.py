"""Router truth for Cast and DLNA devices: home_set/home_command/home_undo map to media_* primitives.

SIMULATED_VERIFIED: the runners are spies, the registry and links are synthetic.
"""
import json
import unittest

from tests.runtime.test_routing import Clock, world
from src.fabric.contracts import Capability, Identifier, Link
from src.runtime import route_contract as rc
from src.runtime.api_v2 import executor, router
from src.runtime.primitives import Executor


class MediaBacking(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.server, self.keys = world(self.clock)
        reg = self.server.fabric_registry
        self.cast = reg.upsert([Identifier('cast_id', 'cast-1', True)], category='media', label='TV du salon')
        reg.devices[self.cast]['cast'] = {'host': '192.168.1.20', 'port': 8009}
        reg.capability(self.cast, Capability('media_control', 'write', 'IMPLEMENTED_UNVERIFIED', 'GOOGLE_CAST', 'test'))
        reg.link(Link('pc', self.cast, 'LAN', ('observe', 'read', 'control'), 'GOOGLE_CAST'))
        self.dlna = reg.upsert([Identifier('upnp_udn', 'dlna-1', True)], category='media', label='Enceinte cuisine')
        reg.devices[self.dlna]['dlna'] = {'location': 'http://192.168.1.21:8200/desc.xml',
                                          'av_control': 'http://192.168.1.21:8200/av',
                                          'rc_control': 'http://192.168.1.21:8200/rc'}
        reg.capability(self.dlna, Capability('media_control', 'write', 'IMPLEMENTED_UNVERIFIED', 'DLNA', 'test'))
        reg.link(Link('pc', self.dlna, 'LAN', ('observe', 'read', 'control'), 'DLNA'))
        self.server.fabric_snapshot = reg.snapshot()
        self.calls = []
        ex = executor(self.server)
        # Instance-level RUNNERS dict (like test_routing_media): mutating Executor.RUNNERS itself
        # would leak these spies into every later Executor in the process.
        spies = {name: (lambda captured: lambda self_, key, params:
                        (captured.append((key, params)), ('VERIFIED', None, None, True, {'ok': True}))[1])(self.calls)
                 for name in ('media_set', 'media_command', 'media_undo')}
        ex.RUNNERS = dict(ex.RUNNERS, **spies)
        self.router = router(self.server)
        self.router.clock = self.clock

    def routes(self, skill, target=None):
        doc = self.router.skill_routes(skill, target)
        self.assertEqual(rc.validate_doc(doc), [], json.dumps(doc, indent=1)[:2000])
        return doc

    def arm_invoke(self, skill, target, params):
        doc = self.routes(skill, target)
        self.assertIsNotNone(doc['selected_route_id'])
        lease = self.router.arm({'skill_id': skill, 'target': target, 'route_id': doc['selected_route_id'],
                                 'params': params, 'consent': True})
        return self.router.invoke({'invocation_id': lease['invocation_id'], 'skill_id': skill,
                                   'route_id': lease['route_id'], 'lease_id': lease['lease_id'],
                                   'graph_revision': lease['graph_revision'], 'params': params,
                                   'consent': True, 'target': target})

    def test_cast_volume_routes_to_media_set(self):
        doc = self.routes('home_set', self.cast)
        self.assertEqual(doc['routes'][0]['hops'][0]['primitive_id'], 'media_set')
        self.assertEqual(doc['routes'][0]['state'], 'READY')
        self.arm_invoke('home_set', self.cast, {'action': 'set_volume', 'value': 35})
        self.assertEqual(self.calls[-1], (self.cast, {'setting': 'volume', 'value': 35}))

    def test_cast_transport_routes_to_media_command(self):
        doc = self.routes('home_command', self.cast)
        self.assertEqual(doc['routes'][0]['hops'][0]['primitive_id'], 'media_command')
        self.arm_invoke('home_command', self.cast, {'action': 'pause'})
        self.assertEqual(self.calls[-1], (self.cast, {'action': 'pause'}))

    def test_dlna_undo_routes_to_media_undo(self):
        doc = self.routes('home_undo', self.dlna)
        self.assertEqual(doc['routes'][0]['hops'][0]['primitive_id'], 'media_undo')
        self.arm_invoke('home_undo', self.dlna, {})
        self.assertEqual(self.calls[-1], (self.dlna, {}))

    def test_missing_value_is_never_fabricated(self):
        r = self.arm_invoke('home_set', self.cast, {'action': 'set_mute'})
        self.assertEqual(r['state'], 'BLOCKED')
        self.assertIn('value', ' '.join(r['errors']))
        self.assertEqual(self.calls, [])

    def test_unsupported_home_action_fails_closed(self):
        # A Cast device has no power action: the routed media_set schema must refuse it, never crash.
        r = self.arm_invoke('home_set', self.cast, {'action': 'turn_on'})
        self.assertEqual(r['state'], 'BLOCKED')
        self.assertIn('setting', ' '.join(r['errors']))

    def test_media_device_without_control_grant_is_unavailable(self):
        snap = self.server.fabric_snapshot
        snap['links'] = [l if l['child'] != self.cast else dict(l, grants=('observe', 'read'))
                         for l in snap['links']]
        doc = self.routes('home_set', self.cast)
        self.assertEqual(doc['routes'][0]['reason'], 'grant_insufficient')
        self.assertIsNone(doc['selected_route_id'])

    def test_media_device_without_capability_has_no_route(self):
        reg = self.server.fabric_registry
        key = reg.upsert([Identifier('cast_id', 'cast-2', True)], category='media', label='Bare TV')
        reg.link(Link('pc', key, 'LAN', ('observe', 'read', 'control'), 'GOOGLE_CAST'))
        self.server.fabric_snapshot = reg.snapshot()
        self.assertIsNone(self.routes('home_set', key)['selected_route_id'])


if __name__ == '__main__':
    unittest.main()
