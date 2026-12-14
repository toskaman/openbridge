"""Seeded, protocol-guided fuzzing of the device-discovery parsers.

Entry points fuzzed (the ones that parse network announcements in
src/fabric/discovery.py and src/ai/discovery.py, plus the raw wire
parsers they are fed by):

- src.fabric.mdns.parse_packet + assemble: raw mDNS/DNS-SD packets.
- src.fabric.ssdp.parse_reply / parse_description: raw SSDP replies and
  UPnP description XML.
- src.fabric.discovery.ingest_mdns / ingest_ssdp / ingest_ble:
  announcement dicts exactly as the discover()/scan() layers emit them,
  then mutated field by field.
- src.ai.discovery.verify_report / explain_device / build_prompt:
  the untrusted model JSON reply and prompt containers.

Contracts asserted for every mutated case:

- fabric ingest: no exception escapes; a record with no usable identity
  field (non-dict record, missing/non-str service+instance for mDNS, no
  usable UDN/uuid for SSDP, no usable address for BLE) leaves the
  registry unchanged; field-level corruption drops only that field and
  never aborts the batch; valid announcements sent before and after a
  storm of garbage are still discovered (no state poisoning); stored
  endpoint ports stay within 1..65535; snapshots stay JSON-serializable.
- raw parsers: parse_packet/parse_reply raise ValueError only;
  parse_description returns None or a dict, including for an unknown
  XML encoding declaration (LookupError from ElementTree is caught).
- ai discovery: only DiscoveryError escapes verify_report and
  explain_device; build_prompt never raises on garbage containers;
  kept peers/needs/skills always satisfy the grounding vocabularies.

Deterministic: stdlib only, random.Random(20261214) per test, no
system randomness, no network, no clock dependence. Seeds are the
valid announcements the existing suites build (test_mdns packets,
test_ssdp reply, test_media_ingest CAST/SSDP_DEVICE dicts,
test_ble_discovery normalize() outputs, test_discovery AI fixtures).

Excluded: discovery.run(), ingest_android(), ingest_windows() and
ingest_tuya() consume fixed shapes produced by trusted in-repo
provider code (discover()/scan() result dicts), not raw announcements.
"""
import copy
import json
import random
import socket
import struct
import unittest

from src.ai import discovery as ai_disc
from src.fabric import ble_local, mdns, ssdp
from src.fabric.discovery import ingest_ble, ingest_mdns, ingest_ssdp
from src.fabric.registry import Registry

SALT = b'\x33' * 32
SEED = 20261214

BAD_VALUES = [None, 0, -1, -99999, 999999999, 2 ** 63, '', ' ', 'x', b'\xff\xfe\x00',
              [], [1, 'a'], {}, {'k': 'v'}, True, False, 3.14, float('inf'), float('nan'),
              'x' * 5000, '\x00\xff\n', '999999999999999999999']


def _rr(name, rtype, rdata):
    return mdns.encode_name(name) + struct.pack('!HHIH', rtype, 1, 120, len(rdata)) + rdata


def _response(records):
    return struct.pack('!HHHHHH', 0, 0x8400, 0, len(records), 0, 0) + b''.join(records)


def _freebox_packet():
    inst = 'Freebox Server._fbx-api._tcp.local'
    return _response([_rr('_fbx-api._tcp.local', mdns.PTR, mdns.encode_name(inst)),
                      _rr(inst, mdns.SRV, struct.pack('!HHH', 0, 0, 80) + mdns.encode_name('Freebox-Server.local')),
                      _rr(inst, mdns.TXT, b''.join(bytes([len(x)]) + x for x in (b'api_version=12.1', b'api_base_url=/api/', b'device_type=FreeboxServer9,1', b'uid=SECRETUID'))),
                      _rr('Freebox-Server.local', mdns.A, socket.inet_aton('192.168.1.254'))])


def _companion_packet():
    inst = 'OpenBridge-39f86439fbae._openbridge-relay._tcp.local'
    return _response([_rr('_openbridge-relay._tcp.local', mdns.PTR, mdns.encode_name(inst)),
                      _rr(inst, mdns.SRV, struct.pack('!HHH', 0, 0, 47800) + mdns.encode_name('SM-L310.local')),
                      _rr(inst, mdns.TXT, b''.join(bytes([len(x)]) + x for x in (b'relay=relay-39f86439fbae', b'proto=openbridge-relay/1', b'ver=12', b'form=watch', b'label=SM-L310'))),
                      _rr('SM-L310.local', mdns.A, socket.inet_aton('192.168.1.14'))])


def _shelly_packet():
    inst = 'shellyhtg3-f85b1b014744._shelly._tcp.local'
    return _response([_rr('_shelly._tcp.local', mdns.PTR, mdns.encode_name(inst)),
                      _rr(inst, mdns.SRV, struct.pack('!HHH', 0, 0, 80) + mdns.encode_name('shellyhtg3-f85b1b014744.local')),
                      _rr(inst, mdns.TXT, b''.join(bytes([len(x)]) + x for x in (b'id=shellyhtg3-f85b1b014744', b'gen=3', b'app=S3HTG3', b'ver=1.4.4'))),
                      _rr('shellyhtg3-f85b1b014744.local', mdns.A, socket.inet_aton('192.168.1.28'))])


