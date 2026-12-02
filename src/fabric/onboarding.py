"""Connect-a-device view: which phones, tablets, watches, computers and other hardware are visible, what model
they appear to be, and the simplest honest way to bring each one into OpenBridge.

Inputs are only what bounded discovery already produced (mDNS/DNS-SD, ADB, Freebox inventory, BLE via relays).
Nothing here probes the network. Each candidate lists ordered onboarding methods with a status:
  READY        the method can be started from the UI now (e.g. the phone is showing its pairing screen)
  NEEDS_STEP   one owner action on the device is required first (instructions included)
  CONNECTED    already linked; nothing to do
  UNAVAILABLE  honestly not possible here (reason included), e.g. there is no iOS Companion app
Model names come from the device itself (ADB getprop, mDNS TXT) or the gateway inventory; vendor-only guesses
from Bluetooth company identifiers are marked weak. Computers never guess their OS: an unlinked PC offers a
guided OS/CPU pick and OpenBridge serves the matching agent build from the hardware matrix.

The install page (src/fabric/install_portal.py) is the simplest path for a computer, phone, tablet or TV that has no
OpenBridge client yet: one address opened on the device, whose browser says what it is. When it runs, every such
candidate offers it first; a device that opened the page carries what its browser reported (matched by IP address),
and a visitor discovery has not seen yet is listed on its own, so a new laptop appears as soon as it opens the page.
"""
from src.fabric.install_portal import visitor_for

APPLE_PREFIX = (('iPhone', 'phone'), ('iPad', 'tablet'), ('Watch', 'watch'), ('AppleTV', 'tv'), ('Mac', 'computer'), ('iMac', 'computer'))
PHONE_BLE = {76: 'Apple', 117: 'Samsung', 224: 'Google', 343: 'Xiaomi', 911: 'Xiaomi', 637: 'Huawei', 1177: 'OnePlus'}


def _val(reg, key, name):
    o = reg.best_value(key, name)
    return None if o is None else o.value


def _methods_android(dev, linked, pairing, companion_ready, kind):
    usb = {'id': 'adb_usb', 'title': 'USB cable', 'status': 'CONNECTED' if linked.get('USB') else 'NEEDS_STEP',
           'steps': ['Settings → About phone → tap "Build number" 7 times', 'Settings → Developer options → USB debugging: on',
                     'Plug the cable into this PC and accept "Allow USB debugging" on the phone'],
           'detail': 'Most complete control. Some vendors (e.g. Xiaomi MIUI) also need "USB debugging (Security settings)" to allow taps and settings.'}
    wifi = {'id': 'adb_wifi', 'title': 'Wi-Fi pairing (Android 11+, Wear OS)',
            'status': 'CONNECTED' if linked.get('WIFI') else 'READY' if pairing else 'NEEDS_STEP',
            'steps': ['Developer options → Wireless debugging: on', 'Tap "Pair device with pairing code"',
                      'Type the 6-digit code here' + ('' if pairing else ' together with the IP:port shown under the code')],
            'pairing_address': f'{pairing[0]}:{pairing[1]}' if pairing else None,
            'detail': 'No cable. The phone shows a 6-digit code; OpenBridge runs the official adb pairing with it.'}
    comp = {'id': 'companion_apk', 'title': 'OpenBridge Companion app (Android)',
            'status': 'UNAVAILABLE' if not companion_ready else 'READY' if (linked.get('USB') or linked.get('WIFI')) else 'NEEDS_STEP',
            'steps': ['Install from this PC once the phone is linked (USB or Wi-Fi)', 'or open the LAN download link on the phone and accept Android\'s install prompt'],
            'detail': 'Adds Bluetooth relay for this PC. Android always asks the owner before installing; OpenBridge cannot install silently.',
            'reason': None if companion_ready else 'Companion APK not built on this PC (python -m dev.build_companion)'}
    if kind == 'watch':
        return [wifi, usb | {'status': 'UNAVAILABLE', 'reason': 'watches have no USB data port'}]
    return [usb, wifi, comp]


def _methods_apple(model):
    return [{'id': 'companion_ios', 'title': 'OpenBridge Companion for iOS', 'status': 'UNAVAILABLE',
             'reason': 'No iOS Companion app exists yet (planned). iOS allows no ADB-like debugging bridge.', 'steps': [],
             'detail': f'{model or "Apple device"} stays observe-only: OpenBridge can show it is on the network, not control it.'}]


