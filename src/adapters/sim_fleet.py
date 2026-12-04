"""100-device stateful simulation fleet for interop and demo-readiness verification.

No hardware, no cloud, no wall-clock waits. Three fakes, all driven through
the REAL adapter classes (HomeAssistant, mqtt.Client + typed devices,
TuyaVacuum), so the interop matrix proves adapter behavior, not fixture echo:

- FakeHA: 79 Home Assistant entities (all 11 mapped domains) behind an
  in-process REST transport injected as HomeAssistant(http=...).
- FakeBroker: 20 MQTT devices (Tasmota / Shelly Gen1 / Zigbee2MQTT) on a
  loopback MQTT 3.1.1 broker (same wire subset as tests/fabric/test_mqtt.py).
- FakeTuyaDevice x1: Tuya-local vacuums via TuyaVacuum(device_factory=...).

79 + 20 + 1 = 100. Deterministic: fixed inventory, stable ordering.
"""
import copy
import json
import socket
import threading

from src.adapters import mqtt as M
from src.adapters.home_assistant import HABlocked, HAError, HomeAssistant
from src.adapters import tuya_local
from src.adapters.tuya_local import TuyaVacuum

HA_COUNT, MQTT_COUNT, TUYA_COUNT = 79, 20, 1
FLEET_TOTAL = HA_COUNT + MQTT_COUNT + TUYA_COUNT

def _ha_entities():
    """76 entities: (domain, object_id, state, attributes)."""
    out = []

    def add(domain, oid, state, **attrs):
        attrs.setdefault('friendly_name', 'Sim %s' % oid[4:].replace('_', ' ').title())
        out.append({'entity_id': '%s.%s' % (domain, oid), 'state': state, 'attributes': dict(attrs)})

    for i in range(17):
        modes = ['brightness'] if i >= 15 else ['brightness', 'color_temp', 'hs']
        attrs = {'supported_color_modes': modes, 'brightness': 128 + (i * 9) % 128}
        if 'color_temp' in modes:
            attrs.update(color_mode='color_temp', color_temp_kelvin=3000,
                         min_color_temp_kelvin=2000, max_color_temp_kelvin=6500)
        elif 'hs' in modes:
            attrs.update(color_mode='hs', hs_color=[(i * 47) % 360, 80])
        add('light', 'sim_light_%02d' % i, 'on' if i % 2 else 'off', **attrs)
    for i in range(10):
        add('switch', 'sim_plug_%02d' % i, 'on' if i % 2 else 'off')
    for i in range(6):
        add('fan', 'sim_fan_%02d' % i, 'on' if i % 2 else 'off',
            percentage=(i * 17) % 101, supported_features=1)
    for i in range(6):
        add('climate', 'sim_thermostat_%02d' % i, ['heat', 'cool', 'off'][i % 3],
            temperature=19.0 + (i % 5), hvac_modes=['off', 'heat', 'cool', 'auto'],
            min_temp=7, max_temp=30, supported_features=1)
    for i in range(8):
        add('media_player', 'sim_speaker_%02d' % i, ['playing', 'paused', 'off', 'idle'][i % 4],
            volume_level=round(0.2 + (i % 5) * 0.15, 2), is_volume_muted=False,
            supported_features=4 | 8 | 16 | 32 | 128 | 256 | 1 | 16384)
    for i in range(6):
        add('cover', 'sim_blind_%02d' % i, 'open' if i % 2 else 'closed',
            device_class=['blind', 'shutter', 'curtain'][i % 3])
    add('cover', 'sim_garage_door', 'closed', device_class='garage')
    add('cover', 'sim_garden_gate', 'closed', device_class='gate')
    for i in range(4):
        add('lock', 'sim_lock_%02d' % i, 'locked' if i % 2 else 'unlocked')
    for i in range(4):
        add('vacuum', 'sim_robot_%02d' % i, ['idle', 'cleaning', 'docked', 'paused'][i % 4],
            supported_features=8192 | 4 | 16, battery_level=60 + i * 10)
    for i in range(8):
        kind = ['temperature', 'humidity', 'power'][i % 3]
        val = {'temperature': '21.5', 'humidity': '45', 'power': '12.4'}[kind]
        unit = {'temperature': '°C', 'humidity': '%', 'power': 'W'}[kind]
        add('sensor', 'sim_sensor_%02d' % i, val, unit_of_measurement=unit,
            device_class=kind)
    for i in range(4):
        add('binary_sensor', 'sim_binary_%02d' % i, 'on' if i % 2 else 'off',
            device_class=['motion', 'door', 'window', 'smoke'][i])
    for i in range(4):
        add('alarm_control_panel', 'sim_alarm_%02d' % i,
            'triggered' if i % 3 == 0 else 'disarmed')
    assert len(out) == HA_COUNT, len(out)
    return out


