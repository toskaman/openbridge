"""B3 remote controls (SIMULATED_VERIFIED: fake Companion mirroring RelayServer.java, fake device runners)."""
import time
import unittest

from src.fabric import relay as R
from src.fabric.contracts import DeviceObservation, Identifier, Link, now
from src.runtime.api_v2 import executor, remote_controls, router
from src.runtime.primitives import Executor
from src.runtime.remote_controls import RemoteControlError
from src.runtime.routing import RouteError
from tests.runtime.test_routing import Clock, world

KEY = R.derive_key('654321', 'rn', 'pn')


class FakeCompanion:
    """Same rules as RelayServer.java: signed commands only, stores {control_id, label}, queues presses, shows results."""
    def __init__(self, key=KEY):
        self.key, self.seen, self.controls, self.queue, self.results, self.ops = key, {}, [], [], [], []
        self.clock = time.time
        self.pending = {}                       # request_id -> fetched_at
        self.late = {}                          # request_id -> expiry, mirrored from RelayServer.java
        self.revision, self.status = 0, {}       # layout v2: applied revision (ACK) and status values
        self.full_control = False                # explicit on-device "Allow full control" toggle
        self.fail_reports = 0                    # inject transient report_result transport failures

    def expire(self):
        """Mirror RelayServer.expirePending(): the UI deadline passes, but a late answer is still shown."""
        now = self.clock()
        for rqid, fetched_at in list(self.pending.items()):
            if now - fetched_at > 20:
                self.pending.pop(rqid, None)
                self.late[rqid] = now + 60

    def press(self, control_id, request_id=None, **extra):
        rid = request_id or ('%032x' % (len(self.ops) * 7919 + int(time.time() * 1000) % 100000 + len(self.queue)))
        self.queue.append({'request_id': rid, 'control_id': control_id, 'pressed_at': int(self.clock() * 1000), **extra})
        return rid

    def __call__(self, relay, message):
        msg = R.verify(self.key, message, self.seen)
        self.ops.append(msg['op'])
        params = {}
        if msg['op'] == 'set_controls':
            self.controls = msg['params']['controls']; self.queue = []
            self.revision = msg['params'].get('revision', 0)
            self.status = {c['control_id']: c.get('value', '') for c in self.controls if c.get('kind') == 'status'}
        elif msg['op'] == 'update_status':
            self.status.update({k: v for k, v in msg['params']['values'].items() if k in self.status})   # queue untouched
        elif msg['op'] == 'get_requests':
            params, self.queue = {'requests': self.queue, 'applied_revision': self.revision, 'full_control': self.full_control}, []
            self.pending.update({r['request_id']: self.clock() for r in params['requests']})
        elif msg['op'] == 'report_result':
            if self.fail_reports:
                self.fail_reports -= 1
                raise OSError('temporary report failure')
            rqid = msg['params']['request_id']
            accepted = self.pending.pop(rqid, None) is not None
            if not accepted:
                until = self.late.pop(rqid, None)
                accepted = until is not None and self.clock() <= until
            if accepted:
                self.results.append(msg['params'])
        # The Java UI timer calls expirePending() after 20 s; late results stay accepted for 60 s.
        elif msg['op'] in ('get_status', 'discover_capabilities'):
            params = {'capabilities': ['remote_controls'], 'permissions': {}, 'full_control': self.full_control}
        t = int(time.time())
        reply = {'protocol': R.PROTOCOL, 'relay_id': msg['relay_id'], 'op': 'reply', 'params': params, 'nonce': 'r' + msg['nonce'], 'issued_at': t, 'expires_at': t + 30}
        return {**reply, 'mac': R.sign(self.key, reply)}


