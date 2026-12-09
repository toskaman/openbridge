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
import json
import os
import tempfile
from pathlib import Path


def _valid_local_key(value):
    return isinstance(value, str) and len(value.strip()) == 16


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--config', required=True)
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

    c = json.loads(Path(a.config).read_text(encoding='utf-8'))
    for field in ('device_id', 'ip_address'):
        if not c.get(field):
            raise SystemExit(f'Config is missing {field!r}; device_id and ip_address are required.')

    profile = c.get('profile')
    if not isinstance(profile, str) or not profile.strip():
        raise SystemExit('Config is missing a profile; add a supported profile id before writing the link.')
    profile = profile.strip()
    from src.adapters.tuya_local import PROFILES, TuyaBlocked, validate_profile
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

    out = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local/share'))) / 'OpenBridge' / 'tuya.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    fd = tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=str(out.parent),
                                     prefix=out.name + '.', suffix='.tmp', delete=False)
    tmp = Path(fd.name)
    try:
        with fd:
            json.dump({'schema': 2, 'profile': profile, 'device_id': c['device_id'], 'ip': c['ip_address'],
                       'local_key': key, 'version': str(c.get('protocol_version', '3.4')), 'source': source}, fd)
            fd.flush()
            os.fsync(fd.fileno())
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, out)
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise

    if a.no_verify:
        print(f'Wrote {out}; local handshake skipped (--no-verify).')
        return

    try:
        import tinytuya
    except Exception as e:
        print(f'Wrote {out}; tinytuya unavailable ({type(e).__name__}); local handshake skipped.')
        raise SystemExit(2)

    try:
        d = tinytuya.Device(c['device_id'], c['ip_address'], key, version=float(c.get('protocol_version', '3.4')))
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


if __name__ == '__main__':
    main()