def _methods_computer(key, dev, registry):
    if 'WINDOWS_AGENT' in dev.get('handles', {}):
        arch = _val(registry, key, 'architecture')
        return [{'id': 'agent_link', 'title': 'OpenBridge agent link', 'status': 'CONNECTED', 'steps': [],
                 'detail': 'This computer already runs the OpenBridge agent and reports to this PC.'
                           + (f' Architecture: {arch}.' if arch else '')
                           + ' Every command still needs your approval.'}]
    return [{'id': 'agent_lan', 'title': 'OpenBridge agent over the LAN', 'status': 'NEEDS_STEP', 'needs_pick': True,
             'steps': ['Pick the operating system and CPU below: OpenBridge serves the matching agent build',
                       'On that computer, open the time-limited link and save the file',
                       'Run it as administrator with your pre-shared key',
                       'It appears here as connected; every command needs your approval'],
             'detail': 'The agent connects back to this PC. OpenBridge picks the build that matches the hardware '
                       '(Windows 64/32-bit, ARM64, Linux, ESP32). Nothing is installed silently.'}]


def _ips(dev):
    ips = {v for k, v in dev.get('weak', ()) if k == 'ip'}
    ips |= {ep[0] for ep in (dev.get('endpoints') or {}).values() if isinstance(ep, (tuple, list)) and ep}
    return ips


def install_method(install, visit=None):
    """'Install page' method: READY with its address while the page runs, else one step to open it."""
    on = bool(install and install.get('running'))
    url = install.get('url') if on else None
    m = {'id': 'install_page', 'title': 'Install page on your network (simplest)', 'status': 'READY' if on else 'NEEDS_STEP',
         'url': url,
         'steps': ([f'On that device, open {url} (same network) and download what it offers',
                    'Computer: click "Connect this computer" there, then Approve here (same code on both screens)',
                    'Open the downloaded agent and click Yes: it connects by itself'] if on else
                   ['Open the install page from this PC (one button, closes by itself)',
                    'On that device, open the address or scan the QR code',
                    'It recognises the device and offers the matching build']),
         'detail': 'One address for every device: the page reads what the browser reports (Windows 64-bit, ARM64, '
                   'Linux, Android…) and offers the right agent or Companion. A computer gets its connection settings '
                   'only after you approve it here; nothing installs without the owner.'}
    if visit:
        m['visit'] = {k: visit.get(k) for k in ('ip', 'summary', 'os', 'arch', 'recommended', 'downloads', 'last_seen', 'enroll')}
        got = [d['id'] for d in visit.get('downloads') or []]
        state = visit.get('enroll')
        m['steps'] = (['Waiting for your approval: check the code and press Approve at the top of this list'] if state == 'pending' else
                      ['Connection file received: open the agent on the device and click Yes'] if state == 'delivered' else
                      [f'Downloaded {", ".join(sorted(set(got)))}: click "Connect this computer" on the device, then approve it here']
                      if got else [f'Opened the page ({visit.get("summary")}): download the recommended build there'])
    return m


def _visitor_candidate(v, install):
    kind = {'computer': 'computer', 'phone': 'phone', 'tablet': 'phone', 'tv': 'tv'}.get(v.get('device'), 'computer')
    platform = {'ios': 'ios/apple', 'macos': 'ios/apple'}.get(v.get('os'), v.get('os') or 'unknown')
    if v.get('os') in ('ios', 'macos', 'chromeos'):
        methods = [{'id': 'install_page', 'title': 'Install page on your network', 'status': 'UNAVAILABLE', 'steps': [],
                    'reason': 'No OpenBridge client for this platform yet.', 'detail': 'The page told the visitor so plainly.'}]
    else:
        methods = [install_method(install, v)]
    return {'device_key': None, 'visit_ip': v['ip'], 'label': f'{v.get("summary") or "Device"} at {v["ip"]}', 'kind': kind,
            'category': 'visitor', 'model': v.get('model'), 'vendor': None, 'platform': platform, 'confidence': 'browser',
            'evidence': ['opened the OpenBridge install page (reported by its browser)'],
            'state': 'READY' if methods[0]['status'] == 'READY' else 'ACTION_NEEDED', 'methods': methods}


def candidates(snapshot, registry, companion_ready=False, install=None):
    out = _candidates(snapshot, registry, companion_ready, install)
    seen = {c.get('_ip_match') for c in out} - {None}
    for c in out:
        c.pop('_ip_match', None)
    for v in (install or {}).get('visits', []):
        if v.get('ip') not in seen:
            out.append(_visitor_candidate(v, install))
    order = {'READY': 0, 'ACTION_NEEDED': 1, 'IDENTIFY': 2, 'CONNECTED': 3}
    return sorted(out, key=lambda c: (order.get(c['state'], 9), c['kind'], c['label']))