MDNS_PACKETS = [_freebox_packet(), _companion_packet(), _shelly_packet()]
CAST = {'service': '_googlecast._tcp', 'instance': 'Living Room TV', 'host': 'tv.local', 'port': 8009,
        'addresses': ['192.168.1.24'], 'txt': {'id': 'cast-abc', 'fn': 'Living Room TV'}, 'category': 'media'}
MDNS_INSTANCES = [inst for pkt in MDNS_PACKETS for inst in mdns.assemble(mdns.parse_packet(pkt))] + [CAST]

REPLY = (b'HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=1800\r\nLOCATION: http://192.168.1.24:49152/desc.xml\r\n'
         b'SERVER: Linux UPnP/1.0\r\nST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n'
         b'USN: uuid:abc-123::urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n')
XML = ('<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><device>'
       '<friendlyName>Living Room</friendlyName><manufacturer>Acme</manufacturer>'
       '<modelName>Renderer</modelName>'
       '<deviceType>urn:schemas-upnp-org:device:MediaRenderer:1</deviceType><UDN>uuid:x</UDN>'
       '<serviceList>'
       '<service><serviceType>urn:schemas-upnp-org:service:AVTransport:1</serviceType><controlURL>/AVTransport/control</controlURL></service>'
       '<service><serviceType>urn:schemas-upnp-org:service:RenderingControl:1</serviceType><controlURL>/RenderingControl/control</controlURL></service>'
       '</serviceList></device></root>').encode()
LOCATION = 'http://192.168.1.30:49152/desc.xml'
SSDP_SEED = {'uuid': 'uuid:tv-1', 'ip': '192.168.1.30', 'location': LOCATION,
             'types': ['urn:schemas-upnp-org:device:MediaRenderer:1'],
             'description': {'friendly_name': 'Living Room', 'manufacturer': 'Acme', 'model': 'MediaRenderer',
                             'device_type': 'urn:schemas-upnp-org:device:MediaRenderer:1', 'udn': 'uuid:tv-1',
                             'services': [
                                 {'service_type': 'urn:schemas-upnp-org:service:RenderingControl:1', 'control_url': '/RenderingControl/control'},
                                 {'service_type': 'urn:schemas-upnp-org:service:AVTransport:1', 'control_url': '/AVTransport/control'}]}}


def _ble_seeds():
    from src.adapters.shelly_ht_g3_emulator import ShellyHtG3Emulator
    frame = ShellyHtG3Emulator(temperature_c=21.75, humidity_pct=49.5, battery_pct=92).encode_bthome_v2(packet_id=12, encrypted=False)
    return [ble_local.normalize('C1:22:33:44:55:66', 'Thermo', -60, {76: b'x'}, ['0000181a-0000-1000-8000-00805f9b34fb'], {}),
            ble_local.normalize('4A:22:33:44:55:66', 'Watch', -70, {}, [], {}),
            ble_local.normalize('C1:5B:1B:01:47:44', 'SBHT-003C', -59, {2985: b''}, [], {ble_local.BTHOME_V2_UUID: frame})]


BLE_SEEDS = _ble_seeds()
BTHOME_HEX = BLE_SEEDS[2]['service_data_bthome']

AI_DEVICE = {'key': 'dev-tv', 'label': 'Android TV', 'category': 'tv', 'handles': {'WIFI': 'h-tv'}}
AI_PEERS = [{'key': 'dev-w', 'label': 'Smartwatch', 'category': 'watch', 'handles': {'USB': 'h-w'}}]
AI_DOCS = [{'source': 'vendor-manual-tv', 'digest': 'd' * 64,
            'excerpt': 'The TV supports app launch and volume control.'}]
AI_GOOD = {'summary': 'A linked Android TV. Can launch apps and change volume.',
           'capabilities': [
               {'skill_id': 'app_launch', 'peers': [], 'needs': [], 'verify': 'observe the app on screen'},
               {'skill_id': 'tv_volume_step', 'peers': ['Smartwatch'], 'needs': ['permission'], 'verify': 'hear the volume change'}],
           'combinations': [
               {'title': 'Watch remote for the TV', 'skills': ['app_launch'], 'devices': ['Smartwatch'], 'needs': ['permission']}],
           'unknowns': ['Bluetooth support is not in telemetry.'],
           'test_plan': ['Launch one app and observe the screen.']}


def _flip_bytes(rng, data, flips):
    mutated = bytearray(data)
    for _ in range(flips):
        mutated[rng.randrange(len(mutated))] = rng.randrange(256)
    return bytes(mutated)