class RemoteControls(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.server, self.keys = world(self.clock)
        reg = self.server.fabric_registry
        w = reg.upsert([Identifier('android_serial', 'watch-1', True)], category='watch', label='SM-L310',
                       observations=[DeviceObservation('model', 'SM-L310', 'ADB', 'WIFI', now(), True)])
        reg.devices[w]['handles'] = {'WIFI': 'h-watch-1'}
        reg.link(Link('pc', w, 'WIFI', ('observe', 'read', 'control'), 'ADB:device'))
        self.server.fabric_snapshot = reg.snapshot()
        self.companion = FakeCompanion(); self.companion.clock = self.clock
        self.server.relays.enroll('r-watch', KEY, 'h-watch-1', {'capabilities': ['remote_controls'], 'permissions': {}})
        self.server.relays.relays['r-watch']['send'] = self.companion
        self.calls = []
        def fake(self_, key, params):
            self.calls.append((key, params)); return 'EXECUTED', None, None, True, {}
        ex = executor(self.server)
        ex.RUNNERS = dict(Executor.RUNNERS, device_action=fake)
        router(self.server).clock = self.clock
        self.rc = remote_controls(self.server)
        self.rc.clock = self.clock
        self.rc._ensure_thread = lambda: None          # tests drive poll_once() directly

    def grant(self, controls, consent=True):
        return self.rc.set_controls({'relay_id': 'r-watch', 'controls': controls, 'consent': consent})

    def vol_up(self):
        st = self.grant([{'label': 'TV volume +', 'skill_id': 'tv_volume_step', 'target': self.keys['tv'], 'params': {'direction': 'up'}}])
        return st['controls'][0]['control_id']

    def test_device_receives_labels_only_and_press_runs_once_with_owner_params(self):
        cid = self.vol_up()
        self.assertEqual(self.companion.controls, [{'control_id': cid, 'label': 'TV volume +'}])   # no skill, target or params on the device
        rid = self.companion.press(cid, direction='down', skill_id='pc_job')                          # injected fields are ignored
        self.assertEqual(self.rc.poll_once(), 1)
        self.assertEqual(self.calls, [(self.keys['tv'], {'action': 'key', 'args': {'key': 'volume_up'}})])
        self.assertEqual(self.companion.results[-1]['request_id'], rid)
        self.assertIn('done', self.companion.results[-1]['text'])
        self.clock.t += 2
        self.companion.press(cid, request_id=rid)                                                       # the same press re-sent
        self.rc.poll_once()
        self.assertEqual(len(self.calls), 1)
        self.assertIn('already done', self.companion.results[-1]['text'])
        self.clock.t += 2
        self.companion.press(cid)                                                                       # a new press = a new invocation
        self.rc.poll_once()
        self.assertEqual(len(self.calls), 2)
        events = [e['kind'] for e in executor(self.server).events_since(0)]
        self.assertIn('remote_request', events)

    def test_unknown_control_and_revocation(self):
        cid = self.vol_up()
        self.companion.press('ctl-000000000000')
        self.assertEqual(self.rc.poll_once(), 1)                 # fetched and explicitly refused, never silent
        self.assertEqual(self.companion.results[-1]['state'], 'REVOKED')
        self.grant([])                                                                                  # owner removes the controls
        self.assertEqual(self.companion.controls, [])
        self.assertEqual(self.rc.poll_once(), 0)                 # nothing queued, but the relay stays watched briefly
        cid2 = self.vol_up()                                     # a new grant replaces the watch
        self.companion.press(cid)
        self.assertEqual(self.rc.poll_once(), 1)                 # old grant id: refuse, do not drop
        self.assertEqual(self.companion.results[-1]['state'], 'REVOKED')
        self.assertEqual(self.calls, [])
        cid = cid2
        self.server.relays.revoke('r-watch')                                                            # relay revoked: controls die
        self.assertEqual(self.rc.poll_once(), 0)
        self.assertEqual(self.rc.state()['controls'], [])

    def test_owner_validation(self):
        with self.assertRaises(RemoteControlError):
            self.grant([{'label': 'x', 'skill_id': 'tv_volume_step', 'target': self.keys['tv'], 'params': {'direction': 'up'}}], consent=False)
        for bad in ({'label': 'x', 'skill_id': 'pc_job', 'params': {}},                                       # not a skill
                    {'label': 'x', 'skill_id': 'tv_volume_step', 'params': {'direction': 'up'}},               # target missing
                    {'label': 'x', 'skill_id': 'tv_volume_step', 'target': self.keys['tv'], 'params': {'direction': 'sideways'}},
                    {'label': '', 'skill_id': 'device_facts', 'target': self.keys['tv'], 'params': {}}):
            with self.assertRaises(RemoteControlError):
                self.grant([bad])
        self.server.relays.relays['r-watch']['capabilities'] = {'ble_scan'}
        with self.assertRaises(RemoteControlError):                                                     # old Companion without controls
            self.vol_up()

    def test_unavailable_route_is_reported_not_executed(self):
        cid = self.vol_up()
        for l in self.server.fabric_snapshot['links']:
            if l['child'] == self.keys['tv']:
                l['grants'] = ['observe']
        self.companion.press(cid)
        self.rc.poll_once()
        self.assertEqual(self.calls, [])
        self.assertIn('not allowed on this device yet', self.companion.results[-1]['text'])     # plain words, no route codes
        self.assertNotIn('_', self.companion.results[-1]['text'])
        self.assertEqual(self.rc.state()['history'][-1]['state'], 'BLOCKED')

    def test_idle_device_is_reproved_once_instead_of_refusing(self):
        from datetime import datetime, timezone
        cid = self.vol_up()
        iso = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat()
        tv = next(d for d in self.server.fabric_snapshot['devices'] if d['key'] == self.keys['tv'])
        tv['last_seen'] = iso(self.clock.t - 600)                         # idle for 10 min: the 60 s lease is stale
        asked = []

        def refresh(key, ok=True):
            asked.append(key)
            if ok:
                tv['last_seen'] = iso(self.clock.t)
            return ok
        self.server.refresh_presence = refresh
        self.companion.press(cid)
        self.rc.poll_once()
        self.assertEqual((asked, len(self.calls)), ([self.keys['tv']], 1))  # re-proved with one adb listing, then run
        self.assertIn('done', self.companion.results[-1]['text'])
        tv['last_seen'] = iso(self.clock.t - 600)
        self.server.refresh_presence = lambda key: refresh(key, ok=False)   # the device really is gone
        self.clock.t += 2
        self.companion.press(cid)
        self.rc.poll_once()
        self.assertEqual(len(self.calls), 1)
        self.assertIn('did not answer', self.companion.results[-1]['text'])

    def test_result_lines_follow_the_screen_language(self):
        cid = self.vol_up()
        self.server.relays.relays['r-watch']['language'] = 'fr'
        self.companion.press(cid)
        self.rc.poll_once()
        self.assertEqual(self.companion.results[-1]['text'], 'TV volume +: fait')
        self.clock.t += 0.1
        self.companion.press(cid)
        self.rc.poll_once()
        self.assertIn('Trop rapide', self.companion.results[-1]['text'])

    def test_rate_limit_per_control(self):
        cid = self.vol_up()
        self.companion.press(cid); self.companion.press(cid, request_id='%032x' % 99)
        self.rc.poll_once()
        self.assertEqual(len(self.calls), 1)
        self.assertIn('Too fast', self.companion.results[-1]['text'])

    def test_owner_lease_cannot_be_used_by_a_relay_actor(self):
        rt = router(self.server)
        doc = rt.skill_routes('tv_volume_step', self.keys['tv'])
        lease = rt.arm({'skill_id': 'tv_volume_step', 'target': self.keys['tv'], 'route_id': doc['selected_route_id'], 'params': {'direction': 'up'}, 'consent': True})
        body = {k: lease[k] for k in ('invocation_id', 'route_id', 'lease_id', 'graph_revision')}
        body.update(skill_id='tv_volume_step', target=self.keys['tv'], params={'direction': 'up'}, consent=True)
        with self.assertRaises(RouteError):
            rt.invoke(body, actor='relay:r-watch')
        self.assertEqual(self.calls, [])
        rt.invoke(body)                                                                                 # the owner can
        self.assertEqual(len(self.calls), 1)

    def test_protocol_bounds(self):
        with self.assertRaises(R.RelayError):
            R.command(KEY, 'r', 'set_controls', {'controls': [{'control_id': 'BAD ID', 'label': 'x'}]})
        with self.assertRaises(R.RelayError):
            R.command(KEY, 'r', 'set_controls', {'controls': [{'control_id': 'ctl-1234', 'label': 'x', 'skill_id': 'pc_job'}]})
        with self.assertRaises(R.RelayError):
            R.command(KEY, 'r', 'report_result', {'request_id': 'x', 'text': 'ok'})
        self.assertEqual(R.validate_requests({'requests': [{'request_id': 'z' * 32, 'control_id': 'ctl-a'}, {'request_id': 'a' * 32, 'control_id': 'ctl-a', 'params': {'x': 1}}]}, {'ctl-a'}),
                         [{'request_id': 'a' * 32, 'control_id': 'ctl-a'}])


if __name__ == '__main__':
    unittest.main()


class Burst(unittest.TestCase):
    setUp = RemoteControls.setUp
    grant = RemoteControls.grant
    vol_up = RemoteControls.vol_up

    def test_unusual_burst_suspends_until_regrant(self):
        cid = self.vol_up()
        for i in range(6):
            self.clock.t += 0.6
            self.companion.press(cid, request_id='%032x' % (1000 + i))
            self.rc.poll_once()
        self.assertEqual(len(self.calls), 3)                              # 4th press inside 10 s suspends the control
        self.assertIn('paused', self.companion.results[-1]['text'])
        self.assertTrue(self.rc.state()['suspended'])
        self.clock.t += 60
        self.companion.press(cid, request_id='%032x' % 2000); self.rc.poll_once()
        self.assertEqual(len(self.calls), 3)                              # still suspended: only the owner re-enables
        cid = self.vol_up()                                               # explicit re-grant
        self.companion.press(cid, request_id='%032x' % 3000); self.rc.poll_once()
        self.assertEqual(len(self.calls), 4)


class FullControl(unittest.TestCase):
    """Server-initiated invocation under the device's standing consent."""
    setUp = RemoteControls.setUp
    grant = RemoteControls.grant
    vol_up = RemoteControls.vol_up

    def test_invoke_refused_until_device_allows(self):
        cid = self.vol_up()
        with self.assertRaises(RemoteControlError) as e:
            self.rc.invoke_now('r-watch', cid)
        self.assertEqual(e.exception.status, 409)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.rc.state()['full_control']['r-watch'],
                         {'device': False, 'blocked': False, 'effective': False})

    def test_invoke_runs_once_with_same_rails(self):
        cid = self.vol_up()
        self.companion.full_control = True
        entry = self.rc.invoke_now('r-watch', cid)
        self.assertEqual(entry['state'], 'EXECUTED')
        self.assertEqual(entry['origin'], 'full_control')
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.companion.results, [])          # no phantom device result
        self.assertTrue(self.rc.state()['full_control']['r-watch']['effective'])
        self.rc.invoke_now('r-watch', cid)                    # too fast: same interval rail as presses
        self.assertEqual(len(self.calls), 1)

    def test_pc_block_overrides_device_flag(self):
        cid = self.vol_up()
        self.companion.full_control = True
        self.rc.set_full_control_block('r-watch', True)
        with self.assertRaises(RemoteControlError):
            self.rc.invoke_now('r-watch', cid)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.rc.state()['full_control']['r-watch']['effective'])
        self.rc.set_full_control_block('r-watch', False)
        self.rc.invoke_now('r-watch', cid)
        self.assertEqual(len(self.calls), 1)

    def test_press_path_unaffected_by_flag(self):
        cid = self.vol_up()
        self.companion.press(cid)                             # physical press works with the flag off
        self.assertEqual(self.rc.poll_once(), 1)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.rc.state()['history'][-1]['origin'], 'press')


