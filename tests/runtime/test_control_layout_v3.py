"""Custom UI, layout v3: sections, look, switches, sliders, 32 entries (SIMULATED_VERIFIED: FakeCompanion)."""
import tempfile
import unittest

from src.fabric import relay as R
from src.fabric.session import SessionJournal
from src.runtime.api_v2 import executor, get, post, remote_controls, router
from src.runtime.primitives import Executor
from src.runtime.remote_controls import RemoteControlError
from tests.runtime.test_remote_controls import FakeCompanion, KEY
from tests.runtime.test_routing import Clock, world


class V3Companion(FakeCompanion):
    """A Companion that reports layout v3 and keeps the whole set_controls message."""
    def __init__(self, v3=True):
        super().__init__()
        self.v3, self.layout = v3, None

    def __call__(self, relay, message):
        reply = super().__call__(relay, message)
        msg = message
        if msg['op'] == 'set_controls':
            self.layout = msg['params'].get('layout')
        if msg['op'] in ('get_status', 'discover_capabilities') and self.v3:
            reply = dict(reply)
            reply.pop('mac')
            reply['params'] = dict(reply['params'], capabilities=['remote_controls', R.CONTROLS_V3])
            reply = {**reply, 'mac': R.sign(self.key, reply)}
        return reply


class LayoutV3(unittest.TestCase):
    def setUp(self, v3=True):
        self.clock = Clock()
        self.server, self.keys = world(self.clock)
        self.companion = V3Companion(v3)
        self.companion.clock = self.clock
        caps = ['remote_controls'] + ([R.CONTROLS_V3] if v3 else [])
        self.server.relays.enroll('r-phone', KEY, 'h-ph-1', {'capabilities': caps, 'permissions': {}})
        self.server.relays.relays['r-phone']['send'] = self.companion
        self.server.session_journal = SessionJournal(tempfile.mkdtemp() + '/s.json')
        self.calls = []

        def fake(self_, key, params):
            self.calls.append((key, params))
            return 'EXECUTED', None, None, True, {}
        executor(self.server).RUNNERS = dict(Executor.RUNNERS, device_action=fake, tv_wake=fake, tv_sleep=fake)
        executor(self.server).probes = {self.keys['tv']: {'ranges': {'media_volume': [0, 15]}}}   # exact volume is measurable
        router(self.server).clock = self.clock
        self.rc = remote_controls(self.server)
        self.rc.clock = self.clock
        self.rc._ensure_thread = lambda: None

    def tv(self, **kw):
        return dict({'target': self.keys['tv']}, **kw)

    def grant(self, controls, layout=None):
        body = {'relay_id': 'r-phone', 'controls': controls, 'consent': True}
        if layout is not None:
            body['layout'] = layout
        return self.rc.set_controls(body)

    def press(self, label, **extra):
        cid = next(c['control_id'] for c in self.companion.controls if c['label'] == label)
        self.companion.press(cid, **extra)
        self.clock.t += 2
        self.rc.poll_once()
        return self.companion.results[-1]

    # ---------- protocol ----------
    def test_wire_carries_look_and_ranges_never_actions(self):
        self.grant([
            self.tv(label='Volume', skill_id='tv_volume_set', params={}, kind='slider',
                    slider={'param': 'value', 'min': 0, 'max': 60, 'step': 5}, section='Living room TV', icon='volume', color='violet'),
            self.tv(label='Screen', skill_id='tv_wake', params={}, kind='toggle', off={'skill_id': 'tv_sleep', 'target': self.keys['tv'], 'params': {}},
                    section='Living room TV', icon='power', size='wide'),
            self.tv(label='Vol +', skill_id='tv_volume_step', params={'direction': 'up'}, icon='plus'),
        ], layout={'columns': 2})
        self.assertEqual(self.companion.layout, {'columns': 2})
        vol, screen, plus = self.companion.controls
        self.assertEqual({k: vol[k] for k in ('kind', 'min', 'max', 'step', 'section', 'icon', 'color')},
                         {'kind': 'slider', 'min': 0, 'max': 60, 'step': 5, 'section': 'Living room TV', 'icon': 'volume', 'color': 'violet'})
        self.assertEqual((screen['kind'], screen['size']), ('toggle', 'wide'))
        for c in self.companion.controls:                       # the device never learns a skill, target or parameter
            self.assertFalse({'skill_id', 'target', 'params', 'off', 'slider'} & set(c))

    def test_protocol_refuses_bad_v3_shapes(self):
        k = b'k' * 32
        for bad in ({'layout': {'columns': 4}, 'controls': []},
                    {'layout': {}, 'controls': [{'control_id': 'ctl-aaaa', 'label': 'x', 'icon': 'rocket'}]},
                    {'layout': {}, 'controls': [{'control_id': 'ctl-aaaa', 'label': 'x', 'kind': 'slider', 'min': 3, 'max': 3}]},
                    {'layout': {}, 'controls': [{'control_id': 'ctl-aaaa', 'label': 'x', 'state': 3}]},
                    {'layout': {}, 'controls': [{'control_id': 'ctl-%04d' % i, 'label': 'x'} for i in range(33)]},
                    {'controls': [{'control_id': 'ctl-aaaa', 'label': 'x', 'section': 'TV'}]}):     # look without a v3 layout
            with self.assertRaises(R.RelayError):
                R.command(k, 'r1', 'set_controls', bad)

    # ---------- dispatch ----------
    def test_slider_press_sets_the_value_inside_the_owner_range(self):
        self.grant([self.tv(label='Volume', skill_id='tv_volume_set', params={}, kind='slider',
                            slider={'param': 'value', 'min': 0, 'max': 60, 'step': 5})])
        res = self.press('Volume', value=35)
        self.assertIn('done', res['text'])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.rc.grants['r-phone'][next(iter(self.rc.grants['r-phone']))]['state'], 35)
        for bad in (80, 33, None):                               # outside the range, off the step, missing
            res = self.press('Volume', **({} if bad is None else {'value': bad}))
            self.assertNotIn('done', res['text'])
        self.assertEqual(len(self.calls), 1)

    def test_unmeasured_volume_is_probed_once_then_set(self):
        if R.CONTROLS_V3 not in self.server.relays.relays['r-phone']['capabilities']:
            self.skipTest('sliders need a layout v3 Companion')
        ex = executor(self.server)
        ex.probes = {}                                           # never measured: the exact route is not ready
        probed = []

        def probe(self_, key, params):
            probed.append(key)
            self_.__dict__.setdefault('probes', {})[key] = {'ranges': {'media_volume': [0, 15]}}
            return 'VERIFIED', None, None, True, {}
        ex.RUNNERS = dict(ex.RUNNERS, device_capabilities=probe)
        self.grant([self.tv(label='Volume', skill_id='tv_volume_set', params={}, kind='slider',
                            slider={'param': 'value', 'min': 0, 'max': 15, 'step': 1})])
        res = self.press('Volume', value=7)
        self.assertEqual(probed, [self.keys['tv']])               # measured with the read-only probe, then set
        self.assertIn('done', res['text'])
        self.assertEqual(len(self.calls), 1)
        self.press('Volume', value=8)
        self.assertEqual(probed, [self.keys['tv']])               # measured once

    def test_switch_runs_on_or_off_action(self):
        self.grant([self.tv(label='Screen', skill_id='tv_wake', params={}, kind='toggle',
                            off={'skill_id': 'tv_sleep', 'target': self.keys['tv'], 'params': {}})])
        self.press('Screen', value=1)
        self.press('Screen', value=0)
        self.press('Screen')                                     # no position: refused
        self.assertEqual(len(self.calls), 2)
        hist = [e['skill_id'] for e in self.rc.history if e['state'] in ('EXECUTED', 'VERIFIED')]
        self.assertEqual(hist, ['tv_wake', 'tv_sleep'])
        self.rc.repush('r-phone')
        self.assertIs(self.companion.controls[0]['state'], False)   # last position comes back after a restart

    def test_owner_validation_of_new_kinds(self):
        bad = [
            self.tv(label='V', skill_id='tv_volume_set', params={}, kind='slider', slider={'param': 'value', 'min': 0, 'max': 200}),
            self.tv(label='V', skill_id='tv_volume_step', params={'direction': 'up'}, kind='slider', slider={'param': 'direction', 'min': 0, 'max': 1}),
            self.tv(label='S', skill_id='tv_wake', params={}, kind='toggle'),
            self.tv(label='S', skill_id='tv_wake', params={}, off={'skill_id': 'tv_sleep', 'target': self.keys['tv'], 'params': {}}),
            self.tv(label='S', skill_id='tv_wake', params={}, icon='rocket'),
            self.tv(label='S', skill_id='tv_wake', params={}, kind='dial'),
        ]
        for c in bad:
            with self.assertRaises(RemoteControlError, msg=str(c)):
                self.grant([c])
        with self.assertRaises(RemoteControlError):
            self.grant([self.tv(label='x', skill_id='tv_wake', params={})], layout={'columns': 5})

    def test_thirty_two_controls(self):
        self.grant([self.tv(label='B%d' % i, skill_id='tv_wake', params={}) for i in range(32)])
        self.assertEqual(len(self.companion.controls), 32)
        with self.assertRaises(RemoteControlError):
            self.grant([self.tv(label='B%d' % i, skill_id='tv_wake', params={}) for i in range(33)])


