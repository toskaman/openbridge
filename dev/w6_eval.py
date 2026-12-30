"""ChinaPC W6 evaluation runner (ChinaPC / SZBOX W6 mini PC + Sonoff ZBDongle-E), issue #243.

The partner's protocol, one phase at a time, on the real hardware only:

    python -m dev.w6_eval preflight --stack zha [--mqtt-host 192.168.1.20]
    python -m dev.w6_eval phase1 --door binary_sensor.door --plug switch.lamp --trials 10 --confirm-lamp
    python -m dev.w6_eval phase2 --door binary_sensor.door --plug switch.lamp --z2m-plug lamp_plug --mqtt-host 192.168.1.20
    python -m dev.w6_eval compare artifacts/partners/chinapc/phase1-*.json artifacts/partners/chinapc/phase2-*.json
    python -m dev.w6_eval power-before --door ... --plug ... --automation automation.door_lamp --boot-sensor sensor.system_monitor_last_boot
    python -m dev.w6_eval power-after --before artifacts/partners/chinapc/power-before-....json [--usb-list usb.txt] [--trial]
    python -m dev.w6_eval phase4 --plug switch.lamp [--z2m-plug lamp_plug --mqtt-host ...] --consent ALLOW
    python -m dev.w6_eval diagnose [--door ... --plug ...] [--mqtt-host ...] [--usb-list usb.txt]
    python -m dev.w6_eval soak [--door ... --plug ...] [--duration-h 720] [--interval-s 300]
    python -m dev.w6_eval history

* Phases 1 and 2: the operator opens the door; latency = the plug's `last_changed` minus the door's `last_changed`, both
  stamped by Home Assistant itself (no polling error). The plug is then read back on a second channel: Zigbee2MQTT's own
  topic in phase 2, a separate Home Assistant read in phase 1 (there is no other channel under ZHA; the report says so).
* ZHA and Zigbee2MQTT must never drive the ZBDongle-E at the same time: every phase checks which stack is live first
  and stops on a conflict.
* Phase 4 goes through the OpenBridge executor (consent gate, receipts, exact Undo), not around it.
* Writes artifacts/partners/chinapc/<phase>-<UTC>.json and .md and appends history.jsonl. Nothing is copied into
  docs/: publishing a result is the owner's decision, after a real run (see docs/partners/CHINAPC.md).
Uses Home Assistant's REST API and the MQTT client already in OpenBridge; no third-party package.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

PARTNER = 'ChinaPC (SZBOX) W6 + Sonoff ZBDongle-E'
ISSUE = 'https://github.com/toskaman/openbridge/issues/243'
OUT = Path('artifacts/partners/chinapc')
# Sonoff ZBDongle-E (EFR32MG21): CH9102F (1a86:55d4) or Silicon Labs CP2102N (10c4:ea60, verified on the received W6).
# A USB listing with none of these fails.
ZBDONGLE_E_USB = ('1a86:55d4', '10c4:ea60', 'zbdongle-e', 'sonoff zigbee 3.0 usb dongle plus v2')
MIN_TRIALS_TO_COMPARE = 5
BRIDGE_MAX_AGE_S = 120.0      # a retained bridge/state older than this is not trusted on its own


def log(msg):
    print('[partner] %s: %s' % (PARTNER, msg), flush=True)


def now_utc():
    return datetime.now(timezone.utc)


def parse_ts(text):
    """Home Assistant ISO timestamp -> aware datetime (None if missing or malformed)."""
    if not isinstance(text, str) or not text:
        return None
    try:
        t = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


# ---------- which Zigbee stack owns the dongle ----------

def _raw_text(raw):
    """Payload bytes or str to text; anything else is None instead of an exception."""
    if raw is None or isinstance(raw, str):
        return raw
    try:
        return bytes(raw).decode('utf-8', 'replace')
    except (TypeError, ValueError):
        return None


def parse_bridge_state(raw):
    """zigbee2mqtt/bridge/state is 'online' (old) or {"state": "online"} (current). None when absent."""
    text = _raw_text(raw)
    if text is None:
        return None
    text = text.strip()
    try:
        doc = json.loads(text)
    except ValueError:
        doc = None
        word = text.lower()
        return word if word.isalpha() else None
    if isinstance(doc, dict):
        value = doc.get('state')
        return value.strip().lower() if isinstance(value, str) and value.strip() else None
    return None


def parse_bridge_info(raw):
    """Coordinator type and firmware from zigbee2mqtt/bridge/info (ember / ezsp / zstack, revision)."""
    text = _raw_text(raw)
    try:
        doc = json.loads(text) if text is not None else None
    except ValueError:
        doc = None
    if not isinstance(doc, dict):
        return None
    coord = doc.get('coordinator') if isinstance(doc.get('coordinator'), dict) else {}
    meta = coord.get('meta') if isinstance(coord.get('meta'), dict) else {}
    return {'z2m_version': str(doc.get('version', ''))[:32] or None, 'coordinator_type': str(coord.get('type', ''))[:32] or None,
            'firmware': str(meta.get('revision', ''))[:64] or None}


def bridge_info_flags(raw):
    """permit_join and network channel from zigbee2mqtt/bridge/info. None when absent or malformed."""
    text = _raw_text(raw)
    try:
        doc = json.loads(text) if text is not None else None
    except ValueError:
        doc = None
    if not isinstance(doc, dict):
        return {'permit_join': None, 'channel': None}
    network = doc.get('network') if isinstance(doc.get('network'), dict) else {}
    channel = network.get('channel')
    return {'permit_join': doc.get('permit_join') if isinstance(doc.get('permit_join'), bool) else None,
            'channel': channel if isinstance(channel, int) and not isinstance(channel, bool) else None}


def ember_firmware_ok(revision):
    """True when a bridge/info firmware revision reaches the EmberZNet 7.4.4 floor of the ember driver.

    Zigbee2MQTT's ember driver needs NCP firmware 7.4.4 or newer on the ZBDongle-E. The legacy
    ezsp driver that ran older images is deprecated. None means the revision could not be read
    as a version at all, which is reported as unknown rather than guessed either way.
    """
    if not isinstance(revision, str):
        return None
    m = re.match(r'\s*(\d+)\.(\d+)(?:\.(\d+))?', revision)
    if not m:
        return None
    major, minor, patch = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    return (major, minor, patch) >= (7, 4, 4)


def bridge_freshness(state, info_present, age_s=None, entities_available=None, max_age_s=BRIDGE_MAX_AGE_S):
    """Cross-check a bridge/state value (often a retained MQTT message) before trusting it.

    A retained ``online`` can outlive a dead Zigbee2MQTT process or a broker restart. It is only
    treated as stale-suspect when a cross-check contradicts it: no fresh bridge/info, an old
    observed age, or Home Assistant entities that deny the bridge is serving devices.
    Note the age is an observation age (when the broker delivered the message here): a retained
    message redelivered at subscribe time looks fresh, which is why the info and entity
    cross-checks carry the detection and the age is only a backstop.
    """
    reasons = []
    if state == 'online':
        if not info_present:
            reasons.append('bridge/info absent: no fresh Zigbee2MQTT metadata crosses the retained state')
        if age_s is not None and age_s > max_age_s:
            reasons.append('bridge/state last observed %.0fs ago (limit %.0fs)' % (age_s, max_age_s))
        if entities_available is False:
            reasons.append('Home Assistant target entities unavailable while the bridge claims online')
    return {'state': state, 'stale_suspect': bool(reasons), 'reasons': reasons}


def parse_usb_serial(text):
    """Sonoff ZBDongle-E presence and serial pinning from ``ha hardware info`` / lsusb text.

    A bare ``/dev/ttyACM<n>`` path drifts between reboots when other USB serial devices appear.
    The stable path is under ``/dev/serial/by-id/``; naming only the bare path is a drift warning.
    """
    if text is None:
        return {'dongle_present': None, 'serial_paths': [], 'by_id': [], 'bare_ttyacm': [],
                'pinned': None, 'drift_warning': None}
    by_id = re.findall(r'/dev/serial/by-id/\S+', text)
    tty = re.findall(r'/dev/ttyACM\d+', text)
    drift = None
    if tty and not by_id:
        drift = ('only bare %s listed; pin the ZBDongle-E by its /dev/serial/by-id path so the '
                 'number cannot drift to another USB serial device after a reboot' % ', '.join(sorted(set(tty))))
    return {'dongle_present': usb_has_dongle(text), 'serial_paths': sorted(set(by_id) | set(tty)),
            'by_id': sorted(set(by_id)), 'bare_ttyacm': sorted(set(tty)),
            'pinned': bool(by_id) if (by_id or tty) else None, 'drift_warning': drift}


def classify_plug_after_boot(before_state, after_state, power_on_behavior):
    """Expected plug state after a power cut, from the plug's own ``power_on_behavior`` setting.

    ``off`` and ``on`` are absolute settings; ``previous`` means the state before the cut.
    Anything missing stays ``unknown`` instead of being guessed.
    """
    behavior = power_on_behavior if isinstance(power_on_behavior, str) else None
    expected = {'off': 'off', 'on': 'on'}.get(behavior, before_state if behavior == 'previous' else None)
    if expected is None or after_state is None:
        cls = 'unknown'
    else:
        cls = 'as_configured' if after_state == expected else 'not_as_configured'
    return {'power_on_behavior': behavior, 'expected': expected, 'observed': after_state, 'class': cls}


def door_state_class(state):
    """Battery door sensors report ``unknown`` until their first physical event after a reboot."""
    if state == 'unknown':
        return 'battery_unknown'
    if state in (None, 'unavailable'):
        return 'unavailable'
    return 'available'


def detect_stack(components, z2m_state):
    """components: Home Assistant's loaded integrations. z2m_state: 'online', 'offline' or None (not checked)."""
    zha = 'zha' in set(components or ())
    z2m = z2m_state == 'online'
    return {'zha': zha, 'z2m': z2m if z2m_state is not None else None, 'conflict': zha and z2m,
            'active': 'conflict' if zha and z2m else 'zha' if zha else 'z2m' if z2m else None}


