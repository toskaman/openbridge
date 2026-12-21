"""OpenBridge -> Home Assistant MQTT Discovery bridge for local Tuya switches.

Publishes Home Assistant MQTT Discovery configs (`homeassistant/switch/openbridge_<id>/config`)
with LWT availability (`openbridge/tuya/availability`), pushes retained switch states
(`openbridge/tuya/<id>/state`), and handles commands on `openbridge/tuya/+/set`.
"""
import inspect
import json

from src.adapters import mqtt, tuya_local

COMMAND_WILDCARD = 'openbridge/tuya/+/set'
AVAILABILITY_TOPIC = 'openbridge/tuya/availability'


def _clean_id(device_id):
    if not isinstance(device_id, str) or not device_id.strip():
        raise ValueError('device_id must be a non-empty string')
    clean = device_id.strip()
    if any(ch in clean for ch in ('/', '+', '#')) or any(ord(ch) < 32 for ch in clean):
        raise ValueError(f'invalid device_id for MQTT topic: {device_id!r}')
    return clean


def discovery_topic(device_id, domain='switch'):
    return f'homeassistant/{domain}/openbridge_{_clean_id(device_id)}/config'


def state_topic(device_id):
    return f'openbridge/tuya/{_clean_id(device_id)}/state'


def command_topic(device_id):
    return f'openbridge/tuya/{_clean_id(device_id)}/set'


def availability_topic():
    return AVAILABILITY_TOPIC


def _device_id(dev):
    if isinstance(dev, dict):
        raw = dev.get('device_id') or dev.get('id')
        return raw.strip() if isinstance(raw, str) and raw.strip() else None
    for attr in ('device_id', 'id'):
        raw = getattr(dev, attr, None)
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    link = getattr(dev, 'link', None)
    if isinstance(link, dict) and isinstance(link.get('device_id'), str) and link['device_id'].strip():
        return link['device_id'].strip()
    inner = getattr(dev, 'device', None) or getattr(dev, '_device', None)
    if inner is not None and inner is not dev:
        return _device_id(inner)
    return None


def _device_profile(dev):
    if isinstance(dev, dict):
        raw = dev.get('profile')
        return raw.strip() if isinstance(raw, str) and raw.strip() else None
    for attr in ('profile', 'profile_id'):
        raw = getattr(dev, attr, None)
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    link = getattr(dev, 'link', None)
    if isinstance(link, dict) and isinstance(link.get('profile'), str) and link['profile'].strip():
        return link['profile'].strip()
    inner = getattr(dev, 'device', None) or getattr(dev, '_device', None)
    if inner is not None and inner is not dev:
        return _device_profile(inner)
    return None


def _device_name(dev, dev_id):
    if isinstance(dev, dict):
        for key in ('label', 'name'):
            raw = dev.get(key)
            if isinstance(raw, str) and raw.strip():
                return raw.strip()
        return f'OpenBridge Switch {dev_id[-4:]}'
    for attr in ('label', 'name'):
        raw = getattr(dev, attr, None)
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    link = getattr(dev, 'link', None)
    if isinstance(link, dict):
        for key in ('label', 'name'):
            raw = link.get(key)
            if isinstance(raw, str) and raw.strip():
                return raw.strip()
    inner = getattr(dev, 'device', None) or getattr(dev, '_device', None)
    if inner is not None and inner is not dev:
        return _device_name(inner, dev_id)
    return f'OpenBridge Switch {dev_id[-4:]}'


def _is_switch_device(dev):
    profile = _device_profile(dev)
    if profile is not None:
        return profile == 'tuya-switch-v1'
    return 'vacuum' not in type(dev).__name__.lower()


def _tuya_target(dev):
    inner = getattr(dev, 'device', None)
    return inner if inner is not None else dev