class LegacyCompanion(LayoutV3):
    def setUp(self):
        super().setUp(v3=False)

    def test_look_is_dropped_but_buttons_still_work(self):
        self.grant([self.tv(label='Vol +', skill_id='tv_volume_step', params={'direction': 'up'}, section='TV', icon='plus')],
                   layout={'columns': 2})
        self.assertEqual(self.companion.controls, [{'control_id': self.companion.controls[0]['control_id'], 'label': 'Vol +'}])
        self.assertIsNone(self.companion.layout)
        self.assertIn('done', self.press('Vol +')['text'])

    def test_switches_sliders_and_more_than_12_ask_for_an_update(self):
        for controls in ([self.tv(label='S', skill_id='tv_wake', params={}, kind='toggle', off={'skill_id': 'tv_sleep', 'target': self.keys['tv'], 'params': {}})],
                         [self.tv(label='B%d' % i, skill_id='tv_wake', params={}) for i in range(13)]):
            with self.assertRaises(RemoteControlError) as e:
                self.grant(controls)
            self.assertIn('update', str(e.exception))
        self.assertEqual(self.companion.controls, [])

    # The v3-only scenarios of the parent class do not apply to an old Companion.
    test_wire_carries_look_and_ranges_never_actions = None
    test_slider_press_sets_the_value_inside_the_owner_range = None
    test_switch_runs_on_or_off_action = None
    test_thirty_two_controls = None
    test_owner_validation_of_new_kinds = None


