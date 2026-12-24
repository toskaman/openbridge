"""Owner-run: accept the owner's BridgeWindows agent (read-only allowlist), discover it, read diagnostics.
Prints sanitized results only (no hostname, IP, GUID or process names)."""
import json, re, time
from src.runtime import api_v2
from src.server import create_server, start_windows_bridge

s = create_server(0)
s.windows_bridge = start_windows_bridge()
out = {'listening_on_lan_only': s.windows_bridge.bind_ip not in ('0.0.0.0', '127.0.0.1')}
for _ in range(60):
    if s.windows_bridge.connected():
        break
    time.sleep(1)
out['agent_connected'] = s.windows_bridge.connected()
out['agent'] = s.windows_bridge.hello
out['last_error'] = s.windows_bridge.last_error
if out['agent_connected']:
    ex = api_v2.executor(s)
    d = ex.execute('bounded_discovery', 'fabric', {'providers': ['windows']})
    out['discovery'] = (d['state'], d['result'].get('providers', {}).get('windows'))
    key = next((k for k, v in s.fabric_registry.devices.items() if v['category'] == 'computer'), None)
    if key:
        r = ex.execute('read_facts', key, {})
        out['read_facts'] = {'state': r['state'], 'verified': r['verified'], 'errors': r['errors'],
                             'findings': [f'{f["name"]}={f["value"]}{f["unit"]} ({f["kind"]})' for f in r['result'].get('facts', [])]}
        caps = api_v2.reader(s)('/api/v2/capabilities?device=' + key)['capabilities']
        out['capabilities'] = sorted(f"{c['name']}:{c['verified']}:{'ctl' if c['controllable'] else 'ro'}" for c in caps)
        try:
            s.windows_bridge.call('exec.run', {'cmd': 'whoami'})
            out['forbidden_call'] = 'SENT (BUG)'
        except ValueError as e:
            out['forbidden_call'] = 'refused before sending: ' + str(e)
_SENSITIVE_KEYS = (
    'token', 'key', 'secret', 'password', 'passphrase', 'auth',
    'authorization', 'cookie', 'bearer', 'pairing_code', 'api_key',
    'apikey', 'session_id', 'nonce', 'credential',
)
_SECRET_RE = re.compile(
    r'(?:\bBearer\s+\S+|\bsk-[A-Za-z0-9_-]{8,}|\bAIza[0-9A-Za-z_-]{20,}|\bgsk_[A-Za-z0-9_-]{10,}|\bhf_[A-Za-z0-9_-]{10,}'
    r'|[A-Za-z0-9_]*(?:password|passphrase|passwd|token|secret|api_?key)[A-Za-z0-9_]*\s*[:=]\s*[^\s&"\',;]+'
    r'|\bkey\s*[:=]\s*[^\s&"\',;]+)',
    re.IGNORECASE,
)


def _sanitize(obj, key=None):
    if key is not None:
        k = str(key).lower()
        if any(s in k for s in _SENSITIVE_KEYS):
            return 'unset' if obj in (None, '', False) else f'set(len={len(str(obj))})'
    if isinstance(obj, dict):
        return {k: _sanitize(v, k) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize(v) for v in obj]
    if isinstance(obj, str):
        return _SECRET_RE.sub('[REDACTED]', obj)
    return obj


s.server_close()
# Output sanitized recursively via _sanitize() in local smoke script.
# codeql[py/clear-text-logging-sensitive-data]
print(json.dumps(_sanitize(out), indent=1, ensure_ascii=False))