def _candidates(snapshot, registry, companion_ready=False, install=None):
    if not snapshot or registry is None:
        return []
    out = []
    links = {}
    for l in snapshot.get('links', []):
        links.setdefault(l['child'], []).append(l)
    for d in snapshot['devices']:
        key, cat = d['key'], d['category']
        dev = registry.devices.get(key, {})
        svcs = set(dev.get('mdns_services') or ())
        model = _val(registry, key, 'model')
        vendor = _val(registry, key, 'manufacturer') or _val(registry, key, 'vendor')
        handles = dev.get('handles', {})
        linked = {'USB': 'USB' in handles, 'WIFI': 'WIFI' in handles}
        ep = dev.get('endpoints') or {}
        pairing = ep.get('_adb-tls-pairing._tcp')
        kind, confidence, evidence, apple = None, 'strong', [], False
        if cat == 'computer' and 'WINDOWS_AGENT' in handles:
            kind, evidence = 'computer', ['agent link (facts read from the device)']
        elif cat in ('phone', 'watch', 'android', 'tv') and (linked['USB'] or linked['WIFI']):
            kind, evidence = ('watch' if cat == 'watch' else 'tv' if cat == 'tv' else 'phone'), ['ADB link (model read from the device)']
        elif svcs & {'_adb-tls-pairing._tcp', '_adb-tls-connect._tcp'}:
            kind, evidence = 'phone', ['Android wireless debugging is on (mDNS)']
        elif svcs & {'_openbridge-relay._tcp'}:
            kind = cat if cat in ('phone', 'watch', 'tv') else 'phone'
            evidence = ['OpenBridge Companion on the LAN (mDNS, no adb needed)']
        elif cat == 'apple' or svcs & {'_apple-mobdev2._tcp', '_companion-link._tcp'}:
            m = str(model or '')
            kind, apple = next((k for p, k in APPLE_PREFIX if m.startswith(p)), 'apple'), True
            evidence = ['Apple device services on the LAN (mDNS)'] + ([f'model identifier {m}'] if m else [])
        elif cat == 'phone':
            kind, evidence = 'phone', ['reported as a phone/tablet by the gateway inventory']
        elif cat == 'computer':
            kind, confidence, evidence = 'computer', 'weak', ['listed as a computer by the router inventory']
        elif cat == 'ble':
            cids = _val(registry, key, 'ble_company_ids') or []
            v = next((PHONE_BLE[c] for c in cids if c in PHONE_BLE), None)
            if v:
                kind, confidence, vendor, evidence = 'phone_maybe', 'weak', v, [f'Bluetooth advertiser from {v} (could be a phone, watch, earbuds…)']
        if not kind:
            continue
        if apple:
            methods = _methods_apple(model)
        elif kind in ('phone', 'watch', 'tv'):
            methods = _methods_android(dev, linked, pairing, companion_ready, kind)
            relay_ep = ep.get('_openbridge-relay._tcp')
            if relay_ep:
                methods.insert(0, {'id': 'companion_lan', 'title': 'Companion app over Wi-Fi', 'status': 'READY',
                    'relay_address': f'{relay_ep[0]}:{relay_ep[1]}',
                    'steps': ['Open the OpenBridge Companion app on the device',
                              'In OpenBridge on this PC, pick this device and start pairing',
                              'Type the 6-digit code shown on the device screen'],
                    'detail': 'Direct Wi-Fi pairing with the Companion relay. No cable, no adb address, no wireless-debugging setup.'})
        elif kind == 'computer':
            methods = _methods_computer(key, dev, registry)
        elif kind == 'phone_maybe':
            methods = [{'id': 'identify', 'title': 'Identify it', 'status': 'NEEDS_STEP', 'steps': ['If it is your Android phone, turn on Wireless debugging and run discovery again'],
                        'detail': 'Bluetooth advertisements alone cannot prove what this device is.'}]
        else:
            methods = _methods_apple(model)
        visit = visitor_for(_ips(dev), install)
        if visit:
            evidence = evidence + [f'opened the install page: {visit.get("summary")}']
        offer = (kind == 'computer' and 'WINDOWS_AGENT' not in handles) or \
                (kind in ('phone', 'tv') and not apple and not linked['USB'] and not linked['WIFI']
                 and not ep.get('_openbridge-relay._tcp'))
        if offer and (install is not None or visit):
            methods.insert(0, install_method(install, visit))
        state = 'CONNECTED' if any(m['status'] == 'CONNECTED' for m in methods) else 'READY' if any(m['status'] == 'READY' for m in methods) else 'ACTION_NEEDED' if kind != 'phone_maybe' else 'IDENTIFY'
        if apple:
            platform = 'ios/apple'
        elif kind in ('phone', 'watch', 'tv'):
            platform = 'android'
        elif kind == 'computer' and 'WINDOWS_AGENT' in handles:
            platform = 'windows'
        else:
            platform = 'unknown'
        if visit and platform == 'unknown' and visit.get('os'):
            platform = {'ios': 'ios/apple', 'macos': 'ios/apple'}.get(visit['os'], visit['os'])
        item = {'device_key': key, 'label': d['label'], 'kind': kind, 'category': cat, 'model': model, 'vendor': vendor,
                'platform': platform, 'confidence': confidence, 'evidence': evidence, 'state': state, 'methods': methods,
                '_ip_match': visit.get('ip') if visit else None}
        if visit:
            item['browser_report'] = {k: visit.get(k) for k in ('ip', 'summary', 'os', 'arch', 'recommended', 'downloads')}
        out.append(item)
    return out
