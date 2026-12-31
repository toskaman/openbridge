"""Discovery manager: runs bounded providers and feeds one registry. Discovery never implies permission to control.

`run()` without explicit providers uses DEFAULT_PROVIDERS (the full startup/API set, HTTP probes
included); direct callers wanting a subset must pass providers explicitly.
"""
import ipaddress
import os
import re
import secrets
import time
from pathlib import Path
from ..fabric.contracts import DeviceObservation, Identifier, Capability, Link, opaque, mac_is_randomized, now
from ..fabric.registry import Registry
from ..fabric import mdns
from ..fabric.cast_ingest import attach_cast
from ..fabric.dlna_ingest import attach_dlna

MDNS_LABEL_KEYS = ('fn', 'friendly_name', 'md', 'box_model_name', 'manufacturer', 'model', 'name')
MAC_TOKEN = re.compile(r'(?i)(?<![0-9a-f])(?:[0-9a-f]{12}|(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2})(?![0-9a-f])')
SHELLY_MAC_LABEL = re.compile(r'(?i)shelly(?:htg3)?[-_ ][0-9a-f]{6,}')
COMPANION_SERVICE = '_openbridge-relay._tcp'

# The providers a plain "discover everything" run uses, at startup and by default in the API.
# AirGradient ONE, Shelly H&T Gen3 and ESPHome lights are in: their mDNS devices are probed over
# local HTTP so the graph carries live measures (and an awake/sleeping state), not just an
# announcement. ESPHome is included because CrowPanel panels speak the ESPHome light protocol.
# Home Assistant is in too, and does nothing until the owner connects it (`ha connect`).
# A run replaces the whole device graph: a provider left out makes its devices disappear.
DEFAULT_PROVIDERS = ('mdns', 'ssdp', 'android', 'freebox', 'ble', 'tuya', 'home_assistant', 'airgradient_one', 'shelly_ht_g3', 'esphome_light', 'sonoff_zigbee')
# Store-compatible relay ids (relay_store.RID): 6-32 hex. Companions emit
# exactly 12 today, but ingest must not drop store-valid ids.
COMPANION_RELAY_ID = re.compile(r'relay-[0-9a-f]{6,32}')


# Bounds for the HTTP probe phases (Shelly / AirGradient): a discovery must stay quick and must
# never hammer a long list of (possibly forged) mDNS announcements while holding the fabric lock.
PROBE_MAX_DEVICES = 16
PROBE_BUDGET_S = 15.0
# Fact names that must never reach the graph as observations (identity/address material).
MAX_LIVE_SCAN = 512
_PROBE_FACT_EXCLUDE = {'serialno', 'serial', 'mac', 'ip'}


def _probe_endpoint(ep):
    """Normalize a registry endpoint to (ip, port); None when absent, ValueError when malformed.

    Accepts the (ip, port) tuple ingest stores, an {'ip'/'host', 'port'} dict, 'host:port' and
    '[ipv6]:port' strings, and a bare IPv6 address (port 80). Callers catch ValueError per device:
    one malformed announcement must never abort a whole discovery batch.
    """
    if isinstance(ep, (list, tuple)):
        if not ep or ep[0] is None:
            return None
        ip = str(ep[0]).strip()
        port = int(ep[1]) if len(ep) > 1 and ep[1] not in (None, '') else 80
    elif isinstance(ep, dict):
        ip = str(ep.get('ip') or ep.get('host') or '').strip()
        raw_port = ep.get('port')
        port = int(raw_port) if raw_port not in (None, '') else 80
    elif isinstance(ep, str) and ep.strip():
        text = ep.strip()
        if '://' in text or '/' in text:
            raise ValueError('endpoint is not a bare host[:port]')
        if text.startswith('['):
            end = text.find(']')
            if end < 0:
                raise ValueError('bad bracketed endpoint')
            ip = text[1:end]
            rest = text[end + 1:]
            if rest.startswith(':'):
                port = int(rest[1:])     # '' or junk after ':' is a malformed port, not "default"
            elif rest:
                raise ValueError('trailing data after bracketed endpoint')
            else:
                port = 80
        elif text.count(':') == 1:
            ip, _, raw_port = text.partition(':')
            ip = ip.strip()
            port = int(raw_port) if raw_port.strip() else 80
        else:
            ip, port = text, 80
    else:
        return None
    if not ip:
        return None
    if not 1 <= port <= 65535:
        raise ValueError('port out of range')
    return ip, port


def _airgradient_label(model) -> str:
    """A name the owner recognises. The announcement itself only gives a model code or a name with the serial in it."""
    model = str(model or '').strip()[:24]
    name = 'AirGradient ONE' if model.upper().startswith('I-9PSL') else 'AirGradient'
    return f'{name} ({model})' if model else name


def read_airgradient_live(registry) -> dict:
    """Read the current measures of every AirGradient found by discovery: {device_key: {name: value}}.

    Read-only, LAN only, and nothing is written to the registry. A monitor that does not answer is left out.
    """
    from ..adapters.airgradient_one import AirgradientOne, AirgradientOneTransport
    found = {}
    for key, dev in list(registry.devices.items())[:MAX_LIVE_SCAN]:
        try:
            parsed = _probe_endpoint((dev.get('endpoints') or {}).get('_airgradient._tcp'))
            if parsed is None or not _lan_probe_target(parsed[0]):
                continue
            facts = AirgradientOne(AirgradientOneTransport(parsed[0], port=parsed[1], timeout=2.0)).facts()
        except Exception:  # noqa: BLE001 - one unreachable monitor must not hide the others
            continue
        if facts:
            found[key] = {f['name']: f['value'] for f in facts}
    return found