class FakeHA:
    """Stateful in-process Home Assistant REST transport.

    http() matches home_assistant._http(method, url, token, body, timeout).
    Service calls mutate entity state exactly as the adapter's EXPECT
    predicates require, so verified read-backs pass.
    """

    BASE = 'http://127.0.0.1:8123'
    TOKEN = 'sim-fleet-token'

    def __init__(self):
        self._lock = threading.Lock()
        self._entities = {e['entity_id']: e for e in _ha_entities()}
        self.calls = []
    def http(self, method, url, token, body=None, timeout=None):
        if token != self.TOKEN:
            raise HABlocked('sim fleet refused the token')
        if not url.startswith(self.BASE):
            raise HAError('sim fleet: bad base URL')
        path = url[len(self.BASE):]
        with self._lock:
            self.calls.append((method, path))
            if method == 'GET' and path == '/api/':
                return {'message': 'API running (sim fleet).'}
            if method == 'GET' and path == '/api/config':
                return {'version': 'sim-1.0', 'components': ['demo', 'mqtt']}
            if method == 'GET' and path == '/api/states':
                return [copy.deepcopy(e) for e in self._entities.values()]
            if method == 'GET' and path.startswith('/api/states/'):
                eid = path[len('/api/states/'):]
                if eid not in self._entities:
                    raise HAError('not found on Home Assistant')
                return copy.deepcopy(self._entities[eid])
            if method == 'POST' and path == '/api/template':
                return []
            if method == 'POST' and path.startswith('/api/services/'):
                _, _, _, domain, service = path.split('/', 4)
                return [self._service(domain, service, body or {})]
            raise HAError('sim fleet: unsupported call %s %s' % (method, path))
    def _entity(self, data):
        eid = data.get('entity_id')
        if not isinstance(eid, str) or eid not in self._entities:
            raise HAError('not found on Home Assistant')
        return self._entities[eid]
    def _service(self, domain, service, data):
        e = self._entity(data)
        st = e['state']
        at = e['attributes']
        if service == 'turn_on':
            e['state'] = 'idle' if domain == 'media_player' and st in ('off', 'standby') else 'on'
            if domain == 'light':
                if 'brightness_pct' in data:
                    at['brightness'] = max(1, min(255, round(data['brightness_pct'] * 255 / 100)))
                if 'color_temp_kelvin' in data:
                    at['color_temp_kelvin'] = data['color_temp_kelvin']
                    at['color_mode'] = 'color_temp'
                if 'hs_color' in data:
                    at['hs_color'] = list(data['hs_color'])
                    at['color_mode'] = 'hs'
        elif service == 'turn_off':
            e['state'] = 'off'
        elif service == 'set_percentage':
            at['percentage'] = int(data['percentage'])
        elif service == 'set_temperature':
            at['temperature'] = float(data['temperature'])
        elif service == 'set_hvac_mode':
            e['state'] = data['hvac_mode']
        elif service == 'volume_set':
            at['volume_level'] = float(data['volume_level'])
        elif service == 'volume_mute':
            at['is_volume_muted'] = bool(data['is_volume_muted'])
        elif service == 'media_play':
            e['state'] = 'playing'
        elif service == 'media_pause':
            e['state'] = 'paused'
        elif service in ('media_next_track', 'media_previous_track'):
            pass  # state stays playing/paused: EXPECT holds
        elif service == 'open_cover':
            e['state'] = 'open'
        elif service == 'close_cover':
            e['state'] = 'closed'
        elif service == 'stop_cover':
            e['state'] = 'stopped'
        elif service == 'lock':
            e['state'] = 'locked'
        elif service == 'start':
            e['state'] = 'cleaning'
        elif service == 'pause':
            e['state'] = 'paused'
        elif service == 'return_to_base':
            e['state'] = 'returning'
        else:
            raise HAError('sim fleet: unsupported service %s.%s' % (domain, service))
        return copy.deepcopy(e)