class ReviewFailures(unittest.TestCase):
    """Codex review of PR #54 (head 581825a): each test failed on that head."""
    setUp = RemoteControls.setUp
    grant = RemoteControls.grant
    vol_up = RemoteControls.vol_up

    def test_revocation_during_inflight_get_requests_never_dispatches(self):
        cid = self.vol_up()
        self.companion.press(cid, request_id='%032x' % 1)
        real = self.companion.__call__
        def revoke_mid_flight(relay, message):
            reply = real(relay, message)
            if R.verify(KEY, message, {})['op'] == 'get_requests':
                self.rc.grants.pop('r-watch', None)            # owner revokes while the reply is on the wire
            return reply
        self.server.relays.relays['r-watch']['send'] = revoke_mid_flight
        self.rc.poll_once()
        self.assertEqual(self.calls, [])

    def test_regrant_with_same_definition_does_not_honour_old_requests(self):
        cid = self.vol_up()
        self.grant([])
        cid2 = self.vol_up()                                   # identical control re-granted
        self.assertNotEqual(cid, cid2)                         # new generation, new id on the device
        self.companion.queue.append({'request_id': '%032x' % 7, 'control_id': cid, 'pressed_at': int(self.clock.t * 1000)})
        self.rc.poll_once()
        self.assertEqual(self.calls, [])

    def test_close_stops_poller_and_late_dispatch(self):
        import threading
        cid = self.vol_up()
        gate, entered = threading.Event(), threading.Event()
        real = self.companion.__call__
        def slow(relay, message):
            if R.verify(KEY, dict(message), {})['op'] == 'get_requests':
                entered.set(); gate.wait(5)
            return real(relay, message)
        self.server.relays.relays['r-watch']['send'] = slow
        self.companion.press(cid, request_id='%032x' % 2)
        t = threading.Thread(target=self.rc.poll_once); t.start()
        entered.wait(5)
        self.rc.close()                                        # server shutting down while the fetch is pending
        gate.set(); t.join(5)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.rc.state()['controls'], [])

    def test_stale_or_future_request_is_refused(self):
        cid = self.vol_up()
        now_ms = int(self.clock.t * 1000)
        self.companion.queue.append({'request_id': '%032x' % 3, 'control_id': cid, 'pressed_at': now_ms - 120_000})
        self.companion.queue.append({'request_id': '%032x' % 4, 'control_id': cid, 'pressed_at': now_ms + 120_000})
        self.rc.poll_once()
        self.assertEqual(self.calls, [])
        self.assertEqual([h['state'] for h in self.rc.state()['history']], ['EXPIRED', 'EXPIRED'])

    def test_repair_with_new_key_invalidates_controls(self):
        cid = self.vol_up()
        k2 = R.derive_key('111111', 'a', 'b')                  # owner re-paired the watch: new key on both sides
        self.server.relays.enroll('r-watch', k2, 'h-watch-1', {'capabilities': ['remote_controls'], 'permissions': {}})
        self.companion.key = k2
        self.server.relays.relays['r-watch']['send'] = self.companion
        self.companion.press(cid, request_id='%032x' % 5)
        self.rc.poll_once()
        self.assertEqual(self.calls, [])

    def test_evidence_chain_is_recorded(self):
        cid = self.vol_up()
        self.companion.queue.append({'request_id': '%032x' % 6, 'control_id': cid, 'pressed_at': int(self.clock.t * 1000), 'seq': 41,
                                     'gesture': 'long_press', 'touch': {'tool': 1, 'pressure': 0.5, 'size': 0.1}})
        self.rc.poll_once()
        h = self.rc.state()['history'][-1]
        self.assertEqual((h['seq'], h['gesture'], h['touch']['tool']), (41, 'long_press', 1))
        self.assertTrue(h['invocation_id'].startswith('inv-')); self.assertTrue(h['transaction_id'].startswith('tx-'))


