# SPDX-License-Identifier: Apache-2.0
"""Coverage-audit gap tests: air-quality monitor/QA, mDNS parser and discovery ingest.

Each test names the uncovered line or partial branch it closes in
audit/coverage/AUDIT.md and audit/coverage/gaps.json. Nothing here touches a real
device: the monitor is driven by injected readers/clocks and mDNS by a fake socket.
"""
import ipaddress
import json
import socket
import struct
import tempfile
import unittest
from pathlib import Path

from src import airquality, airquality_qa
from src.fabric import mdns
from src.fabric.discovery import ingest_mdns
from src.fabric.registry import Registry


class ConfigAndNumberGaps(unittest.TestCase):
    """airquality.py 52-53, 94-95."""

    def test_stored_config_that_is_not_an_object_falls_back_to_defaults(self):
        # 52-53
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'airquality.json'
            for bad in ('[]', '"x"', '42', 'null'):
                with self.subTest(bad=bad):
                    path.write_text(bad, encoding='utf8')
                    self.assertEqual(airquality.load_config(path), airquality.DEFAULT_CONFIG)

    def test_number_of_a_non_numeric_value_is_zero(self):
        # 94-95
        for bad in (None, 'abc', [], {}):
            with self.subTest(bad=bad):
                self.assertEqual(airquality.number(bad), '0')
        self.assertEqual(airquality.number('1706.6'), '1707')