def _assert_clean_snapshot(testcase, registry):
    json.dumps(registry.snapshot())
    for dev in registry.devices.values():
        for endpoint in (dev.get('endpoints') or {}).values():
            if isinstance(endpoint, (list, tuple)) and len(endpoint) > 1:
                testcase.assertTrue(1 <= endpoint[1] <= 65535, endpoint)


def _mdns_registrable(inst):
    return (isinstance(inst, dict) and isinstance(inst.get('service'), str) and bool(inst.get('service'))
            and isinstance(inst.get('instance'), str))


def _ssdp_registrable(dev):
    if not isinstance(dev, dict):
        return False
    desc = dev.get('description') if isinstance(dev.get('description'), dict) else {}
    udn = desc.get('udn') if isinstance(desc.get('udn'), str) and desc.get('udn') else dev.get('uuid')
    return isinstance(udn, str) and bool(udn)


def _ble_registrable(dev):
    return isinstance(dev, dict) and isinstance(dev.get('address'), str) and bool(dev.get('address'))


def _mdns_case(rng):
    if rng.random() < 0.08:
        return rng.choice([None, 'junk', 42, [], b'\xff'])
    inst = copy.deepcopy(rng.choice(MDNS_INSTANCES))
    op = rng.randrange(6)
    if op == 0:
        inst.pop(rng.choice(list(inst)), None)
    elif op == 1:
        inst[rng.choice(list(inst))] = rng.choice(BAD_VALUES)
    elif op == 2:
        txt = inst.get('txt') if isinstance(inst.get('txt'), dict) else {}
        txt[rng.choice(['id', 'fn', 'bt', 'deviceid', 'relay', 'model', 'serialno', 'api_domain', 'label', 'form'])] = rng.choice(BAD_VALUES)
        inst['txt'] = txt
    elif op == 3:
        inst['addresses'] = rng.choice(BAD_VALUES + [['192.168.1.1', 42, None], '192.168.1.9', ('10.0.0.1',)])
    elif op == 4:
        inst['port'] = rng.choice(BAD_VALUES + [0, -1, 65535, 65536, '9000', '-5'])
    else:
        str_keys = [k for k, v in inst.items() if isinstance(v, str)]
        key = rng.choice(str_keys)
        inst[key] = inst[key][:rng.randrange(len(inst[key]) + 1)]
    return inst


def _ssdp_case(rng):
    if rng.random() < 0.08:
        return rng.choice([None, 'junk', 42, [], b'\xff'])
    dev = copy.deepcopy(SSDP_SEED)
    op = rng.randrange(6)
    if op == 0:
        dev.pop(rng.choice(list(dev)), None)
    elif op == 1:
        dev[rng.choice(list(dev))] = rng.choice(BAD_VALUES)
    elif op == 2:
        desc = dev.get('description') if isinstance(dev.get('description'), dict) else {}
        desc[rng.choice(['udn', 'friendly_name', 'manufacturer', 'model', 'device_type', 'services'])] = rng.choice(BAD_VALUES)
        dev['description'] = desc
    elif op == 3:
        dev['types'] = rng.choice(BAD_VALUES + [[123, None], ['urn:x', 5], 'MediaRenderer'])
    elif op == 4:
        desc = dev['description']
        key = rng.choice(['friendly_name', 'manufacturer', 'model', 'device_type', 'udn'])
        desc[key] = desc[key][:rng.randrange(len(desc[key]) + 1)]
    else:
        dev[rng.choice(['location', 'ip', 'uuid'])] = rng.choice(BAD_VALUES)
    return dev


def _ble_case(rng):
    if rng.random() < 0.08:
        return rng.choice([None, 'junk', 42, [], b'\xff'])
    dev = copy.deepcopy(rng.choice(BLE_SEEDS))
    op = rng.randrange(6)
    if op == 0:
        dev.pop(rng.choice(list(dev)), None)
    elif op == 1:
        dev[rng.choice(list(dev))] = rng.choice(BAD_VALUES)
    elif op == 2:
        dev['service_data_bthome'] = rng.choice(
            [BTHOME_HEX[:rng.randrange(len(BTHOME_HEX) + 1)], 'zz', 'abc', '', '00' * 40, 42, None, b'\x40\x01'])
    elif op == 3:
        dev['company_ids'] = rng.choice(BAD_VALUES + [[76, 'x', None], 'Apple', {76: b''}])
    elif op == 4:
        dev['service_uuids'] = rng.choice(BAD_VALUES + [[42, None], 'uuid'])
    else:
        str_keys = [k for k, v in dev.items() if isinstance(v, str)]
        key = rng.choice(str_keys)
        dev[key] = dev[key][:rng.randrange(len(dev[key]) + 1)]
    return dev


