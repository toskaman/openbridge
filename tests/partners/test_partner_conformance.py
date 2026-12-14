# SPDX-License-Identifier: Apache-2.0
"""Reusable partner-adapter conformance battery (loopback only, stdlib only).

Specification vs procedure: the ``test_pcNN_*`` methods below are the *spec*
(one method per requirement ID, same cases for every adapter), while the
``_raw_handler`` / ``_serving`` / ``_call_read`` helpers are the *procedure*
(how each fault is injected on 127.0.0.1 and how hangs are detected).
Requirement-to-test traceability and per-adapter results live in
``docs/partners/CONFORMANCE.md``; Req IDs (PC-00 .. PC-07) used here and
there must stay in sync.

Covered adapters are the partner HTTP clients in ``src/adapters/`` that are
instantiable against a loopback fake with a uniform probe,
``<Transport>.read()`` raising a typed business error:

- AirGradient ONE (AirgradientOneTransport.read)
- ESPHome Light (EsphomeLightTransport.read)
- Shelly H&T Gen3 (ShellyHtG3HttpTransport.read)

Shelly note: the device-level ``ShellyHtG3.facts()`` deliberately converts
"unreachable + empty cache" into ``sleeping_no_data`` with no fabricated
measurements (deep-sleep design, covered by tests/partners/test_shelly_ht_g3.py).
This battery therefore probes the Shelly HTTP *client* entry point, whose
contract is a typed ``ShellyHtG3Error``, exactly like the other two clients.

Adapters without a loopback HTTP client (ChinaPC protocol docs only, Sonoff
Zigbee2MQTT emulator only, Heltec LoRa serial/LoRa, ENGO/ActiveLook BLE,
CrowPanel/Elecrow firmware, Kalea/SSK feedback docs) and the SOAP/XML
Fritzbox client are out of scope here; see CONFORMANCE.md "Out of scope".

No adapter source is modified by this battery: a leaked non-business
exception or a false success fails the test (honest RED in the matrix).
"""
import contextlib
import os
import socket
import threading
import unittest
from dataclasses import dataclass

from src.adapters.airgradient_one import (
    MAX_BODY as _AG_MAX_BODY,
    AirgradientOneError,
    AirgradientOneTransport,
)
from src.adapters.esphome_light import (
    MAX_BODY as _ES_MAX_BODY,
    EsphomeLightError,
    EsphomeLightTransport,
)
from src.adapters.shelly_ht_g3 import (
    MAX_BODY as _SH_MAX_BODY,
    ShellyHtG3Error,
    ShellyHtG3HttpTransport,
)
from tests.partners import httpfake

TRANSPORT_TIMEOUT_S = 1.5
WATCHDOG_S = 10.0

_PROXY_VARS = ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY',
               'all_proxy', 'ALL_PROXY')
_saved_proxy_env = {}


def setUpModule():
    # Loopback-only guarantee: never let ambient proxy env reroute 127.0.0.1
    # traffic (some transports do not install an empty ProxyHandler).
    for name in _PROXY_VARS:
        if name in os.environ:
            _saved_proxy_env[name] = os.environ.pop(name)
    _saved_proxy_env['__no_proxy__'] = os.environ.get('NO_PROXY')
    os.environ['NO_PROXY'] = '127.0.0.1,localhost'
    os.environ['no_proxy'] = '127.0.0.1,localhost'


def tearDownModule():
    for name in _PROXY_VARS:
        os.environ.pop(name, None)
    for name, value in _saved_proxy_env.items():
        if name == '__no_proxy__':
            if value is None:
                os.environ.pop('NO_PROXY', None)
            else:
                os.environ['NO_PROXY'] = value
        else:
            os.environ[name] = value


@dataclass(frozen=True)
class AdapterSpec:
    key: str
    class_name: str
    make_transport: object  # callable(port) -> transport with .read()
    error_type: type
    max_body: int
    valid_raw: bytes
    valid_key: str


SPECS = (
    AdapterSpec(
        key='airgradient_one',
        class_name='AirgradientOne',
        make_transport=lambda port: AirgradientOneTransport(
            '127.0.0.1', port=port, timeout=TRANSPORT_TIMEOUT_S),
        error_type=AirgradientOneError,
        max_body=_AG_MAX_BODY,
        valid_raw=b'{"pm02": 18, "wifi": -71, "model": "I-9PSL-DE", "firmware": "3.1.4"}',
        valid_key='pm02',
    ),
    AdapterSpec(
        key='esphome_light',
        class_name='EsphomeLight',
        make_transport=lambda port: EsphomeLightTransport(
            '127.0.0.1', 'desk', port=port, timeout=TRANSPORT_TIMEOUT_S),
        error_type=EsphomeLightError,
        max_body=_ES_MAX_BODY,
        valid_raw=b'{"state": "ON", "brightness": 128}',
        valid_key='power',
    ),
    AdapterSpec(
        key='shelly_ht_g3',
        class_name='ShellyHtG3',
        make_transport=lambda port: ShellyHtG3HttpTransport(
            '127.0.0.1', port=port, timeout=TRANSPORT_TIMEOUT_S),
        error_type=ShellyHtG3Error,
        max_body=_SH_MAX_BODY,
        valid_raw=(b'{"temperature:0": {"tC": 21.5}, "humidity:0": {"rh": 48.0}, '
                   b'"devicepower:0": {"battery": {"V": 5.8, "percent": 90}, '
                   b'"external": {"present": true}}, "wifi": {"rssi": -60}}'),
        valid_key='temperature_c',
    ),
)