def _extract_on_state(data):
    if isinstance(data, bool):
        return data
    if isinstance(data, str):
        up = data.strip().upper()
        if up in ('ON', 'TRUE', '1'):
            return True
        if up in ('OFF', 'FALSE', '0'):
            return False
        return None
    if not isinstance(data, dict):
        return None
    for key in ('switch', 'power', 'on', 'is_on', 'switch_1', 'switch_led', 'state'):
        if key in data and data[key] is not None:
            val = _extract_on_state(data[key])
            if val is not None:
                return val
    for container_key in ('values', 'reading', 'dps', 'result'):
        sub = data.get(container_key)
        if isinstance(sub, dict):
            val = _extract_on_state(sub)
            if val is not None:
                return val
            for dp_key in ('1', 1, '20', 20):
                if dp_key in sub and isinstance(sub[dp_key], bool):
                    return sub[dp_key]
    for dp_key in ('1', 1):
        if dp_key in data and isinstance(data[dp_key], bool):
            return data[dp_key]
    return None


def _read_device_state(dev):
    for fn_name in ('read', 'status', 'read_state', 'state'):
        fn = getattr(tuya_local, fn_name, None)
        if callable(fn):
            try:
                res = fn(dev)
            except TypeError:
                continue
            val = _extract_on_state(res)
            if val is not None:
                return val
    for meth_name in ('read', 'status', 'get_state', 'state'):
        meth = getattr(dev, meth_name, None)
        if callable(meth):
            try:
                res = meth()
            except TypeError:
                continue
            val = _extract_on_state(res)
            if val is not None:
                return val
    for attr_name in ('is_on', 'on', 'switch', 'power', 'state'):
        if hasattr(dev, attr_name):
            raw = getattr(dev, attr_name)
            if not callable(raw):
                val = _extract_on_state(raw)
                if val is not None:
                    return val
    return None


def _parse_command_payload(payload):
    if isinstance(payload, (bytes, bytearray)):
        payload = payload.decode('utf-8', errors='replace')
    if isinstance(payload, dict):
        for key in ('state', 'power', 'command'):
            if key in payload:
                return _parse_command_payload(payload[key])
        return None
    if not isinstance(payload, str):
        return None
    text = payload.strip()
    if not text:
        return None
    if text.startswith('{'):
        try:
            parsed = json.loads(text)
        except ValueError:
            return None
        if isinstance(parsed, dict):
            return _parse_command_payload(parsed)
        return None
    up = text.upper()
    if up in ('ON', 'OFF', 'TOGGLE'):
        return up
    return None


def build_discovery_configs(devices):
    """Build Home Assistant MQTT Discovery config payloads keyed by discovery topic."""
    configs = {}
    for dev in devices:
        if not _is_switch_device(dev):
            continue
        dev_id = _device_id(dev)
        if not dev_id:
            continue
        name = _device_name(dev, dev_id)
        unique_id = f'openbridge_{dev_id}'
        topic = discovery_topic(dev_id, domain='switch')
        configs[topic] = {
            'name': name,
            'unique_id': unique_id,
            'object_id': unique_id,
            'state_topic': state_topic(dev_id),
            'command_topic': command_topic(dev_id),
            'availability_topic': availability_topic(),
            'payload_available': 'online',
            'payload_not_available': 'offline',
            'payload_on': 'ON',
            'payload_off': 'OFF',
            'state_on': 'ON',
            'state_off': 'OFF',
            'device': {
                'identifiers': [unique_id],
                'name': name,
                'manufacturer': 'Tuya (via OpenBridge)',
                'model': _device_profile(dev) or 'tuya-switch-v1',
                'via_device': 'openbridge',
            },
        }
    return configs