class ProfilesV3(LayoutV3):
    def save(self, buttons, layout=None, name='Living room'):
        body = {'relay_id': 'r-phone', 'name': name, 'buttons': buttons}
        if layout is not None:
            body['layout'] = layout
        return post(self.server, '/api/v2/control_profiles/save', body)

    def test_profile_round_trip_and_apply(self):
        buttons = [
            {'label': 'Volume', 'skill_id': 'tv_volume_set', 'device': 'Android TV', 'params': {}, 'kind': 'slider',
             'slider': {'param': 'value', 'min': 0, 'max': 100, 'step': 5}, 'section': 'Living room TV', 'icon': 'volume'},
            {'label': 'Screen', 'skill_id': 'tv_wake', 'device': 'Android TV', 'params': {}, 'kind': 'toggle',
             'off': {'skill_id': 'tv_sleep', 'params': {}}, 'section': 'Living room TV', 'color': 'green', 'size': 'wide'},
        ]
        code, body = self.save(buttons, {'columns': 2})
        self.assertEqual(code, 200, body)
        prof = body['profile']
        self.assertEqual(prof['layout'], {'columns': 2})
        self.assertEqual(prof['buttons'][1]['off'], {'skill_id': 'tv_sleep', 'params': {}})
        code, body = post(self.server, '/api/v2/control_profiles/apply', {'relay_id': 'r-phone', 'profile_id': prof['id'], 'consent': True})
        self.assertEqual(code, 200, body)
        self.assertEqual([c['kind'] for c in self.companion.controls], ['slider', 'toggle'])
        self.assertEqual(self.companion.layout, {'columns': 2})
        g = next(g for g in self.rc.grants['r-phone'].values() if g['ui_kind'] == 'toggle')
        self.assertEqual(g['off']['target'], self.keys['tv'])     # "off" acts on the same device
        _, st = get(self.server, '/api/v2/control_profiles', '')
        self.assertTrue(st['screens']['r-phone']['layout_v3'])
        self.assertIn('volume', st['look']['icons'])
        code, body = post(self.server, '/api/v2/control_profiles/capture', {'relay_id': 'r-phone', 'name': 'Copy'})
        self.assertEqual(code, 200, body)
        self.assertEqual([b.get('kind') for b in body['profile']['buttons']], ['slider', 'toggle'])
        self.assertEqual(body['profile']['layout'], {'columns': 2})

    def test_v1_profiles_keep_their_digest(self):
        from src.runtime.control_profiles import digest
        b = [{'label': 'Vol +', 'skill_id': 'tv_volume_step', 'device': 'Android TV', 'params': {'direction': 'up'}}]
        self.assertEqual(digest(b), digest([dict(b[0], device_key=None)]))
        self.assertNotEqual(digest(b), digest([dict(b[0], icon='plus')]))

    def test_profile_validation(self):
        bad = [
            [{'label': 'V', 'skill_id': 'tv_volume_set', 'device': 'Android TV', 'params': {}, 'kind': 'slider', 'slider': {'param': 'value', 'min': 0, 'max': 101}}],
            [{'label': 'S', 'skill_id': 'tv_wake', 'device': 'Android TV', 'params': {}, 'kind': 'toggle', 'off': {'skill_id': 'pc_run', 'params': {}}}],
            [{'label': 'S', 'skill_id': 'tv_wake', 'device': 'Android TV', 'params': {}, 'color': 'pink'}],
            [{'label': 'S', 'skill_id': 'tv_wake', 'device': 'Android TV', 'params': {}, 'section': 'x' * 30}],
        ]
        for buttons in bad:
            code, _ = self.save(buttons)
            self.assertEqual(code, 400, buttons)
        code, _ = self.save([{'label': 'S', 'skill_id': 'tv_wake', 'device': 'Android TV', 'params': {}}], {'columns': 0})
        self.assertEqual(code, 400)

    test_wire_carries_look_and_ranges_never_actions = None
    test_protocol_refuses_bad_v3_shapes = None
    test_slider_press_sets_the_value_inside_the_owner_range = None
    test_switch_runs_on_or_off_action = None
    test_owner_validation_of_new_kinds = None
    test_thirty_two_controls = None


if __name__ == '__main__':
    unittest.main()
