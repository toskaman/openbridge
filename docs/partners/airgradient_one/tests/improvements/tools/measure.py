#!/usr/bin/env python3
"""Measurement harness for the AirGradient ONE integration (read-only, loopback only).

Everything here talks to a loopback socket or to the in-repo emulator. Nothing here is
physical-hardware evidence: results are SIMULATED_LOOPBACK.

Run from the repository root:
    PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 python <abs path>/measure.py --json out.json
"""
import argparse
import json
import statistics
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from src.adapters.airgradient_one import (
    AirgradientOne,
    AirgradientOneTransport,
    POLL_INTERVAL_S,
    SETTLE_S,
)
from src.adapters.airgradient_one_emulator import AirgradientOneEmulator
from src import airquality


# ---------------------------------------------------------------- wire capture
class _Capture(BaseHTTPRequestHandler):
    """Counts TCP connections and bytes; answers with a fixed measures document."""

    protocol_version = 'HTTP/1.1'

    def log_message(self, *_):
        pass

    def setup(self):
        super().setup()
        srv = self.server
        srv.stats['connections'] += 1

    def do_GET(self):
        srv = self.server
        head = self.headers.as_bytes() if hasattr(self.headers, 'as_bytes') else b''
        srv.stats['request_head_bytes'] += len(head)
        srv.stats['requests'] += 1
        body = json.dumps(srv.doc).encode()
        srv.stats['response_body_bytes'] += len(body)
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        head_out = ('HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n'
                    % len(body)).encode()
        srv.stats['response_head_bytes'] += len(head_out)
        self.wfile.write(body)


def wire_cost(requests=25):
    doc = AirgradientOneEmulator().get_measures_payload()
    srv = ThreadingHTTPServer(('127.0.0.1', 0), _Capture)
    srv.doc = doc
    srv.stats = {'connections': 0, 'requests': 0, 'request_head_bytes': 0,
                 'response_head_bytes': 0, 'response_body_bytes': 0}
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    host, port = srv.server_address
    try:
        dev = AirgradientOne(AirgradientOneTransport(host, port=port))
        for _ in range(requests):
            dev.facts()
    finally:
        srv.shutdown()
        srv.server_close()
    st = dict(srv.stats)
    per_poll = (st['request_head_bytes'] + st['response_head_bytes'] + st['response_body_bytes']) / st['requests']
    return {
        'requests': st['requests'],
        'tcp_connections': st['connections'],
        'connections_per_request': round(st['connections'] / st['requests'], 3),
        'request_head_bytes_per_poll': round(st['request_head_bytes'] / st['requests'], 1),
        'response_head_bytes_per_poll': round(st['response_head_bytes'] / st['requests'], 1),
        'response_body_bytes_per_poll': round(st['response_body_bytes'] / st['requests'], 1),
        'bytes_on_wire_per_poll': round(per_poll, 1),
    }


# ------------------------------------------------------------ payload sizes
def payload_sizes():
    emu = AirgradientOneEmulator()
    measures = json.dumps(emu.get_measures_payload())
    config = json.dumps(emu.get_config_payload())
    real_vocab = json.dumps({k: v for k, v in emu.get_measures_payload().items()})
    return {
        'measures_current_json_bytes': len(measures.encode()),
        'measures_current_keys': len(emu.get_measures_payload()),
        'config_json_bytes': len(config.encode()),
        'config_keys': len(emu.get_config_payload()),
        'parse_measures_output_keys': len(emu.read()),
        'full_document_bytes': len(real_vocab.encode()),
    }


# --------------------------------------------------- requests per hour (poll loop)
class _VirtualStop:
    """Replaces threading.Event in AirQualityMonitor._run so one hour runs instantly."""

    def __init__(self, clock_advance, limit_s):
        self.advance = clock_advance
        self.limit = limit_s

    def is_set(self):
        return self.advance.state['t'] >= self.limit

    def wait(self, seconds):
        self.advance.state['t'] += float(seconds)


def requests_per_hour(poll_s, repeat_s=300):
    state = {'t': 0.0}
    calls = {'reads': 0}

    class Adv:
        state_ = state

    advance = Adv()
    advance.state = state

    def reader(_host):
        calls['reads'] += 1
        return {'pm02': 12.0, 'rco2': 700}

    mon = airquality.AirQualityMonitor(
        config_path='C:/nonexistent/airquality.json',
        reader=reader,
        discover=lambda: '127.0.0.1',
        clock=lambda: state['t'],
    )
    mon.config['host'] = '127.0.0.1'
    mon.config['poll_s'] = poll_s
    mon.config['repeat_s'] = repeat_s
    mon._stop = _VirtualStop(advance, 3600.0)
    mon._run()
    return {'poll_s': poll_s, 'device_reads_per_hour': calls['reads']}


# ------------------------------------------------------- write amplification
class _Counting:
    """Wraps the emulator and counts every transport call the adapter makes."""

    settle_s = SETTLE_S

    def __init__(self, inner):
        self.inner = inner
        self.counts = {}

    def _bump(self, name):
        self.counts[name] = self.counts.get(name, 0) + 1

    def read(self):
        self._bump('GET /measures/current')
        return self.inner.read()

    def read_config(self):
        self._bump('GET /config')
        return self.inner.read_config()

    def read_serial(self):
        self._bump('GET /measures/current')
        return self.inner.read_serial()

    def write(self, name, value):
        self._bump('PUT /config')
        return self.inner.write(name, value)

    def command(self, name, value=None):
        self._bump('PUT /config')
        return self.inner.command(name, value)