def require_stack(stack, expected):
    if stack['conflict']:
        raise SystemExit('FAIL: ZHA and Zigbee2MQTT are both live on the ZBDongle-E. Stop one before testing.')
    if stack['active'] != expected:
        raise SystemExit('FAIL: expected %s on the ZBDongle-E, found %s' % (expected, stack['active'] or 'nothing'))


# ---------- phases 1 and 2: door sensor -> smart plug ----------

def run_trial(ha, door, plug, window_s=10.0, wait_open_s=180.0, poll_s=0.2, readback=None, ask=None,
              clock=time.monotonic, sleep=time.sleep):
    """One door-open event. The operator opens the door; nothing is sent to any device here.

    A Home Assistant transport failure mid-trial is recorded as ``HA_UNREACHABLE`` instead of
    escaping as a traceback. A plug timestamp earlier than the door timestamp means the clock
    jumped (typically NTP right after a reboot): the trial is ``CLOCK_SKEW`` and no latency
    is recorded, because a negative or shifted delta is not a measurement.
    """
    def _state(eid):
        s = ha.state(eid)
        return s if isinstance(s, dict) else {}

    try:
        d0, p0 = _state(door), _state(plug)
        if p0.get('state') == 'on':
            return {'status': 'SKIPPED', 'reason': 'plug already on: switch it off and close the door first'}
        end = clock() + wait_open_s
        while True:
            d = _state(door)
            if d.get('state') == 'on' and d.get('last_changed') != d0.get('last_changed'):
                break
            if clock() >= end:
                return {'status': 'NO_DOOR_EVENT', 'reason': 'door not opened within %gs' % wait_open_s}
            sleep(poll_s)
        end = clock() + window_s
        while True:
            p = _state(plug)
            if p.get('state') == 'on':
                break
            if clock() >= end:
                return {'status': 'READBACK_TIMEOUT', 'reason': 'plug not on %gs after the door opened' % window_s,
                        'plug_state': p.get('state')}
            sleep(poll_s)
    except Exception as e:                       # hostile network mid-poll: a finding, not a crash
        return {'status': 'HA_UNREACHABLE', 'reason': str(e)[:120]}
    t_door, t_plug = parse_ts(d.get('last_changed')), parse_ts(p.get('last_changed'))
    raw_ms = round((t_plug - t_door).total_seconds() * 1000) if t_door and t_plug else None
    if raw_ms is not None and raw_ms < 0:
        return {'status': 'CLOCK_SKEW', 'latency_ms': None, 'raw_delta_ms': raw_ms,
                'reason': 'plug last_changed predates door last_changed: clock jump suspected, latency not recorded',
                'door_changed': d.get('last_changed'), 'plug_changed': p.get('last_changed')}
    try:
        rb = readback() if readback else {'channel': 'home_assistant_second_read', 'power': _state(plug).get('state')}
    except Exception as e:                       # a refused or cut read-back channel is a mismatch, not a crash
        rb = {'channel': 'readback_error', 'power': None, 'error': str(e)[:120]}
    latency_ms = raw_ms
    if raw_ms is not None and raw_ms > window_s * 1000:
        latency_ms = None          # a stamp gap beyond the trial window is a clock jump, not a latency
    out = {'status': 'VERIFIED' if rb.get('power') == 'on' else 'READBACK_MISMATCH', 'latency_ms': latency_ms,
           'door_changed': d.get('last_changed'), 'plug_changed': p.get('last_changed'), 'readback': rb}
    if latency_ms is None:
        out['latency_unavailable'] = True
        if raw_ms is not None:
            out['raw_delta_ms'] = raw_ms
    if ask is not None:
        try:
            out['lamp_seen_on'] = ask('Is the lamp physically ON? [y/n] ')
        except Exception:
            pass                   # a closed stdin must not lose a finished trial
    return out