class MonitorGaps(unittest.TestCase):
    """airquality.py 246-247, 287-288, 292-293, 295-298, 309-312, 361-362, 366-372, 375-376,
    387-394, 398-399, 429-430, 431->436, 433->431, 434->433."""

    def make(self, values, discover=None, on_alert=None):
        state = {'t': 1000.0, 'i': 0}

        def reader(host):
            return values[min(state['i'], len(values) - 1)]

        mon = airquality.AirQualityMonitor(
            config_path=Path(tempfile.mkdtemp()) / 'a.json', reader=reader,
            discover=discover if discover is not None else (lambda: '192.168.1.50'),
            on_alert=on_alert, clock=lambda: state['t'])
        mon.state = state
        return mon

    def test_held_co2_episode_continues_as_a_warning_above_the_release_ratio(self):
        # 246-247: a held CO2 alert at 1440 ppm (> 1500 * 0.95) stays a warning.
        alerts, held = airquality.evaluate({'rco2': 1440}, {'co2': 'danger'})
        self.assertEqual([(a['key'], a['level']) for a in alerts], [('co2', 'warning')])
        self.assertEqual(held, {'co2': 'warning'})
        self.assertEqual(airquality.evaluate({'rco2': 1400}, {'co2': 'warning'})[0], [])

    def test_explicit_host_short_circuits_discovery(self):
        # 287-288
        calls = []
        mon = self.make([{'rco2': 600}], discover=lambda: calls.append(True) or '10.0.0.9')
        mon.config = dict(mon.config, host='192.168.1.77')
        self.assertEqual(mon._resolve_host(), '192.168.1.77')
        self.assertEqual(calls, [])

    def test_failed_discovery_is_throttled_to_once_a_minute(self):
        # 292-293 (recent failure is remembered), 294-298 (a new failure is stamped)
        calls = []
        mon = self.make([{'rco2': 600}], discover=lambda: calls.append(True) or None)
        mon.config = dict(mon.config, host='')
        self.assertEqual(mon._resolve_host(), '')
        self.assertEqual(len(calls), 1)
        self.state = mon.state
        mon.state['t'] += 30
        self.assertEqual(mon._resolve_host(), '')       # within 60 s: no second search
        self.assertEqual(len(calls), 1)
        mon.state['t'] += 31
        mon._resolve_host()
        self.assertEqual(len(calls), 2)

    def test_no_host_reports_not_found_without_raising(self):
        # 309-312
        mon = self.make([{'rco2': 600}], discover=lambda: None)
        mon.config = dict(mon.config, host='')
        result = mon.read()
        self.assertEqual(result, {'ok': False, 'error': 'AirGradient ONE not found on this network'})
        self.assertFalse(mon.snapshot()['online'])

    def test_alert_callback_failure_never_breaks_the_poll(self):
        # 361-362: the on_alert callback raising is swallowed.
        def boom(_due):
            raise RuntimeError('phone push failed')

        mon = self.make([{'pm02': 900}], on_alert=boom)
        mon.config = dict(mon.config, repeat_s=300)
        result = mon.poll()
        self.assertTrue(result['ok'])
        self.assertEqual([a['key'] for a in mon.alerts], ['pm25'])

    def test_polling_loop_survives_a_raising_poll_and_stops(self):
        # 366-372: one exception inside the loop is caught, then the loop exits on stop().
        mon = self.make([{'rco2': 600}])
        calls = {'n': 0}

        def boom(force=False):
            calls['n'] += 1
            raise RuntimeError('one bad poll')

        mon.poll = boom
        mon._stop.wait = lambda _s: mon._stop.set()   # end the loop after the first iteration
        mon._run()
        self.assertEqual(calls['n'], 1)

    def test_enabled_false_skips_the_poll(self):
        # 368->372
        mon = self.make([{'rco2': 600}])
        calls = []
        mon.poll = lambda force=False: calls.append(True) or {'ok': True}
        mon.config = dict(mon.config, enabled=False)
        mon._stop.wait = lambda _s: mon._stop.set()
        mon._run()
        self.assertEqual(calls, [])

    def test_start_is_idempotent_and_stop_stops(self):
        # 375-376 (a second start returns the running monitor)
        mon = self.make([{'rco2': 600}])
        mon.config = dict(mon.config, enabled=False)
        first = mon.start()
        self.assertIs(first, mon)
        thread = mon._thread
        self.assertIs(mon.start(), mon)
        self.assertIs(mon._thread, thread)
        mon.stop()
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())

    def test_update_config_validates_and_persists(self):
        # 387-394
        mon = self.make([{'rco2': 600}])
        with self.assertRaises(ValueError):
            mon.update_config(['not', 'a', 'dict'])
        stored = mon.update_config({'host': '192.168.1.60', 'poll_s': 999, 'unknown': 1})
        self.assertEqual(stored['host'], '192.168.1.60')
        self.assertEqual(stored['poll_s'], 120)          # clamped
        self.assertNotIn('unknown', stored)
        self.assertEqual(mon.host, '192.168.1.60')
        self.assertEqual(mon._discovered_at, 0.0)

    def test_default_reader_goes_through_the_local_http_transport(self):
        # 302-304: with no reader injected the monitor reads through AirgradientOneTransport(host).
        from unittest import mock
        from src.adapters import airgradient_one as adapter

        seen = []

        class FakeTransport:
            def __init__(self, host, *a, **k):
                seen.append(host)

            def read(self):
                return {'pm02': 12, 'rco2': 700}

        path = Path(tempfile.mkdtemp()) / 'a.json'
        with mock.patch.object(adapter, 'AirgradientOneTransport', FakeTransport):
            mon = airquality.AirQualityMonitor(config_path=path, discover=lambda: '192.168.1.50')
            mon.config = dict(mon.config, host='')
            result = mon.read()
        self.assertTrue(result['ok'])
        self.assertEqual(seen, ['192.168.1.50'])
        self.assertEqual(result['metrics'], {'pm02': 12, 'rco2': 700})

    def test_snapshot_refresh_forces_one_read(self):
        # 398-399
        mon = self.make([{'pm02': 10}])
        snap = mon.snapshot(refresh=True)
        self.assertTrue(snap['ok'])
        self.assertEqual(snap['metrics'], {'pm02': 10})
        self.assertEqual(snap['device'], 'AirGradient ONE')