def _raw_handler(raw, *, truncate_body=False, reset_connection=False):
    """Loopback handler answering every method with `raw`, optionally faulted.

    truncate_body: full Content-Length headers, half the body, clean FIN
    (disconnect mid-read). reset_connection: SO_LINGER=0 abort, no response.
    """
    class Handler(httpfake.Quiet):
        pass

    Handler.truncate_body = truncate_body
    Handler.reset_connection = reset_connection

    def _any(self):
        self._send_raw(raw, 200, 'application/json')

    Handler.do_GET = _any
    Handler.do_POST = _any
    Handler.do_PUT = _any
    return Handler


@contextlib.contextmanager
def _serving(raw, **faults):
    srv = httpfake.serve(_raw_handler(raw, **faults))
    try:
        yield srv.server_port
    finally:
        srv.shutdown()
        srv.server_close()


def _closed_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def _call_read(spec, port):
    """Run transport.read() under a watchdog thread; a hang fails, never blocks."""
    box = {}

    def target():
        try:
            box['value'] = spec.make_transport(port).read()
        except BaseException as err:  # recorded, classified by the caller
            box['error'] = err

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(WATCHDOG_S)
    if thread.is_alive():
        raise AssertionError(
            '%s: read() hung beyond %.1fs watchdog (no typed refusal, no return)'
            % (spec.key, WATCHDOG_S))
    return box


class _ConformanceCases:
    """One test per requirement (PC-00..PC-07); subclassed once per adapter."""

    SPEC = None

    def _refused(self, port):
        box = _call_read(self.SPEC, port)
        if 'value' in box:
            self.fail('%s: false success, read() returned %.200r instead of '
                      'raising %s' % (self.SPEC.key, box['value'],
                                       self.SPEC.error_type.__name__))
        err = box['error']
        self.assertIsInstance(
            err, self.SPEC.error_type,
            '%s: expected business error %s, got %s.%s: %s'
            % (self.SPEC.key, self.SPEC.error_type.__name__,
               type(err).__module__, type(err).__name__, err))
        return err

    def test_pc00_positive_control_valid_payload(self):
        # Vacuity guard: the same probe must succeed on a valid payload.
        with _serving(self.SPEC.valid_raw) as port:
            box = _call_read(self.SPEC, port)
        if 'error' in box:
            self.fail('%s: valid payload raised %s.%s: %s'
                      % (self.SPEC.key, type(box['error']).__module__,
                         type(box['error']).__name__, box['error']))
        value = box['value']
        self.assertIsInstance(value, dict)
        self.assertIn(self.SPEC.valid_key, value)

    def test_pc01_connection_refused_closed_port(self):
        self._refused(_closed_port())

    def test_pc02_truncated_json(self):
        with _serving(b'{"state": "ON", "brightness": ') as port:
            self._refused(port)

    def test_pc03_wrong_types_envelope_not_object(self):
        for raw in (b'[1, 2, 3]', b'"just-a-string"', b'12345'):
            with self.subTest(raw=raw):
                with _serving(raw) as port:
                    self._refused(port)

    def test_pc04_non_utf8_bytes(self):
        with _serving(b'\xff\xfe\x00\x01garbage') as port:
            self._refused(port)

    def test_pc05_disconnect_mid_read_truncated_body(self):
        raw = (b'{"state": "ON", "brightness": 128, "model": "I-9PSL-DE", '
               b'"temperature:0": {"tC": 21.5}, "pad": "' + b'a' * 32 + b'"}')
        with _serving(raw, truncate_body=True) as port:
            self._refused(port)

    def test_pc06_connection_reset_no_response(self):
        with _serving(self.SPEC.valid_raw, reset_connection=True) as port:
            self._refused(port)

    def test_pc07_oversized_payload(self):
        raw = b'{"pad": "' + b'x' * (self.SPEC.max_body + 1024) + b'"}'
        with _serving(raw) as port:
            self._refused(port)


def _adapter_test_class(spec):
    return type('%sConformanceTests' % spec.class_name,
                (_ConformanceCases, unittest.TestCase),
                {'SPEC': spec, '__module__': __name__})


for _spec in SPECS:
    globals()['%sConformanceTests' % _spec.class_name] = _adapter_test_class(_spec)


class BatteryInventoryTests(unittest.TestCase):
    def test_battery_covers_at_least_two_distinct_adapters(self):
        self.assertGreaterEqual(len(SPECS), 2)
        self.assertEqual(len({s.key for s in SPECS}), len(SPECS))
        self.assertEqual(len({s.error_type for s in SPECS}), len(SPECS))


if __name__ == '__main__':
    unittest.main()