def _ai_case(rng):
    """One seeded corruption of the valid AI report (direct API: non-JSON types allowed)."""
    if rng.random() < 0.08:
        return rng.choice([None, 'junk', 42, [], b'\xff'])
    doc = copy.deepcopy(AI_GOOD)
    op = rng.randrange(7)
    if op == 0:
        doc.pop(rng.choice(list(doc)), None)
    elif op == 1:
        doc[rng.choice(list(doc))] = rng.choice(BAD_VALUES)
    elif op == 2:
        cap = doc['capabilities'][rng.randrange(len(doc['capabilities']))]
        cap[rng.choice(['skill_id', 'peers', 'needs', 'verify'])] = rng.choice(BAD_VALUES)
    elif op == 3:
        cap = doc['capabilities'][rng.randrange(len(doc['capabilities']))]
        cap[rng.choice(['peers', 'needs'])] = rng.choice(BAD_VALUES + [[['x']], [{'a': 1}], [42, None], ['Smartwatch', ['x']]])
    elif op == 4:
        combo = doc['combinations'][0]
        combo[rng.choice(['title', 'skills', 'devices', 'needs'])] = rng.choice(BAD_VALUES + [[['x']], [42]])
    elif op == 5:
        doc[rng.choice(['unknowns', 'test_plan'])] = rng.choice(BAD_VALUES + [[42, None, ''], ['x' * 900]])
    else:
        doc['capabilities'] = rng.choice(BAD_VALUES + [['junk', 42], [None]])
    return doc


def _attempt(func, accepted):
    """Run func(); return (result, None), or (None, type name) when the accepted
    contract exception is raised. Any other exception propagates as a test error."""
    try:
        return func(), None
    except accepted as error:
        return None, type(error).__name__


class MdnsPacketFuzzTests(unittest.TestCase):
    def test_truncations_all_lengths(self):
        cases = 0
        for pkt in MDNS_PACKETS:
            for cut in range(len(pkt) + 1):
                cases += 1
                with self.subTest(cut=cut, length=len(pkt)):
                    records, rejected = _attempt(lambda: mdns.parse_packet(pkt[:cut]), ValueError)
                    if rejected is None:
                        self.assertIsInstance(records, list)
                        instances = mdns.assemble(records)
                        registry = Registry()
                        ingest_mdns(registry, {'instances': instances}, SALT)
                        _assert_clean_snapshot(self, registry)
        self.assertGreaterEqual(cases, 600)

    def test_seeded_byte_flips(self):
        rng = random.Random(SEED)
        cases = 0
        for _ in range(300):
            cases += 1
            mutated = _flip_bytes(rng, rng.choice(MDNS_PACKETS), rng.randrange(1, 5))
            with self.subTest(case=cases, mutated=mutated[:40]):
                records, rejected = _attempt(lambda: mdns.parse_packet(mutated), ValueError)
                if rejected is None:
                    instances = mdns.assemble(records)
                    registry = Registry()
                    ingest_mdns(registry, {'instances': instances}, SALT)
                    _assert_clean_snapshot(self, registry)
        self.assertEqual(cases, 300)


class SsdpWireFuzzTests(unittest.TestCase):
    def test_reply_truncations_all_lengths(self):
        cases = 0
        for cut in range(len(REPLY) + 1):
            cases += 1
            with self.subTest(cut=cut):
                headers, rejected = _attempt(lambda: ssdp.parse_reply(REPLY[:cut]), ValueError)
                if rejected is None:
                    self.assertIn('usn', headers)
                    self.assertIn('location', headers)
        self.assertGreaterEqual(cases, 150)

    def test_reply_seeded_header_corruptions(self):
        rng = random.Random(SEED)
        lines = REPLY.decode().split('\r\n')
        cases = 0
        for _ in range(250):
            cases += 1
            mutated_lines = list(lines)
            op = rng.randrange(9)
            idx = rng.randrange(1, len(mutated_lines) - 1) if len(mutated_lines) > 2 else 1
            if op == 0:
                name, _, value = mutated_lines[idx].partition(':')
                mutated_lines[idx] = name.lower() + ':' + value
            elif op == 1:
                name, _, value = mutated_lines[idx].partition(':')
                mutated_lines[idx] = name + '  :  ' + value
            elif op == 2:
                mutated_lines.insert(idx, mutated_lines[idx])  # duplicated header
            elif op == 3:
                mutated_lines[idx] = mutated_lines[idx].replace(':', ' ')  # line without colon
            elif op == 4:
                name = mutated_lines[idx].split(':')[0]
                mutated_lines[idx] = name + ':'
            elif op == 5:
                mutated_lines.insert(idx, 'X-FUZZ: ' + '9' * 5000)
            elif op == 6:
                mutated_lines[idx] = mutated_lines[idx] + '\xff\xfe'
            elif op == 7:
                mutated_lines.insert(idx + 1, 'CONTENT-LENGTH: 99999999999999999999')
            else:
                mutated_lines.insert(idx, 'CACHE-CONTROL: max-age=-99999')
            mutated = '\r\n'.join(mutated_lines).encode('utf-8', 'replace')
            if rng.random() < 0.3:
                mutated = mutated.replace(b'\r\n', b'\n')
            with self.subTest(case=cases, op=op):
                headers, rejected = _attempt(lambda: ssdp.parse_reply(mutated), ValueError)
                if rejected is None:
                    self.assertTrue(all(isinstance(k, str) and isinstance(v, str) for k, v in headers.items()))
                    self.assertTrue(all(len(v) <= 300 for v in headers.values()))
        self.assertEqual(cases, 250)

    def test_description_truncations_and_flips(self):
        cases = 0
        for cut in range(len(XML) + 1):
            cases += 1
            result = ssdp.parse_description(XML[:cut])
            self.assertTrue(result is None or isinstance(result, dict), (cut, result))
        rng = random.Random(SEED)
        for _ in range(150):
            cases += 1
            result = ssdp.parse_description(_flip_bytes(rng, XML, rng.randrange(1, 5)))
            self.assertTrue(result is None or isinstance(result, dict), result)
        self.assertGreaterEqual(cases, 400)

    def test_description_bogus_encoding_returns_none(self):
        # ElementTree raises LookupError (not ParseError) for an unknown declared
        # encoding; parse_description's contract is "None when unusable", so the
        # bogus encoding must come back as None, never as an escaping exception.
        self.assertIsNone(
            ssdp.parse_description(b'<?xml version="1.0" encoding="bogus-codec-zz"?><root/>'))


