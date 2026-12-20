"""Link the owner's Tuya vacuum locally, with or without the Tuya IoT Cloud.

The cloud mode reads the owner's project credentials (api_key/api_secret/region) and device id
from a config file, asks Tuya's cloud API for the device's local key (the same call
`python -m tinytuya wizard` makes), and stores {schema: 2, profile, device_id, ip,
local_key, version} in %LOCALAPPDATA%/OpenBridge/tuya.json. A config profile is required so
a missing, unknown or incomplete profile is never written.

The no-cloud modes never instantiate `tinytuya.Cloud` and never make a cloud request:
    python -m dev.tuya_link --config "<config>.json" --local-key "<16-character key>"
    python -m dev.tuya_link --config "<config>.json" --no-cloud
    python -m dev.tuya_link --config "<config>.json" --local-key "<key>" --no-verify

`--local-key` supplies the key on the command line; it remains in shell history and the
process list, so prefer `--no-cloud` with a config file when possible. `--no-cloud` reads
`local_key` from the config. Both still require `device_id` and `ip_address`, and run the
local handshake unless `--no-verify` is given. With `--local-key` or `--no-cloud`,
`--no-verify` writes the file and makes no network call at all. Nothing prints the key.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import types

SWITCH_CATEGORIES = frozenset({
    'cz', 'kg', 'pc', 'dj', 'dd', 'fwd', 'xdd', 'dc', 'cl', 'switch', 'socket', 'light',
})
VACUUM_CATEGORIES = frozenset({'sd'})

HA_CLIENT_ID = 'HA_3y9q4ak7g4ephrvke'
HA_SCHEMA = 'haauthorize'
HA_ENDPOINT = 'https://apigw.iotbing.com'
_TUYA_SHARING_SUBMODULES = (
    'const',
    'customerlogging',
    'exceptions',
    'customerapi',
    'user',
    'home',
)
_QR_PAIRING_TIP = (
    "Fermez complètement l'application Tuya Smart / Smart Life sur votre téléphone après "
    "appairage si vous voyez une erreur 901/10054 (une prise Tuya v3.1 n'accepte qu'une "
    "connexion TCP 6668 à la fois)."
)


def _valid_local_key(value):
    return isinstance(value, str) and len(value.strip()) == 16


def _tuya_json_path():
    return Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local/share'))) / 'OpenBridge' / 'tuya.json'


def _profile_for_category(category):
    if not isinstance(category, str):
        return None
    cat = category.strip().lower()
    if cat in SWITCH_CATEGORIES:
        return 'tuya-switch-v1'
    if cat in VACUUM_CATEGORIES:
        return 'tuya-vacuum-v1'
    return None


def cloud_fetch_devices(api_key, api_secret, known_device_id=None, region='eu',
                        cloud_factory=None, lan_devices=None, scan=False,
                        scan_timeout=4.0, links_path=None):
    """Fetch all devices in a Tuya account via Tuya IoT Cloud and correlate with LAN info."""
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError('api_key is required')
    if not isinstance(api_secret, str) or not api_secret.strip():
        raise ValueError('api_secret is required')

    from src.adapters.tuya_local import owner_links, scan_lan

    if not known_device_id:
        links = owner_links(links_path)
        if not links:
            raise ValueError('known_device_id is required when no existing Tuya device is linked')
        known_device_id = links[0]['device_id']

    if cloud_factory is None:
        import tinytuya
        cl = tinytuya.Cloud(apiRegion=region, apiKey=api_key.strip(), apiSecret=api_secret.strip())
    else:
        cl = cloud_factory(apiRegion=region, apiKey=api_key.strip(), apiSecret=api_secret.strip())

    dev_resp = cl.cloudrequest(f'/v1.0/devices/{known_device_id}')
    if not isinstance(dev_resp, dict) or not dev_resp.get('success'):
        msg = dev_resp.get('msg') if isinstance(dev_resp, dict) else 'invalid response'
        raise RuntimeError(f'Tuya cloud device lookup failed: {msg}')
    uid = (dev_resp.get('result') or {}).get('uid')
    if not isinstance(uid, str) or not uid.strip():
        raise RuntimeError('Tuya cloud device lookup returned no uid')

    list_resp = cl.cloudrequest(f'/v1.0/users/{uid}/devices')
    if not isinstance(list_resp, dict) or not list_resp.get('success') or not isinstance(list_resp.get('result'), list):
        msg = list_resp.get('msg') if isinstance(list_resp, dict) else 'invalid response'
        raise RuntimeError(f'Tuya cloud user devices lookup failed: {msg}')

    if lan_devices is None and scan:
        lan_devices = scan_lan(timeout=scan_timeout)
    lan_by_id = {}
    for lan in (lan_devices or []):
        if isinstance(lan, dict) and lan.get('device_id'):
            lan_by_id[lan['device_id']] = lan

    devices = []
    for raw in list_resp['result']:
        if not isinstance(raw, dict):
            continue
        dev_id = raw.get('id')
        if not isinstance(dev_id, str) or not dev_id.strip():
            continue
        dev_id = dev_id.strip()
        raw_key = raw.get('local_key')
        local_key = raw_key.strip() if _valid_local_key(raw_key) else ''
        category = str(raw.get('category') or '').strip()
        name = str(raw.get('name') or '').strip()
        product_name = str(raw.get('product_name') or '').strip()
        lan = lan_by_id.get(dev_id)
        lan_ip = lan.get('ip') if isinstance(lan, dict) and isinstance(lan.get('ip'), str) else ''
        cloud_ip = raw.get('ip') if isinstance(raw.get('ip'), str) else ''
        ip = (lan_ip or cloud_ip).strip()
        lan_ver = lan.get('version') if isinstance(lan, dict) and lan.get('version') else None
        raw_ver = raw.get('version') if raw.get('version') else None
        version = str(lan_ver or raw_ver or '3.4').strip()
        devices.append({
            'device_id': dev_id,
            'name': name,
            'label': name or product_name or dev_id,
            'local_key': local_key,
            'category': category,
            'product_name': product_name,
            'profile': _profile_for_category(category),
            'ip': ip,
            'version': version,
            'source': 'Tuya IoT Cloud import',
        })
    return devices


def _load_tuya_sharing_modules():
    """Load tuya_sharing REST/QR submodules without executing tuya_sharing/__init__.py.

    Avoids the Python 3.14 import chain (__init__ -> manager -> mq -> paho.mqtt ->
    dnspython -> aioquic -> pyOpenSSL GEN_EMAIL failure).
    """
    spec = importlib.util.find_spec('tuya_sharing')
    if spec is None or not spec.submodule_search_locations:
        raise RuntimeError(
            'tuya-device-sharing-sdk is not installed. '
            'Install it with: pip install tuya-device-sharing-sdk qrcode[pil]'
        )
    pkg_dir = Path(next(iter(spec.submodule_search_locations)))
    pkg = sys.modules.get('tuya_sharing')
    if pkg is None:
        pkg = types.ModuleType('tuya_sharing')
        pkg.__path__ = list(spec.submodule_search_locations)
        pkg.__package__ = 'tuya_sharing'
        pkg.__spec__ = spec
        sys.modules['tuya_sharing'] = pkg

    loaded = {}
    for name in _TUYA_SHARING_SUBMODULES:
        full_name = f'tuya_sharing.{name}'
        mod = sys.modules.get(full_name)
        if mod is None:
            mod_file = pkg_dir / f'{name}.py'
            if not mod_file.is_file():
                raise RuntimeError(f'tuya_sharing submodule missing: {mod_file}')
            sub_spec = importlib.util.spec_from_file_location(full_name, str(mod_file))
            if sub_spec is None or sub_spec.loader is None:
                raise RuntimeError(f'Cannot load tuya_sharing submodule: {full_name}')
            mod = importlib.util.module_from_spec(sub_spec)
            mod.__package__ = 'tuya_sharing'
            sys.modules[full_name] = mod
            setattr(pkg, name, mod)
            try:
                sub_spec.loader.exec_module(mod)
            except Exception:
                sys.modules.pop(full_name, None)
                raise
        loaded[name] = mod
    return loaded


def _write_qr_png(qr_url, qr_out=None, open_qr=True):
    """Optionally generate a scannable QR PNG. Returns (written_path, is_temp)."""
    try:
        import qrcode
    except ImportError:
        print('Tip: install optional QR renderer with: pip install tuya-device-sharing-sdk qrcode[pil]')
        return None, False

    if qr_out:
        qr_path = Path(qr_out)
        is_temp = False
    else:
        tmp = tempfile.NamedTemporaryFile(prefix='openbridge_tuya_qr_', suffix='.png', delete=False)
        tmp.close()
        qr_path = Path(tmp.name)
        is_temp = True

    try:
        qrcode.make(qr_url).save(str(qr_path))
    except Exception:
        if is_temp:
            try:
                qr_path.unlink()
            except OSError:
                pass
        try:
            qr = qrcode.QRCode()
            qr.add_data(qr_url)
            qr.print_ascii(invert=True)
        except Exception:
            pass
        print('Tip: install Pillow for PNG export with: pip install tuya-device-sharing-sdk qrcode[pil]')
        return None, False

    print(f'  QR PNG: {qr_path}')
    if open_qr and os.name == 'nt' and hasattr(os, 'startfile'):
        try:
            os.startfile(str(qr_path))
        except OSError:
            pass
    return qr_path, is_temp


def qr_fetch_devices(user_code, known_device_id=None, qr_wait=180.0, qr_out=None,
                     scan_timeout=4.0, lan_devices=None, poll_interval=2.0,
                     open_qr=True, sharing_loader=None):
    """Authenticate via Smart Life / Tuya Smart QR scan and fetch device local keys."""
    if not isinstance(user_code, str) or not user_code.strip():
        raise ValueError('user_code is required')
    user_code = user_code.strip()

    mods = (sharing_loader or _load_tuya_sharing_modules)()
    login_control = mods['user'].LoginControl()
    CustomerApi = mods['customerapi'].CustomerApi
    CustomerTokenInfo = mods['customerapi'].CustomerTokenInfo
    HomeRepository = getattr(mods['home'], 'HomeRepository', None)

    qr_resp = login_control.qr_code(HA_CLIENT_ID, HA_SCHEMA, user_code)
    if not isinstance(qr_resp, dict) or not qr_resp.get('success'):
        msg = qr_resp.get('msg') if isinstance(qr_resp, dict) else 'invalid response'
        raise RuntimeError(f'Tuya QR code request failed: {msg}')
    qr_token = str((qr_resp.get('result') or {}).get('qrcode') or '').strip()
    if not qr_token:
        raise RuntimeError('Tuya QR code request returned no token')

    qr_url = f'tuyaSmart--qrLogin?token={qr_token}'
    print('Scan this QR code in Smart Life / Tuya Smart (Me -> scan icon):')
    print(f'  QR URL: {qr_url}')

    qr_path, is_temp = _write_qr_png(qr_url, qr_out=qr_out, open_qr=open_qr)
    wait_s = max(1.0, float(qr_wait))
    deadline = time.monotonic() + wait_s
    login_info = None
    try:
        while True:
            res = login_control.login_result(qr_token, HA_CLIENT_ID, user_code)
            ok, info = res if isinstance(res, tuple) and len(res) == 2 else (False, res)
            if ok and isinstance(info, dict):
                login_info = info
                break
            if time.monotonic() >= deadline:
                raise RuntimeError(
                    f'QR login timed out after {int(wait_s)}s; scan the QR code in Smart Life / Tuya Smart and retry.'
                )
            time.sleep(min(float(poll_interval), max(0.1, deadline - time.monotonic())))
    finally:
        if is_temp and qr_path is not None:
            try:
                qr_path.unlink()
            except OSError:
                pass

    token_dict = dict(login_info)
    token_dict.setdefault('t', int(time.time() * 1000))
    token_info = CustomerTokenInfo(token_dict)
    default_ep = getattr(mods['const'], 'URL_PATH', HA_ENDPOINT)
    endpoint = str(login_info.get('endpoint') or default_ep or HA_ENDPOINT).strip()
    api = CustomerApi(token_info, HA_CLIENT_ID, user_code, endpoint)

    from src.adapters.tuya_local import scan_lan
    if lan_devices is None:
        lan_devices = scan_lan(timeout=scan_timeout)
    lan_by_id = {}
    for lan in (lan_devices or []):
        if isinstance(lan, dict) and lan.get('device_id'):
            lan_by_id[str(lan['device_id']).strip()] = lan

    if isinstance(known_device_id, str) and known_device_id.strip():
        target_ids = [d.strip() for d in known_device_id.split(',') if d.strip()]
    else:
        target_ids = list(lan_by_id.keys())

    if not target_ids and HomeRepository is not None:
        try:
            for home in (HomeRepository(api).query_homes() or []):
                hid = getattr(home, 'id', None) or (home.get('home_id') if isinstance(home, dict) else None)
                if not hid:
                    continue
                h_resp = api.get('/v1.0/m/life/ha/home/devices', {'homeId': str(hid)})
                if isinstance(h_resp, dict) and h_resp.get('success') and isinstance(h_resp.get('result'), list):
                    for item in h_resp['result']:
                        did = (item.get('id') or item.get('devId') or item.get('device_id')) if isinstance(item, dict) else None
                        if isinstance(did, str) and did.strip() and did.strip() not in target_ids:
                            target_ids.append(did.strip())
        except Exception:
            pass

    if not target_ids:
        raise RuntimeError(
            'No Tuya devices discovered on LAN; ensure devices are powered on on the same network '
            'or pass --known-device-id.'
        )

    raw_devices = []
    for idx in range(0, len(target_ids), 20):
        batch = target_ids[idx:idx + 20]
        detail_resp = api.get('/v1.0/m/life/ha/devices/detail', {'devIds': ','.join(batch)})
        if not isinstance(detail_resp, dict) or not detail_resp.get('success'):
            msg = detail_resp.get('msg') if isinstance(detail_resp, dict) else 'invalid response'
            raise RuntimeError(f'Tuya device detail lookup failed: {msg}')
        result = detail_resp.get('result')
        if isinstance(result, list):
            raw_devices.extend(result)
        elif isinstance(result, dict):
            raw_devices.append(result)

    devices = []
    for raw in raw_devices:
        if not isinstance(raw, dict):
            continue
        dev_id = raw.get('id') or raw.get('devId') or raw.get('device_id')
        if not isinstance(dev_id, str) or not dev_id.strip():
            continue
        dev_id = dev_id.strip()
        raw_key = raw.get('local_key') or raw.get('localKey')
        local_key = raw_key.strip() if _valid_local_key(raw_key) else ''
        category = str(raw.get('category') or '').strip()
        name = str(raw.get('name') or '').strip()
        product_name = str(raw.get('product_name') or raw.get('productName') or '').strip()
        lan = lan_by_id.get(dev_id)
        lan_ip = lan.get('ip') if isinstance(lan, dict) and isinstance(lan.get('ip'), str) else ''
        cloud_ip = raw.get('ip') if isinstance(raw.get('ip'), str) else ''
        ip = (lan_ip or cloud_ip).strip()
        lan_ver = lan.get('version') if isinstance(lan, dict) and lan.get('version') else None
        raw_ver = raw.get('version') if raw.get('version') else None
        version = str(lan_ver or raw_ver or '3.4').strip()
        devices.append({
            'device_id': dev_id,
            'name': name,
            'label': name or product_name or dev_id,
            'local_key': local_key,
            'category': category,
            'product_name': product_name,
            'profile': _profile_for_category(category),
            'ip': ip,
            'version': version,
            'source': 'Tuya QR login (tuya-device-sharing-sdk)',
        })
    return devices


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--config', help='device config JSON file')
    p.add_argument('--add', action='store_true',
                   help='upsert this device by device_id into tuya.json (schema 2 if 1 device, schema 3 if >=2)')
    p.add_argument('--scan', action='store_true',
                   help='listen for Tuya devices broadcasting on the LAN (no cloud)')
    p.add_argument('--scan-timeout', type=float, default=4.0,
                   help='UDP scan timeout in seconds (default: 4.0)')
    p.add_argument('--list', action='store_true',
                   help='list linked Tuya devices in tuya.json without printing local keys')
    p.add_argument('--remove', metavar='DEVICE_ID',
                   help='remove a linked Tuya device from tuya.json by device_id')
    p.add_argument('--cloud-import', action='store_true',
                   help='import all supported Tuya devices from a Tuya IoT Cloud account into tuya.json')
    p.add_argument('--api-key', help='Tuya IoT Cloud API key (Access ID) for --cloud-import')
    p.add_argument('--api-secret', help='Tuya IoT Cloud API secret for --cloud-import (never printed)')
    p.add_argument('--region', default='eu', help='Tuya IoT Cloud region for --cloud-import (default: eu)')
    p.add_argument('--known-device-id',
                   help='known Tuya device_id in the account (defaults to first linked device)')
    p.add_argument('--qr-login', metavar='USER_CODE',
                   help='pair supported Tuya switches/lights via Smart Life / Tuya Smart QR scan '
                        '(no Tuya IoT developer account required)')
    p.add_argument('--qr-wait', type=float, default=180.0,
                   help='QR login confirmation timeout in seconds (default: 180)')
    p.add_argument('--qr-out', metavar='PATH',
                   help='optional path to save the QR code PNG (default: temporary file deleted after login)')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--local-key', metavar='KEY',
                      help='16-character local key; never instantiates tinytuya.Cloud. '
                           'It remains visible in shell history and the process list; '
                           'prefer --no-cloud when possible')
    mode.add_argument('--no-cloud', action='store_true',
                      help='read local_key from the config; never instantiates tinytuya.Cloud')
    p.add_argument('--no-verify', action='store_true',
                   help='write tuya.json and skip the local handshake; with --local-key or '
                        '--no-cloud the command makes no network call at all')
    a = p.parse_args()

    out = _tuya_json_path()

    if a.scan:
        from src.adapters.tuya_local import scan_lan
        devices = scan_lan(timeout=a.scan_timeout)
        if not devices:
            print(f'No Tuya devices detected on LAN (timeout {a.scan_timeout}s).')
            return
        print(f'Detected {len(devices)} Tuya device(s) on LAN:')
        for d in devices:
            print(f"  device_id={d['device_id']} ip={d['ip']} version={d['version']} "
                  f"product_key={d['product_key']} active={d['active']} encrypt={d['encrypt']}")
        return

    if a.list:
        from src.adapters.tuya_local import owner_links
        links = owner_links(out)
        if not links:
            print(f'No Tuya devices linked in {out}.')
            return
        print(f'Linked Tuya devices ({len(links)}) in {out}:')
        for d in links:
            label_part = f" label={d['label']!r}" if d.get('label') else ''
            print(f"  device_id={d['device_id']} profile={d.get('profile')} ip={d['ip']} "
                  f"version={d['version']}{label_part}")
        return

    if a.remove is not None:
        from src.adapters.tuya_local import owner_links, remove_link
        if not remove_link(a.remove, path=out):
            raise SystemExit(f'Device {a.remove!r} not found in {out}.')
        remaining = owner_links(out)
        if not remaining:
            try:
                out.unlink()
            except OSError:
                pass
            print(f'Removed {a.remove}; removed empty {out}.')
        else:
            print(f'Removed {a.remove}; {len(remaining)} device(s) remaining in {out}.')
        return

    if a.cloud_import:
        from src.adapters.tuya_local import TuyaBlocked, upsert_link
        api_key = a.api_key
        api_secret = a.api_secret
        region = a.region
        known_device_id = a.known_device_id
        if a.config:
            cfg = json.loads(Path(a.config).read_text(encoding='utf-8'))
            cloud = cfg.get('cloud') if isinstance(cfg.get('cloud'), dict) else {}
            api_key = api_key or cloud.get('api_key')
            api_secret = api_secret or cloud.get('api_secret')
            region = a.region if a.region != 'eu' else (cloud.get('region') or 'eu')
            known_device_id = known_device_id or cfg.get('device_id')
        if not api_key or not api_secret:
            raise SystemExit('--cloud-import requires --api-key and --api-secret (or --config with cloud credentials).')
        try:
            devices = cloud_fetch_devices(
                api_key=api_key,
                api_secret=api_secret,
                known_device_id=known_device_id,
                region=region,
                scan=True,
                scan_timeout=a.scan_timeout,
                links_path=out,
            )
        except Exception as e:
            raise SystemExit(f'Cloud import failed ({type(e).__name__}): {e}') from None
        imported = 0
        skipped = 0
        for dev in devices:
            if not dev.get('profile'):
                skipped += 1
                print(f"  skipped device_id={dev['device_id']} category={dev['category']!r} (unsupported category)")
                continue
            if not _valid_local_key(dev.get('local_key')) or not dev.get('ip'):
                skipped += 1
                print(f"  skipped device_id={dev['device_id']} profile={dev['profile']} (missing ip or local key)")
                continue
            try:
                upsert_link(dev, path=out)
            except TuyaBlocked as e:
                skipped += 1
                print(f"  skipped device_id={dev['device_id']} ({e})")
                continue
            imported += 1
            print(f"  imported device_id={dev['device_id']} profile={dev['profile']} "
                  f"ip={dev['ip']} version={dev['version']} label={dev.get('label')!r}")
        print(f'Cloud import complete: {imported} imported, {skipped} skipped -> {out}.')
        return

    if a.qr_login:
        from src.adapters.tuya_local import TuyaBlocked, owner_links, upsert_link
        existing_vacuum_ids = {
            d.get('device_id')
            for d in owner_links(out)
            if d.get('profile') == 'tuya-vacuum-v1'
        }
        try:
            devices = qr_fetch_devices(
                user_code=a.qr_login,
                known_device_id=a.known_device_id,
                qr_wait=a.qr_wait,
                qr_out=a.qr_out,
                scan_timeout=a.scan_timeout,
            )
        except Exception as e:
            raise SystemExit(f'QR login failed ({type(e).__name__}): {e}') from None
        imported = 0
        skipped = 0
        for dev in devices:
            if dev['device_id'] in existing_vacuum_ids or dev.get('profile') != 'tuya-switch-v1':
                skipped += 1
                print(f"  skipped device_id={dev['device_id']} category={dev['category']!r} (non-switch or protected device)")
                continue
            if not _valid_local_key(dev.get('local_key')) or not dev.get('ip'):
                skipped += 1
                print(f"  skipped device_id={dev['device_id']} profile={dev['profile']} (missing ip or local key)")
                continue
            try:
                upsert_link(dev, path=out)
            except TuyaBlocked as e:
                skipped += 1
                print(f"  skipped device_id={dev['device_id']} ({e})")
                continue
            imported += 1
            print(f"  imported device_id={dev['device_id']} profile={dev['profile']} "
                  f"ip={dev['ip']} version={dev['version']} label={dev.get('label')!r}")
        print(f'QR login import complete: {imported} imported, {skipped} skipped -> {out}.')
        print(_QR_PAIRING_TIP)
        return

    if not a.config:
        p.error('one of --config, --scan, --list, --remove, --cloud-import, or --qr-login is required')

    c = json.loads(Path(a.config).read_text(encoding='utf-8'))
    if not c.get('device_id'):
        raise SystemExit("Config is missing 'device_id'; device_id is required.")

    profile = c.get('profile')
    if not isinstance(profile, str) or not profile.strip():
        raise SystemExit('Config is missing a profile; add a supported profile id before writing the link.')
    profile = profile.strip()
    from src.adapters.tuya_local import PROFILES, TuyaBlocked, save_links, upsert_link, validate_link, validate_profile
    if profile not in PROFILES:
        raise SystemExit(f'Unknown profile {profile!r}; supported profiles: {", ".join(sorted(PROFILES))}.')
    try:
        validate_profile(profile)
    except TuyaBlocked as e:
        raise SystemExit(f'Invalid profile {profile!r}: {e}') from None

    key, source = None, None
    if a.local_key is not None:
        if not _valid_local_key(a.local_key):
            raise SystemExit('Local key must be exactly 16 characters; no key was written.')
        key, source = a.local_key.strip(), 'command line --local-key (cloud not used)'
    elif a.no_cloud:
        if not _valid_local_key(c.get('local_key')):
            raise SystemExit('No valid local_key in the config: add a 16-character "local_key" '
                             'or pass --local-key.')
        key, source = c['local_key'].strip(), "owner's saved config local_key (cloud not used)"
    else:
        cloud = c.get('cloud')
        if isinstance(cloud, dict) and cloud:
            try:
                import tinytuya
                cl = tinytuya.Cloud(apiRegion=cloud.get('region', 'eu'),
                                    apiKey=cloud['api_key'], apiSecret=cloud['api_secret'])
                r = cl.cloudrequest('/v1.0/devices/' + c['device_id'])
                if isinstance(r, dict) and r.get('success') and _valid_local_key((r.get('result') or {}).get('local_key', '')):
                    key, source = r['result']['local_key'].strip(), 'Tuya IoT Cloud project (official, live)'
                else:
                    print('Tuya cloud:', (r or {}).get('msg') if isinstance(r, dict) else r)
            except Exception as e:
                print('Tuya cloud unreachable:', type(e).__name__)
        if key is None and _valid_local_key(c.get('local_key')):
            # Key the owner already saved from the same Tuya IoT project; the local handshake proves it is right.
            key, source = c['local_key'].strip(), "owner's saved config local_key (cloud not used)"
    if key is None:
        raise SystemExit('No local key: add a 16-character "local_key" to the config, pass '
                         '--local-key KEY, or use --no-cloud. A Tuya IoT Core subscription '
                         'can also be renewed, then retried.')

    raw_ip = c.get('ip_address')
    if isinstance(raw_ip, str):
        raw_ip = raw_ip.strip()
    protocol_version = str(c['protocol_version']) if c.get('protocol_version') else None
    if not raw_ip or (isinstance(raw_ip, str) and raw_ip.lower() == 'auto'):
        from src.adapters.tuya_local import scan_lan
        scanned = scan_lan(timeout=a.scan_timeout)
        match = next((d for d in scanned if d.get('device_id') == c['device_id'] and d.get('ip')), None)
        if not match:
            raise SystemExit(f"Could not resolve ip_address for {c['device_id']!r} via LAN scan; "
                             "set 'ip_address' in config or ensure the device is broadcasting.")
        ip_address = match['ip']
        if not protocol_version and match.get('version'):
            protocol_version = str(match['version'])
    else:
        ip_address = raw_ip
    protocol_version = protocol_version or '3.4'

    entry = {
        'profile': profile,
        'device_id': c['device_id'],
        'ip': ip_address,
        'local_key': key,
        'version': protocol_version,
        'source': source,
    }
    raw_label = c.get('label')
    if isinstance(raw_label, str) and raw_label.strip():
        entry['label'] = raw_label.strip()

    try:
        entry = validate_link(entry)
    except TuyaBlocked as e:
        raise SystemExit(f'Invalid Tuya link: {e}') from None

    if a.add:
        upsert_link(entry, path=out)
    else:
        save_links([entry], path=out)

    if a.no_verify:
        print(f'Wrote {out}; local handshake skipped (--no-verify).')
        return

    try:
        import tinytuya
    except Exception as e:
        print(f'Wrote {out}; tinytuya unavailable ({type(e).__name__}); local handshake skipped.')
        raise SystemExit(2)

    try:
        d = tinytuya.Device(c['device_id'], ip_address, key, version=float(protocol_version))
        d.set_socketTimeout(4)
        st = d.status()
    except Exception as e:
        print(f'Wrote {out}; local handshake failed: {type(e).__name__}.')
        raise SystemExit(2)

    ok = isinstance(st, dict) and isinstance(st.get('dps'), dict)
    print(f"Linked {c['device_id'][:4]}… source: {source} -> {out}; "
          f"local handshake: {'OK, ' + str(len(st['dps'])) + ' DPs' if ok else st}")
    if not ok:
        raise SystemExit(2)

    reported_dps = {str(k) for k in st['dps']}
    expected_dps = set(PROFILES[profile]['read'])
    missing_dps = sorted(expected_dps - reported_dps, key=int)
    if missing_dps:
        print(f"Warning: profile {profile!r} expected DPs not reported by device: {', '.join(missing_dps)}.")


if __name__ == '__main__':
    main()