class Shutdown(unittest.TestCase):
    def test_server_close_stops_remote_controls(self):
        import tempfile
        from src.server import create_server
        from src.fabric.session import SessionJournal
        s = create_server(0, fabric_salt=b's', session_journal=SessionJournal(tempfile.mkdtemp() + '/s.json'))
        rc = remote_controls(s)
        s.server_close()
        self.assertTrue(rc.state()['closed'])
        with self.assertRaises(RemoteControlError):
            rc.set_controls({'relay_id': 'x', 'controls': [], 'consent': True})


class PendingAck(unittest.TestCase):
    setUp = RemoteControls.setUp
    grant = RemoteControls.grant
    vol_up = RemoteControls.vol_up

    def test_every_fetched_request_is_acknowledged_whatever_the_outcome(self):
        cid = self.vol_up()
        now_ms = int(self.clock.t * 1000)
        self.companion.queue += [{'request_id': '%032x' % 1, 'control_id': cid, 'pressed_at': now_ms},
                                 {'request_id': '%032x' % 2, 'control_id': cid, 'pressed_at': now_ms - 600_000}]   # executed + expired
        self.rc.poll_once()
        self.assertEqual(self.companion.pending, {})
        self.assertEqual(len(self.companion.results), 2)

    def test_closed_pc_leaves_request_pending_for_the_device_timeout(self):
        cid = self.vol_up()
        self.companion.press(cid, request_id='%032x' % 3)
        real = self.companion.__call__
        def close_after_fetch(relay, message):
            reply = real(relay, message)
            if R.verify(self.companion.key, dict(message), {})['op'] == 'get_requests':
                self.rc.close()
            return reply
        self.server.relays.relays['r-watch']['send'] = close_after_fetch
        self.rc.poll_once()
        self.assertEqual(self.calls, [])
        self.assertIn('%032x' % 3, self.companion.pending)   # device shows "Not confirmed" after 20 s; never re-sent