class IngestMdnsFuzzTests(unittest.TestCase):
    def test_seeded_mutations_no_crash_no_phantom(self):
        rng = random.Random(SEED)
        cases = 0
        for _ in range(350):
            cases += 1
            inst = _mdns_case(rng)
            registry = Registry()
            with self.subTest(case=cases, inst=repr(inst)[:160]):
                out = ingest_mdns(registry, {'instances': [inst]}, SALT)
                self.assertEqual(set(out), {'ingested', 'capped'})
                if not _mdns_registrable(inst):
                    self.assertEqual(len(registry.devices), 0)
                    self.assertEqual(out['ingested'], 0)
                _assert_clean_snapshot(self, registry)
        self.assertEqual(cases, 350)

    def test_result_level_garbage(self):
        for result in (None, 'junk', 42, [], {}, {'instances': None}, {'instances': 'ab'},
                       {'instances': {'a': 1}}, {'instances': [None, 'x', 42, [], b'\xff']}, {'devices': []}):
            registry = Registry()
            out = ingest_mdns(registry, result, SALT)
            self.assertEqual(out, {'ingested': 0, 'capped': 0}, result)
            self.assertEqual(len(registry.devices), 0, result)

    def test_duplicates_and_contradictions(self):
        registry = Registry()
        ingest_mdns(registry, {'instances': [copy.deepcopy(CAST), copy.deepcopy(CAST)]}, SALT)
        self.assertEqual(len(registry.devices), 1)
        contradictory = dict(copy.deepcopy(CAST), txt={'id': 'cast-other', 'fn': 'Other Name'}, port=99999)
        ingest_mdns(registry, {'instances': [contradictory]}, SALT)
        self.assertEqual(len(registry.devices), 1)  # same strong host identity merges
        _assert_clean_snapshot(self, registry)

    def test_storm_does_not_poison_later_valid_announcements(self):
        rng = random.Random(SEED)
        registry = Registry()
        valids = [copy.deepcopy(CAST), copy.deepcopy(MDNS_INSTANCES[0]), copy.deepcopy(MDNS_INSTANCES[1])]
        for inst in valids:
            ingest_mdns(registry, {'instances': [inst]}, SALT)
        for _ in range(40):
            ingest_mdns(registry, {'instances': [_mdns_case(rng)]}, SALT)
        for inst in valids:  # valid announcements still discovered after the storm
            ingest_mdns(registry, {'instances': [copy.deepcopy(inst)]}, SALT)
        labels = {d['label'] for d in registry.snapshot()['devices']}
        self.assertIn('Living Room TV', labels)
        self.assertIn('SM-L310', labels)
        self.assertIn('freebox server', labels)  # assemble() lowercases instance names
        _assert_clean_snapshot(self, registry)

    def test_minimal_regressions(self):
        # port='x' crashed int() after upsert and aborted the batch.
        registry = Registry()
        out = ingest_mdns(registry, {'instances': [dict(copy.deepcopy(CAST), port='x')]}, SALT)
        self.assertEqual(out['ingested'], 1)
        self.assertNotIn('endpoints', next(iter(registry.devices.values())))
        # txt bt as a 17-element list crashed in mac_is_randomized (.split).
        registry = Registry()
        ingest_mdns(registry, {'instances': [dict(copy.deepcopy(CAST), txt={'bt': ['0'] * 17})]}, SALT)
        self.assertEqual(len(registry.devices), 1)
        # service as int crashed on string concatenation; missing category KeyErrored.
        registry = Registry()
        ingest_mdns(registry, {'instances': [dict(copy.deepcopy(CAST), service=123)]}, SALT)
        self.assertEqual(len(registry.devices), 0)
        registry = Registry()
        inst = copy.deepcopy(CAST)
        del inst['category']
        ingest_mdns(registry, {'instances': [inst]}, SALT)
        self.assertEqual(len(registry.devices), 1)
        # float('inf') port crashed inside cast endpoint conversion.
        registry = Registry()
        ingest_mdns(registry, {'instances': [dict(copy.deepcopy(CAST), port=float('inf'))]}, SALT)
        self.assertEqual(len(registry.devices), 1)
        _assert_clean_snapshot(self, registry)


