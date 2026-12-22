import json
import socket
import threading
from types import SimpleNamespace
import unittest
from unittest import mock
import os
import tempfile
from pathlib import Path


import dev.tuya_link as tuya_link_mod
from dev.tuya_link import cloud_fetch_devices
from src.adapters import mqtt, tuya_local
from src.runtime import api_v2
from src.fabric.ha_mqtt_bridge import (
    COMMAND_WILDCARD,
    HaMqttBridge,
    availability_topic,
    build_discovery_configs,
    command_topic,
    discovery_topic,
    state_topic,
)


class _MonkeyPatchShim:
    """Minimal monkeypatch stand-in so these tests run under plain `unittest discover` too."""

    def __init__(self):
        self._undo = []

    def setattr(self, target, name, value=None, raising=True):
        patcher = mock.patch.object(target, name, value, create=not raising)
        patcher.start()
        self._undo.append(patcher.stop)

    def setenv(self, key, value):
        patcher = mock.patch.dict(os.environ, {key: value})
        patcher.start()
        self._undo.append(patcher.stop)

    def delenv(self, key, raising=True):
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        os.environ.pop(key, None)
        self._undo.append(patcher.stop)

    def undo(self):
        for stop in reversed(self._undo):
            stop()
        self._undo.clear()


def _read_mqtt_str(buf, pos):
    ln = int.from_bytes(buf[pos:pos + 2], 'big')
    start = pos + 2
    end = start + ln
    return buf[start:end], end


class _FakeSocket:
    def __init__(self, incoming=b''):
        self.sent = []
        self._incoming = bytearray(incoming)
        self.closed = False
        self.timeout = None

    def settimeout(self, timeout):
        self.timeout = timeout

    def sendall(self, data):
        self.sent.append(bytes(data))

    def recv(self, size):
        if not self._incoming:
            raise socket.timeout('timed out')
        chunk = bytes(self._incoming[:size])
        del self._incoming[:size]
        return chunk

    def close(self):
        self.closed = True


class _FakeMqttClient:
    def __init__(self, **kwargs):
        self.init_kwargs = kwargs
        self.connect_calls = []
        self.published = []
        self.subscriptions = []
        self.inbox = []
        self.closed = False

    def connect(self, **kwargs):
        self.connect_calls.append(kwargs)
        return True

    def subscribe(self, filt, qos=0):
        self.subscriptions.append((filt, qos))

    def publish(self, topic, payload, qos=0, timeout=5.0, retain=False):
        self.published.append((topic, payload, retain))

    def poll(self, timeout=0.2):
        batch = list(self.inbox)
        self.inbox.clear()
        return batch

    def close(self):
        self.closed = True


