# SPDX-License-Identifier: Apache-2.0
"""SONOFF Zigbee sensors/plugs via Zigbee2MQTT: OpenBridge adapter.

The devices (SNZB-03P motion, SNZB-04P door contact, SNZB-02LD temperature probe,
SNZB-06P presence, S60ZB metering plug) publish JSON state on
``zigbee2mqtt/<friendly_name>``; plugs accept ``zigbee2mqtt/<friendly_name>/set``.
This adapter parses those payloads into typed facts (identity material such as the
IEEE address, MAC and IP never leaves the parser), and offers opt-in reversible
power control for plugs only — read-only by default, every write read back, exact
Undo. Battery sensors stay silent between events: an empty/retained-less topic is
an error, never invented values.

Status: SIMULATED_VERIFIED (emulator round-trip). Real-hardware runs are recorded
in docs/evidence/sonoff-w6-21dec.md and docs/DEVICE_EVIDENCE.json.
"""
import json
import math

READ = {
    'contact': '',
    'occupancy': '',
    'illumination': '',
    'temperature': 'C',
    'humidity': '%',
    'battery': '%',
    'voltage': 'mV',
    'power': 'W',
    'current': 'A',
    'energy': 'kWh',
    'linkquality': '',
    'radar_distance_cm': 'cm',
    'target_count': '',
    'state': '',
    'tamper': '',
    'water_leak': '',
}

# Models whose relay can be switched. Everything else is a read-only sensor.
PLUG_MODELS = frozenset({'S60ZB', 'S60', 'PLUG'})

WRITABLE = {
    'state': ('on', 'off'),
}

POLICY = {
    ('firmware', '*'): 'Firmware is never changed by OpenBridge.',
    ('ota', '*'): 'OTA updates are never triggered by OpenBridge.',
    ('reset', '*'): 'Factory reset is never triggered by OpenBridge.',
    ('reboot', '*'): 'OpenBridge never reboots the device.',
    ('permit_join', '*'): 'Zigbee permit-join is never toggled by OpenBridge.',
    ('network_formation', '*'): 'Zigbee channel/network parameters are never changed by OpenBridge.',
}

# Identity material that must never become a fact. None of these names is in
# READ today (the allowlist alone would drop them); the explicit strip is kept
# as defense-in-depth so a future READ addition cannot leak identity by accident.
_PRIVATE_KEYS = frozenset({'ieee_address', 'ieee', 'mac', 'address', 'ip', 'serialno', 'serial'})

_BOOL_FIELDS = frozenset({'contact', 'occupancy', 'tamper', 'water_leak'})

# Plausible physical ranges; out-of-range readings are refused, never clamped.
_RANGES = {
    'battery': (0, 100),
    'humidity': (0, 100),
    'temperature': (-40, 85),
    'linkquality': (0, 255),
    'voltage': (0, 300000),  # mV: battery ~2000-3600, mains 230 V = 230000
    'power': (0, 4000),
    'current': (0, 20),
    'energy': (0, 100000),
    'radar_distance_cm': (0, 2000),
    'target_count': (0, 100),
}

# SNZB-06P reports one of these levels; anything else (incl. opaque strings that
# could carry identity material) is refused.
_ILLUMINATION_LEVELS = frozenset({'dark', 'dim', 'bright'})

_MAX_PAYLOAD_KEYS = 64
_NUM_FIELDS = frozenset({'temperature', 'humidity', 'battery', 'voltage', 'power', 'current',
                         'energy', 'linkquality', 'radar_distance_cm', 'target_count'})


class SonoffBlocked(PermissionError):
    """Refused before anything was sent."""


class SonoffError(OSError):
    """The device payload is missing or malformed."""


def _refusal(name, value):
    try:
        if (name, value) in POLICY:
            return POLICY[(name, value)]
        if (name, '*') in POLICY:
            return POLICY[(name, '*')]
    except TypeError:
        return None  # unhashable name/value: no policy match; callers refuse it downstream
    return None