class IngestSsdpFuzzTests(unittest.TestCase):
    def test_seeded_mutations_no_crash_no_phantom(self):
        rng = random.Random(SEED)
        cases = 0
        for _ in range(300):
            cases += 1
            dev = _ssdp_case(rng)
            registry = Registry()
            with self.subTest(case=cases, dev=repr(dev)[:160]):
                out = ingest_ssdp(registry, {'devices': [dev]}, SALT)
                self.assertEqual(set(out), {'ingested', 'capped'})
                if not _ssdp_registrable(dev):
                    self.assertEqual(len(registry.devices), 0)
                    self.assertEqual(out['ingested'], 0)
                _assert_clean_snapshot(self, registry)
        self.assertEqual(cases, 300)

    def test_result_level_garbage(self):
        for result in (None, 'junk', 42, [], {}, {'devices': None}, {'devices': 'ab'},
                       {'devices': [None, 'x', 42, []]}):
            registry = Registry()
            out = ingest_ssdp(registry, result, SALT)
            self.assertEqual(out, {'ingested': 0, 'capped': 0}, result)
            self.assertEqual(len(registry.devices), 0, result)

    def test_duplicates_and_contradictions(self):
        registry = Registry()
        ingest_ssdp(registry, {'devices': [copy.deepcopy(SSDP_SEED), copy.deepcopy(SSDP_SEED)]}, SALT)
        self.assertEqual(len(registry.devices), 1)
        contradictory = copy.deepcopy(SSDP_SEED)
        contradictory['description'] = dict(contradictory['description'], friendly_name='Renamed TV', udn='uuid:other')
        contradictory['uuid'] = 'uuid:other'
        ingest_ssdp(registry, {'devices': [contradictory]}, SALT)
        self.assertEqual(len(registry.devices), 2)
        _assert_clean_snapshot(self, registry)

    def test_storm_does_not_poison_later_valid_announcements(self):
        rng = random.Random(SEED)
        registry = Registry()
        ingest_ssdp(registry, {'devices': [copy.deepcopy(SSDP_SEED)]}, SALT)
        for _ in range(40):
            ingest_ssdp(registry, {'devices': [_ssdp_case(rng)]}, SALT)
        second = copy.deepcopy(SSDP_SEED)
        second['uuid'] = 'uuid:tv-9'
        second['description'] = dict(second['description'], udn='uuid:tv-9', friendly_name='Kitchen TV')
        ingest_ssdp(registry, {'devices': [second]}, SALT)
        labels = {d['label'] for d in registry.snapshot()['devices']}
        self.assertIn('Living Room', labels)
        self.assertIn('Kitchen TV', labels)
        _assert_clean_snapshot(self, registry)

    def test_minimal_regressions(self):
        # types=None crashed on list concatenation and aborted the batch.
        registry = Registry()
        out = ingest_ssdp(registry, {'devices': [dict(copy.deepcopy(SSDP_SEED), types=None)]}, SALT)
        self.assertEqual(out['ingested'], 1)
        # No uuid and no description UDN KeyErrored on d['uuid'].
        registry = Registry()
        dev = copy.deepcopy(SSDP_SEED)
        del dev['uuid']
        dev['description'] = {'friendly_name': 'NoIdentity'}
        ingest_ssdp(registry, {'devices': [dev]}, SALT)
        self.assertEqual(len(registry.devices), 0)
        # Description as a plain string crashed on .get.
        registry = Registry()
        ingest_ssdp(registry, {'devices': [dict(copy.deepcopy(SSDP_SEED), description='oops')]}, SALT)
        self.assertEqual(len(registry.devices), 1)