class TestHaMqttBridge(unittest.TestCase):
    def setUp(self):
        self._mp = _MonkeyPatchShim()
        self.addCleanup(self._mp.undo)
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        self.tmp_path = Path(self._tmpdir.name)

    def test_encode_connect_without_lwt_backwards_compatible(self):
        pkt = mqtt.encode_connect('cid1', keepalive=45, username='alice', password='secret', clean=True)
        assert pkt[0] == 0x10
        rem_len, pos = mqtt._decode_remaining(pkt, 1)
        body = pkt[pos:pos + rem_len]
        proto, idx = _read_mqtt_str(body, 0)
        assert proto == b'MQTT'
        assert body[idx] == 4
        flags = body[idx + 1]
        assert flags == (0x80 | 0x40 | 0x02)
        assert (flags & 0x04) == 0
        assert (flags & 0x20) == 0
        keepalive = int.from_bytes(body[idx + 2:idx + 4], 'big')
        assert keepalive == 45
        cid, idx = _read_mqtt_str(body, idx + 4)
        user, idx = _read_mqtt_str(body, idx)
        pwd, idx = _read_mqtt_str(body, idx)
        assert (cid, user, pwd) == (b'cid1', b'alice', b'secret')
        assert idx == len(body)



    def test_encode_connect_with_lwt_flags_and_payload_order(self):
        pkt = mqtt.encode_connect(
            'bridge-1',
            keepalive=30,
            username='ha',
            password='pw',
            clean=True,
            will_topic='openbridge/tuya/availability',
            will_payload=b'offline',
            will_qos=1,
            will_retain=True,
        )
        assert pkt[0] == 0x10
        rem_len, pos = mqtt._decode_remaining(pkt, 1)
        body = pkt[pos:pos + rem_len]
        proto, idx = _read_mqtt_str(body, 0)
        assert proto == b'MQTT'
        assert body[idx] == 4
        flags = body[idx + 1]
        expected_flags = 0x80 | 0x40 | 0x20 | (1 << 3) | 0x04 | 0x02
        assert flags == expected_flags
        cid, idx = _read_mqtt_str(body, idx + 4)
        w_topic, idx = _read_mqtt_str(body, idx)
        w_payload, idx = _read_mqtt_str(body, idx)
        user, idx = _read_mqtt_str(body, idx)
        pwd, idx = _read_mqtt_str(body, idx)
        assert cid == b'bridge-1'
        assert w_topic == b'openbridge/tuya/availability'
        assert w_payload == b'offline'
        assert user == b'ha'
        assert pwd == b'pw'
        assert idx == len(body)



    def test_client_connect_lwt_and_publish_retain(self):
        monkeypatch = self._mp
        connack = b'\x20\x02\x00\x00'
        fake_sock = _FakeSocket(incoming=connack)
        monkeypatch.setattr(socket, 'create_connection', lambda addr, timeout=None: fake_sock)

        client = mqtt.Client(
            '127.0.0.1',
            client_id='test-ob',
            will_topic='openbridge/tuya/availability',
            will_payload=b'offline',
            will_qos=0,
            will_retain=True,
        )
        assert client.connect() is True
        connect_pkt = fake_sock.sent[0]
        assert connect_pkt[0] == 0x10
        _, pos = mqtt._decode_remaining(connect_pkt, 1)
        flags = connect_pkt[pos + 7]
        assert (flags & 0x04) == 0x04
        assert (flags & 0x20) == 0x20

        client.publish('openbridge/tuya/dev1/state', 'ON', retain=True)
        client.publish('openbridge/tuya/dev1/state', 'OFF', retain=False)
        pub_retained = fake_sock.sent[1]
        pub_plain = fake_sock.sent[2]
        assert (pub_retained[0] >> 4) == 3
        assert (pub_retained[0] & 0x01) == 1
        assert (pub_plain[0] >> 4) == 3
        assert (pub_plain[0] & 0x01) == 0
        client.close()



    def test_save_upsert_and_remove_links(self):
        tmp_path = self.tmp_path
        p = tmp_path / 'tuya.json'
        sw1 = {
            'profile': 'tuya-switch-v1',
            'device_id': 'dev_sw_1',
            'ip': '192.168.1.10',
            'local_key': '0123456789abcdef',
            'version': '3.4',
            'label': 'Salon',
        }
        sw2 = {
            'profile': 'tuya-switch-v1',
            'device_id': 'dev_sw_2',
            'ip': '192.168.1.11',
            'local_key': 'fedcba9876543210',
            'version': '3.5',
            'label': 'Bureau',
        }

        tuya_local.save_links([sw1], path=p)
        raw = json.loads(p.read_text(encoding='utf-8'))
        assert raw['schema'] == 2
        assert raw['device_id'] == 'dev_sw_1'

        tuya_local.upsert_link(sw2, path=p)
        raw = json.loads(p.read_text(encoding='utf-8'))
        assert raw['schema'] == 3
        assert len(raw['devices']) == 2

        updated_sw1 = dict(sw1, ip='192.168.1.99', label='Salon Nord')
        tuya_local.upsert_link(updated_sw1, path=p)
        links = tuya_local.owner_links(p)
        assert len(links) == 2
        assert next(d for d in links if d['device_id'] == 'dev_sw_1')['ip'] == '192.168.1.99'

        assert tuya_local.remove_link('does_not_exist', path=p) is False
        assert tuya_local.remove_link('dev_sw_2', path=p) is True
        raw = json.loads(p.read_text(encoding='utf-8'))
        assert raw['schema'] == 2
        assert raw['device_id'] == 'dev_sw_1'

        assert tuya_local.remove_link('dev_sw_1', path=p) is True
        raw = json.loads(p.read_text(encoding='utf-8'))
        assert raw == {'schema': 3, 'devices': []}
        assert tuya_local.owner_links(p) == []

        with self.assertRaises(tuya_local.TuyaBlocked):
            tuya_local.save_links([dict(sw1, profile='unknown-profile')], path=p)
        with self.assertRaises(tuya_local.TuyaBlocked):
            tuya_local.save_links([dict(sw1, local_key='short')], path=p)



    def test_cloud_fetch_devices_maps_categories_and_correlates_lan(self):
        tmp_path = self.tmp_path
        calls = []

        class _FakeCloud:
            def __init__(self, apiRegion, apiKey, apiSecret):
                calls.append(('init', apiRegion, apiKey))

            def cloudrequest(self, endpoint):
                calls.append(('req', endpoint))
                if endpoint == '/v1.0/devices/dev_known':
                    return {'success': True, 'result': {'uid': 'user_42'}}
                if endpoint == '/v1.0/users/user_42/devices':
                    return {
                        'success': True,
                        'result': [
                            {
                                'id': 'sw_1',
                                'name': 'Douille Salon',
                                'local_key': 'aaaaaaaaaaaaaaaa',
                                'category': 'cz',
                                'product_name': 'Smart Socket',
                                'ip': '82.1.2.3',
                            },
                            {
                                'id': 'bulb_1',
                                'name': 'Plafonnier',
                                'local_key': 'bbbbbbbbbbbbbbbb',
                                'category': 'dj',
                                'product_name': 'WiFi Bulb',
                                'ip': '',
                            },
                            {
                                'id': 'vac_1',
                                'name': 'Aspirateur',
                                'local_key': 'cccccccccccccccc',
                                'category': 'sd',
                                'product_name': 'Robot Vac',
                                'ip': '192.168.1.50',
                            },
                            {
                                'id': 'sensor_1',
                                'name': 'Thermo',
                                'local_key': 'dddddddddddddddd',
                                'category': 'wsdcg',
                                'product_name': 'Temp Sensor',
                                'ip': '',
                            },
                        ],
                    }
                raise AssertionError(f'Unexpected endpoint {endpoint}')

        p = tmp_path / 'tuya.json'
        tuya_local.save_links([{
            'profile': 'tuya-vacuum-v1',
            'device_id': 'dev_known',
            'ip': '192.168.1.50',
            'local_key': 'cccccccccccccccc',
            'version': '3.4',
        }], path=p)

        lan = [
            {'device_id': 'sw_1', 'ip': '192.168.1.40', 'version': '3.5'},
            {'device_id': 'bulb_1', 'ip': '192.168.1.41', 'version': '3.3'},
        ]
        fetched = cloud_fetch_devices(
            api_key='my_key',
            api_secret='my_secret',
            region='eu',
            cloud_factory=_FakeCloud,
            lan_devices=lan,
            links_path=p,
        )
        assert ('req', '/v1.0/devices/dev_known') in calls
        assert ('req', '/v1.0/users/user_42/devices') in calls

        by_id = {d['device_id']: d for d in fetched}
        assert by_id['sw_1']['profile'] == 'tuya-switch-v1'
        assert by_id['sw_1']['ip'] == '192.168.1.40'
        assert by_id['sw_1']['version'] == '3.5'
        assert by_id['bulb_1']['profile'] == 'tuya-switch-v1'
        assert by_id['bulb_1']['ip'] == '192.168.1.41'
        assert by_id['bulb_1']['version'] == '3.3'
        assert by_id['vac_1']['profile'] == 'tuya-vacuum-v1'
        assert by_id['sensor_1']['profile'] is None



    def test_build_discovery_configs_filters_switches(self):
        sw = SimpleNamespace(device_id='sw1', profile='tuya-switch-v1', label='Lampe Salon')
        vac = SimpleNamespace(device_id='vac1', profile='tuya-vacuum-v1', label='Aspirateur')
        configs = build_discovery_configs([sw, vac])
        assert list(configs.keys()) == [discovery_topic('sw1', domain='switch')]
        cfg = configs[discovery_topic('sw1')]
        assert cfg['unique_id'] == 'openbridge_sw1'
        assert cfg['name'] == 'Lampe Salon'
        assert cfg['payload_on'] == 'ON'
        assert cfg['payload_off'] == 'OFF'
        assert cfg['state_topic'] == state_topic('sw1')
        assert cfg['command_topic'] == command_topic('sw1')
        assert cfg['availability_topic'] == availability_topic()
        assert cfg['device']['identifiers'] == ['openbridge_sw1']



    def test_ha_mqtt_bridge_publish_discovery_and_handle_messages(self):
        monkeypatch = self._mp
        fake_client = _FakeMqttClient()
        dev_state = {'sw1': False, 'sw2': True}
        cmd_log = []

        sw1 = SimpleNamespace(device_id='sw1', profile='tuya-switch-v1', label='Douille 1')
        sw2 = SimpleNamespace(device_id='sw2', profile='tuya-switch-v1', label='Douille 2')
        vac = SimpleNamespace(device_id='vac1', profile='tuya-vacuum-v1', label='Robot')

        def fake_read(dev):
            return {'switch': dev_state[dev.device_id]}

        def fake_command(dev, cmd):
            cmd_log.append((dev.device_id, cmd))
            if cmd == 'turn_on':
                dev_state[dev.device_id] = True
            elif cmd == 'turn_off':
                dev_state[dev.device_id] = False
            return {'switch': dev_state[dev.device_id]}

        monkeypatch.setattr(tuya_local, 'read', fake_read, raising=False)
        monkeypatch.setattr(tuya_local, 'command', fake_command, raising=False)

        bridge = HaMqttBridge(
            [sw1, sw2, vac],
            mqtt_client_factory=lambda **kw: fake_client,
            host='127.0.0.1',
            port=1883,
        )
        configs = bridge.publish_discovery()
        assert len(configs) == 2

        assert fake_client.connect_calls[0]['will_topic'] == availability_topic()
        assert fake_client.connect_calls[0]['will_payload'] == b'offline'
        assert fake_client.connect_calls[0]['will_retain'] is True

        published_map = {t: (p, r) for t, p, r in fake_client.published}
        assert published_map[availability_topic()] == ('online', True)
        assert published_map[state_topic('sw1')] == ('OFF', True)
        assert published_map[state_topic('sw2')] == ('ON', True)
        cfg_payload, cfg_retain = published_map[discovery_topic('sw1')]
        assert cfg_retain is True
        assert json.loads(cfg_payload)['unique_id'] == 'openbridge_sw1'

        fake_client.published.clear()

        assert bridge.handle_message(command_topic('sw1'), b'ON') == 'ON'
        assert cmd_log[-1] == ('sw1', 'turn_on')
        assert fake_client.published[-1] == (state_topic('sw1'), 'ON', True)

        assert bridge.handle_message(command_topic('sw1'), 'OFF') == 'OFF'
        assert cmd_log[-1] == ('sw1', 'turn_off')
        assert fake_client.published[-1] == (state_topic('sw1'), 'OFF', True)

        assert bridge.handle_message(command_topic('sw1'), b'TOGGLE') == 'ON'
        assert cmd_log[-1] == ('sw1', 'turn_on')
        assert fake_client.published[-1] == (state_topic('sw1'), 'ON', True)

        assert bridge.handle_message(command_topic('sw1'), b'TOGGLE') == 'OFF'
        assert cmd_log[-1] == ('sw1', 'turn_off')
        assert fake_client.published[-1] == (state_topic('sw1'), 'OFF', True)

        assert bridge.handle_message(command_topic('sw1'), b'{"state": "ON"}') == 'ON'
        assert cmd_log[-1] == ('sw1', 'turn_on')
        assert fake_client.published[-1] == (state_topic('sw1'), 'ON', True)

        assert bridge.handle_message(command_topic('unknown'), b'ON') is None
        assert bridge.handle_message(command_topic('sw1'), b'INVALID') is None

        fake_client.inbox.append((command_topic('sw2'), b'OFF'))
        handled = bridge.step(timeout=0.1)
        assert fake_client.subscriptions == [(COMMAND_WILDCARD, 0)]
        assert handled == [(command_topic('sw2'), 'OFF')]
        assert dev_state['sw2'] is False

        stop = threading.Event()
        stop.set()
        bridge.serve(stop_event=stop, poll_timeout=0.05)
        assert fake_client.closed is True



    def test_api_v2_tuya_routes_registered(self):
        assert '/api/v2/tuya/devices' in api_v2.GET_ROUTES
        for route in (
            '/api/v2/tuya/scan',
            '/api/v2/tuya/link',
            '/api/v2/tuya/cloud-import',
            '/api/v2/tuya/unlink',
            '/api/v2/ha/publish-mqtt',
        ):
            assert route in api_v2.POST_ROUTES



    def test_api_v2_tuya_devices_lists_links_without_local_key(self):
        monkeypatch = self._mp
        tmp_path = self.tmp_path
        p = tmp_path / 'tuya.json'
        secret1 = 's3cr3tkey0000001'
        secret2 = 's3cr3tkey0000002'
        tuya_local.save_links([
            {
                'profile': 'tuya-switch-v1',
                'device_id': 'sw_salon',
                'ip': '192.168.1.20',
                'local_key': secret1,
                'version': '3.4',
                'label': 'Douille Salon',
            },
            {
                'profile': 'tuya-vacuum-v1',
                'device_id': 'vac_main',
                'ip': '192.168.1.21',
                'local_key': secret2,
                'version': '3.5',
                'label': 'Aspirateur',
            },
        ], path=p)

        orig_owner = tuya_local.owner_links
        monkeypatch.setattr(tuya_local, 'owner_links', lambda path=p: orig_owner(path))

        server = SimpleNamespace(tuya='cached')
        status, data = api_v2.get(server, '/api/v2/tuya/devices', '')
        assert status == 200
        assert data['count'] == 2
        serialized = json.dumps(data)
        assert 'local_key' not in serialized
        assert secret1 not in serialized
        assert secret2 not in serialized
        for dev in data['devices']:
            assert set(dev.keys()) == {'device_id', 'ip', 'profile', 'version', 'label', 'source'}



    def test_api_v2_tuya_scan_annotates_linked(self):
        monkeypatch = self._mp
        tmp_path = self.tmp_path
        p = tmp_path / 'tuya.json'
        secret = 'abcdef0123456789'
        tuya_local.save_links([{
            'profile': 'tuya-switch-v1',
            'device_id': 'sw_linked',
            'ip': '192.168.1.30',
            'local_key': secret,
            'version': '3.4',
            'label': 'Lampe',
        }], path=p)

        seen_timeouts = []
        orig_owner = tuya_local.owner_links
        monkeypatch.setattr(tuya_local, 'owner_links', lambda path=p: orig_owner(path))
        monkeypatch.setattr(
            tuya_local,
            'scan_lan',
            lambda timeout=4.0: (seen_timeouts.append(timeout) or [
                {'device_id': 'sw_linked', 'ip': '192.168.1.30', 'version': '3.4'},
                {'device_id': 'sw_new', 'ip': '192.168.1.31', 'version': '3.5'},
            ]),
        )

        server = SimpleNamespace(tuya='cached')
        status, data = api_v2.post(server, '/api/v2/tuya/scan', {'timeout': 2.5})
        assert status == 200
        assert seen_timeouts == [2.5]
        by_id = {d['device_id']: d for d in data['devices']}
        assert by_id['sw_linked']['linked'] is True
        assert by_id['sw_new']['linked'] is False
        serialized = json.dumps(data)
        assert 'local_key' not in serialized
        assert secret not in serialized



    def test_api_v2_tuya_link_resolves_ip_verifies_and_redacts(self):
        monkeypatch = self._mp
        tmp_path = self.tmp_path
        p = tmp_path / 'tuya.json'
        secret = '1122334455667788'
        orig_owner = tuya_local.owner_links
        orig_upsert = tuya_local.upsert_link
        verified_ids = []

        class _FakeSwitch:
            def __init__(self, link):
                self.device_id = link['device_id']
                self.profile = link['profile']
                self.label = link.get('label', '')

            def facts(self):
                verified_ids.append(self.device_id)
                return {'device_id': self.device_id, 'switch': False, 'local_key': secret}

        monkeypatch.setattr(tuya_local, 'owner_links', lambda path=p: orig_owner(path))
        monkeypatch.setattr(tuya_local, 'upsert_link', lambda entry, path=p: orig_upsert(entry, path=path))
        monkeypatch.setattr(
            tuya_local,
            'scan_lan',
            lambda timeout=4.0: [{'device_id': 'sw_auto', 'ip': '192.168.1.77', 'version': '3.5'}],
        )
        monkeypatch.setattr(tuya_local, 'build_tuya_device', lambda link: _FakeSwitch(link))

        server = SimpleNamespace(tuya='stale-instance')

        bad_status, _ = api_v2.post(server, '/api/v2/tuya/link', {
            'device_id': 'sw_auto',
            'local_key': 'too_short',
        })
        assert bad_status == 400
        assert server.tuya == 'stale-instance'

        status, data = api_v2.post(server, '/api/v2/tuya/link', {
            'device_id': 'sw_auto',
            'local_key': secret,
            'ip': 'auto',
            'label': 'Douille Bureau',
            'verify': True,
        })
        assert status == 200
        assert data['ok'] is True
        assert data['device']['device_id'] == 'sw_auto'
        assert data['device']['ip'] == '192.168.1.77'
        assert data['device']['version'] == '3.5'
        assert data['device']['profile'] == 'tuya-switch-v1'
        assert verified_ids == ['sw_auto']
        assert server.tuya is None

        serialized = json.dumps(data)
        assert 'local_key' not in serialized
        assert secret not in serialized
        assert len(tuya_local.owner_links(p)) == 1



    def test_api_v2_tuya_cloud_import_non_blocking_and_hides_secrets(self):
        monkeypatch = self._mp
        tmp_path = self.tmp_path
        p = tmp_path / 'tuya.json'
        api_secret = 'cloud-super-secret-xyz'
        key_online = 'aaaa1111bbbb2222'
        key_offline = 'cccc3333dddd4444'
        orig_owner = tuya_local.owner_links
        orig_upsert = tuya_local.upsert_link

        class _FakeSwitch:
            def __init__(self, link):
                self.device_id = link['device_id']

            def facts(self):
                if self.device_id == 'sw_off':
                    raise TimeoutError(f'unreachable with {key_offline}')
                return {'device_id': self.device_id, 'switch': True}

        monkeypatch.setattr(tuya_local, 'owner_links', lambda path=p: orig_owner(path))
        monkeypatch.setattr(tuya_local, 'upsert_link', lambda entry, path=p: orig_upsert(entry, path=path))
        monkeypatch.setattr(
            tuya_local,
            'scan_lan',
            lambda timeout=4.0: [
                {'device_id': 'sw_on', 'ip': '192.168.1.60', 'version': '3.5'},
                {'device_id': 'sw_off', 'ip': '192.168.1.61', 'version': '3.4'},
            ],
        )
        monkeypatch.setattr(tuya_local, 'build_tuya_device', lambda link: _FakeSwitch(link))
        monkeypatch.setattr(
            tuya_link_mod,
            'cloud_fetch_devices',
            lambda **kw: [
                {'device_id': 'sw_on', 'name': 'Salon', 'local_key': key_online, 'profile': 'tuya-switch-v1', 'ip': ''},
                {'device_id': 'sw_off', 'name': 'Garage', 'local_key': key_offline, 'profile': 'tuya-switch-v1', 'ip': ''},
                {'device_id': 'sensor_x', 'name': 'Thermo', 'local_key': 'eeee5555ffff6666', 'profile': None, 'ip': ''},
            ],
        )

        server = SimpleNamespace(tuya='stale')
        status, data = api_v2.post(server, '/api/v2/tuya/cloud-import', {
            'api_key': 'cloud-key',
            'api_secret': api_secret,
            'region': 'eu',
            'verify': True,
        })
        assert status == 200
        assert data['ok'] is True
        assert data['count'] == 2
        assert server.tuya is None
        by_id = {d['device_id']: d for d in data['imported']}
        assert by_id['sw_on']['online'] is True
        assert by_id['sw_off']['online'] is False
        assert len(data['skipped']) == 1
        assert data['skipped'][0]['device_id'] == 'sensor_x'

        serialized = json.dumps(data)
        assert 'local_key' not in serialized
        assert api_secret not in serialized
        assert key_online not in serialized
        assert key_offline not in serialized



    def test_api_v2_tuya_unlink_removes_and_deletes_empty_file(self):
        monkeypatch = self._mp
        tmp_path = self.tmp_path
        p = tmp_path / 'tuya.json'
        tuya_local.save_links([
            {
                'profile': 'tuya-switch-v1',
                'device_id': 'sw_1',
                'ip': '192.168.1.80',
                'local_key': '0123456789abcdef',
                'version': '3.4',
                'label': 'Switch 1',
            },
            {
                'profile': 'tuya-switch-v1',
                'device_id': 'sw_2',
                'ip': '192.168.1.81',
                'local_key': 'fedcba9876543210',
                'version': '3.4',
                'label': 'Switch 2',
            },
        ], path=p)

        orig_owner = tuya_local.owner_links
        orig_remove = tuya_local.remove_link
        monkeypatch.setattr(tuya_local, 'owner_links', lambda path=p: orig_owner(path))
        monkeypatch.setattr(tuya_local, 'remove_link', lambda device_id, path=p: orig_remove(device_id, path=path))

        server = SimpleNamespace(tuya='cached')
        status, data = api_v2.post(server, '/api/v2/tuya/unlink', {'device_id': 'sw_1'})
        assert status == 200
        assert data['ok'] is True
        assert data['removed'] is True
        assert server.tuya is None
        assert p.exists()
        assert len(tuya_local.owner_links(p)) == 1

        miss_status, miss_data = api_v2.post(server, '/api/v2/tuya/unlink', {'device_id': 'unknown_dev'})
        assert miss_status == 404
        assert miss_data['removed'] is False

        server.tuya = 'cached-again'
        status2, data2 = api_v2.post(server, '/api/v2/tuya/unlink', {'device_id': 'sw_2'})
        assert status2 == 200
        assert data2['removed'] is True
        assert server.tuya is None
        assert not p.exists()



    def test_api_v2_ha_publish_mqtt_dry_run_no_socket_and_no_local_key(self):
        monkeypatch = self._mp
        tmp_path = self.tmp_path
        p = tmp_path / 'tuya.json'
        sw_secret = '9988776655443322'
        vac_secret = '2233445566778899'
        tuya_local.save_links([
            {
                'profile': 'tuya-switch-v1',
                'device_id': 'sw_ha_1',
                'ip': '192.168.1.90',
                'local_key': sw_secret,
                'version': '3.5',
                'label': 'Douille Salon',
            },
            {
                'profile': 'tuya-vacuum-v1',
                'device_id': 'vac_ha_1',
                'ip': '192.168.1.91',
                'local_key': vac_secret,
                'version': '3.4',
                'label': 'Robot',
            },
        ], path=p)

        orig_owner = tuya_local.owner_links
        monkeypatch.setattr(tuya_local, 'owner_links', lambda path=p: orig_owner(path))
        monkeypatch.setattr(
            tuya_local,
            'build_tuya_device',
            lambda link: SimpleNamespace(
                device_id=link['device_id'],
                profile=link['profile'],
                label=link.get('label', ''),
            ),
        )

        def _forbid_socket(*args, **kwargs):
            raise AssertionError('dry_run must not open a network socket')

        monkeypatch.setattr(socket, 'create_connection', _forbid_socket)

        server = SimpleNamespace()
        status, data = api_v2.post(server, '/api/v2/ha/publish-mqtt', {
            'host': '127.0.0.1',
            'port': 1883,
            'username': 'ha',
            'password': 'mqtt-password-secret',
            'dry_run': True,
        })
        assert status == 200
        assert data['ok'] is True
        assert data['dry_run'] is True
        assert list(data['configs'].keys()) == [discovery_topic('sw_ha_1', domain='switch')]
        cfg = data['configs'][discovery_topic('sw_ha_1', domain='switch')]
        assert cfg['name'] == 'Douille Salon'
        assert cfg['unique_id'] == 'openbridge_sw_ha_1'

        serialized = json.dumps(data)
        assert 'local_key' not in serialized
        assert sw_secret not in serialized
        assert vac_secret not in serialized
        assert 'mqtt-password-secret' not in serialized

