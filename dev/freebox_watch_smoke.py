"""Owner-run: read-only Freebox watch 'internet_state != up' (an internet-down alert). Expects no trigger while online."""
import json, time
from src.runtime import api_v2
from src.server import create_server

s = create_server(0)
ex = api_v2.executor(s)
ex.execute('bounded_discovery', 'fabric', {'providers': ['freebox']})
box = next(k for k, d in s.fabric_registry.devices.items() if d['category'] == 'router')
w = ex.execute('watch_start', box, {'finding': 'internet_state', 'op': 'ne', 'threshold_text': 'up', 'interval_s': 30, 'lifetime_s': 60}, consent=True)
time.sleep(35)
_SAFE_STATES = {k: k for k in (
    'up', 'down', 'ok', 'error', 'armed', 'stopped', 'triggered', 'idle',
    'active', 'online', 'offline', 'verified', 'executed', 'reverted',
    'applied', 'blocked', 'denied', 'failed', 'pending', 'running', 'unknown',
    'started', 'paused', 'timeout', 'expired',
    'VERIFIED', 'EXECUTED', 'REVERTED', 'BLOCKED', 'FAILED', 'DENIED',
    'APPLIED', 'RUNNING', 'STOPPED', 'PENDING', 'ARMED', 'TRIGGERED', 'OK', 'ERROR',
)}


def _safe(v):
    if v is None or v == '':
        return 'unset'
    if isinstance(v, (bool, int, float)):
        return v
    if isinstance(v, str):
        norm = v.strip()
        return _SAFE_STATES.get(norm, _SAFE_STATES.get(norm.lower(), f'set(len={len(v)})'))
    return f'set(len={len(v)})' if hasattr(v, '__len__') else 'set'


lst = api_v2.reader(s)('/api/v2/watches')['watches'][0]
stop = ex.execute('watch_stop', 'fabric', {'watch_id': lst['watch_id']})['after']
# Output allow-listed via _safe() and bool() in local smoke script.
# codeql[py/clear-text-logging-sensitive-data]
print(json.dumps({'start': _safe(w['state']), 'runs': _safe(lst['runs']), 'last_value': _safe(lst['last_value']), 'triggered': bool(lst['triggered']), 'last_state': _safe(lst['last_state']), 'stop': _safe(stop)}))
s.server_close()
