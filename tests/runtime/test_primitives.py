"""Executor reliability scenarios (SIMULATED_VERIFIED: fakes stand in for devices; no physical claim)."""
import json
import tempfile
import threading
import time
import unittest
import urllib.request
from types import SimpleNamespace

from src.core.agent import AgentBlocked
from src.fabric.contracts import Identifier, Link
from src.fabric.registry import Registry
from src.fabric.relay import RelayError
from src.fabric.session import SessionJournal
from src.runtime import primitives
from src.runtime.primitives import Executor, PRIMITIVES, validate, PrimitiveError
from src.runtime.contract import ReversibilityClass


class FakeAndroid:
    def __init__(self):
        self._handles = {'SERIAL1': 'h1'}
        self.identity = 'id-1'
        self.runs = []

    def stable_identifier(self, handle, salt):
        return self.identity if handle in self._handles.values() else None

    def discover(self):
        return {'devices': []}

    def _run(self, args, max_bytes=131072):
        self.runs.append(args)
        if args[3:] == ['cat', '/proc/uptime']:
            return '3600 1'
        raise ValueError('no')


class FakeAgent:
    def __init__(self):
        self.mode = 'ok'
        self.plans = {'p1': {'handle': 'h1'}, 'p2': {'handle': 'other'}}
        self.hang_started = threading.Event()
        self.hang_done = threading.Event()

    def _get(self, pid):
        if pid not in self.plans:
            raise AgentBlocked('Unknown or expired plan')
        return self.plans[pid]

    def execute(self, pid, consent):
        if self.mode == 'unplug':
            raise OSError('adb: device not found')          # USB pulled during the write
        if self.mode == 'readback':
            raise AgentBlocked('Independent read-back failed')
        if self.mode == 'hang':
            self.hang_started.set()
            time.sleep(1.5)
            self.hang_done.set()
        return {'state': 'VERIFIED', 'before_code': 1, 'observed_code': 3, 'verified': True, 'package': 'x'}

    def undo(self, pid):
        if self.mode == 'inexact':
            raise AgentBlocked('Exact restoration not verified')
        return {'restored_code': 1, 'exact': True}


def ctx(tmp):
    reg = Registry()
    key = reg.upsert([Identifier('android_serial', 'id-1', True)], category='phone', label='Phone')
    reg.devices[key]['handles'] = {'USB': 'h1'}
    reg.link(Link('pc', key, 'USB', ('read', 'control'), 'ADB:device'))
    relays = SimpleNamespace(relays={'r1': {'device_key': 'h1', 'permissions': {}, 'online': True}}, revoked=[])
    relays.revoke = lambda rid: (relays.revoked.append(rid), relays.relays.pop(rid, None))
    c = SimpleNamespace(fabric_registry=reg, fabric_salt=b's', android=FakeAndroid(), relays=relays, agent=FakeAgent(),
                        session_journal=SessionJournal(tmp + '/s.json'), fabric_lock=threading.Lock(),
                        fabric_adapters=lambda providers=None: {}, fabric_snapshot=reg.snapshot())
    c.relay_action = lambda path, body: {'providers': {'relay': {'devices': 4}}}
    return c, key


class Registry_(unittest.TestCase):
    def test_every_primitive_is_complete(self):
        for p in PRIMITIVES.values():
            self.assertTrue(p.input_schema and p.verification and p.errors and p.timeout_s > 0, p.primitive_id)
            self.assertIn(p.reversibility, {r.value for r in ReversibilityClass})
            self.assertIn(p.concurrency, ('single-per-device', 'single-global', 'parallel'))
            if p.inverse:
                self.assertIn(p.inverse, PRIMITIVES)
            if p.reversibility != 'NONE':
                self.assertTrue(p.requires_consent, p.primitive_id)
            self.assertIn(p.primitive_id, Executor.RUNNERS)

    def test_schema_is_strict(self):
        s = PRIMITIVES['relay_ble_scan'].input_schema
        validate(s, {'relay_id': 'r', 'seconds': 15})
        for bad in ({'relay_id': 'r', 'seconds': 16}, {'relay_id': 'r', 'seconds': True}, {}, {'relay_id': 'r', 'cmd': 'rm -rf'}):
            with self.assertRaises(PrimitiveError):
                validate(s, bad)