class HaMqttBridge:
    """Expose local Tuya switches to Home Assistant over MQTT Discovery."""

    def __init__(self, devices, mqtt_client_factory=None, host='127.0.0.1', port=1883,
                 username=None, password=None):
        self.host = host
        self.port = int(port)
        self.username = username
        self.password = password
        self._mqtt_client_factory = mqtt_client_factory
        self._device_list = []
        self.devices = {}
        for dev in devices:
            if not _is_switch_device(dev):
                continue
            dev_id = _device_id(dev)
            if not dev_id:
                continue
            self._device_list.append(dev)
            self.devices[dev_id] = dev
        self.client = None
        self._connected = False
        self._subscribed = False
        self._states = {}

    def _make_client(self):
        factory = self._mqtt_client_factory or mqtt.Client
        kwargs = {
            'host': self.host,
            'port': self.port,
            'username': self.username,
            'password': self.password,
            'will_topic': availability_topic(),
            'will_payload': b'offline',
            'will_qos': 0,
            'will_retain': True,
        }
        try:
            sig = inspect.signature(factory)
            params = sig.parameters
            has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
            if not params:
                return factory()
            if not has_var_kw:
                kwargs = {k: v for k, v in kwargs.items() if k in params}
        except (TypeError, ValueError):
            pass
        return factory(**kwargs)

    def _ensure_connected(self):
        if self.client is None:
            self.client = self._make_client()
        if not self._connected:
            try:
                self.client.connect(
                    will_topic=availability_topic(),
                    will_payload=b'offline',
                    will_qos=0,
                    will_retain=True,
                )
            except TypeError:
                self.client.connect()
            self._connected = True

    def publish_discovery(self):
        """Connect with LWT, publish online availability, HA configs and initial states."""
        self._ensure_connected()
        self.client.publish(availability_topic(), 'online', retain=True)
        configs = build_discovery_configs(self._device_list)
        for topic, cfg in configs.items():
            self.client.publish(topic, json.dumps(cfg), retain=True)
        for dev_id, dev in self.devices.items():
            try:
                is_on = _read_device_state(_tuya_target(dev))
            except Exception:
                is_on = None
            if is_on is None:
                is_on = self._states.get(dev_id, False)
            self._states[dev_id] = bool(is_on)
            self.client.publish(state_topic(dev_id), 'ON' if is_on else 'OFF', retain=True)
        return configs

    def subscribe_commands(self):
        self._ensure_connected()
        if not self._subscribed:
            self.client.subscribe(COMMAND_WILDCARD)
            self._subscribed = True

    def handle_message(self, topic, payload):
        """Handle an incoming MQTT command on openbridge/tuya/<device_id>/set."""
        if not isinstance(topic, str):
            return None
        parts = topic.split('/')
        if len(parts) != 4 or parts[0] != 'openbridge' or parts[1] != 'tuya' or parts[3] != 'set':
            return None
        dev_id = parts[2]
        dev = self.devices.get(dev_id)
        if dev is None:
            return None

        action = _parse_command_payload(payload)
        if action is None:
            return None

        target_dev = _tuya_target(dev)
        if action == 'TOGGLE':
            current = self._states.get(dev_id)
            if current is None:
                try:
                    current = _read_device_state(target_dev)
                except Exception:
                    current = False
            want_on = not bool(current)
        else:
            want_on = (action == 'ON')

        cmd_name = 'turn_on' if want_on else 'turn_off'
        cmd_res = tuya_local.command(target_dev, cmd_name)

        try:
            resulting = _read_device_state(target_dev)
        except Exception:
            resulting = None
        if resulting is None:
            resulting = _extract_on_state(cmd_res)
        if resulting is None:
            resulting = want_on

        resulting = bool(resulting)
        self._states[dev_id] = resulting
        state_str = 'ON' if resulting else 'OFF'
        self._ensure_connected()
        self.client.publish(state_topic(dev_id), state_str, retain=True)
        return state_str

    def step(self, timeout=1.0):
        """Subscribe to command topics if needed, poll once, and process incoming commands."""
        self.subscribe_commands()
        messages = self.client.poll(timeout=timeout) or []
        handled = []
        for topic, payload in messages:
            res = self.handle_message(topic, payload)
            if res is not None:
                handled.append((topic, res))
        return handled

    def serve(self, stop_event=None, poll_timeout=1.0):
        """Publish discovery, subscribe, and loop until stop_event is set."""
        self.publish_discovery()
        self.subscribe_commands()
        try:
            while stop_event is None or not stop_event.is_set():
                self.step(timeout=poll_timeout)
        finally:
            self.close()

    def close(self):
        if self.client is not None:
            if self._connected:
                try:
                    self.client.publish(availability_topic(), 'offline', retain=True)
                except Exception:
                    pass
            try:
                self.client.close()
            except Exception:
                pass
        self._connected = False
        self._subscribed = False