class IngestBleFuzzTests(unittest.TestCase):
    def test_seeded_mutations_no_crash_no_phantom(self):
        rng = random.Random(SEED)
        cases = 0
        for _ in range(300):
            cases += 1
            dev = _ble_case(rng)
            registry = Registry()
            with self.subTest(case=cases, dev=repr(dev)[:160]):
                out = ingest_ble(registry, {'devices': [dev]}, SALT)
                self.assertEqual(set(out), {'ingested', 'capped'})
                if not _ble_registrable(dev):
                    self.assertEqual(len(registry.devices), 0)
                    self.assertEqual(out['ingested'], 0)
                _assert_clean_snapshot(self, registry)
        self.assertEqual(cases, 300)

    def test_bthome_hex_truncations_all_lengths(self):
        cases = 0
        for cut in range(len(BTHOME_HEX) + 1):
            cases += 1
            dev = copy.deepcopy(BLE_SEEDS[2])
            dev['service_data_bthome'] = BTHOME_HEX[:cut]
            registry = Registry()
            out = ingest_ble(registry, {'devices': [dev]}, SALT)
            self.assertEqual(out['ingested'], 1, cut)
            _assert_clean_snapshot(self, registry)
        self.assertGreaterEqual(cases, 30)

    def test_result_level_garbage(self):
        for result in (None, 'junk', 42, [], {}, {'devices': None}, {'devices': 'ab'},
                       {'devices': [None, 'x', 42, []]}):
            registry = Registry()
            out = ingest_ble(registry, result, SALT)
            self.assertEqual(out, {'ingested': 0, 'capped': 0}, result)
            self.assertEqual(len(registry.devices), 0, result)

    def test_storm_does_not_poison_later_valid_announcements(self):
        rng = random.Random(SEED)
        registry = Registry()
        ingest_ble(registry, {'devices': [copy.deepcopy(BLE_SEEDS[0])]}, SALT)
        for _ in range(40):
            ingest_ble(registry, {'devices': [_ble_case(rng)]}, SALT)
        ingest_ble(registry, {'devices': [copy.deepcopy(BLE_SEEDS[1])]}, SALT)
        labels = {d['label'] for d in registry.snapshot()['devices']}
        self.assertIn('Thermo', labels)
        self.assertIn('Watch', labels)
        _assert_clean_snapshot(self, registry)

    def test_minimal_regressions(self):
        # company_ids as a bare int crashed on iteration; missing address_kind KeyErrored.
        registry = Registry()
        out = ingest_ble(registry, {'devices': [dict(copy.deepcopy(BLE_SEEDS[0]), company_ids=76)]}, SALT)
        self.assertEqual(out['ingested'], 1)
        registry = Registry()
        dev = copy.deepcopy(BLE_SEEDS[0])
        del dev['address_kind']
        ingest_ble(registry, {'devices': [dev]}, SALT)
        self.assertEqual(len(registry.devices), 1)
        # Address as int crashed on .lower().
        registry = Registry()
        ingest_ble(registry, {'devices': [dict(copy.deepcopy(BLE_SEEDS[0]), address=123)]}, SALT)
        self.assertEqual(len(registry.devices), 0)