def write_amplification(defer_reads=3, settle_s=None):
    emu = AirgradientOneEmulator(defer_reads=defer_reads)
    counting = _Counting(emu)
    dev = AirgradientOne(counting, allow_writes=True, settle_s=settle_s)
    r = dev.set_reversible('ledBarBrightness', 80)
    undo = dev.undo('ledBarBrightness')
    polls = max(0.0, float(SETTLE_S) - 0.0) / POLL_INTERVAL_S
    return {
        'set_verified': r['verified'],
        'undo_exact': undo['exact'],
        'defer_reads': defer_reads,
        'settle_s': dev.settle_s,
        'poll_interval_s': POLL_INTERVAL_S,
        'max_config_reads_per_settle': int(polls) + 2,
        'requests_for_one_setting_change': dict(counting.counts),
        'total_requests_for_set_and_undo': sum(counting.counts.values()),
    }


# ------------------------------------------------------------ alert flapping
def alert_flapping_events(poll_s=15, minutes=60, amplitude=120.0, period_s=120.0, repeat_s=300):
    """Deterministic sine signal around 1500 ppm: count spoken alert events per hour."""
    state = {'t': 0.0}
    spoken = []

    def clock():
        return state['t']

    mon = airquality.AirQualityMonitor(
        config_path='C:/nonexistent/airquality.json',
        reader=lambda h: {'rco2': 1500.0 + amplitude},
        clock=clock,
    )
    mon.config['repeat_s'] = repeat_s
    mon.config['host'] = 'x'
    steps = int(minutes * 60 / poll_s)
    for i in range(steps):
        t = i * poll_s
        state['t'] = t
        import math
        value = 1500.0 + amplitude * math.sin(2 * math.pi * t / period_s)
        mon.metrics = {'rco2': value}
        mon.error = None
        mon.read_at = t
        mon.alerts, mon.held = airquality.evaluate(mon.metrics, mon.held)
        due = mon.due_alerts()
        for a in due:
            spoken.append((round(t, 3), a['key'], a['level'], round(a['value'], 1)))
    return {'poll_s': poll_s, 'minutes': minutes, 'repeat_s': repeat_s,
            'spoken_events': len(spoken), 'events': spoken[:20]}


def hysteresis_band():
    """Smallest CO2 value that keeps a held warning, and PM2.5 equivalent."""
    co2_release = airquality.THRESHOLDS['co2'] * airquality.RELEASE_RATIO
    pm_release = airquality.THRESHOLDS['pm25'] * airquality.RELEASE_RATIO
    danger_release = airquality.THRESHOLDS['co2_danger'] * airquality.RELEASE_RATIO
    # measured: does a value exactly on the release point stay held?
    probes = {}
    for value in (1425.0, 1425.1, 1400.0):
        alerts, _ = airquality.evaluate({'rco2': value}, {'co2': 'warning'})
        probes['held_at_%s' % value] = bool(alerts)
    return {
        'co2_threshold_ppm': airquality.THRESHOLDS['co2'],
        'co2_release_ppm': co2_release,
        'co2_band_ppm': airquality.THRESHOLDS['co2'] - co2_release,
        'co2_band_pct_of_threshold': round((1 - airquality.RELEASE_RATIO) * 100, 2),
        'co2_danger_release_ppm': danger_release,
        'pm25_release_ugm3': pm_release,
        'pm25_band_ugm3': airquality.THRESHOLDS['pm25'] - pm_release,
        'probe_still_held': probes,
    }


# ------------------------------------------------------ mDNS identity fallback
def mdns_identity():
    from src.fabric import discovery
    from src.fabric.registry import Registry

    def instance(txt):
        return {'service': '_airgradient._tcp', 'instance': 'airgradient_ecda3b1eaaaf',
                'host': 'airgradient_ecda3b1eaaaf.local', 'port': 80,
                'addresses': ['192.168.1.42'], 'txt': txt, 'category': 'sensor'}

    salt = b'audit-salt'
    device_txt = {'fw_ver': '3.3.9', 'model': 'I-9PSL', 'disableCloudConnection': 'true'}
    out = {}
    reg = Registry()
    discovery.ingest_mdns(reg, {'instances': [instance(device_txt)]}, salt)
    key = next(iter(reg.devices))
    dev = reg.devices[key]
    out['device_txt_identifiers'] = sorted({getattr(i, 'kind', str(i)) for i in dev.get('identifiers', ())})
    out['device_txt_observation_keys'] = sorted(dev.get('observations', {}).keys())
    out['device_txt_label'] = dev.get('label')
    out['device_txt_capability_status'] = sorted({c.status for c in dev.get('capabilities', {}).values()})

    with_serial = dict(device_txt, serialno='ECD A3B1EAAF'.replace(' ', ''))
    reg2 = Registry()
    discovery.ingest_mdns(reg2, {'instances': [instance(with_serial)]}, salt)
    from src.fabric.contracts import opaque
    out['discovery_key_with_txt_serialno'] = opaque('airgradient_serial', with_serial['serialno'].lower(), salt)
    out['ingest_key_with_raw_serial'] = opaque('airgradient_serial', with_serial['serialno'], salt)
    out['keys_equal_when_case_differs'] = out['discovery_key_with_txt_serialno'] == out['ingest_key_with_raw_serial']
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--json', help='write the JSON report here')
    args = ap.parse_args(argv)

    report = {
        'simulated_loopback': True,
        'python': sys.version.split()[0],
        'wire': wire_cost(),
        'payload': payload_sizes(),
        'requests_per_hour': [requests_per_hour(p) for p in (15, 30, 60)],
        'write_amplification': write_amplification(),
        'alert_flapping': alert_flapping_events(),
        'hysteresis': hysteresis_band(),
        'mdns_identity': mdns_identity(),
    }
    text = json.dumps(report, indent=2, default=str)
    print(text)
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as fh:
            fh.write(text + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