class DiscoverHostGaps(unittest.TestCase):
    """airquality.py 426-430 (OSError), 431->436 (no matching service), 433->431, 434->433."""

    def test_discover_host_returns_none_when_mdns_is_unavailable(self):
        # 426-430
        from unittest import mock
        with mock.patch.object(mdns, 'discover', side_effect=OSError('no multicast')):
            self.assertIsNone(airquality.discover_host(timeout=0.1))

    def test_discover_host_ignores_other_services_and_bad_addresses(self):
        # 431->436, 433->431, 434->433
        from unittest import mock
        found = {'instances': [
            {'service': '_googlecast._tcp', 'addresses': ['192.168.1.5']},
            {'service': '_airgradient._tcp', 'addresses': []},
            {'service': '_airgradient._tcp', 'addresses': ['', None, 5]},
        ]}
        with mock.patch.object(mdns, 'discover', return_value=found):
            self.assertIsNone(airquality.discover_host(timeout=0.1))

    def test_discover_host_returns_the_first_usable_address(self):
        from unittest import mock
        found = {'instances': [{'service': '_airgradient._tcp', 'addresses': ['', '192.168.1.42']}]}
        with mock.patch.object(mdns, 'discover', return_value=found):
            self.assertEqual(airquality.discover_host(timeout=0.1), '192.168.1.42')


class QaGaps(unittest.TestCase):
    """airquality_qa.py 84-85, 184-185, 194-195, 219-220, 316->318, 337->339."""

    def test_pm_and_co2_in_one_question_is_both(self):
        # 84-85
        self.assertEqual(airquality_qa.classify('Il y a des particules et du CO2 ?'), ('both', 'fr'))
        self.assertEqual(airquality_qa.classify('particles and carbon dioxide?'), ('both', 'en'))

    def test_unknown_quality_uses_the_stale_sentence(self):
        # 184-185 (through the offline-exempt intent path the monitor can still hit)
        state = airquality_qa.assess({}, online=True, stale=True)
        self.assertEqual(state['quality'], 'unknown')
        self.assertEqual(airquality_qa._quality_answer(state, 'fr'), airquality_qa._STALE['fr'])

    def test_danger_with_particles_mentions_both(self):
        # 194-195
        text = airquality_qa.answer('Quelle est la qualite de l air ?', {'pm02': 1900, 'rco2': 1900})['text']
        self.assertIn('particules fines', text)

    def test_medium_with_particles_and_co2_says_both(self):
        # 219-220
        text = airquality_qa.answer('Quelle est la qualite de l air ?', {'pm02': 300, 'rco2': 1100})['text']
        self.assertIn('particules fines et le CO2 monte', text)

    def test_stuffy_medium_with_both_causes_both_languages(self):
        # 316->318 and 337->339
        fr = airquality_qa.answer('La piece est renfermee', {'pm02': 300, 'rco2': 1100})['text']
        en = airquality_qa.answer('The room is stuffy', {'pm02': 300, 'rco2': 1100})['text']
        self.assertIn('particules fines et le CO2 monte', fr)
        self.assertIn('fine particles and CO2 is rising', en)