def read_present_devices(server) -> set:
    """Keys of the known devices that are on the network now: they announce themselves over mDNS, the Freebox lists
    them as connected, or adb reaches them. Read-only and light; it adds no device and changes no graph."""
    known = dict(server.fabric_registry.devices)
    present = set()
    providers = ('mdns', 'freebox')
    if server.fabric_lock.acquire(blocking=False):       # held during a full discovery, which says the same and more
        try:
            _, light = run(server.fabric_adapters(providers), server.fabric_salt, providers=providers)
        finally:
            server.fabric_lock.release()
        for dev in list(light.devices.values()):
            if 'FREEBOX_API' in dev['observations'].get('sleep_state', {}) and not dev.get('endpoints'):
                continue                                      # listed although it sleeps: that is not being here now
            strong = {i for i in dev['identifiers'] if i.strong}
            for key, other in known.items():
                if strong & other['identifiers']:
                    present.add(key)
                elif not strong and not any(i.strong for i in other['identifiers']):
                    # A phone that hides its MAC address: only the same name at the same address counts.
                    kinds = {kind for kind, _ in dev['weak'] & other['weak']}
                    if {'ip', 'name'} <= kinds:
                        present.add(key)
    reachable = {d.get('id') for d in server.android.discover().get('devices', []) if d.get('state') == 'device'}
    for key, dev in known.items():
        if reachable & {h for transport, h in (dev.get('handles') or {}).items() if transport != 'TUYA_LOCAL'}:
            present.add(key)
    return present


def _lan_probe_target(ip) -> bool:
    """True when a probe may aim at this target: a LAN address, never loopback or a public IP.

    mDNS announcements are unauthenticated: without this check a spoofed announcement could aim
    the HTTP probes at this PC's own services or out to the internet (SSRF). Non-IP names are
    left to the transports, which enforce the same LAN rule themselves (netguard).
    """
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        # A name, not an IP: the transports enforce netguard on it, but loopback names never probe.
        from ..fabric import netguard
        name = str(ip).lower().rstrip('.')
        if name == 'localhost' or name.endswith('.localhost'):
            return False
        return netguard.local_host(ip, bare_names=True)
    if isinstance(addr, ipaddress.IPv6Address):
        # ::ffff:127.0.0.1 is not loopback to ipaddress, yet it reaches loopback: judge the mapped v4.
        # Any other IPv6 is a LAN target only as unique-local or link-local: IPv6Address.is_private
        # also accepts Teredo, documentation and 6to4-embedded forms, none of which are LAN devices.
        if addr.ipv4_mapped is not None:
            addr = addr.ipv4_mapped
        else:
            return addr in ipaddress.ip_network('fc00::/7') or addr in ipaddress.ip_network('fe80::/10')
    if addr.is_loopback or addr.is_unspecified or addr.is_multicast or addr.is_reserved:
        return False
    if addr.version == 4 and addr.is_link_local:
        return False     # 169.254.0.0/16: autoconfiguration + cloud metadata surface, never a probe target
    if addr.is_private:
        return True
    return addr in ipaddress.ip_network('100.64.0.0/10')


def install_salt(root=None):
    root = Path(root or os.environ.get('LOCALAPPDATA', str(Path.home() / '.local/share'))) / 'OpenBridge'
    root.mkdir(parents=True, exist_ok=True)
    path = root / 'fabric-salt.bin'
    if not path.exists():
        path.write_bytes(secrets.token_bytes(32))
    return path.read_bytes()


def _capped_counter():
    return {'ingested': 0, 'capped': 0}


def _clean_txt(raw):
    """mDNS TXT records are str->str by construction (mdns.parse_packet); drop anything else field-wise."""
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, str)}


def _clean_str_list(raw):
    if not isinstance(raw, (list, tuple)):
        return []
    return [v for v in raw if isinstance(v, str)]


