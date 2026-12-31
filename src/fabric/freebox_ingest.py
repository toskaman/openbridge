"""Freebox into the graph: public identity always; authenticated LAN inventory only with an official app token.
A host seen by the Freebox is linked Freebox -> host with grant 'observe' only: not reachable or controllable from the PC."""
import re
import time
from datetime import datetime, timezone

from ..fabric.contracts import DeviceObservation, Identifier, Capability, opaque, mac_is_randomized, now
from ..adapters.freebox_auth import FreeboxAuthError

CATEGORY = {'smartphone': 'phone', 'tablet': 'phone', 'television': 'tv', 'multimedia_device': 'media', 'workstation': 'computer',
            'laptop': 'computer', 'printer': 'printer', 'nas': 'nas', 'freebox_player': 'tv', 'freebox_hd': 'tv',
            'networking_device': 'network', 'ip_camera': 'iot', 'iot': 'iot', 'car': 'iot', 'other': 'unknown'}

_SHELLY_HOST = re.compile(r'(shelly[a-z0-9]*)-([0-9a-f]{12})')
SHELLY_ASLEEP_MAX_S = 48 * 3600


def shelly_id_of(host):
    """The Shelly device id a host announces as its name, only when it carries that host's own MAC address."""
    name = str(host.get('name') or '').strip().lower()
    match = _SHELLY_HOST.fullmatch(name)
    return name if match and match.group(2) == str(host.get('mac') or '').replace(':', '').lower() else None


def shelly_label(shelly_id):
    """A name without the MAC address that is part of the id."""
    return shelly_id and ('Shelly H&T Gen3' if shelly_id.startswith('shellyhtg3') else 'Shelly device')


def shelly_category(shelly_id):
    """The router files every Espressif chip under 'workstation': the Shelly id says what it really is."""
    return shelly_id and ('sensor' if shelly_id.startswith('shellyht') else 'iot')


def sleeping_shelly(host):
    """(id, last heard) of a battery Shelly between two wake-ups. The router calls it inactive almost all day."""
    shelly_id, heard = shelly_id_of(host), host.get('last_activity')
    if shelly_id is None or isinstance(heard, bool) or not isinstance(heard, (int, float)):
        return None
    return (shelly_id, heard) if -300 <= time.time() - heard <= SHELLY_ASLEEP_MAX_S else None


def ingest_freebox(registry, adapters, salt):
    public, session = adapters.get('public'), adapters.get('session')
    t = now()
    inv = public.discover() if public else {'status': 'GATEWAY_UNAVAILABLE', 'devices': []}
    if not inv['devices']:
        return {'status': inv['status']}
    facts = inv['devices'][0]['facts']
    # Merge with the mDNS view of the same box through its api_domain-derived id when available.
    box = None
    for key, dev in registry.devices.items():
        if any(i.kind == 'freebox_uid' for i in dev['identifiers']):
            box = key
    obs = [DeviceObservation(k, v, 'FREEBOX_API', 'LAN', t, True) for k, v in facts.items()]
    if box is None:
        box = registry.upsert([], category='router', label='Freebox', observations=obs)
    else:
        for o in obs:
            registry.observe(box, o)
    from ..fabric.contracts import Link as _L
    registry.link(_L('pc', box, 'LAN', ('read',), 'FREEBOX_API:public'))
    report = {'status': 'PUBLIC_ONLY', 'lan_hosts': 0}
    if session is None:
        registry.capability(box, Capability('lan_inventory', 'read', 'BLOCKED', 'FREEBOX_API', 'app authorization required'))
        return report
    state = session.state()
    report['authorization'] = state
    if state != 'AUTHORIZED':
        registry.capability(box, Capability('lan_inventory', 'read', 'BLOCKED', 'FREEBOX_API', state.lower()))
        return report
    try:
        hosts = session.lan_hosts()
    except (FreeboxAuthError, OSError, ValueError) as error:
        registry.capability(box, Capability('lan_inventory', 'read', 'BLOCKED', 'FREEBOX_API', str(error)[:80]))
        report['status'] = 'AUTH_ERROR'
        return report
    registry.capability(box, Capability('lan_inventory', 'read', 'REAL_HARDWARE_VERIFIED', 'FREEBOX_API', 'GET lan/browser/pub/'))
    for capability in ('router_settings', 'wifi_settings', 'dhcp', 'firewall'):
        registry.capability(box, Capability(capability, 'write', 'BLOCKED', 'FREEBOX_API', 'read-only by policy: no independent recovery path'))
    inactive = sum(1 for h in hosts if not h['active'])
    capped = 0
    asleep = 0
    for host in hosts:
        found = None if host['active'] else sleeping_shelly(host)
        if found is None:
            continue
        shelly_id, heard = found
        heard_at = datetime.fromtimestamp(heard, timezone.utc).isoformat()
        try:
            key = registry.upsert(
                [Identifier('mac_global', opaque('mac_global', host['mac'].lower(), salt), True),
                 Identifier('shelly_id', opaque('shelly_id', shelly_id, salt), True)],
                category=shelly_category(shelly_id),
                label=shelly_label(shelly_id),
                observations=[DeviceObservation('lan_active', False, 'FREEBOX_API', 'INVENTORY', t, False),
                              DeviceObservation('sleep_state', 'asleep', 'FREEBOX_API', 'INVENTORY', heard_at, False)])
        except OverflowError:
            capped += 1
            continue
        if not registry.devices[key].get('endpoints'):          # it did not announce itself over mDNS either
            registry.devices[key]['last_seen'] = heard_at       # when the router last heard it, not when we asked
        registry.link(_L(box, key, 'INVENTORY', ('observe',), 'FREEBOX_API:lan'))
        asleep += 1
    for host in (h for h in hosts if h['active']):
        ids = []
        if host['mac'] and not mac_is_randomized(host['mac']):
            ids.append(Identifier('mac_global', opaque('mac_global', host['mac'].lower(), salt), True))
            if shelly_id_of(host):
                ids.append(Identifier('shelly_id', opaque('shelly_id', shelly_id_of(host), salt), True))
        hobs = [DeviceObservation('lan_active', host['active'], 'FREEBOX_API', 'INVENTORY', t, False),
                DeviceObservation('host_type', host['type'], 'FREEBOX_API', 'INVENTORY', t, False)]
        if host['vendor']:
            hobs.append(DeviceObservation('manufacturer', host['vendor'], 'FREEBOX_API', 'INVENTORY', t, False, 0.6))
        if host['mac'] and mac_is_randomized(host['mac']):
            hobs.append(DeviceObservation('randomized_mac', True, 'FREEBOX_API', 'INVENTORY', t, True))
        try:
            key = registry.upsert(ids, category=shelly_category(shelly_id_of(host)) or CATEGORY.get(host['type'], 'unknown'),
                                  label=shelly_label(shelly_id_of(host)) or host['name'] or host['vendor'] or 'LAN host',
                                  observations=hobs, weak=[('ip', ip) for ip in host['ipv4']] + ([('name', host['name'].lower())] if host['name'] else []))
        except OverflowError:
            capped += 1       # registry full: skip new hosts, keep merging the rest
            continue
        registry.link(_L(box, key, 'INVENTORY', ('observe',), 'FREEBOX_API:lan'))
    report.update(status='AUTHENTICATED', lan_hosts=len(hosts) - inactive, inactive_hidden=inactive - asleep, asleep=asleep, capped=capped)
    return report
