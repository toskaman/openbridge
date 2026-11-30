"""ChinaPC W6 evaluation runner (ChinaPC / SZBOX W6 mini PC + Sonoff ZBDongle-E), issue #243.

The partner's protocol, one phase at a time, on the real hardware only:

    python -m dev.w6_eval preflight --stack zha [--mqtt-host 192.168.1.20]
    python -m dev.w6_eval phase1 --door binary_sensor.door --plug switch.lamp --trials 10 --confirm-lamp
    python -m dev.w6_eval phase2 --door binary_sensor.door --plug switch.lamp --z2m-plug lamp_plug --mqtt-host 192.168.1.20
    python -m dev.w6_eval compare artifacts/partners/chinapc/phase1-*.json artifacts/partners/chinapc/phase2-*.json
    python -m dev.w6_eval power-before --door ... --plug ... --automation automation.door_lamp --boot-sensor sensor.system_monitor_last_boot
    python -m dev.w6_eval power-after --before artifacts/partners/chinapc/power-before-....json [--usb-list usb.txt] [--trial]
    python -m dev.w6_eval phase4 --plug switch.lamp [--z2m-plug lamp_plug --mqtt-host ...] --consent ALLOW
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
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

PARTNER = 'ChinaPC (SZBOX) W6 + Sonoff ZBDongle-E'
ISSUE = 'https://github.com/toskaman/openbridge/issues/243'
OUT = Path('artifacts/partners/chinapc')
# Sonoff ZBDongle-E (EFR32MG21, CH9102F USB bridge). Confirm on the real dongle; a listing with none of these fails.
ZBDONGLE_E_USB = ('1a86:55d4', 'zbdongle-e', 'sonoff zigbee 3.0 usb dongle plus v2')
MIN_TRIALS_TO_COMPARE = 5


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

def parse_bridge_state(raw):
    """zigbee2mqtt/bridge/state is 'online' (old) or {"state": "online"} (current). None when absent."""
    if raw is None:
        return None
    text = bytes(raw).decode('utf-8', 'replace').strip()
    try:
        doc = json.loads(text)
        text = doc.get('state', '') if isinstance(doc, dict) else str(doc)
    except ValueError:
        pass
    return text.strip().lower() or None


def parse_bridge_info(raw):
    """Coordinator type and firmware from zigbee2mqtt/bridge/info (ember / ezsp / zstack, revision)."""
    try:
        doc = json.loads(bytes(raw).decode('utf-8')) if raw is not None else None
    except (ValueError, UnicodeDecodeError):
        doc = None
    if not isinstance(doc, dict):
        return None
    coord = doc.get('coordinator') if isinstance(doc.get('coordinator'), dict) else {}
    meta = coord.get('meta') if isinstance(coord.get('meta'), dict) else {}
    return {'z2m_version': str(doc.get('version', ''))[:32] or None, 'coordinator_type': str(coord.get('type', ''))[:32] or None,
            'firmware': str(meta.get('revision', ''))[:64] or None}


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
    """One door-open event. The operator opens the door; nothing is sent to any device here."""
    d0, p0 = ha.state(door), ha.state(plug)
    if p0.get('state') == 'on':
        return {'status': 'SKIPPED', 'reason': 'plug already on: switch it off and close the door first'}
    end = clock() + wait_open_s
    while True:
        d = ha.state(door)
        if d.get('state') == 'on' and d.get('last_changed') != d0.get('last_changed'):
            break
        if clock() >= end:
            return {'status': 'NO_DOOR_EVENT', 'reason': 'door not opened within %gs' % wait_open_s}
        sleep(poll_s)
    end = clock() + window_s
    while True:
        p = ha.state(plug)
        if p.get('state') == 'on':
            break
        if clock() >= end:
            return {'status': 'READBACK_TIMEOUT', 'reason': 'plug not on %gs after the door opened' % window_s,
                    'plug_state': p.get('state')}
        sleep(poll_s)
    t_door, t_plug = parse_ts(d.get('last_changed')), parse_ts(p.get('last_changed'))
    latency = round((t_plug - t_door).total_seconds() * 1000) if t_door and t_plug else None
    rb = readback() if readback else {'channel': 'home_assistant_second_read', 'power': ha.state(plug).get('state')}
    out = {'status': 'VERIFIED' if rb.get('power') == 'on' else 'READBACK_MISMATCH', 'latency_ms': latency,
           'door_changed': d.get('last_changed'), 'plug_changed': p.get('last_changed'), 'readback': rb}
    if ask is not None:
        out['lamp_seen_on'] = ask('Is the lamp physically ON? [y/n] ')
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
    fails = {}
    for t in trials:
        if t.get('status') != 'VERIFIED':
            fails[t.get('status', '?')] = fails.get(t.get('status', '?'), 0) + 1
    seen = [t['lamp_seen_on'] for t in trials if 'lamp_seen_on' in t]
    return {'trials': len(trials), 'verified': len(lat), 'success_rate': round(len(lat) / len(trials), 3) if trials else None,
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
    if (a['verified'] or 0) < MIN_TRIALS_TO_COMPARE or (b['verified'] or 0) < MIN_TRIALS_TO_COMPARE:
        out['verdict'] = 'insufficient data: at least %d verified trials per stack' % MIN_TRIALS_TO_COMPARE
        return out
    out['delta_ms'] = {k: b['latency_ms'][k] - a['latency_ms'][k] for k in ('p50', 'p95', 'max')}
    out['delta_success_rate'] = round(b['success_rate'] - a['success_rate'], 3)
    faster = 'z2m' if out['delta_ms']['p50'] < 0 else 'zha' if out['delta_ms']['p50'] > 0 else 'equal'
    out['verdict'] = 'median latency: %s (%+d ms for Zigbee2MQTT)' % (faster, out['delta_ms']['p50'])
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
            s = ha.state(eid)
            return {'state': s.get('state'), 'last_triggered': (s.get('attributes') or {}).get('last_triggered')}
        except Exception as e:                      # an entity that vanished after the reboot is a finding, not a crash
            return {'state': None, 'error': str(e)[:80]}
    return {'taken_at': now_utc().isoformat(), 'door': st(door), 'plug': st(plug),
            'automation': st(automation) if automation else None,
            'last_boot': st(boot_sensor)['state'] if boot_sensor else None, 'z2m': z2m}


def evaluate_power(before, after, usb_text=None, trial=None):
    """Checks after the power cut. PASS only when every check is True; an unchecked item makes it INCOMPLETE."""
    cut, boot, taken = parse_ts(before.get('taken_at')), parse_ts(after.get('last_boot')), parse_ts(after.get('taken_at'))
    checks = {
        'rebooted_after_cut': (boot > cut) if boot and cut else None,
        'api_back': after.get('api_ok'),
        'dongle_on_usb': usb_has_dongle(usb_text),
        'zigbee_devices_available': all((after.get(k) or {}).get('state') not in (None, 'unavailable', 'unknown')
                                        for k in ('door', 'plug')),
        'automation_enabled': ((after.get('automation') or {}).get('state') == 'on') if after.get('automation') else None,
        'automation_fired_after_boot': (trial.get('status') == 'VERIFIED') if trial else None,
    }
    if (before.get('z2m') or {}).get('bridge') == 'online':
        checks['z2m_bridge_back'] = (after.get('z2m') or {}).get('bridge') == 'online'
    status = 'FAIL' if False in checks.values() else 'INCOMPLETE' if None in checks.values() else 'PASS'
    return {'status': status, 'checks': checks,
            'uptime_s': round((taken - boot).total_seconds()) if taken and boot else None,
            'api_wait_s': after.get('api_wait_s')}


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


# ---------- phase 4: OpenBridge on top ----------

def phase4(ex, ha, key, plug, readback=None):
    """Consent gate, change + independent read-back, exact Undo, safety refusal. Changes only the plug, then undoes it."""
    steps = []
    before = ha.state(plug).get('state')
    action = 'turn_on' if before == 'off' else 'turn_off'
    target = 'on' if action == 'turn_on' else 'off'
    r = ex.execute('ha_set', key, {'action': action}, consent=False)
    unchanged = ha.state(plug).get('state') == before
    steps.append({'step': 'consent_required', 'ok': r['state'] == 'BLOCKED' and unchanged,
                  'receipt_state': r['state'], 'errors': r['errors'][:1]})
    r = ex.execute('ha_set', key, {'action': action}, consent=True)
    rb = readback() if readback else {'channel': 'home_assistant_second_read', 'power': ha.state(plug).get('state')}
    steps.append({'step': 'change_with_consent', 'ok': bool(r['verified']) and rb.get('power') == target,
                  'receipt_state': r['state'], 'transaction_id': r.get('transaction_id'), 'readback': rb})
    if r['verified']:
        u = ex.execute('ha_undo', key, {}, consent=True)
        restored = ha.state(plug).get('state')
        steps.append({'step': 'exact_undo', 'ok': u['state'] == 'REVERTED' and restored == before,
                      'receipt_state': u['state'], 'restored': restored, 'expected': before})
    else:
        steps.append({'step': 'exact_undo', 'ok': False, 'reason': 'skipped: the change was not verified'})
    now = ha.state(plug).get('state')
    r = ex.execute('ha_command', key, {'action': 'unlock'}, consent=True)
    steps.append({'step': 'safety_refusal', 'ok': r['state'] == 'BLOCKED' and ha.state(plug).get('state') == now,
                  'receipt_state': r['state'], 'errors': r['errors'][:1]})
    return {'status': 'PASS' if all(s['ok'] for s in steps) else 'FAIL', 'steps': steps, 'plug_before': before}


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
    for k in ('checks', 'steps', 'comparison', 'stack', 'firmware'):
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


def _z2m(args):
    """(client, bridge dict) when --mqtt-host is given, else (None, None)."""
    if not getattr(args, 'mqtt_host', None):
        return None, None
    import os
    from src.adapters import mqtt as M
    pwd = os.environ.get(args.mqtt_password_env) if args.mqtt_password_env else None
    client = M.Client(args.mqtt_host, port=args.mqtt_port, username=args.mqtt_user, password=pwd)
    client.connect()
    for t in ('zigbee2mqtt/bridge/state', 'zigbee2mqtt/bridge/info'):
        client.subscribe(t)
    client.spin(2.0)
    bridge = {'bridge': parse_bridge_state(client.cached('zigbee2mqtt/bridge/state', max_age=1e9)),
              'info': parse_bridge_info(client.cached('zigbee2mqtt/bridge/info', max_age=1e9))}
    return client, bridge


def _z2m_readback(client, name):
    from src.adapters import mqtt as M
    dev = M.Zigbee2MqttDevice(client, name)
    def read():
        facts = {f['name']: f['value'] for f in dev.facts()}
        return {'channel': 'zigbee2mqtt/' + name, 'power': facts.get('power')}
    return read


def _ask(prompt):
    return input(prompt).strip().lower().startswith(('y', 'o'))


def cmd_preflight(args):
    ha = _ha()
    _, bridge = _z2m(args)
    cfg = ha.config()
    stack = detect_stack(cfg['components'], (bridge or {}).get('bridge'))
    return {'phase': 'preflight', 'ha_version': cfg['version'], 'stack': stack, 'z2m': bridge,
            'status': 'PASS' if not stack['conflict'] and stack['active'] == args.stack else 'FAIL'}


def cmd_trials(args, phase, expected):
    ha = _ha()
    client, bridge = _z2m(args)
    stack = detect_stack(ha.config()['components'], (bridge or {}).get('bridge'))
    require_stack(stack, expected)
    readback = _z2m_readback(client, args.z2m_plug) if client and args.z2m_plug else None
    if expected == 'z2m' and readback is None:
        raise SystemExit('FAIL: phase 2 needs --mqtt-host and --z2m-plug for the independent read-back')
    trials = []
    for i in range(args.trials):
        log('%s trial %d/%d: open the door' % (phase, i + 1, args.trials))
        t = run_trial(ha, args.door, args.plug, args.window, readback=readback, ask=_ask if args.confirm_lamp else None)
        trials.append(t)
        log('%s trial %d: %s %s ms' % (phase, i + 1, t['status'], t.get('latency_ms')))
        if i + 1 < args.trials:
            log('close the door and switch the plug off (or let your reset automation do it)')
            _wait_reset(ha, args.door, args.plug)
    s = summarize(trials)
    return {'phase': phase, 'stack': stack, 'door': args.door, 'plug': args.plug, 'trials': trials, 'summary': s,
            'readback_channel': 'zigbee2mqtt' if readback else 'home_assistant_second_read',
            'firmware': (bridge or {}).get('info') if expected == 'z2m' else {'coordinator_firmware': args.firmware},
            'status': 'PASS' if s['verified'] == s['trials'] and s['trials'] else 'FAIL'}


def _wait_reset(ha, door, plug, timeout_s=300.0):
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        if ha.state(door).get('state') == 'off' and ha.state(plug).get('state') == 'off':
            return True
        time.sleep(1.0)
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
    wait = wait_api(ha, args.api_timeout)
    after = {'taken_at': now_utc().isoformat(), 'api_ok': wait is not None, 'api_wait_s': wait}
    if wait is not None:
        _, bridge = _z2m(args)
        after = dict(snapshot(ha, before['door_id'], before['plug_id'], before.get('automation_id'), before.get('boot_sensor'), bridge),
                     api_ok=True, api_wait_s=wait)
    usb = Path(args.usb_list).read_text(encoding='utf-8', errors='replace') if args.usb_list else None
    trial = None
    if args.trial and wait is not None:
        log('open the door once: the automation must work again on its own')
        trial = run_trial(ha, before['door_id'], before['plug_id'])
    ev = evaluate_power(before, after, usb, trial)
    return {'phase': 'power-loss', 'before': before, 'after': after, 'trial': trial, **ev}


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
    sp.add_argument('--api-timeout', type=float, default=900.0)
    sp = sub.add_parser('phase4'); mqtt(sp)
    sp.add_argument('--plug', required=True); sp.add_argument('--z2m-plug'); sp.add_argument('--consent')
    sub.add_parser('history')
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    started = now_utc().isoformat()
    run = {'preflight': cmd_preflight, 'phase1': lambda a: cmd_trials(a, 'phase1', 'zha'),
           'phase2': lambda a: cmd_trials(a, 'phase2', 'z2m'), 'compare': cmd_compare, 'power-before': cmd_power_before,
           'power-after': cmd_power_after, 'phase4': cmd_phase4, 'history': cmd_history}[args.cmd]
    doc = run(args)
    if doc is None:
        return 0
    doc.update(partner=PARTNER, issue=ISSUE, measured_on=args.measured_on, started=started, finished=now_utc().isoformat())
    write_report(doc, args.out)
    return 0 if doc.get('status') in ('PASS', 'DONE') else 1


if __name__ == '__main__':
    sys.exit(main())
