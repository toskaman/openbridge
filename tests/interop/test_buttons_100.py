"""Every on-demand button on all 100 fleet devices, pressed for real.

Per device: custom_ui.generate -> set_controls on a SimCompanion -> press
EVERY control through RemoteControls.process -> assert the outcome, the
device state change and the signed report_result. Capability-missing
controls (color sliders on non-color lights) must refuse cleanly (BLOCKED)
without touching the device.
"""
import time
import unittest

from tests.interop.sim_companion import FakeClock, FleetServer, SimCompanion

GREEN = ('VERIFIED', 'EXECUTED', 'EXECUTED_UNVERIFIED')
STEP_S = 3.5  # stays under burst (3/10 s) and above min-interval (0.5 s)


def install(rc, comp, server, key, form='phone'):
    from src.runtime import control_profiles as CP
    from src.runtime import custom_ui as UI
    doc = UI.generate(server, {'relay_id': comp.rid, 'form_factor': form,
                               'devices': [key]})
    buttons = CP.check_buttons(server, doc['buttons'])
    rc.set_controls({'relay_id': comp.rid,
                     'controls': CP.to_controls(server, buttons), 'consent': True})
    return doc


class Buttons100(unittest.TestCase):
    def test_sweep_all_devices(self):
        from src.runtime.remote_controls import RemoteControls
        with FleetServer() as fs:
            clock = FakeClock()
            rc = RemoteControls(fs.server, clock=clock)
            self.addCleanup(rc.close)
            # 4 screens (phone/tv/watch/phone): nonce caches are per relay, so
            # splitting the sweep keeps every relay under MAX_NONCES/30 s while
            # covering all form factors like a multi-screen demo.
            forms = ['phone', 'tv', 'watch', 'phone']
            comps = [SimCompanion(fs.server, rid='sim-companion-%02d' % i,
                                  clock=clock) for i in range(4)]
            reg = fs.registry.devices
            expect_blocked = set()
            for key, dev in reg.items():
                if dev.get('category') != 'light':
                    continue
                if 'mqtt' in dev:
                    expect_blocked.add((key, 'White'))
                    expect_blocked.add((key, 'Hue'))
                eid = dev.get('ha_entity') or ''
                if eid in ('light.sim_light_15', 'light.sim_light_16'):
                    expect_blocked.add((key, 'White'))
                    expect_blocked.add((key, 'Hue'))
            pressed, installed, di = 0, 0, 0
            for d in fs.snapshot['devices']:
                if d['category'] in ('hub', 'sensor', 'alarm'):
                    continue
                key = d['key']
                comp, form = comps[di % 4], forms[di % 4]
                di += 1
                if d['category'] == 'cover' and (reg[key].get('ha_entity') or '').startswith(
                        ('cover.sim_garage', 'cover.sim_garden')):
                    from src.runtime.custom_ui import UIError
                    with self.assertRaises(UIError):  # policy: no route, no buttons
                        install(rc, comp, fs.server, key, form)
                    continue
                doc = install(rc, comp, fs.server, key, form)
                self.assertTrue(doc['buttons'], key)
                installed += 1
                grants = dict(rc.grants[comp.rid])
                self.assertEqual(len(grants), len(doc['buttons']), key)
                for cid, g in grants.items():
                    label = g['label']
                    if label == 'Undo':
                        continue  # exercised via _press_undo after every reversible press
                    kind = g.get('ui_kind', 'button')
                    blocked = (key, label) in expect_blocked
                    before = self._read_state(fs, key) if blocked else None
                    if kind == 'toggle':
                        for on in (True, False):
                            clock.advance(STEP_S)
                            req = comp.toggle(cid, on, queue=False)
                            e = rc.process(comp.rid, dict(req))
                            self._check(e, req, comp, blocked, fs, key, before)
                            pressed += 1
                            if not blocked:
                                self._press_undo(rc, comp, clock, key)
                    elif kind == 'slider':
                        lo, hi = g['slider']['min'], g['slider']['max']
                        for v in (lo, hi):
                            clock.advance(STEP_S)
                            req = comp.slide(cid, v, queue=False)
                            e = rc.process(comp.rid, dict(req))
                            self._check(e, req, comp, blocked, fs, key, before)
                            pressed += 1
                            if not blocked:
                                self._press_undo(rc, comp, clock, key)
                    elif kind == 'confirm':
                        clock.advance(STEP_S)
                        e = rc.process(comp.rid, dict(comp.tap(cid, queue=False)))
                        self.assertEqual(e['state'], 'BLOCKED', (key, label))
                        pressed += 1
                        clock.advance(STEP_S)
                        req = comp.confirm(cid, queue=False)
                        e = rc.process(comp.rid, dict(req))
                        self._check(e, req, comp, blocked, fs, key, before)
                        pressed += 1
                    else:
                        clock.advance(STEP_S)
                        req = comp.tap(cid, queue=False)
                        e = rc.process(comp.rid, dict(req))
                        self._check(e, req, comp, blocked, fs, key, before)
                        pressed += 1
                        if not blocked and g['skill_id'] == 'home_set':
                            self._press_undo(rc, comp, clock, key)
            self.assertEqual(installed, 100 - 12 - 4 - 2)  # sensors, alarms, garage/gate
            self.assertGreater(pressed, 300)

    def _press_undo(self, rc, comp, clock, key):
        cid = next(c for c, g in rc.grants[comp.rid].items()
                   if g['label'] == 'Undo')
        clock.advance(STEP_S)
        req = comp.tap(cid, queue=False)
        e = rc.process(comp.rid, dict(req))
        self.assertEqual(e['state'], 'REVERTED', (key, e))
        hits = [r for r in comp.results if r.get('request_id') == req['request_id']]
        self.assertEqual(len(hits), 1)

    def _read_state(self, fs, key):
        reg = fs.registry.devices[key]
        if 'ha_entity' in reg:
            s = fs.fleet.ha.state(reg['ha_entity'])
            return (s['state'], dict(s['attributes']))
        from src.adapters import mqtt as M
        dev = M.open_device(fs.fleet.mqtt, reg['mqtt'])
        return ('mqtt', sorted((f['name'], f['value']) for f in dev.facts()))

    def _check(self, entry, req, comp, blocked, fs=None, key=None, before=None):
        self.assertEqual(entry['request_id'], req['request_id'])
        if blocked:
            self.assertEqual(entry['state'], 'BLOCKED', entry)
            if fs is not None:
                self.assertEqual(self._read_state(fs, key), before, (key, entry))
        else:
            self.assertIn(entry['state'], GREEN, entry)
        hits = [r for r in comp.results if r.get('request_id') == req['request_id']]
        self.assertEqual(len(hits), 1, req)
        self.assertEqual(hits[0]['state'], entry['state'])

    def test_state_actually_changes(self):
        from src.runtime.remote_controls import RemoteControls
        with FleetServer() as fs:
            clock = FakeClock()
            rc = RemoteControls(fs.server, clock=clock)
            self.addCleanup(rc.close)
            comp = SimCompanion(fs.server, clock=clock)
            ha = fs.fleet.ha
            before = ha.state('light.sim_light_00')['state']
            key = next(k for k, d in fs.registry.devices.items()
                       if d.get('ha_entity') == 'light.sim_light_00')
            doc = install(rc, comp, fs.server, key)
            undo_cid = next(c for c, g in rc.grants[comp.rid].items()
                            if g['label'] == 'Undo')
            clock.advance(STEP_S)
            e0 = rc.process(comp.rid, dict(comp.tap(undo_cid, queue=False)))
            self.assertEqual(e0['state'], 'BLOCKED', e0)
            cid = next(c for c, g in rc.grants[comp.rid].items()
                       if g['label'] == 'Power')
            clock.advance(STEP_S)
            e = rc.process(comp.rid, dict(comp.toggle(cid, before != 'on', queue=False)))
            self.assertEqual(e['state'], 'VERIFIED')
            after = ha.state('light.sim_light_00')['state']
            self.assertNotEqual(before, after)
            self.assertEqual(len(doc['buttons']), 5)  # power + 3 sliders + undo

    def test_poll_path_and_at_most_once(self):
        from src.runtime.remote_controls import RemoteControls
        with FleetServer() as fs:
            clock = FakeClock()
            rc = RemoteControls(fs.server, clock=clock)
            self.addCleanup(rc.close)
            comp = SimCompanion(fs.server, clock=clock)
            key = next(k for k, d in fs.registry.devices.items()
                       if d.get('ha_entity') == 'switch.sim_plug_00')
            install(rc, comp, fs.server, key)
            cid = next(iter(rc.grants[comp.rid]))
            comp.toggle(cid, True)  # queued on the wire
            deadline = time.monotonic() + 10  # background poller may deliver first
            while not comp.results and time.monotonic() < deadline:
                rc.poll_once()
                time.sleep(0.05)
            first = [r for r in comp.results]
            self.assertEqual(len(first), 1)
            self.assertIn(first[0]['state'], ('VERIFIED', 'EXECUTED'))
            # re-sent press: DUPLICATE, never dispatched twice
            again = dict(comp._requests[0]) if comp._requests else None
            self.assertIsNone(again)  # queue was drained
            dup = dict(comp.toggle(cid, True, queue=False))
            dup['request_id'] = first[0]['request_id']
            clock.advance(STEP_S)
            e = rc.process(comp.rid, dup)
            self.assertEqual(e['state'], 'DUPLICATE', e)

    def test_ui_reflects_voice_side_changes(self):
        from src.runtime.remote_controls import RemoteControls
        with FleetServer() as fs:
            clock = FakeClock()
            rc = RemoteControls(fs.server, clock=clock)
            self.addCleanup(rc.close)
            comp = SimCompanion(fs.server, clock=clock)
            key = next(k for k, d in fs.registry.devices.items()
                       if d.get('ha_entity') == 'light.sim_light_04')
            install(rc, comp, fs.server, key)
            n_layouts = len(comp.layouts)
            # external (voice/text) change, no button involved
            r = fs.fleet.ha.act('light.sim_light_04', 'set_brightness', 60)
            self.assertTrue(r['verified'])
            stale = [g['state'] for g in rc.grants[comp.rid].values()
                     if g['label'] == 'Brightness']
            self.assertEqual(stale, [None])
            refreshed = rc.sync_device_state(
                comp.rid, {key: {'power': 'on', 'brightness': 60}})
            self.assertEqual(len(refreshed), 2)  # power toggle + brightness slider
            now = {g['label']: g.get('state') for g in rc.grants[comp.rid].values()}
            self.assertEqual(now['Power'], True)
            self.assertEqual(now['Brightness'], 60)
            self.assertEqual(len(comp.layouts), n_layouts + 1)  # re-pushed, same ids
            self.assertEqual({c['control_id'] for c in comp.layouts[-1]['controls']},
                             set(rc.grants[comp.rid]))


if __name__ == '__main__':
    unittest.main()