class PressConfirmationRegression(unittest.TestCase):
    """Five presses at the relay boundary: each success line reaches the phone and each outcome is in PC history."""
    setUp = RemoteControls.setUp
    grant = RemoteControls.grant
    vol_up = RemoteControls.vol_up

    def test_five_presses_confirm_on_device_and_in_pc_history(self):
        cid = self.vol_up()
        rids = ['%032x' % (0x500 + i) for i in range(5)]
        for i, rid in enumerate(rids):
            self.clock.t += 11                    # one press per burst window, well inside REQUEST_TTL_S
            if i == 2:
                self.companion.fail_reports = 1   # the third answer is lost on the wire and must be retried
            self.companion.press(cid, request_id=rid)
            self.assertEqual(self.rc.poll_once(), 1)

        history = self.rc.state()['history']
        self.assertEqual([h['state'] for h in history], ['EXECUTED'] * 5)
        self.assertEqual({h['request_id'] for h in history}, set(rids))
        self.assertEqual(len(self.companion.results), 5)          # five success lines on the phone
        self.assertEqual(len(self.calls), 5)                      # and exactly five executions
        self.assertEqual({r['request_id'] for r in self.companion.results}, set(rids))
        for result in self.companion.results:
            self.assertEqual(result['state'], 'EXECUTED')
            self.assertIn('done', result['text'])

    def test_stale_press_on_fresh_server_after_empty_grant_is_refused(self):
        # No previous local grant: a server restart still must watch a screen that may hold old buttons.
        self.grant([])
        rid = '%032x' % 0x77c
        self.companion.press('ctl-000000000000', request_id=rid)
        self.assertEqual(self.rc.poll_once(), 1)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.rc.state()['history'][-1]['state'], 'REVOKED')
        self.assertEqual(self.companion.results[-1]['state'], 'REVOKED')

    def test_stale_press_after_all_controls_revoked_is_refused_and_recorded(self):
        cid = self.vol_up()
        rid = '%032x' % 0x779
        self.grant([])                                           # every control is revoked
        self.companion.press(cid, request_id=rid)                # stale on-device button from the old layout
        self.assertEqual(self.rc.poll_once(), 1)                 # still fetched, not silently lost
        self.assertEqual(self.calls, [])                         # never dispatched
        self.assertEqual(self.rc.state()['history'][-1]['state'], 'REVOKED')
        self.assertEqual(self.companion.results[-1]['request_id'], rid)
        self.assertEqual(self.companion.results[-1]['state'], 'REVOKED')

    def test_failed_revoke_push_keeps_watch_for_stale_presses(self):
        cid = self.vol_up()
        real = self.server.relays.relays['r-watch']['send']
        def fail_once(relay, message):
            self.server.relays.relays['r-watch']['send'] = real
            raise OSError('link down during revoke')
        self.server.relays.relays['r-watch']['send'] = fail_once
        with self.assertRaises(R.RelayError):
            self.grant([])                                       # the empty push never lands
        self.clock.t += 6                                         # reconnect probe
        rid = '%032x' % 0x77d
        self.companion.press(cid, request_id=rid)
        self.assertEqual(self.rc.poll_once(), 1)                  # still fetched and refused
        self.assertEqual(self.calls, [])
        self.assertEqual(self.rc.state()['history'][-1]['state'], 'REVOKED')
        self.assertEqual(self.companion.results[-1]['state'], 'REVOKED')

    def test_queued_result_still_drains_after_all_controls_are_revoked(self):
        cid = self.vol_up()
        rid = '%032x' % 0x77a
        self.companion.fail_reports = 1                           # the first answer is lost
        self.companion.press(cid, request_id=rid)
        self.assertEqual(self.rc.poll_once(), 1)
        self.assertEqual(self.rc.state()['history'][-1]['state'], 'EXECUTED')
        self.grant([])                                           # and then the owner revokes everything
        self.clock.t += 6                                         # past the reconnect probe after the failed report
        self.assertEqual(self.rc.poll_once(), 0)                  # no new press, but the outbox is flushed
        self.assertEqual(self.companion.results[-1]['request_id'], rid)
        self.assertEqual(self.companion.results[-1]['state'], 'EXECUTED')
        self.assertEqual(len(self.companion.results), 1)

    def test_late_success_after_phone_timeout_is_still_shown(self):
        cid = self.vol_up()
        rid = '%032x' % 0x77b
        self.companion.fail_reports = 1
        self.companion.press(cid, request_id=rid)
        self.assertEqual(self.rc.poll_once(), 1)
        self.assertEqual(self.companion.results, [])              # the first answer was lost
        self.clock.t += 25                                        # the phone's 20 s deadline passes
        self.companion.expire()
        self.clock.t += 6                                         # reconnect probe, then the outbox retry
        self.assertEqual(self.rc.poll_once(), 0)                  # no new press, but the answer is flushed
        self.assertEqual(self.companion.results[-1]['request_id'], rid)
        self.assertEqual(self.companion.results[-1]['state'], 'EXECUTED')

    def test_success_is_sent_before_optional_status_side_effects(self):
        cid = self.vol_up()
        rid = '%032x' % 0x778
        seen = []
        def status(*args, **kwargs):
            seen.append(any(r['request_id'] == rid for r in self.companion.results))
        self.rc._update_status = status
        self.companion.press(cid, request_id=rid)
        self.assertEqual(self.rc.poll_once(), 1)
        self.assertEqual(seen, [True])          # the phone already has the success line

    def test_unexpected_dispatch_error_still_acks_and_records(self):
        cid = self.vol_up()
        rid = '%032x' % 0x777
        def boom(*args, **kwargs):
            raise RuntimeError('simulated dispatch bug')
        self.rc._dispatch = boom
        self.companion.press(cid, request_id=rid)
        self.assertEqual(self.rc.poll_once(), 1)
        self.assertEqual(self.rc.state()['history'][-1]['state'], 'FAILED')
        self.assertEqual(self.companion.results[-1]['request_id'], rid)
        self.assertEqual(self.companion.results[-1]['state'], 'FAILED')
        self.assertIn('nothing was confirmed', self.companion.results[-1]['text'])