class FakeBroker:
    """Parametric loopback MQTT 3.1.1 broker: 8 Tasmota + 6 Shelly + 6 Zigbee2MQTT.
    Same wire subset as tests/fabric/test_mqtt.py FakeBroker (CONNACK, SUBACK,
    retained-style answers on SUBSCRIBE, state updates + fan-out on writes,
    PUBACK, PINGRESP), generalized to N scripted devices.
    """
    def __init__(self, n_tasmota=8, n_shelly=6, n_z2m=6):
        self.tasmota = {'sim_tasma_%02d' % i: {'power': 'on' if i % 2 else 'off',
                                               'dimmer': (20 + i * 9) % 101}
                        for i in range(n_tasmota)}
        self.shelly = {'sim_shelly_%02d' % i: {'switch': 'on' if i % 2 else 'off'}
                       for i in range(n_shelly)}
        for v in self.shelly.values():
            v['watts'] = 42.5 if v['switch'] == 'on' else 0.0
        self.z2m = {'sim_zbulb_%02d' % i: {'zpower': 'on' if i % 2 else 'off',
                                           'zbright': (30 + i * 37) % 255}
                    for i in range(n_z2m)}
        self.received = []
        self.subs = []
        self._lock = threading.Lock()
        self._send_lock = threading.Lock()
        self._conns = set()
        self._send_lock = threading.Lock()
        self._conns = set()
        self._send_lock = threading.Lock()
        self._conns = set()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(16)
        self.port = self.sock.getsockname()[1]
        self._stop = threading.Event()
        threading.Thread(target=self._accept, daemon=True).start()
    @property
    def device_count(self):
        return len(self.tasmota) + len(self.shelly) + len(self.z2m)
    def close(self):
        self._stop.set()
        with self._lock:
            conns = list(self._conns)
        for c in conns:
            try:
                c.close()
            except OSError:
                pass
        try:
            socket.create_connection(('127.0.0.1', self.port), timeout=2).close()
        except OSError:
            pass
        self.sock.close()
    def _accept(self):
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()
    @staticmethod
    def _read_packet(fh):
        head = fh.read(1)
        if not head:
            return None, None, None
        ptype, flags = head[0] >> 4, head[0] & 0x0F
        n, mult = 0, 1
        for _ in range(4):
            b = fh.read(1)
            if not b:
                return None, None, None
            n += (b[0] & 0x7F) * mult
            mult *= 128
            if not b[0] & 0x80:
                break
        body = fh.read(n) if n else b''
        return ptype, flags, body
    def _topics(self):
        """Every readable (topic, payload) pair across all devices."""
        out = []
        _ = out
        with self._lock:
            tasmota = {t: dict(s) for t, s in self.tasmota.items()}
            shelly = {t: dict(s) for t, s in self.shelly.items()}
            z2m = {t: dict(s) for t, s in self.z2m.items()}
        for t, s in tasmota.items():
            out.append(('tele/%s/STATE' % t, {'POWER': s['power'].upper(), 'Dimmer': s['dimmer']}))
            out.append(('stat/%s/POWER' % t, s['power']))
            out.append(('stat/%s/RESULT' % t, {'POWER': s['power'].upper(), 'Dimmer': s['dimmer']}))
        for t, s in shelly.items():
            out.append(('shellies/%s/relay/0' % t, s['switch']))
            out.append(('shellies/%s/relay/0/power' % t, str(s['watts'])))
        for t, s in z2m.items():
            out.append(('zigbee2mqtt/%s' % t, {'state': s['zpower'].upper(),
                                               'brightness': s['zbright']}))
        return out
    def _retained(self, send, filt):
        for topic, payload in self._topics():
            if M.filter_match(filt, topic):
                send(M.encode_publish(topic, payload))
    def _send_locked(self, send, data):
        with self._send_lock:
            send(data)

    def _fanout(self, topic, payload):
        if isinstance(payload, dict):
            payload = json.dumps(payload)
        if isinstance(payload, str):
            payload = payload.encode()
        with self._lock:
            subs = list(self.subs)
        for send, filt in subs:
            if M.filter_match(filt, topic):
                try:
                    self._send_locked(send, M.encode_publish(topic, payload))
                except OSError:
                    pass
    def _on_publish(self, send, topic, payload, qos, pktid):
        with self._lock:
            self.received.append((topic, payload))
        if qos:
            with self._send_lock:
                send(M.encode_puback(pktid))
        text = payload.decode('utf-8', 'replace')
        parts = topic.split('/')
        if topic.startswith('cmnd/') and len(parts) == 3 and parts[1] in self.tasmota:
            s = self.tasmota[parts[1]]
            if parts[2] == 'Power':
                with self._lock:
                    s['power'] = {'ON': 'on', 'OFF': 'off'}.get(
                        text, 'on' if s['power'] == 'off' else 'off')
                self._fanout('stat/%s/POWER' % parts[1], s['power'])
                self._fanout('stat/%s/RESULT' % parts[1], {'POWER': s['power'].upper()})
            elif parts[2] == 'Dimmer':
                try:
                    dimmer = int(text)
                except ValueError:
                    return
                with self._lock:
                    s['dimmer'] = max(0, min(100, dimmer))
                self._fanout('stat/%s/RESULT' % parts[1], {'Dimmer': s['dimmer']})
        elif topic.startswith('shellies/') and topic.endswith('/command'):
            sid = parts[1]
            if sid in self.shelly and len(parts) == 5 and parts[3].isdigit():
                s = self.shelly[sid]
                with self._lock:
                    s['switch'] = {'on': 'on', 'off': 'off'}.get(
                        text, 'on' if s['switch'] == 'off' else 'off')
                    s['watts'] = 42.5 if s['switch'] == 'on' else 0.0
                self._fanout('shellies/%s/relay/0' % sid, s['switch'])
                self._fanout('shellies/%s/relay/0/power' % sid, str(s['watts']))
        elif topic.startswith('zigbee2mqtt/') and topic.endswith('/set'):
            name = topic[len('zigbee2mqtt/'):-len('/set')]
            if name in self.z2m:
                try:
                    doc = json.loads(text)
                except ValueError:
                    return
                with self._lock:
                    s = self.z2m[name]
                    if doc.get('state') == 'TOGGLE':
                        s['zpower'] = 'off' if s['zpower'] == 'on' else 'on'
                    elif doc.get('state') in ('ON', 'OFF'):
                        s['zpower'] = doc['state'].lower()
                    if 'brightness' in doc:
                        try:
                            s['zbright'] = max(0, min(254, int(doc['brightness'])))
                        except (TypeError, ValueError):
                            pass
                    state = {'state': s['zpower'].upper(), 'brightness': s['zbright']}
                self._fanout('zigbee2mqtt/%s' % name, state)
    def _handle(self, conn):
        def send(data):
            conn.sendall(data)

        with self._lock:
            self._conns.add(conn)
        fh = conn.makefile('rb')
        try:
            ptype, _, _ = self._read_packet(fh)
            if ptype != 1:
                return
            send(b'\x20\x02\x00\x00')
            while True:
                ptype, flags, body = self._read_packet(fh)
                if ptype is None:
                    return
                if ptype == 8:
                    pos = 2
                    n_subs = 0
                    while pos < len(body):
                        ln = int.from_bytes(body[pos:pos + 2], 'big')
                        filt = body[pos + 2:pos + 2 + ln].decode()
                        pos += 2 + ln + 1
                        n_subs += 1
                        with self._lock:
                            self.subs.append((send, filt))
                        self._retained(send, filt)
                    send(b'\x90' + bytes([2 + n_subs]) + body[:2] + b'\x00' * n_subs)
                elif ptype == 3:
                    topic, payload, qos, pktid = M.decode_publish(body, flags)
                    self._on_publish(send, topic, payload, qos, pktid)
                elif ptype == 12:
                    send(M.PINGRESP)
                elif ptype == 14:
                    return
        except (OSError, ValueError):
            pass
        finally:
            with self._lock:
                self.subs = [(s, f) for s, f in self.subs if s != send]
                self._conns.discard(conn)
            try:
                conn.close()
            except OSError:
                pass