class Reliability(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.c, self.key = ctx(self.tmp)
        self.ex = Executor(self.c)

    def run_(self, pid, params=None, consent=True, key=None):
        return self.ex.execute(pid, key or self.key, params or {}, consent)

    def test_unknown_primitive_and_free_form_refused(self):
        self.assertEqual(self.run_('adb_shell', {'cmd': 'reboot'})['state'], 'BLOCKED')
        self.assertIn('UNEXPECTED', self.run_('read_facts', {'cmd': 'x'})['errors'][0].upper())

    def test_consent_required_for_writes(self):
        r = self.run_('android_optional_app_state', {'plan_id': 'p1'}, consent=False)
        self.assertEqual(r['state'], 'BLOCKED'); self.assertIn('CONSENT_REQUIRED', r['errors'][0])

    def test_success_is_verified_with_before_after(self):
        r = self.run_('android_optional_app_state', {'plan_id': 'p1'})
        self.assertEqual((r['state'], r['before'], r['after'], r['verified']), ('VERIFIED', 1, 3, True))
        self.assertTrue(self.run_('undo_transaction', {'plan_id': 'p1'})['verified'])

    def test_usb_unplugged_during_write(self):
        self.c.agent.mode = 'unplug'
        r = self.run_('android_optional_app_state', {'plan_id': 'p1'})
        self.assertEqual(r['state'], 'FAILED'); self.assertFalse(r['verified'])
        self.assertIn(r['transaction_id'], primitives.to_json(self.ex.recovery())['pending_transactions'])

    def test_inconsistent_readback(self):
        self.c.agent.mode = 'readback'
        r = self.run_('android_optional_app_state', {'plan_id': 'p1'})
        self.assertEqual(r['state'], 'BLOCKED'); self.assertFalse(r['verified']); self.assertIn('read-back', r['errors'][0])

    def test_inexact_undo_never_reported_verified(self):
        self.c.agent.mode = 'inexact'
        r = self.run_('undo_transaction', {'plan_id': 'p1'})
        self.assertFalse(r['verified']); self.assertIn('RESTORE_NOT_EXACT', r['errors'][0])

    def test_device_replaced_under_same_link(self):
        self.c.android.identity = 'id-2'
        r = self.run_('android_optional_app_state', {'plan_id': 'p1'})
        self.assertIn('IDENTITY_CHANGED', r['errors'][0])

    def test_tv_off_or_unauthorized(self):
        self.c.android.identity = None
        self.assertIn('DEVICE_UNAVAILABLE', self.run_('read_facts')['errors'][0])
        self.c.android._handles = {}
        self.assertIn('DEVICE_UNAVAILABLE', self.run_('read_facts')['errors'][0])

    def test_reattach_by_identity_after_reconnect(self):
        self.c.android._handles = {'SERIAL1': 'h9'}          # same device, new ADB handle
        self.assertEqual(self.run_('read_facts')['state'], 'VERIFIED')
        self.assertEqual(self.c.fabric_registry.devices[self.key]['handles']['USB'], 'h9')
        self.c.android.identity = 'id-other'
        self.c.android._handles = {'SERIAL2': 'h10'}         # a different device must never be adopted
        self.assertIn('DEVICE_UNAVAILABLE', self.run_('read_facts')['errors'][0])

    def test_link_lost_during_reads_is_partial(self):
        a = self.c.android
        orig = a._run
        def drop(args, **kw):
            a._handles = {}
            raise ValueError('device offline')
        a._run = drop
        r = self.run_('read_facts')
        self.assertEqual((r['state'], r['verified'], r['result']['lost_link']), ('PARTIAL', False, True))
        self.assertNotIn(r['transaction_id'], primitives.to_json(self.ex.recovery())['pending_transactions'])

    def test_plan_for_other_device_refused(self):
        self.assertIn('PLAN_DEVICE_MISMATCH', self.run_('android_optional_app_state', {'plan_id': 'p2'})['errors'][0])

    def test_read_facts_uses_allowlist_only(self):
        r = self.run_('read_facts')
        self.assertEqual(r['state'], 'VERIFIED')
        names = {f['name'] for f in r['result']['facts']}
        self.assertIn('uptime', names)
        for args in self.c.android.runs:
            self.assertIn(tuple(args[3:]), primitives.diagnostics.ANDROID_READS)

    def test_concurrent_requests_on_same_device(self):
        self.c.agent.mode = 'hang'
        out = []
        t = threading.Thread(target=lambda: out.append(self.run_('android_optional_app_state', {'plan_id': 'p1'})))
        t.start()
        self.assertTrue(self.c.agent.hang_started.wait(timeout=5), 'hanging write never started')
        second = self.run_('read_facts')
        t.join()
        self.assertIn('CONCURRENT', second['errors'][0])
        self.assertEqual(out[0]['state'], 'VERIFIED')

    def test_timeout_is_unknown_and_keeps_lock(self):
        self.c.agent.mode = 'hang'
        old = PRIMITIVES['android_optional_app_state']
        PRIMITIVES['android_optional_app_state'] = old.__class__(**{**old.__dict__, 'timeout_s': 0.3})
        try:
            r = self.run_('android_optional_app_state', {'plan_id': 'p1'})
            self.assertEqual(r['state'], 'UNKNOWN_TIMEOUT'); self.assertFalse(r['verified'])
            self.assertIn('CONCURRENT', self.run_('read_facts')['errors'][0])   # unfinished write still owns the device
            self.assertTrue(self.c.agent.hang_done.wait(timeout=5), 'hanging write never finished')
            self.assertEqual(self.run_('read_facts')['state'], 'VERIFIED')
        finally:
            PRIMITIVES['android_optional_app_state'] = old

    def test_relay_disappears_and_revocation(self):
        self.assertEqual(self.run_('relay_ble_scan', {'relay_id': 'r1', 'seconds': 5})['result']['advertisers'], 4)
        def gone(path, body):
            raise RelayError('Relay unreachable: TimeoutError')
        self.c.relay_action = gone
        self.assertIn('RELAY_UNAVAILABLE', self.run_('relay_ble_scan', {'relay_id': 'r1'})['errors'][0])
        self.assertTrue(self.run_('relay_revoke', {'relay_id': 'r1'})['verified'])
        self.assertIn('RELAY_UNAVAILABLE', self.run_('relay_ble_scan', {'relay_id': 'r1'})['errors'][0])

    def test_server_restart_keeps_recovery_state(self):
        self.c.session_journal.record('adb_network_connected', 'TV', {'address': 'x'}, 'not connected', 'connected')
        fresh = Executor(ctx(self.tmp)[0])        # new process, same journal file
        self.assertEqual(len(primitives.to_json(fresh.recovery())['open_session_changes']), 1)

    def test_events_ring_buffer(self):
        self.run_('read_facts')
        ev = self.ex.events_since(0)
        self.assertEqual([e['kind'] for e in ev], ['started', 'receipt'])
        self.assertEqual(self.ex.events_since(ev[-1]['seq']), [])

    def test_receipts_are_bounded(self):
        for _ in range(600):
            self.ex.execute('no-such-primitive', self.key, {})
        self.assertLessEqual(len(self.ex.receipts), 512)

    def test_airgradient_one_read_setting_and_undo(self):
        from src.adapters.airgradient_one import AirgradientOne
        from src.adapters.airgradient_one_emulator import AirgradientOneEmulator

        emu = AirgradientOneEmulator()
        adapter = AirgradientOne(emu, allow_writes=False)
        writes_observed = []
        orig_write = emu.write
        def tracked_write(name, value):
            writes_observed.append((name, value, adapter.allow_writes))
            return orig_write(name, value)
        emu.write = tracked_write

        ag_key = self.c.fabric_registry.upsert([Identifier('mdns_name', 'airgradient-1', True)], category='sensor', label='AirGradient ONE')
        self.c.fabric_registry.devices[ag_key]['capabilities'] = {('airgradient_status', 'MDNS')}
        self.c.fabric_adapters = lambda providers=None: {'airgradient_one': adapter} if providers and 'airgradient_one' in providers else {}

        # Read-only via airgradient_one_read and read_facts
        r_read = self.run_('airgradient_one_read', consent=False, key=ag_key)
        self.assertEqual(r_read['state'], 'VERIFIED')
        self.assertTrue(r_read['verified'])
        self.assertFalse(adapter.allow_writes)
        by_name = {f['name']: f for f in r_read['result']['facts']}
        self.assertEqual(by_name['rco2']['value'], 612)
        self.assertEqual(by_name['rco2']['source'], 'AirGradient ONE local HTTP')
        self.assertNotIn('serialno', by_name)

        r_diag = self.run_('read_facts', consent=False, key=ag_key)
        self.assertEqual(r_diag['state'], 'VERIFIED')
        self.assertEqual({f['name']: f['source'] for f in r_diag['result']['facts']}['pm02'], 'AirGradient ONE local HTTP')
        self.assertFalse(adapter.allow_writes)

        # Opt-in setting change requires consent and enables allow_writes=True only during execution
        r_no_consent = self.run_('airgradient_one_setting', {'setting': 'ledBarMode', 'value': 'co2'}, consent=False, key=ag_key)
        self.assertEqual(r_no_consent['state'], 'BLOCKED')
        self.assertIn('CONSENT_REQUIRED', r_no_consent['errors'][0])

        r_set = self.run_('airgradient_one_setting', {'setting': 'ledBarMode', 'value': 'co2'}, consent=True, key=ag_key)
        self.assertEqual((r_set['state'], r_set['before'], r_set['after'], r_set['verified']), ('VERIFIED', 'pm', 'co2', True))
        self.assertEqual(emu.config['ledBarMode'], 'co2')
        self.assertEqual(writes_observed[-1], ('ledBarMode', 'co2', True))
        self.assertFalse(adapter.allow_writes)

        # Integer setting coercion (ledBarBrightness) + exact undo
        r_bright = self.run_('airgradient_one_setting', {'setting': 'ledBarBrightness', 'value': '25'}, consent=True, key=ag_key)
        self.assertEqual((r_bright['state'], r_bright['before'], r_bright['after'], r_bright['verified']), ('VERIFIED', 50, 25, True))
        self.assertEqual(emu.config['ledBarBrightness'], 25)
        self.assertFalse(adapter.allow_writes)

        r_undo = self.run_('airgradient_one_undo', {'setting': 'ledBarMode'}, consent=True, key=ag_key)
        self.assertEqual((r_undo['state'], r_undo['after'], r_undo['verified']), ('REVERTED', 'pm', True))
        self.assertEqual(emu.config['ledBarMode'], 'pm')
        self.assertEqual(writes_observed[-1], ('ledBarMode', 'pm', True))
        self.assertFalse(adapter.allow_writes)

        r_undo_again = self.run_('airgradient_one_undo', {'setting': 'ledBarMode'}, consent=True, key=ag_key)
        self.assertEqual(r_undo_again['state'], 'BLOCKED')
        self.assertIn('NOTHING_TO_UNDO', r_undo_again['errors'][0])
        self.assertFalse(adapter.allow_writes)

        # Endpoint resolution fallback via _airgradient._tcp over loopback HTTP
        srv = emu.serve_http()
        try:
            self.c.fabric_adapters = lambda providers=None: {}
            ep_key = self.c.fabric_registry.upsert([Identifier('mdns_name', 'airgradient-ep', True)], category='sensor', label='AirGradient EP')
            self.c.fabric_registry.devices[ep_key]['endpoints'] = {'_airgradient._tcp': f'127.0.0.1:{srv.server_port}'}
            r_ep_read = self.run_('airgradient_one_read', consent=False, key=ep_key)
            self.assertEqual(r_ep_read['state'], 'VERIFIED')
            r_ep_set = self.run_('airgradient_one_setting', {'setting': 'temperatureUnit', 'value': 'f'}, consent=True, key=ep_key)
            self.assertEqual((r_ep_set['state'], r_ep_set['before'], r_ep_set['after']), ('VERIFIED', 'c', 'f'))
            r_ep_undo = self.run_('airgradient_one_undo', {'setting': 'temperatureUnit'}, consent=True, key=ep_key)
            self.assertEqual((r_ep_undo['state'], r_ep_undo['after']), ('REVERTED', 'c'))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_shelly_ht_g3_read_deep_sleep_and_loopback(self):
        from src.adapters.shelly_ht_g3 import ShellyHtG3
        from src.adapters.shelly_ht_g3_emulator import ShellyHtG3Emulator

        t_now = [1000.0]
        emu = ShellyHtG3Emulator(
            device_id='shellyhtg3-f85b1b014744',
            mac='F85B1B014744',
            sta_ip='192.168.1.28',
            temperature_c=21.9,
            humidity_pct=47.5,
            battery_pct=95,
            external_power=True,
            sleeping=True,
        )
        adapter = ShellyHtG3(
            emu,
            allow_writes=False,
            clock=lambda: t_now[0],
            utc_now=lambda: '2026-12-10T19:00:00Z',
            ttl_external_s=900.0,
        )

        sh_key = self.c.fabric_registry.upsert(
            [Identifier('shelly_id', 'opaque-shelly-1', True)],
            category='sensor',
            label='Shelly H&T Gen3',
        )
        self.c.fabric_registry.devices[sh_key]['capabilities'] = {('shelly_ht_g3_status', 'MDNS')}
        self.c.fabric_adapters = lambda providers=None: {'shelly_ht_g3': adapter} if providers and 'shelly_ht_g3' in providers else {}

        # Sleeping with empty cache: honest PARTIAL without fabricated values.
        r_empty = self.run_('shelly_ht_g3_read', consent=False, key=sh_key)
        self.assertEqual((r_empty['state'], r_empty['verified']), ('PARTIAL', False))
        self.assertEqual(r_empty['result']['facts'], [])
        self.assertEqual(r_empty['result']['sleep_state'], 'sleeping_no_data')
        self.assertFalse(adapter.allow_writes)

        # Wake up: live read returns all expected fields and never leaks MAC, IP, or raw id.
        emu.wake()
        r_live = self.run_('shelly_ht_g3_read', consent=False, key=sh_key)
        self.assertEqual((r_live['state'], r_live['verified']), ('VERIFIED', True))
        self.assertFalse(adapter.allow_writes)
        by_name = {f['name']: f for f in r_live['result']['facts']}
        self.assertEqual(by_name['temperature_c']['value'], 21.9)
        self.assertEqual(by_name['humidity_pct']['value'], 47.5)
        self.assertEqual(by_name['battery_pct']['value'], 95)
        self.assertEqual(by_name['external_power']['value'], True)
        self.assertEqual(by_name['reading_age_s']['value'], 0)
        self.assertEqual(by_name['freshness']['value'], 'fresh')
        self.assertEqual(by_name['sleep_state']['value'], 'awake')
        self.assertEqual(by_name['source_transport']['value'], 'http_rpc')
        self.assertEqual(by_name['temperature_c']['source'], 'Shelly H&T Gen3 local HTTP')
        dumped = json.dumps(r_live)
        for secret in ('shellyhtg3-f85b1b014744', 'F85B1B014744', 'F8:5B:1B:01:47:44', '192.168.1.28'):
            self.assertNotIn(secret, dumped)

        # Generic read_facts delegates to Shelly H&T Gen3 read-only path.
        r_diag = self.run_('read_facts', consent=False, key=sh_key)
        self.assertEqual((r_diag['state'], r_diag['verified']), ('VERIFIED', True))
        self.assertEqual({f['name']: f['value'] for f in r_diag['result']['facts']}['temperature_c'], 21.9)

        # Enter deep sleep: cached fresh reading -> VERIFIED with growing age; past TTL -> PARTIAL stale.
        emu.sleep()
        t_now[0] += 180.0
        r_cached = self.run_('shelly_ht_g3_read', consent=False, key=sh_key)
        self.assertEqual((r_cached['state'], r_cached['verified']), ('VERIFIED', True))
        cached_map = {f['name']: f['value'] for f in r_cached['result']['facts']}
        self.assertEqual(cached_map['sleep_state'], 'sleeping_cached')
        self.assertEqual(cached_map['reading_age_s'], 180)
        self.assertEqual(cached_map['freshness'], 'fresh')

        t_now[0] += 900.0
        r_stale = self.run_('shelly_ht_g3_read', consent=False, key=sh_key)
        self.assertEqual((r_stale['state'], r_stale['verified']), ('PARTIAL', False))
        self.assertEqual(r_stale['result']['freshness'], 'stale')

        # Unlinked device fails cleanly with NOT_LINKED.
        self.c.fabric_adapters = lambda providers=None: {}
        unlinked_key = self.c.fabric_registry.upsert([Identifier('shelly_id', 'opaque-shelly-unlinked', True)], category='sensor', label='Unlinked Shelly')
        r_unlinked = self.run_('shelly_ht_g3_read', consent=False, key=unlinked_key)
        self.assertEqual(r_unlinked['state'], 'BLOCKED')
        self.assertIn('NOT_LINKED', r_unlinked['errors'][0])

        # Endpoint resolution fallback via _shelly._tcp over loopback HTTP (awake -> sleep cached).
        emu.wake()
        srv = emu.serve_http(sleep_delay_s=0.35)
        try:
            ep_key = self.c.fabric_registry.upsert([Identifier('shelly_id', 'opaque-shelly-ep', True)], category='sensor', label='Shelly EP')
            self.c.fabric_registry.devices[ep_key]['endpoints'] = {'_shelly._tcp': ('127.0.0.1', srv.server_port)}
            r_ep = self.run_('shelly_ht_g3_read', consent=False, key=ep_key)
            self.assertEqual((r_ep['state'], r_ep['verified']), ('VERIFIED', True))
            self.assertEqual({f['name']: f['value'] for f in r_ep['result']['facts']}['temperature_c'], 21.9)
            self.assertNotIn('192.168.1.28', json.dumps(r_ep))
        finally:
            srv.shutdown()
            srv.server_close()


class Http(unittest.TestCase):
    def test_v2_routes_local_and_csrf(self):
        from src.server import create_server
        s = create_server(0, fabric_salt=b't', session_journal=SessionJournal(tempfile.mkdtemp() + '/s.json'))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{s.server_port}'
        try:
            get = lambda p: json.loads(urllib.request.urlopen(base + p).read())
            self.assertEqual(get('/api/v2/contract')['version'], '1.0.0')
            self.assertEqual(len(get('/api/v2/primitives')['primitives']), len(PRIMITIVES))
            self.assertIn('pending_transactions', get('/api/v2/recovery'))
            self.assertEqual(get('/api/v2/relays'), {'routes': [], 'advertisers': []})
            self.assertEqual(get('/api/v2/diagnosis')['findings'][0]['value'], 'empty')
            body = json.dumps({'primitive_id': 'read_facts', 'device_key': 'x'}).encode()
            req = urllib.request.Request(base + '/api/v2/execute', body, {'Content-Type': 'application/json'})
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(req)
            self.assertEqual(e.exception.code, 403); e.exception.close()
            csrf = get('/api/session')['csrf_token']
            req = urllib.request.Request(base + '/api/v2/execute', body, {'Content-Type': 'application/json', 'X-CSRF-Token': csrf, 'Origin': base})
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(req)
            self.assertEqual(e.exception.code, 409)
            self.assertIn('DEVICE_UNKNOWN', json.loads(e.exception.read())['errors'][0]); e.exception.close()
            ack = lambda payload, token=csrf: urllib.request.urlopen(urllib.request.Request(base + '/api/v2/recovery/acknowledge', json.dumps(payload).encode(),
                                                                                             {'Content-Type': 'application/json', 'X-CSRF-Token': token, 'Origin': base}))
            for payload, token, code in (({'transaction_id': 'tx-x', 'consent': True}, 'bad', 403), ({'transaction_id': 'tx-x'}, csrf, 400),
                                         ({'transaction_id': 'tx-x', 'consent': True}, csrf, 404)):
                with self.assertRaises(urllib.error.HTTPError) as e:
                    ack(payload, token)
                self.assertEqual(e.exception.code, code); e.exception.close()
        finally:
            s.shutdown(); s.server_close()


if __name__ == '__main__':
    unittest.main()