def _is_number(val):
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _normalize_value(name, value):
    if name == 'state':
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in ('on', 'off'):
                return lowered
            raise SonoffError(f'state must be ON/OFF, got {value!r}')
        if isinstance(value, bool):
            return 'on' if value else 'off'
        raise SonoffError(f'state must be ON/OFF, got {value!r}')
    if name in _BOOL_FIELDS:
        if isinstance(value, bool):
            return value
        raise SonoffError(f'{name} must be a boolean, got {value!r}')
    if name in _NUM_FIELDS:
        if not _is_number(value):
            raise SonoffError(f'{name} must be a finite number, got {value!r}')
        lo, hi = _RANGES.get(name, (None, None))
        if (lo is not None and value < lo) or (hi is not None and value > hi):
            raise SonoffError(f'{name}={value!r} out of range [{lo}, {hi}]')
        return value
    if name == 'illumination':
        if isinstance(value, str) and value in _ILLUMINATION_LEVELS:
            return value
        raise SonoffError(f'illumination must be one of {sorted(_ILLUMINATION_LEVELS)}, got {value!r}')
    return value


def parse_z2m_state(raw, model=None):
    """Parse one Zigbee2MQTT device state payload into typed values.

    Accepts bytes/str JSON or an already-decoded dict. Identity keys are stripped.
    Raises SonoffError on malformed, non-dict or empty payloads — a silent battery
    sensor must surface as an error, never as fabricated readings.
    """
    if isinstance(raw, (bytes, bytearray)):
        text = bytes(raw).decode('utf-8', 'replace')
        try:
            doc = json.loads(text)
        except (TypeError, ValueError) as error:
            raise SonoffError(f'payload is not valid JSON: {error}') from error
    elif isinstance(raw, str):
        try:
            doc = json.loads(raw)
        except (TypeError, ValueError) as error:
            raise SonoffError(f'payload is not valid JSON: {error}') from error
    elif isinstance(raw, dict):
        doc = raw
    else:
        raise SonoffError(f'payload must be JSON bytes/str or a dict, got {type(raw).__name__}')
    if not isinstance(doc, dict) or not doc:
        raise SonoffError('payload is not a non-empty JSON object')
    if len(doc) > _MAX_PAYLOAD_KEYS:
        raise SonoffError(f'payload has {len(doc)} keys (max {_MAX_PAYLOAD_KEYS})')
    values = {}
    for name, value in doc.items():
        if name in _PRIVATE_KEYS or name not in READ:
            continue
        values[name] = _normalize_value(name, value)
    if 'voltage' in values:
        # Zigbee2MQTT mains plugs report volts (110-264), battery sensors report
        # millivolts (>= ~2000). READ declares mV. Conversion is dispatched by
        # model, not by magnitude guessing: known plugs always convert their
        # sub-1000 (volts) reading; with no model, only a plausible mains-volts
        # reading (90-300) converts. A sub-1000 mV battery reading on a known
        # sensor model is preserved as-is, never multiplied into nonsense.
        # Unknown non-None models get sensor treatment (no conversion): never
        # guess volts for an unrecognised device. Already-converted values
        # (>= 1000) are untouched, so re-parsing a transport's parsed output
        # cannot double-convert.
        voltage = values['voltage']
        if model in PLUG_MODELS:
            if voltage < 1000:
                voltage = voltage * 1000
        elif model is None and 90 <= voltage <= 300:
            voltage = voltage * 1000
        values['voltage'] = voltage
        if voltage > 300000:
            raise SonoffError(f'voltage={voltage!r} out of range [0, 300000]')
    if not values:
        raise SonoffError('payload carries no known SONOFF measurement fields')
    return {'model': model, 'values': values}


class EmulatorTransport:
    """Transport over a `sonoff_zigbee_emulator` device (offline tests, partner kit)."""

    def __init__(self, emulator):
        self.emulator = emulator

    def read(self):
        return self.emulator.payload()

    def write(self, name, value):
        if name != 'state' or not hasattr(self.emulator, 'set_state'):
            raise SonoffBlocked(f'{name} is not a writable setting on this device')
        self.emulator.set_state(value == 'on')