class MdnsParserGaps(unittest.TestCase):
    """mdns.py 38->39, 52->53, 59->60, 68->69, 94->95, 108->104, 113->116, 118->87, 133->126,
    149-150, 168-169, 203->205, 213-214, 242->262, 244-245."""

    def test_encode_name_rejects_empty_and_oversized_labels(self):
        # 38->39
        for bad in ('', 'a' * 64 + '.local', '.local'):
            with self.subTest(bad=bad[:10]), self.assertRaises(ValueError):
                mdns.encode_name(bad)

    def test_malformed_names_and_pointers_raise(self):
        # 52->53 (offset past the end), 59->60 (pointer needs a second byte), 68->69 (label too long)
        with self.assertRaises(ValueError):
            mdns.read_name(b'\x03abc', 10)
        with self.assertRaises(ValueError):
            mdns.read_name(b'\xc0', 0)
        with self.assertRaises(ValueError):
            mdns.read_name(bytes([64]) + b'x' * 64, 0)

    def test_truncated_rdata_raises(self):
        # 94->95
        body = mdns.encode_name('a.local') + struct.pack('!HHIH', 1, 1, 120, 50) + b'\x01\x02'
        with self.assertRaises(ValueError):
            mdns.parse_packet(struct.pack('!HHHHHH', 0, 0x8400, 0, 1, 0, 0) + body)

    def test_txt_limits_and_unknown_record_types(self):
        # 108->104 (more than 40 TXT items are dropped past the cap), 113->116 (an unrelated rtype
        # yields no value), 118->87 (a value-less record is not appended)
        items = b''.join(bytes([4]) + b'k%02d=' % i for i in range(60))
        rrs = [mdns.encode_name('x.local') + struct.pack('!HHIH', mdns.TXT, 1, 120, len(items)) + items,
               mdns.encode_name('x.local') + struct.pack('!HHIH', 99, 1, 120, 2) + b'zz']
        out = mdns.parse_packet(struct.pack('!HHHHHH', 0, 0x8400, 0, len(rrs), 0, 0) + b''.join(rrs))
        self.assertEqual(len(out), 1)
        self.assertEqual(len(out[0][2]), 40)

    def test_assemble_ignores_srv_without_a_ptr(self):
        # 133->126: records that are neither PTR/SRV/TXT nor A/AAAA fall through the classifier.
        recs = [('orphan.local', mdns.SRV, ('host.local', 80)), ('host.local', mdns.A, '192.168.1.9'),
                ('odd.local', 99, 'v')]
        self.assertEqual(mdns.assemble(recs), [])

    def test_empty_txt_chunk_is_skipped(self):
        # 106->104: a zero-length TXT chunk is dropped, the following one is kept.
        rdata = b'\x00\x03ab'
        body = mdns.encode_name('t.local') + struct.pack('!HHIH', mdns.TXT, 1, 120, len(rdata)) + rdata
        out = mdns.parse_packet(struct.pack('!HHHHHH', 0, 0x8400, 0, 1, 0, 0) + body)
        self.assertEqual(out, [('t.local', mdns.TXT, {'ab': ''})])

    def test_in_scope_rejects_unparsable_addresses(self):
        # 149-150
        scope = mdns.default_scope()
        self.assertFalse(mdns.in_scope('not-an-ip', scope))
        self.assertTrue(mdns.in_scope('192.168.1.10', scope))

    def test_question_section_is_skipped(self):
        # 84-85: a packet carrying a question record parses to no answers.
        q = mdns.encode_name('_hap._tcp.local') + struct.pack('!HH', mdns.PTR, 0x8001)
        packet = struct.pack('!HHHHHH', 0, 0, 1, 0, 0, 0) + q
        self.assertEqual(mdns.parse_packet(packet), [])

    def test_lan_interface_ip_returns_the_probe_address_inside_scope(self):
        # 167 and 172: the probe socket reports a private address, and it is inside the scope.
        from unittest import mock

        class Probe:
            def connect(self, *_):
                pass

            def getsockname(self):
                return ('192.168.1.50', 9)

            def close(self):
                pass

        with mock.patch.object(mdns.socket, 'socket', return_value=Probe()):
            self.assertEqual(mdns.lan_interface_ip(mdns.default_scope()), '192.168.1.50')

    def test_extra_interfaces_from_env_reject_non_addresses(self):
        # 188-189: an unparsable entry is skipped, a private IPv4 is kept, loopback is dropped.
        import os
        from unittest import mock
        env = {'OPENBRIDGE_MDNS_IFACES': 'junk,10.0.0.5,127.0.0.1,192.168.5.5'}
        with mock.patch.dict(os.environ, env, clear=False):
            self.assertEqual(set(mdns.extra_ifaces_from_env()), {'10.0.0.5', '192.168.5.5'})

    def test_lan_interface_ip_returns_none_when_the_routing_probe_fails(self):
        # 168-169
        from unittest import mock

        class Broken:
            def connect(self, *_):
                raise OSError('no route')

            def close(self):
                pass

        with mock.patch.object(mdns.socket, 'socket', return_value=Broken()):
            self.assertIsNone(mdns.lan_interface_ip(mdns.default_scope()))

    def test_browse_without_any_interface_uses_the_default_socket(self):
        # 203->205 (no default interface) and 213-214 (empty interface list degrades to [None])
        from unittest import mock
        seen = []

        def fake_discover(**kwargs):
            seen.append(kwargs.get('interface_ip'))
            return {'status': 'OK', 'instances': [], 'ignored_out_of_scope': 0, 'packets': 0}

        with mock.patch.object(mdns, 'lan_interface_ip', return_value=None), \
                mock.patch.object(mdns, 'discover', side_effect=fake_discover):
            out = mdns.browse_interfaces(extra_ifaces=[], timeout=0.2)
        self.assertEqual(out['status'], 'READY')
        self.assertEqual(seen, [None])

    def test_browse_accepts_private_extra_interfaces_only(self):
        from unittest import mock
        seen = []

        def fake_discover(**kwargs):
            seen.append(kwargs.get('interface_ip'))
            return {'status': 'OK', 'instances': [], 'ignored_out_of_scope': 0, 'packets': 0}

        with mock.patch.object(mdns, 'lan_interface_ip', return_value='192.168.1.10'), \
                mock.patch.object(mdns, 'discover', side_effect=fake_discover):
            mdns.browse_interfaces(extra_ifaces=['10.0.0.5', '8.8.8.8', '127.0.0.1',
                                                 'junk'], timeout=0.2)
        self.assertEqual(seen, ['192.168.1.10', '10.0.0.5'])

    def test_discover_binds_the_reported_interface(self):
        # 235-236: an explicit interface is selected on the socket with IP_MULTICAST_IF.
        options = []

        class Quiet:
            def setsockopt(self, level, option, value):
                options.append((level, option, value))

            def bind(self, addr):
                self.bound = addr

            def sendto(self, *_):
                pass

            def settimeout(self, _):
                pass

            def recvfrom(self, _n):
                raise socket.timeout()

            def close(self):
                pass

        sock = Quiet()
        mdns.discover(timeout=0.2, sock_factory=lambda: sock, interface_ip='192.168.1.10')
        self.assertIn((socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton('192.168.1.10')), options)
        self.assertEqual(sock.bound, ('192.168.1.10', 0))

    def test_discover_stops_on_the_deadline(self):
        # 244-245 (the loop breaks when the remaining time reaches zero) and 242->262 is the
        # MAX_PACKETS/MAX_RECORDS exit; both are exercised by an always-empty socket.
        from unittest import mock

        class Quiet:
            def __init__(self):
                self.closed = False

            def setsockopt(self, *_):
                pass

            def bind(self, *_):
                pass

            def sendto(self, *_):
                pass

            def settimeout(self, _):
                pass

            def recvfrom(self, _n):
                raise socket.timeout()

            def close(self):
                self.closed = True

        sock = Quiet()
        out = mdns.discover(timeout=0.2, sock_factory=lambda: sock)
        self.assertEqual(out['status'], 'OK')
        self.assertTrue(sock.closed)

    def test_discover_breaks_when_the_deadline_passes_between_packets(self):
        # 244-245: a responder that keeps answering slower than the deadline makes the loop exit
        # through the time check, not through the socket timeout.
        import time as _time
        packet = struct.pack('!HHHHHH', 0, 0x8400, 0, 0, 0, 0)

        class Slow:
            def setsockopt(self, *_):
                pass

            def bind(self, *_):
                pass

            def sendto(self, *_):
                pass

            def settimeout(self, _):
                pass

            def recvfrom(self, _n):
                _time.sleep(0.06)
                return packet, ('192.168.1.9', 5353)

            def close(self):
                pass

        out = mdns.discover(timeout=0.2, sock_factory=lambda: Slow())
        self.assertEqual(out['status'], 'OK')
        self.assertLess(out['packets'], mdns.MAX_PACKETS)

    def test_discover_hits_the_packet_cap(self):
        # 242->262: MAX_PACKETS is a hard ceiling; the loop exits through the while condition.
        packet = struct.pack('!HHHHHH', 0, 0x8400, 0, 0, 0, 0)

        class Flood:
            def __init__(self):
                self.n = 0

            def setsockopt(self, *_):
                pass

            def bind(self, *_):
                pass

            def sendto(self, *_):
                pass

            def settimeout(self, _):
                pass

            def recvfrom(self, _n):
                self.n += 1
                if self.n > mdns.MAX_PACKETS + 10:
                    raise socket.timeout()
                return packet, ('192.168.1.9', 5353)

            def close(self):
                pass

        out = mdns.discover(timeout=2.0, sock_factory=lambda: Flood())
        self.assertEqual(out['packets'], mdns.MAX_PACKETS)