def percentile(values, q):
    """Nearest-rank percentile (q in 0..100)."""
    xs = sorted(values)
    if not xs:
        return None
    k = max(1, -(-q * len(xs) // 100))
    return xs[min(len(xs), int(k)) - 1]


def summarize(trials):
    lat = [t['latency_ms'] for t in trials if t.get('status') == 'VERIFIED' and isinstance(t.get('latency_ms'), (int, float))]
    verified = sum(1 for t in trials if t.get('status') == 'VERIFIED')
    fails = {}
    for t in trials:
        if t.get('status') != 'VERIFIED':
            fails[t.get('status', '?')] = fails.get(t.get('status', '?'), 0) + 1
    seen = [t['lamp_seen_on'] for t in trials if 'lamp_seen_on' in t]
    return {'trials': len(trials), 'verified': verified, 'success_rate': round(verified / len(trials), 3) if trials else None,
            'latency_ms': {'min': min(lat), 'p50': percentile(lat, 50), 'p95': percentile(lat, 95), 'max': max(lat),
                           'mean': round(sum(lat) / len(lat))} if lat else None,
            'failures': fails, 'lamp_seen_on': {'yes': seen.count(True), 'no': seen.count(False)} if seen else None}


def compare(zha, z2m):
    """Structured ZHA vs Zigbee2MQTT comparison from two phase reports. Numbers only; no winner below enough data."""
    def side(r):
        s = r.get('summary') or {}
        return {'trials': s.get('trials'), 'verified': s.get('verified'), 'success_rate': s.get('success_rate'),
                'latency_ms': s.get('latency_ms'), 'failures': s.get('failures'), 'firmware': r.get('firmware'),
                'measured_on': r.get('measured_on'), 'finished': r.get('finished')}
    a, b = side(zha), side(z2m)
    out = {'zha': a, 'z2m': b, 'same_devices': (zha.get('door'), zha.get('plug')) == (z2m.get('door'), z2m.get('plug'))}
    fa, fb = (a.get('firmware') or {}).get('firmware') if isinstance(a.get('firmware'), dict) else a.get('firmware'), \
             (b.get('firmware') or {}).get('firmware') if isinstance(b.get('firmware'), dict) else b.get('firmware')
    fa = (a.get('firmware') or {}).get('coordinator_firmware') or fa
    fb = (b.get('firmware') or {}).get('coordinator_firmware') or fb
    out['firmware_match'] = None if fa is None or fb is None else fa == fb
    if (a['verified'] or 0) < MIN_TRIALS_TO_COMPARE or (b['verified'] or 0) < MIN_TRIALS_TO_COMPARE:
        out['verdict'] = 'insufficient data: at least %d verified trials per stack' % MIN_TRIALS_TO_COMPARE
        return out
    out['delta_ms'] = {k: b['latency_ms'][k] - a['latency_ms'][k] for k in ('p50', 'p95', 'max')}
    out['delta_success_rate'] = round(b['success_rate'] - a['success_rate'], 3)
    faster = 'z2m' if out['delta_ms']['p50'] < 0 else 'zha' if out['delta_ms']['p50'] > 0 else 'equal'
    out['verdict'] = 'median latency: %s (%+d ms for Zigbee2MQTT)' % (faster, out['delta_ms']['p50'])
    if not out['same_devices']:
        out['verdict'] = ('incomparable: the two phases did not measure the same door and plug entities. '
                          'Re-run both phases on the same entities.')
    elif out['firmware_match'] is False:
        out['verdict'] = ('incomparable: coordinator firmware differs between phases (%s vs %s), so the delta '
                          'mixes firmware and stack. Re-run both phases on the same dongle firmware.' % (fa, fb))
    if out['verdict'].startswith('incomparable'):
        out.pop('delta_ms', None)
        out.pop('delta_success_rate', None)
    return out


# ---------- phase 3: power loss and auto-boot ----------

def usb_has_dongle(text):
    if text is None:
        return None
    low = text.lower()
    return any(p in low for p in ZBDONGLE_E_USB)


def snapshot(ha, door, plug, automation=None, boot_sensor=None, z2m=None):
    def st(eid):
        try:
            s = ha.state(eid) or {}
            attrs = s.get('attributes') or {}
            return {'state': s.get('state'), 'last_triggered': attrs.get('last_triggered'),
                    'power_on_behavior': attrs.get('power_on_behavior')}
        except Exception as e:                      # an entity that vanished after the reboot is a finding, not a crash
            return {'state': None, 'error': str(e)[:80]}
    return {'taken_at': now_utc().isoformat(), 'door': st(door), 'plug': st(plug),
            'automation': st(automation) if automation else None,
            'last_boot': st(boot_sensor)['state'] if boot_sensor else None, 'z2m': z2m}


def evaluate_power(before, after, usb_text=None, trial=None):
    """Checks after the power cut. PASS only when every check is True; an unchecked item makes it INCOMPLETE.

    A battery door sensor in ``unknown`` after the reboot is classified ``battery_unknown``: it
    does not fail the recovery on its own, because it reports again at its first physical event.
    An ``unavailable`` door or plug still fails. Readiness waits (api, bridge, entities) and the
    plug's ``power_on_behavior`` outcome are reported under ``readiness`` without inventing checks
    for data the caller never collected.
    """
    cut, boot, taken = parse_ts(before.get('taken_at')), parse_ts(after.get('last_boot')), parse_ts(after.get('taken_at'))
    boot_before = parse_ts(before.get('last_boot'))
    # taken_at is stamped by the runner machine, last_boot by the W6. Comparing the two W6 stamps
    # (before vs after) keeps the reboot check on one clock; the runner stamp is only a fallback
    # for snapshots taken before last_boot was recorded.
    rebooted = (boot > boot_before) if boot and boot_before else ((boot > cut) if boot and cut else None)
    door_state, plug_state = (after.get('door') or {}).get('state'), (after.get('plug') or {}).get('state')
    door_class = door_state_class(door_state)
    plug_class = 'available' if plug_state not in (None, 'unavailable', 'unknown') else 'unavailable'
    plug_behavior = classify_plug_after_boot((before.get('plug') or {}).get('state'), plug_state,
                                             (after.get('plug') or {}).get('power_on_behavior'))
    checks = {
        'rebooted_after_cut': rebooted,
        'api_back': after.get('api_ok'),
        'dongle_on_usb': usb_has_dongle(usb_text),
        'zigbee_devices_available': plug_class == 'available' and door_class != 'unavailable',
        'automation_enabled': ((after.get('automation') or {}).get('state') == 'on') if after.get('automation') else None,
        'automation_fired_after_boot': (trial.get('status') == 'VERIFIED') if trial else None,
    }
    if plug_behavior['power_on_behavior'] is not None:
        checks['plug_power_on_behavior'] = {'as_configured': True, 'not_as_configured': False}.get(plug_behavior['class'])
    if (before.get('z2m') or {}).get('bridge') == 'online':
        az = after.get('z2m') or {}
        checks['z2m_bridge_back'] = az.get('bridge') == 'online' and not az.get('stale_suspect')
    status = 'FAIL' if False in checks.values() else 'INCOMPLETE' if None in checks.values() else 'PASS'
    uptime_s = round((taken - boot).total_seconds()) if taken and boot else None
    # taken_at is stamped by the runner machine, last_boot by the W6: two clocks. A snapshot stamped
    # before the boot it claims to follow means one clock jumped (typical NTP catch-up after the cut),
    # so uptime is dropped and the comparison is flagged instead of trusted.
    clock_suspect = uptime_s is not None and uptime_s < 0
    return {'status': status, 'checks': checks, 'clock_suspect': clock_suspect,
            'uptime_s': None if clock_suspect else uptime_s,
            'api_wait_s': after.get('api_wait_s'),
            'readiness': {'api_wait_s': after.get('api_wait_s'), 'z2m_wait_s': after.get('z2m_wait_s'),
                          'entities_wait_s': after.get('entities_wait_s'), 'door_class': door_class,
                          'plug_class': plug_class, 'plug_after_boot': plug_behavior},
            'usb_serial': parse_usb_serial(usb_text)}


def wait_api(ha, timeout_s=900.0, poll_s=5.0, clock=time.monotonic, sleep=time.sleep):
    t0 = clock()
    while True:
        try:
            ha.ping()
            return round(clock() - t0, 1)
        except Exception:
            if clock() - t0 >= timeout_s:
                return None
            sleep(poll_s)


def wait_ready(ha, door, plug, z2m_state=None, timeout_s=900.0, poll_s=5.0,
               clock=time.monotonic, sleep=time.sleep):
    """Post-power-cut readiness, measured as three separate waits from the same start instant.

    ``api_wait_s``: first successful ``GET /api/``. ``z2m_wait_s``: first fresh bridge ``online``
    (only when a ``z2m_state`` callable is given). ``entities_wait_s``: first time the plug is out
    of ``unavailable``/``unknown``. A door sensor still in ``unknown`` does not hold the entities
    wait: a battery sensor stays unknown until its first physical event, which is recorded in
    ``door_state`` instead of being hidden. A wait that never completes stays ``None``.
    """
    if poll_s <= 0:
        raise ValueError('poll_s must be > 0')
    t0 = clock()
    api_wait = z2m_wait = entities_wait = None
    door_state = plug_state = None
    while True:
        now = round(clock() - t0, 1)
        if api_wait is None:
            try:
                ha.ping()
                api_wait = now
            except Exception:
                pass
        if api_wait is not None and z2m_wait is None and z2m_state is not None:
            try:
                if z2m_state() == 'online':
                    z2m_wait = now
            except Exception:
                pass
        if api_wait is not None and entities_wait is None:
            try:
                door_state = (ha.state(door) or {}).get('state')
                plug_state = (ha.state(plug) or {}).get('state')
                if plug_state not in (None, 'unavailable', 'unknown'):
                    entities_wait = now
            except Exception:
                pass
        if api_wait is not None and entities_wait is not None and (z2m_state is None or z2m_wait is not None):
            break
        if clock() - t0 >= timeout_s:
            break
        sleep(poll_s)
    return {'api_wait_s': api_wait, 'z2m_wait_s': z2m_wait, 'entities_wait_s': entities_wait,
            'door_state': door_state, 'plug_state': plug_state,
            'ready': api_wait is not None and entities_wait is not None}


# ---------- phase 4: OpenBridge on top ----------

def phase4(ex, ha, key, plug, readback=None):
    """Consent gate, change + independent read-back, exact Undo, safety refusal. Changes only the plug, then undoes it."""
    steps = []

    def _plug_state():
        try:
            s = ha.state(plug)
            return s.get('state') if isinstance(s, dict) else None
        except Exception:
            return None

    before = _plug_state()
    if before not in ('on', 'off'):
        return {'status': 'FAIL', 'plug_before': before,
                'steps': [{'step': 'initial_state', 'ok': False,
                           'reason': 'plug state %r is not on/off; fix the entity before phase 4' % before}]}
    action = 'turn_on' if before == 'off' else 'turn_off'
    target = 'on' if action == 'turn_on' else 'off'
    r = ex.execute('ha_set', key, {'action': action}, consent=False)
    unchanged = _plug_state() == before
    steps.append({'step': 'consent_required', 'ok': r.get('state') == 'BLOCKED' and unchanged,
                  'receipt_state': r.get('state'), 'errors': (r.get('errors') or [])[:1]})
    r = ex.execute('ha_set', key, {'action': action}, consent=True)
    try:
        rb = readback() if readback else {'channel': 'home_assistant_second_read', 'power': _plug_state()}
    except Exception as e:
        rb = {'channel': 'readback_error', 'power': None, 'error': str(e)[:120]}
    verified = bool(r.get('verified')) and rb.get('power') == target
    # A cut or crash mid ha_set can leave the change applied but unproven. That state is UNCERTAIN:
    # never undo blindly (the plug may already be back) and never resend the command.
    uncertain = not verified and r.get('state') not in ('BLOCKED', None)
    steps.append({'step': 'change_with_consent', 'ok': verified, 'uncertain': uncertain,
                  'receipt_state': r.get('state'), 'transaction_id': r.get('transaction_id'), 'readback': rb})
    if verified:
        try:
            u = ex.execute('ha_undo', key, {}, consent=True)
            restored = _plug_state()
            steps.append({'step': 'exact_undo', 'ok': u.get('state') == 'REVERTED' and restored == before,
                          'receipt_state': u.get('state'), 'restored': restored, 'expected': before})
        except Exception as e:
            steps.append({'step': 'exact_undo', 'ok': False, 'uncertain': True,
                          'reason': 'undo raised %s: inspect the plug before any retry' % str(e)[:100],
                          'restored': _plug_state(), 'expected': before})
    else:
        steps.append({'step': 'exact_undo', 'ok': False, 'uncertain': uncertain,
                      'reason': ('skipped: the change is UNCERTAIN (applied but not verified); '
                                 'no blind undo or resend, inspect the plug first' if uncertain else
                                 'skipped: the change was not verified')})
    now = _plug_state()
    r = ex.execute('ha_command', key, {'action': 'unlock'}, consent=True)
    steps.append({'step': 'safety_refusal', 'ok': r.get('state') == 'BLOCKED' and _plug_state() == now,
                  'receipt_state': r.get('state'), 'errors': (r.get('errors') or [])[:1]})
    return {'status': 'PASS' if all(s['ok'] for s in steps) else 'FAIL', 'steps': steps, 'plug_before': before}


# ---------- layered diagnosis: where did it break ----------

def _finding(name, value, kind, basis):
    return {'name': name, 'value': value, 'kind': kind, 'basis': basis}


def zigbee_band_mhz(channel):
    """Occupied 2 MHz band of a Zigbee 2.4 GHz channel (11..26): centre 2405 + 5*(ch-11) MHz."""
    if not isinstance(channel, int) or isinstance(channel, bool) or not 11 <= channel <= 26:
        raise ValueError('zigbee channel must be an integer in 11..26')
    centre = 2405 + 5 * (channel - 11)
    return centre - 1, centre + 1


def wifi_band_mhz(channel):
    """Occupied 20 MHz band of a 2.4 GHz Wi-Fi channel (1..14): centres 2412 + 5*(n-1), 2484 for 14."""
    if not isinstance(channel, int) or isinstance(channel, bool) or not 1 <= channel <= 14:
        raise ValueError('wifi channel must be an integer in 1..14')
    centre = 2484 if channel == 14 else 2412 + 5 * (channel - 1)
    return centre - 10, centre + 10


def channel_guard_mhz(zigbee_channel, wifi_channel):
    """Clear space between a Zigbee channel and a Wi-Fi channel, in MHz.

    Positive: MHz of empty spectrum between the bands. Negative: MHz of overlap
    (minus the shared width). Zigbee 15 against Wi-Fi 6 leaves 1 MHz; Zigbee 11
    sits 2 MHz inside Wi-Fi 1.
    """
    zlo, zhi = zigbee_band_mhz(zigbee_channel)
    wlo, whi = wifi_band_mhz(wifi_channel)
    if zhi < wlo:
        return wlo - zhi
    if whi < zlo:
        return zlo - whi
    return -(min(zhi, whi) - max(zlo, wlo))


def best_zigbee_channel(wifi_channel):
    """Widest-guarded Zigbee channel among the usual 15, 20, 25, 11 for one Wi-Fi channel.

    Ties keep the 15, 20, 25, 11 order the Zigbee2MQTT and ZHA guides recommend.
    """
    wifi_band_mhz(wifi_channel)          # validate before ranking
    best, best_guard = None, None
    for channel in (15, 20, 25, 11):
        guard = channel_guard_mhz(channel, wifi_channel)
        if best_guard is None or guard > best_guard:
            best, best_guard = channel, guard
    return best


def diagnose_layers(probe):
    """Split a probe dict into the four bench layers. OBSERVED is what was read; INFERRED says so.

    Layers: 1 host/LAN/Home Assistant REST, 2 HA integrations and target entities (including the
    zha+z2m conflict), 3 Mosquitto TCP and the Zigbee2MQTT bridge, 4 USB hardware and serial
    pinning. ``faulty_layer`` is the lowest failing layer. ``recovery`` is ``software`` when a
    service or add-on restart is the expected fix, ``inspect_on_site`` when a person must look
    at the hardware or the BIOS (Restore on AC Power Loss, JetKVM when the OS is frozen), and
    ``none_needed`` when nothing failed. A ``None`` probe value means "not checked", never "off".
    """
    def layer(num, name, status, findings):
        return {'layer': num, 'name': name, 'status': status, 'findings': findings}

    ping_ok, ha_error = probe.get('ha_ping_ok'), probe.get('ha_error')
    if ping_ok is True:
        l1_findings = [_finding('ha_api', 'answers', 'OBSERVED', 'GET /api/')]
        l1_status = 'OK'
        if probe.get('ha_version'):
            l1_findings.append(_finding('ha_version', probe['ha_version'], 'OBSERVED', 'GET /api/config'))
        if ha_error:
            # GET /api/ answered but /api/config refused: the host is alive, so this is a
            # degraded REST layer (scoped token, partial boot), never a silent OK.
            l1_findings.append(_finding('ha_config', 'refused (%s)' % ha_error, 'OBSERVED', 'GET /api/config'))
            l1_status = 'WARN'
        l1 = layer(1, 'host_ha_rest', l1_status, l1_findings)
    elif ping_ok is False and probe.get('ha_auth_failed'):
        l1 = layer(1, 'host_ha_rest', 'FAIL', [
            _finding('ha_auth', 'token refused (HTTP 401/403)', 'OBSERVED', 'GET /api/: %s' % (ha_error or 'refused')),
            _finding('auth_recovery', 'the host answered, so this is not a dead machine: create a fresh '
                       'long-lived token in the Home Assistant profile and reconnect '
                       '(python -m src.cli ha connect --store-token)', 'INFERRED',
                     'Home Assistant replied to the request but refused the credential')])
    elif ping_ok is False:
        basis = ('GET /api/ failed (%s). The host may be down, still booting, off the LAN, or frozen; '
                 'a frozen OS is not observable from here' % (ha_error or 'no answer'))
        l1 = layer(1, 'host_ha_rest', 'FAIL', [
            _finding('ha_api', 'no answer', 'OBSERVED', 'GET /api/'),
            _finding('host_recovery', 'software restart if the OS answers out of band, otherwise BIOS '
                       'Restore on AC Power Loss check or JetKVM console when the OS is frozen',
                     'INFERRED', basis)])
    else:
        l1 = layer(1, 'host_ha_rest', 'UNKNOWN', [_finding('ha_api', 'not checked', 'OBSERVED', 'no probe ran')])

    entities_available = None
    if 'plug_state' in probe:
        entities_available = probe.get('plug_state') not in (None, 'unavailable', 'unknown')
    elif 'door_state' in probe:
        # door-only probe: a battery door in unknown is normal sleep, not evidence against the bridge
        entities_available = probe.get('door_state') not in (None, 'unavailable')
    bridge_state = probe.get('bridge_state')
    fresh = bridge_freshness(bridge_state, bool(probe.get('bridge_info_present', False)),
                             age_s=probe.get('bridge_age_s'), entities_available=entities_available)
    fresh_online = bridge_state == 'online' and not fresh['stale_suspect']
    stack = detect_stack(probe.get('components'), bridge_state if fresh_online else
                         (bridge_state if bridge_state == 'offline' else None))
    f2 = [_finding('components', probe.get('components'), 'OBSERVED', 'GET /api/config')]
    if stack['conflict']:
        f2.append(_finding('stack_conflict', 'zha and zigbee2mqtt both live on the ZBDongle-E', 'OBSERVED',
                           'zha in components and fresh bridge online'))
        l2_status = 'FAIL'
    elif probe.get('plug_state') in ('unavailable', 'unknown', None) and 'plug_state' in probe:
        f2.append(_finding('plug_entity', probe.get('plug_state'), 'OBSERVED', 'GET /api/states/<plug>'))
        l2_status = 'FAIL'
    elif probe.get('door_state') == 'unavailable':
        f2.append(_finding('door_entity', 'unavailable', 'OBSERVED', 'GET /api/states/<door>'))
        l2_status = 'FAIL'
    elif 'plug_state' not in probe and 'door_state' not in probe:
        l2_status = 'UNKNOWN'
    else:
        l2_status = 'OK'
    if probe.get('door_state') == 'unknown':
        f2.append(_finding('door_battery_unknown', 'unknown', 'OBSERVED', 'GET /api/states/<door>'))
        plug_answer = probe.get('plug_state') not in (None, 'unavailable', 'unknown')
        basis = ('door unknown while the plug answers' if plug_answer else
                 'door unknown while the plug does not answer either: battery sleep and mesh loss both fit')
        f2.append(_finding('door_interpretation', 'battery door sensor asleep until its first physical '
                           'event after reboot; not by itself proof of a dead ZBDongle-E', 'INFERRED', basis))
    door_battery = probe.get('door_battery')
    if isinstance(door_battery, (int, float)) and not isinstance(door_battery, bool):
        f2.append(_finding('door_battery', door_battery, 'OBSERVED', 'GET /api/states/<door> attributes'))
        if door_battery <= 20 and l2_status == 'OK':
            f2.append(_finding('door_battery_low',
                               'at or below 20 (check the unit on the HA screen: percent or volts)',
                               'OBSERVED', 'door battery attribute %r' % door_battery))
            f2.append(_finding('door_battery_advice',
                               'replace or recharge the door battery before it dies mid-bench; a battery death '
                               'looks like a mesh loss until the availability and USB layers clear it', 'INFERRED',
                               'door battery attribute at or below 20'))
            l2_status = 'WARN'
    if l2_status == 'FAIL':
        f2.append(_finding('entities_recovery', 'restart the failing integration or re-pair the entity',
                           'INFERRED', 'entity state read above'))
    l2 = layer(2, 'ha_entities_stack', l2_status, f2)

    f3 = []
    if probe.get('mqtt_connected') is None:
        l3_status = 'UNKNOWN'
        f3.append(_finding('mqtt', 'not checked', 'OBSERVED', 'no broker probe ran'))
    elif probe.get('mqtt_connected') is False:
        f3.append(_finding('mqtt_tcp', 'unreachable', 'OBSERVED', probe.get('mqtt_error') or 'connect failed'))
        l3_status = 'FAIL'
    elif probe.get('mqtt_error'):
        f3.append(_finding('mqtt_subscribe_refused', 'connected but a subscription was refused', 'OBSERVED',
                           probe.get('mqtt_error')))
        f3.append(_finding('broker_acl', 'check the Mosquitto ACL and credentials for this client; the '
                           'network path itself works', 'INFERRED', 'TCP connect succeeded, subscribe failed'))
        l3_status = 'FAIL'
    elif fresh['stale_suspect']:
        f3.append(_finding('bridge_state_freshness', 'stale suspect', 'OBSERVED',
                           '; '.join(fresh['reasons'])))
        f3.append(_finding('bridge_interpretation', 'retained online not trusted: Zigbee2MQTT may be down '
                           'or the broker restarted', 'INFERRED', '; '.join(fresh['reasons'])))
        l3_status = 'FAIL'
    elif bridge_state == 'offline':
        f3.append(_finding('bridge_state', 'offline', 'OBSERVED', 'zigbee2mqtt/bridge/state'))
        l3_status = 'FAIL'
    elif bridge_state is None:
        f3.append(_finding('bridge_state', 'absent', 'OBSERVED', 'zigbee2mqtt/bridge/state after subscribe'))
        l3_status = 'FAIL'
    elif bridge_state != 'online':
        f3.append(_finding('bridge_state', 'unexpected value %r' % bridge_state, 'OBSERVED',
                           'zigbee2mqtt/bridge/state'))
        l3_status = 'FAIL'
    else:
        f3.append(_finding('bridge_state', bridge_state, 'OBSERVED', 'zigbee2mqtt/bridge/state, fresh'))
        f3.append(_finding('bridge_info_present', bool(probe.get('bridge_info_present')), 'OBSERVED',
                           'zigbee2mqtt/bridge/info'))
        l3_status = 'OK'
        if probe.get('z2m_device_present') is False:
            f3.append(_finding('z2m_device_topic', 'absent', 'OBSERVED', 'zigbee2mqtt/<device> after subscribe'))
            l3_status = 'FAIL'
        warnings = []
        if probe.get('permit_join') is True:
            warnings.append(_finding('permit_join_open', True, 'OBSERVED', 'zigbee2mqtt/bridge/info permit_join'))
            warnings.append(_finding('join_risk', 'any device can join during the evaluation; close joining '
                                       'outside pairing windows', 'INFERRED', 'permit_join read True'))
        channel = probe.get('channel')
        if channel is not None:
            f3.append(_finding('zigbee_channel', channel, 'OBSERVED', 'zigbee2mqtt/bridge/info network.channel'))
            if channel == 11:
                warnings.append(_finding('channel_warning', 'channel 11 is the Zigbee2MQTT default and overlaps '
                                             'Wi-Fi channel 1; prefer 15, 20 or 25', 'INFERRED',
                                         'channel read 11'))
            elif channel == 26:
                warnings.append(_finding('channel_warning', 'channel 26 can mean reduced transmit power in some '
                                             'regions and some devices refuse it; prefer 15, 20 or 25', 'INFERRED',
                                         'channel read 26'))
        wifi_channel = probe.get('wifi_channel')
        if channel is not None and wifi_channel is not None:
            try:
                guard = channel_guard_mhz(channel, wifi_channel)
            except ValueError:
                f3.append(_finding('wifi_channel', wifi_channel, 'OBSERVED',
                                   'invalid 2.4 GHz channel; overlap not computed'))
            else:
                zlo, zhi = zigbee_band_mhz(channel)
                wlo, whi = wifi_band_mhz(wifi_channel)
                if guard < 0:
                    warnings.append(_finding('channel_wifi_overlap', '%d MHz overlap' % -guard, 'OBSERVED',
                                             'zigbee %d at %d-%d MHz against wifi %d at %d-%d MHz'
                                             % (channel, zlo, zhi, wifi_channel, wlo, whi)))
                    warnings.append(_finding('channel_wifi_advice',
                                             'move Zigbee to channel %d for this Wi-Fi channel, or move the access point'
                                             % best_zigbee_channel(wifi_channel), 'INFERRED',
                                             'bands overlap by %d MHz' % -guard))
                else:
                    f3.append(_finding('channel_wifi_guard', guard, 'OBSERVED',
                                       'zigbee %d at %d-%d MHz against wifi %d at %d-%d MHz'
                                       % (channel, zlo, zhi, wifi_channel, wlo, whi)))
        if probe.get('z2m_device_present') and probe.get('z2m_device_last_seen') is False:
            # advanced.last_seen defaults to disable: sleepy devices then refresh HA rarely and
            # a stale last_changed looks like a dead sensor.
            warnings.append(_finding('last_seen_disabled', 'device payload has no last_seen', 'OBSERVED',
                                     'zigbee2mqtt/<device> payload keys'))
            warnings.append(_finding('last_seen_advice',
                                     'set advanced.last_seen: ISO_8601_local in configuration.yaml so '
                                     'sleepy-device timestamps refresh in Home Assistant', 'INFERRED',
                                     'last_seen absent from device payload'))
        dev_battery = probe.get('z2m_device_battery')
        if isinstance(dev_battery, (int, float)) and not isinstance(dev_battery, bool) and dev_battery <= 20:
            warnings.append(_finding('device_battery_low', dev_battery, 'OBSERVED',
                                     'zigbee2mqtt/<device> payload battery'))
            warnings.append(_finding('device_battery_advice',
                                     'replace the device battery soon; treat a later silence as battery first, '
                                     'mesh second', 'INFERRED', 'device battery at or below 20 percent'))
        availability = probe.get('z2m_device_availability')
        if availability == 'offline':
            # Retained offline on the availability topic: bridge healthy, one device silent past
            # its check-in window (default 1500 min for battery devices) or gone for good.
            warnings.append(_finding('device_availability_offline', 'offline', 'OBSERVED',
                                     'zigbee2mqtt/<device>/availability'))
            warnings.append(_finding('device_availability_meaning',
                                     'battery device silent past its check-in window (default 1500 min passive '
                                     'timeout) or device gone; distinguish with last_seen and one physical event',
                                     'INFERRED', 'availability topic retained offline'))
        elif availability == 'online':
            f3.append(_finding('device_availability', 'online', 'OBSERVED',
                               'zigbee2mqtt/<device>/availability'))
        elif probe.get('z2m_device_present'):
            f3.append(_finding('device_availability', 'absent (feature off by default)', 'OBSERVED',
                               'zigbee2mqtt/<device>/availability after subscribe'))
        firmware = probe.get('firmware')
        if ember_firmware_ok(firmware) is False:
            warnings.append(_finding('firmware_below_floor', firmware, 'OBSERVED',
                                     'zigbee2mqtt/bridge/info coordinator meta revision'))
            warnings.append(_finding('firmware_warning', 'below NCP 7.4.4: the ember driver needs 7.4.4 or newer '
                                       'on the ZBDongle-E and the older ezsp driver is deprecated; update the '
                                       'coordinator firmware before phase 2 (back up the network first)',
                                     'INFERRED', 'revision %s parses below (7, 4, 4)' % firmware))
        ctype = probe.get('coordinator_type')
        if ctype and not any(k in str(ctype).lower() for k in ('ember', 'ezsp', 'silicon')):
            warnings.append(_finding('coordinator_type_unexpected', ctype, 'OBSERVED',
                                     'zigbee2mqtt/bridge/info coordinator type'))
        f3.extend(warnings)
        if warnings and l3_status == 'OK':
            l3_status = 'WARN'
    if l3_status == 'FAIL':
        f3.append(_finding('broker_recovery', 'restart Mosquitto or the Zigbee2MQTT add-on, then re-check '
                           'this layer', 'INFERRED', 'broker and bridge reads above'))
    l3 = layer(3, 'broker_z2m', l3_status, f3)

    usb = parse_usb_serial(probe.get('usb_text'))
    if probe.get('usb_text') is None:
        l4 = layer(4, 'usb_serial', 'UNKNOWN',
                   [_finding('zbdongle_e_usb', 'not checked', 'OBSERVED', 'no USB list supplied')])
    elif not usb['dongle_present']:
        l4 = layer(4, 'usb_serial', 'FAIL', [
            _finding('zbdongle_e_usb', 'absent (no 1a86:55d4)', 'OBSERVED', 'ha hardware info / lsusb text'),
            _finding('usb_recovery', 'reseat the Sonoff ZBDongle-E on a USB 2.0 port or extension and '
                       're-check; a hub or USB 3 port can hide it', 'INFERRED', 'USB list read above')])
    elif usb['drift_warning']:
        l4 = layer(4, 'usb_serial', 'WARN', [
            _finding('zbdongle_e_usb', 'present (1a86:55d4)', 'OBSERVED', 'ha hardware info / lsusb text'),
            _finding('serial_drift_warning', usb['drift_warning'], 'OBSERVED', 'serial paths in USB list')])
    else:
        pinned_txt = 'pinned by-id' if usb['pinned'] else 'no serial path listed'
        l4 = layer(4, 'usb_serial', 'OK', [
            _finding('zbdongle_e_usb', 'present (1a86:55d4)', 'OBSERVED', 'ha hardware info / lsusb text'),
            _finding('serial_pinning', pinned_txt, 'OBSERVED', 'serial paths in USB list')])

    layers = [l1, l2, l3, l4]
    faulty = next((l['layer'] for l in layers if l['status'] == 'FAIL'), None)
    recovery = {None: 'none_needed', 1: 'inspect_on_site', 2: 'software', 3: 'software',
                4: 'inspect_on_site'}[faulty]
    if faulty == 1 and probe.get('ha_auth_failed'):
        recovery = 'software'      # the host answered; only the credential is wrong
    return {'layers': layers, 'faulty_layer': faulty, 'recovery': recovery,
            'conflict': bool(stack['conflict']), 'stack': stack, 'bridge_freshness': fresh}


def _payload_has_last_seen(raw):
    """True/False when a device payload parses as JSON (last_seen key or not), else None."""
    if raw is None:
        return None
    try:
        doc = json.loads(bytes(raw).decode('utf-8')) if isinstance(raw, (bytes, bytearray)) else raw
    except (ValueError, UnicodeDecodeError):
        return None
    return isinstance(doc, dict) and 'last_seen' in doc


def _payload_fields(raw):
    """Bench telemetry from a device payload: battery, linkquality, firmware ids when present."""
    if raw is None:
        return {}
    try:
        doc = json.loads(bytes(raw).decode('utf-8')) if isinstance(raw, (bytes, bytearray)) else raw
    except (ValueError, UnicodeDecodeError):
        return {}
    if not isinstance(doc, dict):
        return {}
    out = {}
    for key in ('battery', 'linkquality'):
        value = doc.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            out[key] = value
    for key in ('software_build_id', 'date_code'):
        value = doc.get(key)
        if value is not None:
            text = str(value).replace('\x00', '').strip()     # some firmwares pad build ids with NULs
            if text:
                out[key] = text[:64]
    return out


def _availability_text(raw):
    if isinstance(raw, (bytes, bytearray)):
        text = bytes(raw).decode('utf-8', 'replace').strip().lower()
    elif isinstance(raw, str):
        text = raw.strip().lower()
    else:
        return None
    return text or None


def collect_diagnosis(ha, door=None, plug=None, mqtt_host=None, mqtt_port=1883, mqtt_user=None,
                      mqtt_password=None, z2m_plug=None, usb_text=None, wifi_channel=None):
    """Read-only live probe: every read is independent and a failure becomes a finding, not a raise."""
    from src.adapters import mqtt as M
    probe = {'ha_ping_ok': None, 'ha_error': None, 'ha_auth_failed': False, 'ha_version': None, 'components': None,
             'mqtt_connected': None, 'mqtt_error': None, 'bridge_state': None,
             'bridge_info_present': False, 'bridge_age_s': None, 'z2m_device_present': None,
             'z2m_device_last_seen': None, 'z2m_device_availability': None, 'door_battery': None,
             'z2m_device_battery': None, 'z2m_device_linkquality': None,
             'z2m_device_software_build_id': None, 'z2m_device_date_code': None,
             'permit_join': None, 'channel': None, 'wifi_channel': wifi_channel,
             'firmware': None, 'coordinator_type': None,
             'usb_text': usb_text}
    if ha is not None:
        try:
            ha.ping()
            probe['ha_ping_ok'] = True
        except Exception as e:
            probe['ha_ping_ok'], probe['ha_error'] = False, str(e)[:120]
            probe['ha_auth_failed'] = isinstance(e, PermissionError)   # HABlocked: token refused, not a dead host
        if probe['ha_ping_ok']:
            try:
                cfg = ha.config()
                probe['ha_version'], probe['components'] = cfg.get('version'), cfg.get('components')
            except Exception as e:
                probe['ha_error'] = str(e)[:120]
            for key, eid in (('door_state', door), ('plug_state', plug)):
                if eid:
                    try:
                        state_obj = ha.state(eid) or {}
                        probe[key] = state_obj.get('state')
                        if key == 'door_state' and isinstance(state_obj.get('attributes'), dict):
                            battery = state_obj['attributes'].get('battery')
                            if isinstance(battery, (int, float)) and not isinstance(battery, bool):
                                probe['door_battery'] = battery
                    except Exception as e:
                        probe[key] = 'unavailable'
                        probe.setdefault('entity_error', str(e)[:120])
    if mqtt_host:
        try:
            client = M.Client(mqtt_host, port=mqtt_port, username=mqtt_user, password=mqtt_password)
        except Exception as e:      # the constructor itself refuses non-local hosts and bad ports
            probe['mqtt_connected'], probe['mqtt_error'] = False, str(e)[:120]
            diagnosis = diagnose_layers(probe)
            diagnosis['probe'] = probe
            return diagnosis
        try:
            client.connect()
            probe['mqtt_connected'] = True
            topics = ['zigbee2mqtt/bridge/state', 'zigbee2mqtt/bridge/info']
            if z2m_plug:
                topics.append('zigbee2mqtt/' + z2m_plug)
                topics.append('zigbee2mqtt/' + z2m_plug + '/availability')
            for topic in topics:
                client.subscribe(topic)
            required = ['zigbee2mqtt/bridge/state', 'zigbee2mqtt/bridge/info'] + (
                ['zigbee2mqtt/' + z2m_plug] if z2m_plug else [])
            _wait_topics(client, required, timeout_s=5.0)
            bridge = _bridge_from_client(client)
            probe['bridge_state'] = bridge['bridge']
            probe['bridge_info_present'] = bridge['info'] is not None
            probe['bridge_age_s'] = bridge['bridge_age_s']
            probe['permit_join'] = bridge.get('permit_join')
            probe['channel'] = bridge.get('channel')
            if bridge.get('info'):
                probe['firmware'] = bridge['info'].get('firmware')
                probe['coordinator_type'] = bridge['info'].get('coordinator_type')
            if z2m_plug:
                device_raw = client.cached('zigbee2mqtt/' + z2m_plug, max_age=1e9)
                probe['z2m_device_present'] = device_raw is not None
                probe['z2m_device_last_seen'] = _payload_has_last_seen(device_raw)
                fields = _payload_fields(device_raw)
                probe['z2m_device_battery'] = fields.get('battery')
                probe['z2m_device_linkquality'] = fields.get('linkquality')
                probe['z2m_device_software_build_id'] = fields.get('software_build_id')
                probe['z2m_device_date_code'] = fields.get('date_code')
                probe['z2m_device_availability'] = _availability_text(
                    client.cached('zigbee2mqtt/' + z2m_plug + '/availability', max_age=1e9))
        except Exception as e:
            if not probe['mqtt_connected']:
                probe['mqtt_connected'] = False      # connect itself failed; a later failure keeps True
            probe['mqtt_error'] = str(e)[:120]
        finally:
            try:
                client.close()
            except Exception:
                pass
    diagnosis = diagnose_layers(probe)
    diagnosis['probe'] = probe
    return diagnosis


# ---------- soak: unattended bench monitoring (Day 14 / Day 30) ----------

def soak_sample(ha, door=None, plug=None, automation=None, boot_sensor=None, temp_sensor=None, z2m_state=None):
    """One unattended health sample. Every read is independent; a failure becomes a tag, never a raise.

    The record keeps the wall-clock stamp, per-entity state and last_changed, the door battery and
    linkquality when Home Assistant exposes them, the plug power_on_behavior, the last boot stamp,
    an optional CPU temperature sensor value, and the bridge state with its stale flag. Tags name
    each abnormal condition so a 30-day file can be tallied without re-reading prose.
    """
    rec = {'taken_at': now_utc().isoformat(), 'api_ok': False, 'tags': []}

    def ent(eid, keys=()):
        try:
            s = ha.state(eid)
        except Exception:
            return None
        if not isinstance(s, dict):
            return None
        attrs = s.get('attributes') or {}
        if not isinstance(attrs, dict):
            attrs = {}
        out = {'state': s.get('state'), 'last_changed': s.get('last_changed')}
        for k in keys:
            if attrs.get(k) is not None:
                out[k] = attrs[k]
        return out

    try:
        ha.ping()
        rec['api_ok'] = True
    except Exception as e:
        rec['api_error'] = str(e)[:120]
        rec['tags'].append('api_down')
        return rec
    if door:
        rec['door'] = ent(door, ('battery', 'linkquality'))
        state = (rec['door'] or {}).get('state')
        if state == 'unknown':
            rec['tags'].append('door_unknown')
        elif state in (None, 'unavailable'):
            rec['tags'].append('door_unavailable')
    if plug:
        rec['plug'] = ent(plug, ('power_on_behavior',))
        if (rec['plug'] or {}).get('state') in (None, 'unavailable', 'unknown'):
            rec['tags'].append('plug_unavailable')
    if automation:
        rec['automation'] = ent(automation)
        if (rec['automation'] or {}).get('state') != 'on':
            rec['tags'].append('automation_off')
    if boot_sensor:
        boot = ent(boot_sensor)
        rec['last_boot'] = (boot or {}).get('state')
    if temp_sensor:
        temp = ent(temp_sensor)
        try:
            rec['cpu_temp'] = float((temp or {}).get('state'))
        except (TypeError, ValueError):
            rec['cpu_temp'] = (temp or {}).get('state')
    if z2m_state is not None:
        try:
            bridge = z2m_state()
        except Exception:
            bridge = None
        if isinstance(bridge, dict):
            rec['bridge'] = bridge.get('bridge')
            rec['bridge_stale_suspect'] = bool(bridge.get('stale_suspect'))
        else:
            rec['bridge'] = bridge
            rec['bridge_stale_suspect'] = False
        if rec.get('bridge') == 'offline':
            rec['tags'].append('bridge_offline')
        elif rec.get('bridge') is None:
            rec['tags'].append('bridge_absent')
        if rec.get('bridge_stale_suspect'):
            rec['tags'].append('bridge_stale')
    return rec


def run_soak(ha, door=None, plug=None, automation=None, boot_sensor=None, temp_sensor=None,
             z2m_state=None, duration_s=86400.0, interval_s=300.0, clock=time.monotonic,
             sleep=time.sleep, wallclock=None, on_record=None):
    """Sample every ``interval_s`` until ``duration_s`` elapses. Append-only: ``on_record`` fires per
    sample so the caller can flush each record to disk and a crash loses at most the current sample."""
    if interval_s <= 0:
        raise ValueError('interval_s must be > 0')
    if duration_s < 0:
        raise ValueError('duration_s must be >= 0')
    wall = wallclock or now_utc
    started = wall().isoformat()
    t0 = clock()
    records, boots = [], []
    next_due = t0 + interval_s        # deadline scheduling: the sample duration never shifts the cadence
    while True:
        rec = soak_sample(ha, door, plug, automation, boot_sensor, temp_sensor, z2m_state)
        records.append(rec)
        if rec.get('last_boot') and (not boots or boots[-1] != rec['last_boot']):
            boots.append(rec['last_boot'])
        if on_record is not None:
            on_record(rec)
        now = clock()
        if now - t0 >= duration_s:
            break
        sleep(max(0.0, min(next_due, t0 + duration_s) - now))
        next_due += interval_s
    tag_counts = {}
    for rec in records:
        for tag in rec['tags']:
            tag_counts[tag] = tag_counts.get(tag, 0) + 1
    api_ok = sum(1 for r in records if r['api_ok'])
    summary = {'started': started, 'finished': wall().isoformat(), 'duration_s': duration_s,
               'interval_s': interval_s, 'samples': len(records), 'api_ok_samples': api_ok,
               'api_availability': round(api_ok / len(records), 4) if records else None,
               'tag_counts': tag_counts, 'reboots_seen': max(0, len(boots) - 1),
               'last_boot_values': boots}
    return dict(summary, records=records)


# ---------- reports ----------

def to_markdown(doc):
    lines = ['# %s: %s' % (PARTNER, doc['phase']), '',
             '- Measured on: %s' % doc.get('measured_on'), '- Started / finished (UTC): %s / %s' % (doc.get('started'), doc.get('finished')),
             '- Partner issue: %s' % ISSUE, '- Status: **%s**' % doc.get('status'), '']
    s = doc.get('summary')
    if s:
        lat = s.get('latency_ms') or {}
        lines += ['| Trials | Verified | Success | p50 ms | p95 ms | max ms |', '|---:|---:|---:|---:|---:|---:|',
                  '| %s | %s | %s | %s | %s | %s |' % (s['trials'], s['verified'], s['success_rate'], lat.get('p50'), lat.get('p95'), lat.get('max')), '']
    for k in ('checks', 'steps', 'comparison', 'stack', 'firmware', 'readiness', 'readiness_detail',
              'usb_serial', 'diagnosis', 'soak'):
        if doc.get(k) is not None:
            lines += ['## ' + k, '', '```json', json.dumps(doc[k], indent=1), '```', '']
    return '\n'.join(lines)


def write_report(doc, out=None):
    out = Path(out or OUT)
    out.mkdir(parents=True, exist_ok=True)
    stem = '%s-%s' % (doc['phase'], now_utc().strftime('%Y%m%dT%H%M%SZ'))
    (out / (stem + '.json')).write_text(json.dumps(doc, indent=1), encoding='utf-8')
    (out / (stem + '.md')).write_text(to_markdown(doc), encoding='utf-8')
    with open(out / 'history.jsonl', 'a', encoding='utf-8') as f:
        f.write(json.dumps({'file': stem + '.json', 'phase': doc['phase'], 'status': doc.get('status'),
                            'finished': doc.get('finished'), 'summary': doc.get('summary')}) + '\n')
    log('%s %s -> %s' % (doc['phase'], doc.get('status'), out / (stem + '.json')))
    return out / (stem + '.json')


# ---------- command line ----------

def _ha():
    from src.adapters import home_assistant as HA
    try:
        return HA.HomeAssistant.from_config()
    except HA.HABlocked as e:
        raise SystemExit('FAIL: %s' % e)


def _wait_topics(client, topics, timeout_s=5.0):
    """Poll until every topic has been delivered once, bounded by timeout_s (a loaded bench or CI
    host can deliver retained messages late; a fixed spin used to misreport that as a dead bridge)."""
    clock_fn = getattr(client, 'clock', None) or time.monotonic
    if all(client.cached(t, max_age=1e9) is not None for t in topics):
        return True          # already delivered (retained message): no spin needed at all
    deadline = clock_fn() + timeout_s
    while True:
        client.spin(0.2)
        if all(client.cached(t, max_age=1e9) is not None for t in topics):
            return True
        if clock_fn() >= deadline:
            return False


def _bridge_from_client(client):
    """Bridge dict from a connected client, with the retained-message age kept next to the value."""
    hit = client.cache.get('zigbee2mqtt/bridge/state') if hasattr(client, 'cache') else None
    age_s = round(client.clock() - hit[1], 1) if hit and hasattr(client, 'clock') else None
    state = parse_bridge_state(client.cached('zigbee2mqtt/bridge/state', max_age=1e9))
    info = parse_bridge_info(client.cached('zigbee2mqtt/bridge/info', max_age=1e9))
    flags = bridge_info_flags(client.cached('zigbee2mqtt/bridge/info', max_age=1e9))
    fresh = bridge_freshness(state, info is not None, age_s=age_s)
    return {'bridge': state, 'info': info, 'bridge_age_s': age_s, 'stale_suspect': fresh['stale_suspect'],
            'permit_join': flags['permit_join'], 'channel': flags['channel']}


def _z2m(args):
    """(client, bridge dict) when --mqtt-host is given, else (None, None).

    A broker that refuses the connection is recorded in the bridge dict (``error`` key) instead
    of raising, so the calling command fails on its own checks with the cause attached.
    """
    if not getattr(args, 'mqtt_host', None):
        return None, None
    import os
    from src.adapters import mqtt as M
    pwd = os.environ.get(args.mqtt_password_env) if args.mqtt_password_env else None
    try:
        client = M.Client(args.mqtt_host, port=args.mqtt_port, username=args.mqtt_user, password=pwd)
    except Exception as e:
        return None, {'bridge': None, 'info': None, 'bridge_age_s': None, 'stale_suspect': False,
                      'error': str(e)[:120]}
    try:
        client.connect()
        for t in ('zigbee2mqtt/bridge/state', 'zigbee2mqtt/bridge/info'):
            client.subscribe(t)
        _wait_topics(client, ['zigbee2mqtt/bridge/state', 'zigbee2mqtt/bridge/info'], timeout_s=5.0)
    except Exception as e:
        try:
            client.close()
        except Exception:
            pass
        return None, {'bridge': None, 'info': None, 'bridge_age_s': None, 'stale_suspect': False,
                      'error': str(e)[:120]}
    return client, _bridge_from_client(client)


def _z2m_session(args, retry_s=2.0, clock=time.monotonic, connect=None):
    """Lazy broker session: (connect_fn, close_fn). Connects on first use and retries while down.

    A post-cut wait starts while the broker on the W6 is still off. Connecting once before the wait
    (the old behaviour) recorded that early failure forever. The session retries until the broker
    answers, then reuses the live client; a dead client (spin raises on a closed socket) is dropped
    and reconnected on the next poll. Retries are throttled to one attempt per ``retry_s`` so a
    long ``power-after`` wait does not hammer a booting broker every poll iteration.
    """
    connect = connect or _z2m
    state = {'client': None, 'last_error': None, 'last_attempt': None, 'last_bridge': None}

    def _drop():
        client, state['client'] = state['client'], None
        if client is not None:
            try:
                client.close()
            except Exception:
                pass

    def current_bridge():
        if state['client'] is None:
            now = clock()
            if state['last_attempt'] is not None and now - state['last_attempt'] < retry_s:
                return state['last_bridge'] or {'bridge': None, 'info': None, 'stale_suspect': False,
                                                 'error': state['last_error']}
            state['last_attempt'] = now
            client, bridge = connect(args)
            if client is None:
                state['last_error'] = (bridge or {}).get('error')
                state['last_bridge'] = bridge or {'bridge': None, 'info': None, 'stale_suspect': False}
                return state['last_bridge']
            state['client'] = client
        try:
            state['client'].spin(0.2)
        except Exception as e:      # dead broker connection: discard, next poll reconnects at once
            _drop()
            state['last_attempt'] = None
            state['last_bridge'] = {'bridge': None, 'info': None, 'bridge_age_s': None,
                                    'stale_suspect': False, 'error': 'broker session lost: %s' % str(e)[:100]}
            return state['last_bridge']
        return _bridge_from_client(state['client'])

    def close():
        _drop()

    return current_bridge, close


def _fresh_bridge(args, connect=None):
    """Bridge reader for samples minutes apart: one short session each, so the retained state is read again.

    A session kept open would age: a bridge that stays online publishes nothing new and would look stale.
    """
    connect = connect or _z2m

    def read():
        client, bridge = connect(args)
        if client is not None:
            client.close()
        return bridge
    return read


def _z2m_readback(client, name):
    from src.adapters import mqtt as M
    dev = M.Zigbee2MqttDevice(client, name)
    topic = 'zigbee2mqtt/' + name
    # Listen before the first trial: a state that is not retained is lost to a later subscription.
    try:
        dev._ensure_subs()
    except M.MqttError:
        pass                              # read() subscribes again and reports the failure

    def read():
        facts = {f['name']: f['value'] for f in dev.facts()}
        hit = client.cache.get(topic) if hasattr(client, 'cache') else None
        age_s = round(client.clock() - hit[1], 1) if hit and hasattr(client, 'clock') else None
        power = facts.get('power')
        if age_s is not None and age_s > 30.0:
            power = None          # a retained state older than the adapter cache bound is not evidence
        return {'channel': topic, 'power': power, 'age_s': age_s}
    return read


def _serving_sleep(client, clock=time.monotonic, sleep=time.sleep):
    """A sleep that keeps the broker session alive: the wait for a door can outlast the MQTT keepalive.

    A lost session does not stop the wait; the read-back of the trial reports it.
    """
    if client is None:
        return sleep

    def nap(seconds):
        start = clock()
        try:
            client.poll(timeout=seconds)
        except Exception:
            pass
        left = seconds - (clock() - start)
        if left > 0:
            sleep(left)
    return nap


def _ask(prompt):
    return input(prompt).strip().lower().startswith(('y', 'o'))


def cmd_preflight(args):
    ha = _ha()
    _, bridge = _z2m(args)
    try:
        cfg = ha.config()
    except Exception as e:
        raise SystemExit('FAIL: Home Assistant refused /api/config: %s' % str(e)[:160])
    bstate = None if (bridge or {}).get('stale_suspect') else (bridge or {}).get('bridge')
    stack = detect_stack(cfg.get('components') or [], bstate)
    return {'phase': 'preflight', 'ha_version': cfg.get('version'), 'stack': stack, 'z2m': bridge,
            'status': 'PASS' if not stack['conflict'] and stack['active'] == args.stack else 'FAIL'}


def cmd_trials(args, phase, expected):
    ha = _ha()
    client, bridge = _z2m(args)
    try:
        components = ha.config().get('components') or []
    except Exception as e:
        raise SystemExit('FAIL: Home Assistant refused /api/config: %s' % str(e)[:160])
    bstate = None if (bridge or {}).get('stale_suspect') else (bridge or {}).get('bridge')
    stack = detect_stack(components, bstate)
    require_stack(stack, expected)
    readback = _z2m_readback(client, args.z2m_plug) if client and args.z2m_plug else None
    if expected == 'z2m' and readback is None:
        raise SystemExit('FAIL: phase 2 needs --mqtt-host and --z2m-plug for the independent read-back')
    trials, nap = [], _serving_sleep(client)
    for i in range(args.trials):
        log('%s trial %d/%d: open the door' % (phase, i + 1, args.trials))
        t = run_trial(ha, args.door, args.plug, args.window, readback=readback, ask=_ask if args.confirm_lamp else None,
                      sleep=nap)
        trials.append(t)
        log('%s trial %d: %s %s ms' % (phase, i + 1, t['status'], t.get('latency_ms')))
        if i + 1 < args.trials:
            log('close the door and switch the plug off (or let your reset automation do it)')
            _wait_reset(ha, args.door, args.plug, sleep=nap)
    s = summarize(trials)
    return {'phase': phase, 'stack': stack, 'door': args.door, 'plug': args.plug, 'trials': trials, 'summary': s,
            'readback_channel': 'zigbee2mqtt' if readback else 'home_assistant_second_read',
            'firmware': (bridge or {}).get('info') if expected == 'z2m' else {'coordinator_firmware': args.firmware},
            'status': 'PASS' if s['verified'] == s['trials'] and s['trials'] else 'FAIL'}


def _wait_reset(ha, door, plug, timeout_s=300.0, sleep=time.sleep):
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        if ha.state(door).get('state') == 'off' and ha.state(plug).get('state') == 'off':
            return True
        sleep(1.0)
    raise SystemExit('FAIL: door still open or plug still on after %gs' % timeout_s)


def cmd_compare(args):
    a, b = (json.loads(Path(p).read_text(encoding='utf-8')) for p in (args.zha, args.z2m))
    if (a.get('phase'), b.get('phase')) != ('phase1', 'phase2'):
        raise SystemExit('FAIL: give a phase1 (ZHA) report, then a phase2 (Zigbee2MQTT) report')
    c = compare(a, b)
    return {'phase': 'compare', 'comparison': c, 'status': 'DONE' if 'delta_ms' in c else 'INSUFFICIENT_DATA'}


def cmd_power_before(args):
    ha = _ha()
    _, bridge = _z2m(args)
    snap = snapshot(ha, args.door, args.plug, args.automation, args.boot_sensor, bridge)
    snap.update(door_id=args.door, plug_id=args.plug, automation_id=args.automation, boot_sensor=args.boot_sensor)
    path = Path(args.save or Path(args.out) / 'power-before.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snap, indent=1), encoding='utf-8')
    log('snapshot saved to %s. Now cut the power at the wall, wait 30 s, restore it, then run power-after.' % path)
    return None


def cmd_power_after(args):
    before = json.loads(Path(args.before).read_text(encoding='utf-8'))
    ha = _ha()
    poll_s = getattr(args, 'poll', 5.0)
    session_bridge, session_close = _z2m_session(args) if getattr(args, 'mqtt_host', None) else (None, lambda: None)
    bridge = None

    def z2m_state():
        bridge_now = session_bridge()
        return 'online' if bridge_now.get('bridge') == 'online' and not bridge_now.get('stale_suspect') \
            else bridge_now.get('bridge')

    try:
        ready = wait_ready(ha, before['door_id'], before['plug_id'],
                           z2m_state=z2m_state if session_bridge is not None else None,
                           timeout_s=args.api_timeout, poll_s=poll_s)
        if session_bridge is not None:
            bridge = session_bridge()       # fresh dict read after the wait, never the pre-wait one
    finally:
        session_close()
    wait = ready['api_wait_s']
    after = {'taken_at': now_utc().isoformat(), 'api_ok': wait is not None, 'api_wait_s': wait,
             'z2m_wait_s': ready['z2m_wait_s'], 'entities_wait_s': ready['entities_wait_s']}
    if wait is not None:
        after = dict(snapshot(ha, before['door_id'], before['plug_id'], before.get('automation_id'),
                              before.get('boot_sensor'), bridge),
                     api_ok=True, api_wait_s=wait, z2m_wait_s=ready['z2m_wait_s'],
                     entities_wait_s=ready['entities_wait_s'])
    usb = Path(args.usb_list).read_text(encoding='utf-8', errors='replace') if args.usb_list else None
    trial = None
    if args.trial and wait is not None:
        log('open the door once: the automation must work again on its own')
        trial = run_trial(ha, before['door_id'], before['plug_id'])
    ev = evaluate_power(before, after, usb, trial)
    return {'phase': 'power-loss', 'before': before, 'after': after, 'trial': trial,
             'readiness_detail': ready, **ev}


def cmd_diagnose(args):
    """Read-only layered diagnosis. Always completes: a dead layer is a finding, not a traceback."""
    import os
    ha = None
    probe_error = None
    auth_failed = False
    try:
        ha = _ha()
    except SystemExit as e:
        probe_error = str(e)[:160]
        auth_failed = any(k in probe_error.lower() for k in ('401', '403', 'token', 'refused'))
        log('diagnose: Home Assistant client unavailable (%s); probing the other layers anyway' % probe_error)
    except Exception as e:
        probe_error = str(e)[:160]
        auth_failed = isinstance(e, PermissionError)
        log('diagnose: Home Assistant client unavailable (%s)' % probe_error)
    usb = Path(args.usb_list).read_text(encoding='utf-8', errors='replace') if getattr(args, 'usb_list', None) else None
    pwd = os.environ.get(args.mqtt_password_env) if getattr(args, 'mqtt_password_env', None) else None
    d = collect_diagnosis(ha, door=getattr(args, 'door', None), plug=getattr(args, 'plug', None),
                          mqtt_host=getattr(args, 'mqtt_host', None), mqtt_port=getattr(args, 'mqtt_port', 1883),
                          mqtt_user=getattr(args, 'mqtt_user', None), mqtt_password=pwd,
                          z2m_plug=getattr(args, 'z2m_plug', None), usb_text=usb,
                          wifi_channel=getattr(args, 'wifi_channel', None))
    if probe_error is not None:
        probe = d['probe']
        probe.update(ha_ping_ok=False, ha_error=probe_error, ha_auth_failed=auth_failed)
        d = diagnose_layers(probe)
        d['probe'] = probe
    if d['faulty_layer'] is None:
        log('diagnose: no failing layer (see report for OBSERVED evidence)')
    else:
        layer = d['layers'][d['faulty_layer'] - 1]
        log('diagnose: layer %d (%s) FAIL, recovery=%s' % (d['faulty_layer'], layer['name'], d['recovery']))
    return {'phase': 'diagnose', 'diagnosis': d, 'probe': d['probe'], 'status': 'DONE'}


def cmd_soak(args):
    """Unattended bench soak: one JSONL record per sample, flushed as it goes, summary at the end."""
    ha = _ha()
    bridge = _fresh_bridge(args) if getattr(args, 'mqtt_host', None) else None

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    soak_path = out_dir / ('soak-%s.jsonl' % now_utc().strftime('%Y%m%dT%H%M%SZ'))
    with open(soak_path, 'a', encoding='utf-8') as f:
        def on_record(rec):
            f.write(json.dumps(rec) + '\n')
            f.flush()
            os.fsync(f.fileno())      # a wall cut must not lose the last sample(s) from the OS buffer
            log('soak sample api_ok=%s tags=%s' % (rec['api_ok'], ','.join(rec['tags']) or '-'))
        result = run_soak(ha, door=args.door, plug=args.plug, automation=args.automation,
                          boot_sensor=args.boot_sensor, temp_sensor=args.temp_sensor,
                          z2m_state=bridge,
                          duration_s=args.duration_h * 3600.0, interval_s=args.interval_s,
                          on_record=on_record)
    summary = {k: v for k, v in result.items() if k != 'records'}
    log('soak done: %d samples, api availability %s, reboots seen %d -> %s'
        % (summary['samples'], summary['api_availability'], summary['reboots_seen'], soak_path))
    return {'phase': 'soak', 'soak': summary, 'soak_file': str(soak_path), 'status': 'DONE'}


def cmd_phase4(args):
    if args.consent != 'ALLOW':
        raise SystemExit('FAIL: phase 4 switches the plug and undoes it. Re-run with --consent ALLOW.')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from src.cli import _ha_fabric
    ha, reg, ex, learner, keys = _ha_fabric(SimpleNamespace())
    if args.plug not in keys:
        raise SystemExit('FAIL: %s is not a controllable Home Assistant device in OpenBridge' % args.plug)
    client, _ = _z2m(args)
    readback = _z2m_readback(client, args.z2m_plug) if client and args.z2m_plug else None
    return dict(phase4(ex, ha, keys[args.plug], args.plug, readback), phase='phase4', plug=args.plug)


def cmd_history(args):
    path = Path(args.out) / 'history.jsonl'
    rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()] if path.exists() else []
    for r in rows:
        print('%-22s %-11s %-18s %s' % (r.get('finished'), r.get('phase'), r.get('status'), r.get('file')))
    return None


def _positive_float(text):
    value = float(text)
    if value <= 0:
        raise argparse.ArgumentTypeError('value must be > 0')
    return value


def build_parser():
    p = argparse.ArgumentParser(prog='python -m dev.w6_eval', description=__doc__.splitlines()[0])
    p.add_argument('--out', default=str(OUT))
    p.add_argument('--measured-on', default='ChinaPC W6 (Celeron N3450) + Sonoff ZBDongle-E',
                   help='hardware this run is on; write the truth (e.g. "test VM") when it is not the W6')
    sub = p.add_subparsers(dest='cmd', required=True)

    def mqtt(sp):
        sp.add_argument('--mqtt-host')
        sp.add_argument('--mqtt-port', type=int, default=1883)
        sp.add_argument('--mqtt-user')
        sp.add_argument('--mqtt-password-env', help='env var holding the broker password (never on the command line)')

    def devices(sp):
        sp.add_argument('--door', required=True, help='door sensor entity, e.g. binary_sensor.front_door_opening')
        sp.add_argument('--plug', required=True, help='smart plug entity, e.g. switch.lamp_plug')

    sp = sub.add_parser('preflight'); sp.add_argument('--stack', choices=['zha', 'z2m'], required=True); mqtt(sp)
    for name in ('phase1', 'phase2'):
        sp = sub.add_parser(name); devices(sp); mqtt(sp)
        sp.add_argument('--trials', type=int, default=10)
        sp.add_argument('--window', type=float, default=10.0, help='seconds allowed between door open and plug on')
        sp.add_argument('--z2m-plug', help='Zigbee2MQTT friendly name of the plug (phase 2 read-back)')
        sp.add_argument('--firmware', help='ZHA coordinator firmware as shown by ZHA (phase 1; Zigbee2MQTT reports its own)')
        sp.add_argument('--confirm-lamp', action='store_true', help='ask the operator to confirm the lamp is on, each trial')
    sp = sub.add_parser('compare'); sp.add_argument('zha'); sp.add_argument('z2m')
    sp = sub.add_parser('power-before'); devices(sp); mqtt(sp)
    sp.add_argument('--automation'); sp.add_argument('--boot-sensor', help='e.g. sensor.system_monitor_last_boot'); sp.add_argument('--save')
    sp = sub.add_parser('power-after'); mqtt(sp)
    sp.add_argument('--before', required=True); sp.add_argument('--usb-list', help='text file: `ha hardware info` or lsusb output')
    sp.add_argument('--trial', action='store_true', help='then ask for one door opening and check the plug')
    sp.add_argument('--api-timeout', type=_positive_float, default=900.0, help='overall readiness timeout in seconds')
    sp.add_argument('--poll', type=_positive_float, default=5.0, help='readiness poll interval in seconds')
    sp = sub.add_parser('diagnose'); mqtt(sp)
    sp.add_argument('--door'); sp.add_argument('--plug'); sp.add_argument('--z2m-plug')
    sp.add_argument('--wifi-channel', type=int, choices=range(1, 14),
                    help='2.4 GHz Wi-Fi channel in use at the bench; layer 3 computes the MHz overlap with the Zigbee channel')
    sp.add_argument('--usb-list', help='text file: `ha hardware info` or lsusb output')
    sp = sub.add_parser('soak'); mqtt(sp)
    sp.add_argument('--door'); sp.add_argument('--plug'); sp.add_argument('--automation')
    sp.add_argument('--boot-sensor'); sp.add_argument('--temp-sensor')
    sp.add_argument('--duration-h', type=_positive_float, default=24.0)
    sp.add_argument('--interval-s', type=_positive_float, default=300.0)
    sp = sub.add_parser('phase4'); mqtt(sp)
    sp.add_argument('--plug', required=True); sp.add_argument('--z2m-plug'); sp.add_argument('--consent')
    sub.add_parser('history')
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    started = now_utc().isoformat()
    run = {'preflight': cmd_preflight, 'phase1': lambda a: cmd_trials(a, 'phase1', 'zha'),
           'phase2': lambda a: cmd_trials(a, 'phase2', 'z2m'), 'compare': cmd_compare, 'power-before': cmd_power_before,
           'power-after': cmd_power_after, 'phase4': cmd_phase4, 'diagnose': cmd_diagnose,
           'soak': cmd_soak, 'history': cmd_history}[args.cmd]
    doc = run(args)
    if doc is None:
        return 0
    doc.update(partner=PARTNER, issue=ISSUE, measured_on=args.measured_on, started=started, finished=now_utc().isoformat())
    write_report(doc, args.out)
    return 0 if doc.get('status') in ('PASS', 'DONE') else 1


if __name__ == '__main__':
    sys.exit(main())