def _test_offline_relay_is_reprobed_and_queued_press_runs(self):
    # Hardware finding (TV, 29 Oct): one failed poll during a Companion restart left the relay offline forever.
    cid = self.vol_up()
    real = self.companion.__call__
    down = {'on': True}
    def flaky(relay, message):
        if down['on']:
            raise OSError('connection refused')
        return real(relay, message)
    self.server.relays.relays['r-watch']['send'] = flaky
    self.rc.poll_once()                                   # fails: relay marked offline
    self.assertFalse(self.server.relays.relays['r-watch']['online'])
    down['on'] = False
    self.companion.press(cid)
    self.clock.t += 1
    self.assertEqual(self.rc.poll_once(), 0)              # within the probe interval: not yet
    self.clock.t += 5
    self.assertEqual(self.rc.poll_once(), 1)              # re-probed, back online, press processed
    self.assertTrue(self.server.relays.relays['r-watch']['online'])
    self.assertEqual(len(self.calls), 1)


RemoteControls.test_offline_relay_is_reprobed_and_queued_press_runs = _test_offline_relay_is_reprobed_and_queued_press_runs


def _test_full_control_revoked_midflight_is_not_executed(self):
    # §3.2: the owner turns full control OFF on the device after invoke_now's
    # pre-check but before dispatch. Point-of-dispatch must recheck and refuse.
    cid = self.vol_up()
    self.companion.full_control = True
    real = self.companion.__call__
    seen = {'n': 0}

    def flip(relay, message):
        out = real(relay, message)
        seen['n'] += 1
        if seen['n'] == 1:
            self.companion.full_control = False
        return out

    self.server.relays.relays['r-watch']['send'] = flip
    entry = self.rc.invoke_now('r-watch', cid)
    self.assertEqual(entry['state'], 'REVOKED')
    self.assertEqual(self.calls, [])