class DiscoveryIngestGaps(unittest.TestCase):
    """discovery.py 42->43, 47->48, 69-71 (capped at upsert), 78-80 (capped at observe)."""

    SALT = b'\x01' * 32

    def test_hap_and_freebox_identifiers_are_ingested(self):
        # 42->43, 47->48
        result = {'instances': [
            {'service': '_hap._tcp', 'instance': 'Lamp', 'host': 'lamp.local',
             'category': 'iot', 'addresses': ['192.168.1.30'], 'port': 80,
             'txt': {'id': 'AA:BB:CC:DD:EE:FF'}},
            {'service': '_fbx-api._tcp', 'instance': 'Freebox', 'host': 'freebox.local',
             'category': 'router', 'addresses': ['192.168.1.254'], 'port': 80,
             'txt': {'api_domain': 'ABCDEF.fbxos.fr'}},
        ]}
        reg = Registry()
        self.assertEqual(ingest_mdns(reg, result, self.SALT), {'ingested': 2, 'capped': 0})
        kinds = {kind for d in reg.snapshot()['devices'] for kind in d['identifier_kinds']}
        self.assertIn('hap_id', kinds)
        self.assertIn('freebox_uid', kinds)

    def test_instance_without_host_is_still_ingested_without_a_host_identifier(self):
        # 38->40: no host means no mdns_host identifier, but the serial identifier still lands.
        result = {'instances': [
            {'service': '_airgradient._tcp', 'instance': 'Desk sensor', 'host': None,
             'category': 'sensor', 'addresses': ['192.168.1.44'], 'port': 80,
             'txt': {'serialno': 'abc123def456'}},
        ]}
        reg = Registry()
        self.assertEqual(ingest_mdns(reg, result, self.SALT), {'ingested': 1, 'capped': 0})
        kinds = {kind for d in reg.snapshot()['devices'] for kind in d['identifier_kinds']}
        self.assertEqual(kinds, {'airgradient_serial'})

    def test_registry_overflow_is_counted_as_capped_not_fatal(self):
        # 69-71: upsert raises OverflowError -> counted and skipped, the next instance still lands.
        class FullUpsert(Registry):
            def __init__(self):
                super().__init__()
                self.n = 0

            def upsert(self, *a, **k):
                self.n += 1
                if self.n == 1:
                    raise OverflowError('cap')
                return super().upsert(*a, **k)

        result = {'instances': [
            {'service': '_airgradient._tcp', 'instance': 'A', 'host': 'a.local',
             'category': 'sensor', 'addresses': ['192.168.1.40'], 'port': 80, 'txt': {}},
            {'service': '_airgradient._tcp', 'instance': 'B', 'host': 'b.local',
             'category': 'sensor', 'addresses': ['192.168.1.41'], 'port': 80, 'txt': {}},
        ]}
        self.assertEqual(ingest_mdns(FullUpsert(), result, self.SALT), {'ingested': 1, 'capped': 1})

    def test_observe_overflow_is_counted_as_capped(self):
        # 78-80: the observation cap is hit after upsert; the instance is counted as capped.
        class FullObserve(Registry):
            def observe(self, *a, **k):
                raise OverflowError('cap')

        result = {'instances': [
            {'service': '_airgradient._tcp', 'instance': 'A', 'host': 'a.local',
             'category': 'sensor', 'addresses': ['192.168.1.40'], 'port': 80, 'txt': {}},
        ]}
        out = ingest_mdns(FullObserve(), result, self.SALT)
        self.assertEqual(out, {'ingested': 0, 'capped': 1})


if __name__ == '__main__':
    unittest.main()