def _clean_port(raw):
    """Ports arrive as SRV ints; accept int-like values in 1..65535 only (bool excluded)."""
    if isinstance(raw, bool) or raw is None or raw == '':
        return None
    try:
        port = int(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    return port if 1 <= port <= 65535 else None


def _shelly_mdns_kind(inst, txt):
    """Return a safe label for any Shelly mDNS service, or None when this is not a Shelly."""
    tokens = [
        str(inst.get('instance') or '').lower(),
        str(inst.get('host') or '').lower(),
        str(txt.get('app') or '').lower(),
        str(txt.get('id') or '').lower(),
        str(txt.get('model') or '').lower(),
    ]
    if any('shellyhtg3' in tok or 's3sn-0u12a' in tok or 's3htg3' in tok or tok == 'htg3' for tok in tokens):
        return 'Shelly H&T Gen3'
    if any(tok.startswith('shelly') for tok in tokens):
        return 'Shelly device'
    return None


def _is_shelly_ht_g3_mdns(inst, txt):
    return _shelly_mdns_kind(inst, txt) == 'Shelly H&T Gen3'


def ingest_mdns(registry, result, salt):
    """Returns {'ingested': n, 'capped': m}: at the registry caps, new devices are counted as
    capped and skipped instead of aborting the batch, so merges into known devices still apply."""
    t = now()
    out = _capped_counter()
    instances = result.get('instances') if isinstance(result, dict) else None
    if not isinstance(instances, (list, tuple)):
        return out
    for raw_inst in instances:
        if not isinstance(raw_inst, dict):
            continue
        service, instance_name = raw_inst.get('service'), raw_inst.get('instance')
        if not isinstance(service, str) or not service or not isinstance(instance_name, str):
            continue
        txt = _clean_txt(raw_inst.get('txt'))
        addresses = _clean_str_list(raw_inst.get('addresses'))
        host = raw_inst.get('host') if isinstance(raw_inst.get('host'), str) else None
        inst = dict(raw_inst, service=service, instance=instance_name, txt=txt, addresses=addresses)
        ids = []
        if host:
            ids.append(Identifier('mdns_host', opaque('mdns_host', host.lower(), salt), True))
        if inst['service'] == '_googlecast._tcp' and txt.get('id'):
            ids.append(Identifier('cast_id', opaque('cast_id', txt['id'].lower(), salt), True))
        if inst['service'] == '_hap._tcp' and txt.get('id'):
            ids.append(Identifier('hap_id', opaque('hap_id', txt['id'].lower(), salt), True))
        mac = txt.get('bt') or txt.get('deviceid')
        if mac and len(mac) == 17 and not mac_is_randomized(mac):
            ids.append(Identifier('mac_global', opaque('mac_global', mac.lower(), salt), True))
        if inst['service'] == '_fbx-api._tcp' and txt.get('api_domain'):
            ids.append(Identifier('freebox_uid', opaque('freebox_uid', txt['api_domain'].lower(), salt), True))
        if inst['service'] == '_airgradient._tcp' and txt.get('serialno'):
            ids.append(Identifier('airgradient_serial', opaque('airgradient_serial', txt['serialno'].lower(), salt), True))
        is_shelly_ht_g3 = inst['service'] == '_shelly._tcp' and _is_shelly_ht_g3_mdns(inst, txt)
        if inst['service'] == '_shelly._tcp' and txt.get('id'):
            ids.append(Identifier('shelly_id', opaque('shelly_id', txt['id'].lower(), salt), True))
        companion = inst['service'] == COMPANION_SERVICE
        if companion and COMPANION_RELAY_ID.fullmatch(txt.get('relay') or ''):
            ids.append(Identifier('companion_relay', opaque('companion_relay', txt['relay'].lower(), salt), True))
        mdns_label = next((txt[k] for k in MDNS_LABEL_KEYS if txt.get(k)), None)
        label = (mdns_label or inst['instance'])[:60]
        shelly_kind = _shelly_mdns_kind(inst, txt)
        if shelly_kind:
            raw_sid = (txt.get('id') or '').lower()
            if ((not mdns_label) or (raw_sid and raw_sid in label.lower())
                    or MAC_TOKEN.search(label) or SHELLY_MAC_LABEL.search(label)):
                label = shelly_kind
        if inst['service'] == '_airgradient._tcp' and not any(txt.get(k) for k in ('fn', 'friendly_name', 'name')):
            label = _airgradient_label(txt.get('model'))
        if companion and txt.get('label'):
            label = txt['label'][:60]
        obs = []
        for k in ('md', 'box_model_name', 'manufacturer', 'api_version', 'model'):
            if txt.get(k) and not (k == 'model' and inst['service'] not in ('_device-info._tcp', '_airplay._tcp', '_companion-link._tcp')):
                obs.append(DeviceObservation({'md': 'model', 'box_model_name': 'model'}.get(k, k), txt[k][:80], 'MDNS', 'LAN', t, False, 0.8))
        if companion and txt.get('label'):
            obs.append(DeviceObservation('model', txt['label'][:80], 'MDNS', 'LAN', t, False, 0.8))
        category = inst.get('category') if isinstance(inst.get('category'), str) else 'unknown'
        if is_shelly_ht_g3:
            category = 'sensor'
        if companion:
            category = txt.get('form') if txt.get('form') in ('phone', 'watch', 'tv') else 'phone'
        try:
            key = registry.upsert(ids, category=category, label=label, observations=obs,
                                  weak=[('ip', a) for a in inst.get('addresses', [])])
        except OverflowError:
            out['capped'] += 1
            continue
        services = registry.devices[key].setdefault('mdns_services', set()); services.add(inst['service'])
        port = _clean_port(inst.get('port'))
        if port and any('.' in a for a in addresses):
            # Kept off the snapshot; used only by the local onboarding view (e.g. the ADB pairing port).
            registry.devices[key].setdefault('endpoints', {})[service] = (next(a for a in addresses if '.' in a), port)
        try:
            registry.observe(key, DeviceObservation('mdns_services', sorted(services), 'MDNS', 'LAN', t, False, 0.9))
        except OverflowError:
            out['capped'] += 1
            continue
        registry.link(Link('pc', key, 'LAN', ('observe',), 'MDNS:' + inst['service']))
        cap = {'_fbx-api._tcp': ('freebox_api', 'read', 'REAL_HARDWARE_VERIFIED'),
               '_androidtvremote2._tcp': ('tv_remote_protocol', 'observe', 'NOT_SUPPORTED'),
               '_adb-tls-connect._tcp': ('wireless_adb', 'observe', 'IMPLEMENTED_UNVERIFIED'),
               '_esphomelib._tcp': ('esphome_api', 'observe', 'IMPLEMENTED_UNVERIFIED'),
               '_airgradient._tcp': ('airgradient_status', 'observe', 'IMPLEMENTED_UNVERIFIED'),
               '_home-assistant._tcp': ('home_assistant_api', 'observe', 'NOT_SUPPORTED'),
               COMPANION_SERVICE: ('companion_relay', 'observe', 'IMPLEMENTED_UNVERIFIED')}.get(inst['service'])
        if is_shelly_ht_g3:
            cap = ('shelly_ht_g3_status', 'observe', 'IMPLEMENTED_UNVERIFIED')
        if cap:
            registry.capability(key, Capability(cap[0], cap[1], cap[2], 'MDNS', inst['service']))
        if inst['service'] == '_googlecast._tcp':
            try:
                attach_cast(registry, key, inst)      # hidden 8009 endpoint + media_control link
            except (OverflowError, TypeError, ValueError):
                pass    # an unconvertible port/address must never abort ingest of the batch
        out['ingested'] += 1
    return out


def ingest_android(registry, adapter, salt):
    inventory = adapter.discover()
    for device in inventory.get('devices', []):
        ident = adapter.stable_identifier(device['id'], salt) if device['state'] == 'device' else None
        ids = [Identifier('android_serial', ident, True)] if ident else []
        bt = adapter.bluetooth_identifier(device['id'], salt) if device['state'] == 'device' and hasattr(adapter, 'bluetooth_identifier') else None
        if bt:
            ids.append(Identifier('mac_global', bt, True))
        obs, category = [], 'android'
        if device['state'] == 'device':
            try:
                report = adapter.inspect(device['id'])
                obs = [DeviceObservation(e['key'], e['value'], 'ADB', device['transport'], e['observed_at'], True) for e in report['evidence']]
                facts = {e['key']: e['value'] for e in report['evidence']}
                category = 'tv' if facts.get('is_television') else 'watch' if facts.get('is_watch') else 'phone'
            except ValueError:
                pass
        market = next((str(o.value) for o in obs if o.key == 'market_name'), None)
        label = market or next((o.value for o in obs if o.key == 'model'), device['name'])
        serial_ip = next((k.split(':')[0] for k, v in getattr(adapter, '_handles', {}).items() if v == device['id'] and ':' in k), None)
        weak = [('ip', serial_ip)] if serial_ip else []
        if market:      # the name such a phone gives to the router: a hint that both entries may be one phone, never a proof
            weak.append(('name', '-'.join(market.lower().split())))
        key = registry.upsert(ids, category=category, label=str(label), observations=obs, weak=weak)
        grants = ('read', 'control') if device['state'] == 'device' else ('observe',)
        registry.link(Link('pc', key, device['transport'], grants, 'ADB:' + device['state']))
        registry.devices[key].setdefault('handles', {})[device['transport']] = device['id']
        if device['state'] == 'device':
            registry.capability(key, Capability('inspect', 'read', 'REAL_HARDWARE_VERIFIED', device['transport'], 'adb read-only allowlist'))
            registry.capability(key, Capability('optional_app_state', 'restore', 'REAL_HARDWARE_VERIFIED', device['transport'], 'consent-gated agent'))
            if any(o.key == 'bluetooth_le' and o.value for o in obs):
                registry.capability(key, Capability('ble_relay', 'observe', 'NOT_SUPPORTED', device['transport'], 'requires OpenBridge Companion'))
        else:
            registry.capability(key, Capability('inspect', 'read', 'BLOCKED', device['transport'], f'adb state {device["state"]}'))


def merge_paired(registry, paired, salt):
    """One device per paired Companion. `paired` is [(relay_id, adb_handle)]: the pairing proves that the phone
    announcing that relay id over mDNS is the phone attached over adb, so the mDNS entry is folded into the adb one
    (whose key profiles use). Returns how many devices were merged."""
    merged = 0
    for rid, handle in paired:
        if not isinstance(rid, str) or not handle:
            continue
        ident = Identifier('companion_relay', opaque('companion_relay', rid.lower(), salt), True)
        adb = next((k for k, d in registry.devices.items() if handle in (d.get('handles') or {}).values()), None)
        announced = next((k for k, d in registry.devices.items() if ident in d['identifiers'] and k != adb), None)
        if adb and announced and registry.merge(adb, announced):
            merged += 1
    return merged


def run(adapters, salt, providers=DEFAULT_PROVIDERS, mdns_timeout=2.5, mdns_fn=mdns.discover):
    """Run the requested providers into one fresh registry; returns (snapshot, registry).

    Without explicit providers this is the full DEFAULT_PROVIDERS set (HTTP probes included):
    pass a subset explicitly when a lighter run is wanted.
    """
    started = time.monotonic()
    registry, report = Registry(), {}
    if 'mdns' in providers:
        res = mdns_fn(mdns_timeout)
        report['mdns'] = {'status': res['status'], 'instances': len(res['instances']), 'packets': res['packets']}
        report['mdns'].update(ingest_mdns(registry, res, salt))
    if 'android' in providers and adapters.get('android'):
        ingest_android(registry, adapters['android'], salt)
        report['android'] = {'status': 'OK'}
    if 'ssdp' in providers:
        from ..fabric import ssdp
        res = adapters.get('ssdp_discover', ssdp.discover)()
        report['ssdp'] = {'status': res['status'], 'devices': len(res['devices'])}
        report['ssdp'].update(ingest_ssdp(registry, res, salt))
    if 'ble' in providers:
        from ..fabric import ble_local
        res = adapters.get('ble_scan', ble_local.scan)()
        report['ble'] = {'status': res['status'], 'devices': len(res['devices'])}
        report['ble'].update(ingest_ble(registry, res, salt))
    if 'windows' in providers and adapters.get('windows'):
        report['windows'] = ingest_windows(registry, adapters['windows'], salt)
    if 'tuya' in providers and adapters.get('tuya'):
        report['tuya'] = ingest_tuya(registry, adapters['tuya'], salt)
    if 'home_assistant' in providers and adapters.get('home_assistant'):
        from ..fabric.home_assistant_ingest import ingest_home_assistant
        report['home_assistant'] = ingest_home_assistant(registry, adapters['home_assistant'], salt)
    if 'freebox' in providers and adapters.get('freebox'):
        from ..fabric.freebox_ingest import ingest_freebox
        report['freebox'] = ingest_freebox(registry, adapters['freebox'], salt)
    if 'esphome_light' in providers and adapters.get('esphome_light'):
        from ..fabric.esphome_light_ingest import ingest_esphome_light
        esp = adapters['esphome_light']
        serial = adapters.get('esphome_serial') or getattr(esp, 'serial', 'esphome-01')
        report['esphome_light'] = ingest_esphome_light(
            registry, esp, salt, serial, emulated=bool(adapters.get('esphome_emulated', False))
        )
    if 'airgradient_one' in providers and adapters.get('airgradient_one'):
        from ..fabric.airgradient_one_ingest import ingest_airgradient_one
        ag = adapters['airgradient_one']
        serial = adapters.get('airgradient_serial') or getattr(ag, 'serial', None) or ''
        if not serial and callable(getattr(ag, 'read_serial', None)):
            try:
                serial = ag.read_serial() or ''
            except Exception:  # noqa: BLE001 - a serial read failure reports UNAVAILABLE below, never aborts discovery
                serial = ''
        if serial:
            report['airgradient_one'] = ingest_airgradient_one(
                registry, ag, salt, serial=serial,
                emulated=bool(adapters.get('airgradient_emulated', False)))
        else:
            report['airgradient_one'] = {'status': 'UNAVAILABLE', 'detail': 'no serial'}
    if 'shelly_ht_g3' in providers and adapters.get('shelly_ht_g3'):
        from ..fabric.shelly_ht_g3_ingest import ingest_shelly_ht_g3
        shelly = adapters['shelly_ht_g3']
        report['shelly_ht_g3'] = ingest_shelly_ht_g3(
            registry, shelly, salt, raw_id=adapters.get('shelly_id'),
            emulated=bool(adapters.get('shelly_emulated', False))
        )
    if 'sonoff_zigbee' in providers and adapters.get('sonoff_zigbee'):
        # SONOFF Zigbee devices arrive through Zigbee2MQTT state topics; the caller
        # supplies one SonoffZigbee per device (server MQTT client or emulator).
        # Without supplied devices this provider is a no-op, never an error, and one
        # malformed entry never aborts the rest of discovery.
        from ..fabric.sonoff_zigbee_ingest import ingest_sonoff_z2m
        supplied = adapters['sonoff_zigbee']
        sonoff_report = {'status': 'OK', 'devices': 0, 'unavailable': 0}
        # Explicit dispatch: a single entry dict, or a list/tuple of entries.
        # Anything else (int, str, ...) is ONE unavailable entry — never
        # iterated char-by-char or key-by-key into corrupt counts.
        if isinstance(supplied, dict):
            entries = [supplied]
        elif isinstance(supplied, (list, tuple)):
            entries = list(supplied)
        else:
            entries = []
            sonoff_report['unavailable'] += 1
        for entry in entries:
            if not isinstance(entry, dict) or 'device' not in entry or 'ieee_address' not in entry:
                sonoff_report['unavailable'] += 1
                continue
            try:
                result = ingest_sonoff_z2m(
                    registry, entry['device'], salt, entry['ieee_address'],
                    entry.get('friendly_name') or '', model=entry.get('model'),
                    emulated=bool(entry.get('emulated', False)))
            except Exception:  # noqa: BLE001 - one bad entry must not abort discovery
                sonoff_report['unavailable'] += 1
                continue
            if result.get('status') == 'OK':
                sonoff_report['devices'] += 1
            else:
                sonoff_report['unavailable'] += 1
        report['sonoff_zigbee'] = sonoff_report
    if 'mdns' in providers and adapters.get('shelly_probe') is not False and (adapters.get('shelly_probe') or ('shelly_ht_g3' in providers and not adapters.get('shelly_ht_g3'))):
        from ..adapters.shelly_ht_g3 import ShellyHtG3, ShellyHtG3HttpTransport, ShellyHtG3Sleeping
        probe = adapters.get('shelly_probe', True)
        probed = {'checked': 0, 'awake': 0, 'sleeping': 0, 'errors': []}
        probe_deadline = time.monotonic() + PROBE_BUDGET_S
        for key, dev in list(registry.devices.items()):
            ep = (dev.get('endpoints') or {}).get('_shelly._tcp')
            if not ep:
                continue
            if probed['checked'] >= PROBE_MAX_DEVICES or time.monotonic() > probe_deadline:
                probed['truncated'] = True
                break
            probed['checked'] += 1
            try:
                parsed = _probe_endpoint(ep)
                if parsed is None:
                    continue
                ip, port = parsed
                if not _lan_probe_target(ip):
                    probed['errors'].append({'key': key, 'error': 'refused_non_lan'})
                    continue
            except (TypeError, ValueError):
                probed['errors'].append({'key': key, 'error': 'bad_endpoint'})
                continue
            try:
                if callable(probe):
                    try:
                        client = probe(ip, port)
                    except TypeError:
                        client = probe(ip)
                else:
                    client = ShellyHtG3(ShellyHtG3HttpTransport(ip, port=port, timeout=max(0.1, min(1.5, probe_deadline - time.monotonic()))))
                facts = client.facts()
                if facts:
                    meta = client.last_observation_meta() if hasattr(client, 'last_observation_meta') else None
                    obs_ts = (meta or {}).get('observed_at_utc') or now()
                    obs_verified = bool(meta is not None and meta.get('freshness') == 'fresh')
                    registry.capability(key, Capability('shelly_ht_g3_status', 'read', 'IMPLEMENTED_UNVERIFIED', 'SHELLY_HTTP', 'local Gen3 HTTP RPC'))
                    for f in facts:
                        name = f['name'] if isinstance(f, dict) else getattr(f, 'name', '')
                        val = f['value'] if isinstance(f, dict) else getattr(f, 'value', '')
                        if name:
                            registry.observe(key, DeviceObservation(name, val, 'SHELLY_HTTP', 'LAN', obs_ts, obs_verified))
                    if getattr(client, 'last_probe_status', '') == 'awake':
                        probed['awake'] += 1
                    else:
                        probed['sleeping'] += 1
                else:
                    probed['sleeping'] += 1
                    registry.observe(key, DeviceObservation('sleep_state', getattr(client, 'last_probe_status', 'sleeping_no_data'), 'SHELLY_HTTP', 'LAN', now(), False))
            except ShellyHtG3Sleeping:
                probed['sleeping'] += 1
                registry.observe(key, DeviceObservation('sleep_state', 'sleeping_no_data', 'SHELLY_HTTP', 'LAN', now(), False))
            except Exception as e:
                probed['errors'].append({'key': key, 'error': type(e).__name__})
        report['shelly_probe'] = probed
    if 'mdns' in providers and adapters.get('airgradient_probe') is not False and (adapters.get('airgradient_probe') or ('airgradient_one' in providers and not adapters.get('airgradient_one'))):
        from ..adapters.airgradient_one import AirgradientOne, AirgradientOneTransport, TIMEOUT_S as AG_TIMEOUT_S
        probe = adapters.get('airgradient_probe', True)
        probed = {'checked': 0, 'ok': 0, 'errors': []}
        probe_deadline = time.monotonic() + PROBE_BUDGET_S
        for key, dev in list(registry.devices.items()):
            ep = (dev.get('endpoints') or {}).get('_airgradient._tcp')
            if not ep:
                continue
            if probed['checked'] >= PROBE_MAX_DEVICES or time.monotonic() > probe_deadline:
                probed['truncated'] = True
                break
            probed['checked'] += 1
            try:
                parsed = _probe_endpoint(ep)
                if parsed is None:
                    continue
                ip, port = parsed
                if not _lan_probe_target(ip):
                    probed['errors'].append({'key': key, 'error': 'refused_non_lan'})
                    continue
            except (TypeError, ValueError):
                probed['errors'].append({'key': key, 'error': 'bad_endpoint'})
                continue
            try:
                if callable(probe):
                    try:
                        client = probe(ip, port)
                    except TypeError:
                        client = probe(ip)
                else:
                    client = AirgradientOne(AirgradientOneTransport(ip, port=port, timeout=max(0.1, min(AG_TIMEOUT_S, probe_deadline - time.monotonic()))))
                facts = client.facts()
                if not facts:
                    probed['errors'].append({'key': key, 'error': 'no_measures'})
                    continue
                registry.capability(key, Capability('airgradient_status', 'read', 'IMPLEMENTED_UNVERIFIED', 'AIRGRADIENT_ONE', 'local HTTP /measures/current'))
                for f in facts:
                    name = f['name'] if isinstance(f, dict) else getattr(f, 'name', '')
                    val = f['value'] if isinstance(f, dict) else getattr(f, 'value', '')
                    if name and name.lower() not in _PROBE_FACT_EXCLUDE:
                        registry.observe(key, DeviceObservation(name, val, 'AIRGRADIENT_ONE', 'LAN', now(), True))
                probed['ok'] += 1
            except Exception as e:  # noqa: BLE001 - one unreachable monitor must not abort the discovery batch
                probed['errors'].append({'key': key, 'error': type(e).__name__})
        report['airgradient_probe'] = probed
    if 'mdns' in providers and adapters.get('esphome_probe') is not False and (adapters.get('esphome_probe') or ('esphome_light' in providers and not adapters.get('esphome_light'))):
        from ..adapters.esphome_light import EsphomeLight, EsphomeLightTransport, TIMEOUT_S as ESPHOME_TIMEOUT_S
        probe = adapters.get('esphome_probe', True)
        probed = {'checked': 0, 'verified': 0, 'errors': []}
        probe_deadline = time.monotonic() + PROBE_BUDGET_S
        for key, dev in list(registry.devices.items()):
            ep = (dev.get('endpoints') or {}).get('_esphomelib._tcp')
            if not ep:
                continue
            if probed['checked'] >= PROBE_MAX_DEVICES or time.monotonic() > probe_deadline:
                probed['truncated'] = True
                break
            probed['checked'] += 1
            try:
                parsed = _probe_endpoint(ep)
                if parsed is None:
                    continue
                ip, _port = parsed    # the HTTP transport stays on port 80; parsed port is only validated
                if not _lan_probe_target(ip):
                    probed['errors'].append({'key': key, 'error': 'refused_non_lan'})
                    continue
            except (TypeError, ValueError):
                probed['errors'].append({'key': key, 'error': 'bad_endpoint'})
                continue
            try:
                if callable(probe):
                    client = probe(ip)
                else:
                    client = EsphomeLight(EsphomeLightTransport(ip, 'Backlight', port=80, timeout=max(0.1, min(ESPHOME_TIMEOUT_S, probe_deadline - time.monotonic()))))
                facts = client.facts()
                if facts:
                    host_disp = f'[{ip}]' if ':' in ip else ip
                    registry.capability(key, Capability('esphome_light_status', 'read', 'REAL_HARDWARE_VERIFIED', 'ESPHOME_HTTP', f'http://{host_disp}:80'))
                    # The probe only reads, so it proves nothing about writing to this light.
                    registry.capability(key, Capability('esphome_light_setting', 'write', 'IMPLEMENTED_UNVERIFIED', 'ESPHOME_HTTP', f'http://{host_disp}:80'))
                    for f in facts:
                        name = f['name'] if isinstance(f, dict) else getattr(f, 'name', '')
                        val = f['value'] if isinstance(f, dict) else getattr(f, 'value', '')
                        if name:
                            registry.observe(key, DeviceObservation(name, val, 'ESPHOME_HTTP', 'LAN', now(), True))
                    probed['verified'] += 1
            except Exception as e:
                probed['errors'].append({'key': key, 'error': str(e)})
        report['esphome_probe'] = probed
    snap = registry.snapshot()
    snap['providers'] = report
    snap['elapsed_ms'] = round((time.monotonic() - started) * 1000)
    snap['generated_at'] = now()
    return snap, registry


# Bluetooth SIG company identifiers (assigned numbers) for common manufacturers; used only for display labels.
BLE_COMPANIES = {6: 'Microsoft', 76: 'Apple', 89: 'Nordic Semiconductor', 117: 'Samsung', 135: 'Garmin', 224: 'Google', 301: 'Sony',
                 343: 'Xiaomi', 637: 'Huawei', 1177: 'OnePlus', 2949: 'Tile', 911: 'Xiaomi', 741: 'Bose', 87: 'Harman', 2312: 'Amazfit/Zepp',
                 2985: 'Shelly'}


def ingest_ble(registry, result, salt, observer='pc', source='BLE:pc'):
    """BLE advertisers. Addresses are weak identity (private addresses rotate). Link grants 'observe' only.

    Returns {'ingested': n, 'capped': m}: at the registry caps, new devices are counted as
    capped and skipped instead of aborting the batch, so merges into known devices still apply."""
    t = now()
    out = _capped_counter()
    devices = result.get('devices') if isinstance(result, dict) else None
    if not isinstance(devices, (list, tuple)):
        return out
    for dev in devices:
        if not isinstance(dev, dict):
            continue
        address = dev.get('address')
        if not isinstance(address, str) or not address:
            continue
        rssi = dev.get('rssi') if isinstance(dev.get('rssi'), int) and not isinstance(dev.get('rssi'), bool) else None
        company_ids = ([c for c in dev.get('company_ids') if isinstance(c, int) and not isinstance(c, bool)]
                       if isinstance(dev.get('company_ids'), (list, tuple, set, frozenset)) else [])
        service_uuids = _clean_str_list(dev.get('service_uuids'))
        ids = []
        if dev.get('address_kind') == 'static_random':
            ids.append(Identifier('ble_address', opaque('ble_address', address.lower(), salt), True))
        obs = [DeviceObservation('ble_rssi', rssi, source, 'BLE', t, True)] if rssi is not None else []
        if company_ids:
            obs.append(DeviceObservation('ble_company_ids', company_ids, source, 'BLE', t, True))
        if service_uuids:
            obs.append(DeviceObservation('ble_services', service_uuids, source, 'BLE', t, True))
        bthome_parsed = {}
        bthome_hex = dev.get('service_data_bthome')
        if isinstance(bthome_hex, str) and bthome_hex and len(bthome_hex) <= 1024:
            from ..adapters.shelly_ht_g3 import ShellyHtG3Error, parse_bthome_v2
            try:
                bthome_parsed = parse_bthome_v2(bytes.fromhex(bthome_hex))
            except (ValueError, ShellyHtG3Error):
                bthome_parsed = {}
        for bk in ('temperature_c', 'humidity_pct', 'battery_pct', 'battery_v', 'external_power', 'bthome_encrypted'):
            if bk in bthome_parsed:
                obs.append(DeviceObservation(bk, bthome_parsed[bk], source, 'BLE', t, True))
        name = dev.get('name') if isinstance(dev.get('name'), str) else ''
        is_shelly_ht_g3_ble = name.startswith('ShellyHTG3-') and 2985 in company_ids
        category = 'sensor' if (bthome_parsed or is_shelly_ht_g3_ble) else 'ble'
        company = next((BLE_COMPANIES[c] for c in company_ids if c in BLE_COMPANIES), None)
        label = name or (f'{company} device (BLE)' if company else 'BLE advertiser')
        try:
            key = registry.upsert(ids, category=category, label=label, observations=obs,
                                  weak=[('ble_addr', opaque('ble_address', address.lower(), salt))])
        except OverflowError:
            out['capped'] += 1
            continue
        registry.link(Link(observer, key, 'BLE', ('observe',), source))
        if is_shelly_ht_g3_ble:
            raw_addr = dev.get('address')
            if isinstance(raw_addr, str) and raw_addr.strip():
                registry.devices[key].setdefault('endpoints', {})['shelly_ble_rpc'] = {'address': raw_addr.strip()}
            registry.capability(key, Capability('shelly_ht_g3_status', 'read', 'IMPLEMENTED_UNVERIFIED', 'BLE', 'Shelly Gen3 BLE GATT RPC'))
        elif bthome_parsed:
            registry.capability(key, Capability('shelly_ht_g3_status', 'observe', 'IMPLEMENTED_UNVERIFIED', 'BLE', 'BTHome v2 (0xFCD2)'))
        out['ingested'] += 1
    return out


UPNP_CATEGORY = (('MediaRenderer', 'media'), ('InternetGatewayDevice', 'router'), ('MediaServer', 'nas'), ('Printer', 'printer'),
                 ('dial', 'tv'), ('Basic', 'iot'))


def ingest_ssdp(registry, result, salt):
    """UPnP devices: the UDN is a stable strong identifier; IP is weak. Observe-only links; no SOAP control is ever used.

    Returns {'ingested': n, 'capped': m}: at the registry caps, new devices are counted as
    capped and skipped instead of aborting the batch, so merges into known devices still apply."""
    t = now()
    out = _capped_counter()
    devices = result.get('devices') if isinstance(result, dict) else None
    if not isinstance(devices, (list, tuple)):
        return out
    for d in devices:
        if not isinstance(d, dict):
            continue
        desc = d.get('description') if isinstance(d.get('description'), dict) else {}
        udn = desc.get('udn') if isinstance(desc.get('udn'), str) and desc.get('udn') else d.get('uuid')
        if not isinstance(udn, str) or not udn:
            continue
        types = _clean_str_list(d.get('types'))
        device_type = desc.get('device_type') if isinstance(desc.get('device_type'), str) else ''
        ids = [Identifier('upnp_udn', opaque('upnp_udn', udn.lower(), salt), True)]
        joined = ' '.join(types + [device_type])
        category = next((c for key, c in UPNP_CATEGORY if key.lower() in joined.lower()), 'unknown')
        obs = [DeviceObservation('upnp_types', types[:6], 'SSDP', 'LAN', t, False, 0.8)]
        for k in ('manufacturer', 'model'):
            if isinstance(desc.get(k), str) and desc.get(k):
                obs.append(DeviceObservation(k, desc[k], 'SSDP', 'LAN', t, False, 0.8))
        friendly = desc.get('friendly_name') if isinstance(desc.get('friendly_name'), str) else None
        model = desc.get('model') if isinstance(desc.get('model'), str) else None
        ip = d.get('ip') if isinstance(d.get('ip'), str) and d.get('ip') else None
        try:
            key = registry.upsert(ids, category=category, label=friendly or model or 'UPnP device',
                                  observations=obs, weak=[('ip', ip)] if ip else [])
        except OverflowError:
            out['capped'] += 1
            continue
        registry.link(Link('pc', key, 'LAN', ('observe',), 'SSDP'))
        if category == 'router':
            registry.capability(key, Capability('upnp_igd_control', 'write', 'BLOCKED', 'SSDP', 'port mapping and every write action refused'))
            location = d.get('location') if isinstance(d.get('location'), str) and d.get('location') else None
            if location and any('InternetGatewayDevice' in t or 'WANIPConnection' in t or 'WANPPPConnection' in t for t in types + [device_type]):
                # Kept off the snapshot (the URL contains an address); used only by read_facts.
                registry.devices[key]['igd_location'] = location
                registry.capability(key, Capability('igd_status', 'read', 'IMPLEMENTED_UNVERIFIED', 'UPNP_IGD',
                                                    'allowlisted read-only IGD queries; external IP masked'))
                registry.link(Link('pc', key, 'LAN', ('observe', 'read'), 'UPNP_IGD'))
        if category in ('media', 'tv') and desc.get('services'):
            attach_dlna(registry, key, desc, d.get('location') if isinstance(d.get('location'), str) else '')   # hidden SOAP endpoints + media_control link
        out['ingested'] += 1
    return out


def ingest_tuya(registry, tuya_devices, salt):
    """Owner-linked Tuya device(s) (official IoT project key). Strong identity = Tuya device id (hashed)."""
    from ..adapters.tuya_local import LEGACY_PROFILE, SWITCH_PROFILE, TuyaInvalidKey

    is_multi = isinstance(tuya_devices, (list, tuple))
    devices = list(tuya_devices) if is_multi else ([tuya_devices] if tuya_devices is not None else [])
    if not devices:
        return {'status': 'UNAVAILABLE', 'devices': 0, 'detail': 'no Tuya devices configured'}

    t = now()
    ingested = 0
    errors = []
    for dev in devices:
        last_exc = None
        try:
            facts = dev.facts()
        except TuyaInvalidKey as e:
            last_exc = e
        except OSError:
            time.sleep(0.8)
            try:
                facts = dev.facts()
            except Exception as e:
                last_exc = e
        except Exception as e:
            last_exc = e
        if last_exc is not None:
            is_invalid_key = isinstance(last_exc, TuyaInvalidKey)
            detail = str(last_exc)[:160] if is_invalid_key else type(last_exc).__name__
            errors.append({'device_id': opaque('tuya_device_id', str(getattr(dev, 'device_id', '')), salt)[:12], 'detail': detail})
            if is_invalid_key or not isinstance(last_exc, OSError):
                continue
            facts = []

        profile_id = getattr(dev, 'profile_id', LEGACY_PROFILE)
        category = getattr(dev, 'category', 'vacuum')
        label = getattr(dev, 'label', 'Robot vacuum (Tuya)')
        ids = [Identifier('tuya_device_id', opaque('tuya_device_id', dev.device_id, salt), True)]
        obs = [DeviceObservation(f['name'], f['value'], 'TUYA_LOCAL', 'LAN', t, True) for f in facts]
        obs.append(DeviceObservation('tuya_profile', profile_id, 'TUYA_LOCAL', 'LAN', t, True))
        # Without an answer the stored address proves nothing: the router may have given it to another device since.
        weak = [('ip', dev.ip)] if last_exc is None else []
        key = registry.upsert(ids, category=category, label=label, observations=obs, weak=weak)
        registry.link(Link('pc', key, 'LAN', ('observe', 'read', 'control'), 'TUYA_LOCAL'))
        handle = getattr(dev, 'device_id', 'tuya-local') if (is_multi or profile_id != LEGACY_PROFILE) else 'tuya-local'
        registry.devices[key].setdefault('handles', {})['TUYA_LOCAL'] = handle
        registry.capability(key, Capability('tuya_status', 'read', 'IMPLEMENTED_UNVERIFIED', 'TUYA_LOCAL', 'local protocol 3.4, owner-linked key'))
        if profile_id == SWITCH_PROFILE:
            registry.capability(key, Capability('tuya_setting', 'write', 'IMPLEMENTED_UNVERIFIED', 'TUYA_LOCAL', 'switch_1 / countdown_s, exact Undo'))
            registry.capability(key, Capability('tuya_switch_control', 'write', 'IMPLEMENTED_UNVERIFIED', 'TUYA_LOCAL', 'turn_on, turn_off: consent per command'))
        elif profile_id == LEGACY_PROFILE:
            registry.capability(key, Capability('tuya_setting', 'write', 'IMPLEMENTED_UNVERIFIED', 'TUYA_LOCAL', 'suction / volume, exact Undo'))
            registry.capability(key, Capability('robot_control', 'write', 'IMPLEMENTED_UNVERIFIED', 'TUYA_LOCAL', 'start, pause, dock, moves (auto-stop), seek, dust, resets: irreversible, consent per command'))
        else:
            registry.capability(key, Capability('tuya_setting', 'write', 'IMPLEMENTED_UNVERIFIED', 'TUYA_LOCAL', f'{profile_id} writable settings, exact Undo'))
            registry.capability(key, Capability('tuya_control', 'write', 'IMPLEMENTED_UNVERIFIED', 'TUYA_LOCAL', f'{profile_id} commands: consent per command'))
        ingested += 1

    if ingested == 0:
        res = {'status': 'UNAVAILABLE', 'detail': errors[0]['detail']}
        if is_multi:
            res['devices'] = 0
            res['errors'] = errors
        return res
    res = {'status': 'OK', 'devices': ingested}
    if errors:
        res['errors'] = errors
    return res


def ingest_windows(registry, bridge, salt):
    """One authenticated BridgeWindows agent -> one 'computer' device with a strong machine identity."""
    if not bridge.connected():
        return {'status': 'NO_AGENT'}
    try:
        ident = bridge.identity(salt)
        diag = bridge.call('sys.diag')
    except ValueError as e:
        return {'status': 'UNAVAILABLE', 'detail': str(e)[:80]}
    if not ident:
        return {'status': 'NO_IDENTITY'}
    t = now()
    obs = [DeviceObservation(k, diag[k], 'WINDOWS_AGENT', 'LAN', t, True) for k in ('os_build', 'architecture', 'cpu_cores') if k in diag]
    key = registry.upsert([Identifier('windows_machine_guid', ident, True)], category='computer', label='Windows PC (agent)',
                          observations=obs, weak=[('ip', bridge.peer_ip)] if bridge.peer_ip else [])
    registry.link(Link('pc', key, 'LAN', ('observe', 'read'), 'WINDOWS_AGENT'))
    registry.devices[key].setdefault('handles', {})['WINDOWS_AGENT'] = 'windows-agent'
    registry.capability(key, Capability('windows_diagnostics', 'read', 'REAL_HARDWARE_VERIFIED', 'WINDOWS_AGENT', 'allowlisted read methods only'))
    for cap in ('run_command', 'file_write', 'registry_write', 'input_injection', 'agent_update'):
        registry.capability(key, Capability(cap, 'write', 'BLOCKED', 'WINDOWS_AGENT', 'not exposed: no bounded inverse'))
    return {'status': 'OK', 'agent_version': bridge.hello.get('version')}
