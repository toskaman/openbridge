"""Find out what each Android device can do, right after it is discovered.

The capability probe is read-only (screen size, which settings can be read, the media volume range, launchable
apps). Until it runs, features that depend on a measurement stay "not ready": an exact volume slider, for example.
Running it by hand was a step nobody knew about. After each discovery, this probes every Android phone, TV or
watch attached over adb that has not been measured since the server started, a few at a time, in the background,
through the normal router (grants checked, receipt written). OPENBRIDGE_AUTO_PROBE=0 turns it off.
"""
import os
import secrets
import threading

ANDROID = ('phone', 'tv', 'android', 'watch')
MAX_PER_RUN = 4
ACTOR = 'owner:auto-probe'


def pending(server):
    """Device keys worth probing now: Android, attached over adb, read granted, not measured yet."""
    from src.runtime.api_v2 import executor
    probes = getattr(executor(server), 'probes', {}) or {}
    tried = getattr(server, '_auto_probed', set())
    snap = getattr(server, 'fabric_snapshot', None) or {'devices': []}
    out = []
    for d in snap.get('devices', []):
        handles = d.get('handles') or {}
        if d.get('category') in ANDROID and any(t in handles for t in ('USB', 'WIFI')) and d['key'] not in probes \
                and d['key'] not in tried:
            out.append(d['key'])
    return out[:MAX_PER_RUN]


def probe(server, key):
    """One read-only probe through the router. Returns the receipt state, or None when no route is ready."""
    from src.runtime.api_v2 import router
    from src.runtime.routing import RouteError
    rt = router(server)
    try:
        doc = rt.skill_routes('capability_probe', key)
        if not doc['selected_route_id']:
            return None
        inv = 'inv-' + secrets.token_hex(16)
        lease = rt.arm({'skill_id': 'capability_probe', 'target': key, 'route_id': doc['selected_route_id'], 'params': {},
                        'consent': True}, actor=ACTOR, invocation_id=inv)
        body = {k: lease[k] for k in ('invocation_id', 'route_id', 'lease_id', 'graph_revision')}
        body.update(skill_id='capability_probe', params={}, consent=True, target=key)
        return rt.invoke(body, actor=ACTOR).get('state')
    except (RouteError, KeyError, ValueError, OSError):
        return None


def run(server):
    """Probe what is pending; each device is tried once per server run. Returns {device_key: state}."""
    keys = pending(server)
    if not hasattr(server, '_auto_probed'):
        server._auto_probed = set()
    server._auto_probed.update(keys)
    return {k: probe(server, k) for k in keys}


def start(server):
    """After a discovery: probe in the background (never slows the discovery reply)."""
    if os.environ.get('OPENBRIDGE_AUTO_PROBE', '1') == '0' or not pending(server):
        return None
    t = threading.Thread(target=run, args=(server,), name='auto-probe', daemon=True)
    server._auto_probe_thread = t
    t.start()
    return t


def settle(server, timeout=12.0):
    """Wait (bounded) for a probe started by the last discovery, so Generate sees the measured features."""
    t = getattr(server, '_auto_probe_thread', None)
    if t is not None and t.is_alive():
        t.join(timeout)