def _test_concurrent_presses_keep_exact_burst_accounting(self):
    # §3.2: burst counters are read-modify-write shared state; concurrent
    # dispatches must not lose updates. Forced thread switches make the
    # pre-fix race deterministic; the locked fix keeps exact counts.
    import sys
    import threading
    cid = self.vol_up()
    old_interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        def hammer(k):
            for i in range(50):
                self.rc.process('r-watch', {'control_id': cid, 'request_id': 't%d-%d' % (k, i),
                                            'pressed_at': int(self.clock() * 1000), 'gesture': 'press'})

        ts = [threading.Thread(target=hammer, args=(k,)) for k in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
    finally:
        sys.setswitchinterval(old_interval)
    self.assertEqual(len(self.rc._recent[('r-watch', cid)]), 400)


RemoteControls.test_full_control_revoked_midflight_is_not_executed = _test_full_control_revoked_midflight_is_not_executed
RemoteControls.test_concurrent_presses_keep_exact_burst_accounting = _test_concurrent_presses_keep_exact_burst_accounting


def _test_resent_press_after_router_restart_is_refused_without_reexecution(self):
    # §3.4/§3.5: the invocation journal outlives the process; a press the device
    # re-reports after a restart is a duplicate, never re-executed.
    from src.runtime.routing import Router
    cid = self.vol_up()
    rid = self.companion.press(cid)
    self.assertEqual(self.rc.poll_once(), 1)
    self.assertEqual(len(self.calls), 1)
    self.server.skill_router = Router(self.server)      # restart: fresh memory, same journal file
    self.server.skill_router.clock = self.clock
    self.clock.t += 2
    self.companion.press(cid, request_id=rid)
    self.rc.poll_once()
    self.assertEqual(len(self.calls), 1)
    self.assertIn('already done', self.companion.results[-1]['text'])


def _test_press_interrupted_by_crash_gets_honest_uncertain_outcome(self):
    # §3.5: an EXECUTING journal row with no DONE (crash between claim and finish) must not
    # report success; the device gets an honest UNCERTAIN and the owner presses again.
    import time as _time
    from src.runtime.routing import Router
    from src.runtime.state_store import StateStore
    cid = self.vol_up()
    rid = '%032x' % 4242
    StateStore.for_server(self.server).claim_invocation('relay:r-watch', 'inv-' + rid, _time.time())
    self.server.skill_router = Router(self.server)
    self.server.skill_router.clock = self.clock
    self.companion.press(cid, request_id=rid)
    self.rc.poll_once()
    self.assertEqual(self.calls, [])
    self.assertEqual(self.rc.history[-1]['state'], 'UNCERTAIN')


RemoteControls.test_resent_press_after_router_restart_is_refused_without_reexecution = _test_resent_press_after_router_restart_is_refused_without_reexecution
RemoteControls.test_press_interrupted_by_crash_gets_honest_uncertain_outcome = _test_press_interrupted_by_crash_gets_honest_uncertain_outcome


class PressHistoryTest(unittest.TestCase):
    def test_filters_by_control(self):
        from unittest import mock
        from src.runtime.remote_controls import RemoteControls as RC
        rc = RC(mock.Mock())
        rc.history.extend([
            {'control_id': 'a', 'request_id': 'r1'},
            {'control_id': 'b', 'request_id': 'r2'},
            {'control_id': 'a', 'request_id': 'r3'}])
        self.assertEqual([e['request_id'] for e in rc.press_history('a')],
                         ['r1', 'r3'])
        self.assertEqual(rc.press_history('zzz'), [])