class AiDiscoveryFuzzTests(unittest.TestCase):
    def test_verify_seeded_mutations_only_discovery_error(self):
        rng = random.Random(SEED)
        live = {'Android TV', 'Smartwatch'}
        cases = 0
        for _ in range(350):
            cases += 1
            doc = _ai_case(rng)
            with self.subTest(case=cases, doc=repr(doc)[:160]):
                rep, rejected = _attempt(
                    lambda: ai_disc.verify_report(doc, copy.deepcopy(AI_DEVICE), copy.deepcopy(AI_PEERS), copy.deepcopy(AI_DOCS)),
                    ai_disc.DiscoveryError)
                if rejected is None:
                    self.assertIsInstance(rep['summary'], str)
                    self.assertLessEqual(len(rep['summary']), 1000)
                    for cap in rep['capabilities']:
                        self.assertIsInstance(cap['skill_id'], str)
                        self.assertTrue(set(cap['peers']) <= live, cap)
                        self.assertTrue(set(cap['needs']) <= ai_disc.NEEDS_VOCAB, cap)
                    for combo in rep['combinations']:
                        self.assertTrue(all(isinstance(s, str) for s in combo['skills']), combo)
                    self.assertTrue(all(isinstance(u, str) and len(u) <= 500 for u in rep['unknowns']))
        self.assertEqual(cases, 350)

    def test_verify_garbage_device_peers_docs(self):
        for device, peers, docs in (
                (None, None, None), ('junk', 'junk', 'junk'), (42, [42, None], [42]),
                (dict(AI_DEVICE, category=123), None, None),
                (dict(AI_DEVICE, category=['tv'], handles={'WIFI': 'h'}), [None], [{'excerpt': 42}])):
            with self.subTest(device=repr(device)[:60]):
                _, rejected = _attempt(
                    lambda: ai_disc.verify_report(copy.deepcopy(AI_GOOD), device, peers, docs),
                    ai_disc.DiscoveryError)
                self.assertIn(rejected, (None, 'DiscoveryError'))

    def test_explain_content_truncations_all_lengths(self):
        content = json.dumps(AI_GOOD)
        cases = 0
        for cut in range(len(content) + 1):
            cases += 1
            mutated = content[:cut]
            with self.subTest(cut=cut):
                rep, rejected = _attempt(
                    lambda: ai_disc.explain_device(copy.deepcopy(AI_DEVICE), copy.deepcopy(AI_PEERS),
                                                   copy.deepcopy(AI_DOCS), lambda prompt, m=mutated: {'content': m}),
                    ai_disc.DiscoveryError)
                if rejected is None:
                    self.assertIn('capabilities', rep)
        self.assertGreaterEqual(cases, 300)

    def test_explain_seeded_corruptions_and_non_str_content(self):
        rng = random.Random(SEED)
        content = json.dumps(AI_GOOD)
        cases = 0
        for _ in range(120):
            cases += 1
            chars = list(content)
            for _ in range(rng.randrange(1, 5)):
                chars[rng.randrange(len(chars))] = rng.choice('{}[]",:0x\\')
            mutated = ''.join(chars)
            with self.subTest(case=cases):
                _, rejected = _attempt(
                    lambda: ai_disc.explain_device(copy.deepcopy(AI_DEVICE), copy.deepcopy(AI_PEERS),
                                                   copy.deepcopy(AI_DOCS), lambda prompt, m=mutated: {'content': m}),
                    ai_disc.DiscoveryError)
                self.assertIn(rejected, (None, 'DiscoveryError'))
        for bad_content in (None, 42, 3.14, ['x'], {'a': 1}, b'{}', json.dumps(AI_GOOD).encode(), True):
            cases += 1
            with self.assertRaises(ai_disc.DiscoveryError, msg=repr(bad_content)[:60]):
                ai_disc.explain_device(copy.deepcopy(AI_DEVICE), [], [], lambda prompt, c=bad_content: {'content': c})
        for bad_res in (None, 'junk', 42, [], {}):
            cases += 1
            with self.assertRaises(ai_disc.DiscoveryError, msg=repr(bad_res)[:60]):
                ai_disc.explain_device(copy.deepcopy(AI_DEVICE), [], [], lambda prompt, r=bad_res: r)
        with self.assertRaises(ai_disc.DiscoveryError):
            ai_disc.explain_device(copy.deepcopy(AI_DEVICE), [], [], lambda prompt: {'content': '[' * 2000 + ']' * 2000})
        cases += 1
        self.assertGreaterEqual(cases, 120)

    def test_build_prompt_garbage_containers(self):
        cases = 0
        for peers in (None, 'junk', 42, [None, 'x', 42, []], {'a': 1}):
            for docs in (None, 'junk', 42, [None, 'x', 42], [{'source': 's', 'excerpt': 42}]):
                cases += 1
                with self.subTest(peers=repr(peers)[:40], docs=repr(docs)[:40]):
                    prompt = ai_disc.build_prompt(copy.deepcopy(AI_DEVICE), peers, docs)
                    self.assertIsInstance(prompt, str)
        for device in (None, 'junk', 42, [], {}, dict(AI_DEVICE, category=123, handles={'WIFI': 'h'}),
                       dict(AI_DEVICE, label=['x'], handles={'WIFI': 'h'})):
            cases += 1
            prompt = ai_disc.build_prompt(device, [], [])
            self.assertIsInstance(prompt, str)
        self.assertGreaterEqual(cases, 30)

    def test_minimal_regressions(self):
        # capabilities as a bare int crashed with TypeError instead of a clean verdict.
        rep = ai_disc.verify_report(dict(copy.deepcopy(AI_GOOD), capabilities=42),
                                     copy.deepcopy(AI_DEVICE), copy.deepcopy(AI_PEERS), [])
        self.assertEqual(rep['capabilities'], [])
        # Unhashable skill_id crashed the SKILLS membership test.
        doc = copy.deepcopy(AI_GOOD)
        doc['capabilities'][0]['skill_id'] = ['app_launch']
        rep = ai_disc.verify_report(doc, copy.deepcopy(AI_DEVICE), copy.deepcopy(AI_PEERS), [])
        self.assertEqual(len(rep['capabilities']), 1)
        self.assertEqual(len(rep['dropped']), 1)
        # Unhashable peer entry crashed the live-label set lookup.
        doc = copy.deepcopy(AI_GOOD)
        doc['capabilities'][0]['peers'] = [['Smartwatch']]
        rep = ai_disc.verify_report(doc, copy.deepcopy(AI_DEVICE), copy.deepcopy(AI_PEERS), [])
        self.assertEqual(rep['capabilities'][0]['peers'], [])
        # Valid JSON returned as bytes crashed on .encode() after parsing.
        with self.assertRaises(ai_disc.DiscoveryError):
            ai_disc.explain_device(copy.deepcopy(AI_DEVICE), [], [],
                                   lambda prompt: {'content': json.dumps(AI_GOOD).encode()})
        # Non-str category with live handles crashed inside candidates_for.
        rep = ai_disc.verify_report(copy.deepcopy(AI_GOOD),
                                     dict(AI_DEVICE, category=123), copy.deepcopy(AI_PEERS), [])
        self.assertEqual(rep['capabilities'], [])


if __name__ == '__main__':
    unittest.main()