class FakeTuyaDevice:
    """In-memory Tuya-local device: status()/set_value() with status mirroring."""
    def __init__(self, suction='normal', volume='vol_normal'):
        self.dps = {'2': False, '3': 'standby', '4': 'stop', '5': 'standby',
                    '6': 87, '7': 90, '8': 80, '9': 70, '11': False, '12': False,
                    '13': False, '14': suction, '16': 12, '17': 9, '18': 0,
                    '20': 'middle', '24': 'both_work', '101': False,
                    '102': False, '104': volume}
    def set_socketTimeout(self, _s):
        pass
    def set_socketRetryLimit(self, _n):
        pass
    def status(self):
        return {'dps': dict(self.dps)}
    def set_value(self, dp, value):
        self.dps[str(dp)] = value
        if int(dp) == 2:  # start/pause mirrors into the status DP like the robot
            self.dps['5'] = 'cleaning' if value is True else 'paused'
        elif int(dp) == 3 and value == 'chargego':
            self.dps['5'] = 'goto_charge'
def _tuya_link(i):
    return {'device_id': 'sim-tuya-%02d' % i, 'ip': '127.0.0.1',
            'local_key': '%016d' % i, 'version': '3.4'}
class SimFleet:
    """The 100 devices, reachable through the real adapter classes.
    - ha: HomeAssistant over FakeHA (79 entities, instant read-back).
    - mqtt: Client on FakeBroker (20 devices) + discover() descriptors.
    - tuyas: 1 TuyaVacuum over FakeTuyaDevice (module sleep stubbed).
    close(): restore patched sleep, close sockets.
    """
    def __init__(self):
        self._sleep_patched = False
        try:
            self._build()
        except Exception:
            self.close()
            raise

    def _build(self):
            self.fake_ha = FakeHA()
            self.ha = HomeAssistant(FakeHA.BASE, FakeHA.TOKEN, http=self.fake_ha.http,
                                    poll_s=0, verify_s=0.01, windows={})
            self.broker = FakeBroker()
            self.mqtt = M.Client('127.0.0.1', self.broker.port)
            self.mqtt.connect()
            import time as _time
            if tuya_local._sleep is _time.sleep:
                self._real_sleep = tuya_local._sleep
                tuya_local._sleep = lambda _s: None
                self._sleep_patched = True
            self.tuyas = []
            for i in range(TUYA_COUNT):
                fake = FakeTuyaDevice()
                self.tuyas.append(TuyaVacuum(_tuya_link(i), device_factory=lambda f=fake: f))
            self.mqtt_descriptors = M.discover(self.mqtt, seconds=0.5)
            assert len(self.mqtt_descriptors) == MQTT_COUNT, len(self.mqtt_descriptors)
    def counts(self):
        return {'ha': HA_COUNT, 'mqtt': MQTT_COUNT, 'tuya': TUYA_COUNT,
                'total': FLEET_TOTAL}

    def close(self):
        if getattr(self, '_sleep_patched', False):
            tuya_local._sleep = self._real_sleep
            self._sleep_patched = False
        for attr in ('mqtt', 'broker'):
            obj = getattr(self, attr, None)
            if obj is not None:
                try:
                    obj.close()
                except OSError:
                    pass