class MqttTransport:
    """Transport over a duck-typed MQTT client: `latest(topic)` and `publish(topic, payload)`.

    The client is any object with those two methods (the server's MQTT gateway
    client wrapped, a paho client adapter, or a test fake). `read()` returns the
    raw latest retained/live payload (like `EmulatorTransport`); parsing and
    validation happen once, in `SonoffZigbee`. `write()` publishes ``<topic>/set``.
    Write policy lives in `SonoffZigbee` (allow_writes + plug model), not here:
    calling `write()` directly bypasses it, so transports stay private to the
    controller.
    """

    def __init__(self, client, topic, model=None):
        self.client = client
        self.topic = topic.rstrip('/')
        self.model = model

    def read(self):
        latest = self.client.latest(self.topic)
        if latest is None:
            raise SonoffError(f'no payload retained on {self.topic} (device silent?)')
        return latest

    def write(self, name, value):
        if name != 'state':
            raise SonoffBlocked(f'{name} is not a writable setting on this device')
        self.client.publish(self.topic + '/set', json.dumps({'state': 'ON' if value == 'on' else 'OFF'}))


class SonoffZigbee:
    """Typed SONOFF Zigbee controller over Zigbee2MQTT state payloads."""

    def __init__(self, transport, model=None, allow_writes=False):
        self.transport = transport
        self.model = model
        self.allow_writes = bool(allow_writes)
        self._before = {}

    def _read_values(self):
        raw = self.transport.read()
        if isinstance(raw, dict) and 'values' in raw and isinstance(raw.get('values'), dict):
            # A transport may hand back parse_z2m_state's wrapped shape; never
            # trust it: re-run the full normalisation so no check is bypassed.
            return parse_z2m_state(raw['values'], model=self.model)['values']
        return parse_z2m_state(raw, model=self.model)['values']

    def facts(self):
        values = self._read_values()
        return [{'name': name, 'value': values[name], 'unit': READ.get(name, '')}
                for name in READ if name in values]

    def is_plug(self):
        return self.model in PLUG_MODELS

    def set_reversible(self, name, value):
        reason = _refusal(name, value)
        if reason:
            raise SonoffBlocked(reason)
        if not isinstance(name, str):
            raise SonoffBlocked('setting name must be a string')
        if not self.allow_writes:
            raise SonoffBlocked('writes are disabled (allow_writes=False)')
        if name not in WRITABLE or value not in WRITABLE[name]:
            raise SonoffBlocked(f'{name}={value!r} is not an allowed setting on this device')
        if name == 'state' and not self.is_plug():
            raise SonoffBlocked('only the SONOFF plug (S60ZB) relay can be switched; sensors are read-only')
        if name in self._before:
            raise SonoffBlocked('this setting has a pending Undo; undo it before changing it again')
        before = self._read_values()
        if name not in before:
            raise SonoffBlocked(f'the device does not report {name}')
        # Record the prior value BEFORE sending: if the write lands but the
        # read-back fails, exact Undo must still be available.
        self._before[name] = before[name]
        try:
            self.transport.write(name, value)
        except Exception:
            self._before.pop(name, None)  # nothing was sent: no Undo to keep
            raise
        try:
            after = self._read_values().get(name)
            readback_error = None
        except Exception as error:  # noqa: BLE001 - reported, Undo stays available
            after = None
            readback_error = type(error).__name__
        verified = after == value
        return {'setting': name, 'before': before[name], 'after': after,
                'verified': verified, 'reversible': verified,
                'undo_available': name in self._before,
                'readback_error': readback_error}

    def undo(self, name):
        if not isinstance(name, str):
            raise SonoffBlocked('setting name must be a string')
        if not self.allow_writes:
            raise SonoffBlocked('writes are disabled (allow_writes=False)')
        if name == 'state' and not self.is_plug():
            raise SonoffBlocked('only the SONOFF plug (S60ZB) relay can be switched; sensors are read-only')
        if name not in self._before:
            raise SonoffBlocked(f'nothing to undo for {name}')
        target = self._before[name]
        self.transport.write(name, target)
        now = self._read_values().get(name)
        if now == target:
            self._before.pop(name)
        return {'setting': name, 'restored': now, 'exact': now == target}

    def command(self, name, value=None):
        reason = _refusal(name, value)
        if reason:
            raise SonoffBlocked(reason)
        if name in ('power_on', 'power_off'):
            return self.set_reversible('state', 'on' if name == 'power_on' else 'off')
        raise SonoffBlocked(f'{name} is not an allowed command')
