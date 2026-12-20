"""/api/v2: versioned, local-only read model + single execute endpoint (contract v1).
No route accepts commands, shell strings, packages or addresses: writes are primitives run by the Executor."""
from urllib.parse import parse_qs

from ..runtime import capabilities, contract
from ..runtime.primitives import PRIMITIVES, Executor
from ..runtime.contract import to_json, DeviceIdentity, RelayRoute, EvidenceFact

# Campaign One §3.6 HTTP hardening: defense-in-depth query caps for direct
# (in-process) callers; the HTTP front end enforces its own URL ceiling first.
MAX_QUERY_BYTES = 8192
MAX_QUERY_FIELDS = 100

GET_ROUTES = ('/api/v2/ai/providers', '/api/v2/hardware/facts', '/api/v2/permissions/catalog', '/api/v2/permissions/state', '/api/v2/contract', '/api/v2/workflows/receipts', '/api/v2/primitives/catalog', '/api/v2/facts/signed', '/api/v2/manifests/receipts', '/api/v2/remote_controls', '/api/v2/skills', '/api/v2/skill_routes',
              '/api/v2/graph',
              '/api/v2/capabilities',
              '/api/v2/facts',
              '/api/v2/routes',
              '/api/v2/primitives',
              '/api/v2/recovery',
              '/api/v2/events',
              '/api/v2/relays',
              '/api/v2/diagnosis',
              '/api/v2/watches',
              '/api/v2/timeline',
              '/api/v2/hypotheses',
              '/api/v2/relays/samples',
              '/api/v2/catalog',
              '/api/v2/onboarding',
              '/api/v2/onboarding/install-portal',
              '/api/v2/command/tiers',
              '/api/v2/command/context',
              '/api/v2/companion/commands',
              '/api/v2/capabilities/explore',
              '/api/v2/capabilities/layouts',
              '/api/v2/capabilities/render',
              '/api/v2/orchestration/status',
              '/api/v2/composer/catalog',
              '/api/v2/composer/summary',
              '/api/v2/route_intel',
              '/api/v2/dashboards/list',
              '/api/v2/control_profiles',
              '/api/v2/custom_ui',
              '/api/v2/custom_ui/schema',
              '/api/v2/companion/updates',
              '/api/v2/device_names',
              '/api/v2/device_profiles',
              '/api/v2/whats_new',
              '/api/v2/pc/full-control',
              '/api/v2/library',
              '/api/v2/voice/oracle/status',
              '/api/v2/companion_modules',
              '/api/v2/engo_watch_controls',
              '/api/v2/crowpanel/status',
              '/api/v2/audio/status',
              '/api/v2/smarthome/probe')
POST_ROUTES = ('/api/v2/ai/providers', '/api/v2/ai/providers/test', '/api/v2/ai/providers/remove', '/api/v2/ai/providers/activate', '/api/v2/hardware/rank', '/api/v2/hardware/bench', '/api/v2/permissions/open', '/api/v2/permissions/recheck', '/api/v2/workflows/grant', '/api/v2/workflows/run', '/api/v2/workflows/revoke', '/api/v2/manifests/ui_install', '/api/v2/manifests/compile', '/api/v2/manifests/grant', '/api/v2/manifests/revoke', '/api/v2/manifests/invoke', '/api/v2/remote_controls', '/api/v2/remote_controls/invoke',
              '/api/v2/remote_controls/full_control', '/api/v2/skill_policy', '/api/v2/skill_arm', '/api/v2/skill_invoke', '/api/v2/onboarding/apk-portal', '/api/v2/onboarding/install-portal', '/api/v2/execute', '/api/v2/recovery/acknowledge', '/api/v2/voice/intent', '/api/v2/voice/transcribe', '/api/v2/command/parse', '/api/v2/command/approve', '/api/v2/command/execute', '/api/v2/capabilities/layouts', '/api/v2/capabilities/followup', '/api/v2/orchestration/run', '/api/v2/orchestration/approve', '/api/v2/orchestration/cancel', '/api/v2/dashboards/create', '/api/v2/control_profiles/save', '/api/v2/control_profiles/delete', '/api/v2/control_profiles/apply', '/api/v2/control_profiles/capture', '/api/v2/control_profiles/clear', '/api/v2/control_profiles/generate', '/api/v2/control_profiles/live', '/api/v2/control_profiles/device_edit', '/api/v2/custom_ui/validate', '/api/v2/custom_ui/import', '/api/v2/custom_ui/export', '/api/v2/companion/update', '/api/v2/device_names', '/api/v2/dashboards/patch', '/api/v2/dashboards/save', '/api/v2/dashboards/load', '/api/v2/dashboards/delete', '/api/v2/dashboards/restore', '/api/v2/migrate/propose', '/api/v2/migrate/apply', '/api/v2/migrate/rollback', '/api/v2/composer/compose', '/api/v2/route_intel/dispatch', '/api/v2/route_intel/failover', '/api/v2/route_intel/simulate_loss', '/api/v2/diagnose', '/api/v2/transplant/run', '/api/v2/transplant/revoke', '/api/v2/transplant/report', '/api/v2/transplant/get',
 '/api/v2/pc/full-control',
 '/api/v2/library/approve', '/api/v2/library/run', '/api/v2/library/enable', '/api/v2/library/remove',
 '/api/v2/remote_controls/skills',
 '/api/v2/voice/oracle', '/api/v2/companion_modules', '/api/v2/engo_watch_controls', '/api/v2/crowpanel/ask', '/api/v2/crowpanel/execute',
 '/api/v2/audio/bt-scan', '/api/v2/audio/bt-connect', '/api/v2/audio/stream/start', '/api/v2/audio/stream/stop',
 '/api/v2/command/context/reset',
 '/api/v2/tuya/qr-start', '/api/v2/tuya/qr-poll',
 '/api/v2/windows-bridge/toggle')


import threading
_ROUTER_INIT_LOCK = threading.Lock()
_REMOTE_CONTROL_INIT_LOCK = threading.Lock()
_HTTP_IDEM_INIT_LOCK = threading.Lock()
_TRANSPLANT_LOCK = threading.Lock()
_SKILL_SERVICE_LOCK = threading.Lock()
_WINDOWS_BRIDGE_LOCK = threading.Lock()


def router(server):
    with _ROUTER_INIT_LOCK:
        if getattr(server, 'skill_router', None) is None:
            from ..runtime.routing import Router
            server.skill_router = Router(server)
        return server.skill_router


def remote_controls(server):
    with _REMOTE_CONTROL_INIT_LOCK:
        if getattr(server, 'remote_controls', None) is None:
            from ..runtime.remote_controls import RemoteControls
            server.remote_controls = rc = RemoteControls(server)
            close = getattr(server, 'server_close', None)
            if close is not None:                          # server shutdown stops the poller: no late dispatch
                def server_close(*a, **k):
                    rc.close()
                    return close(*a, **k)
                server.server_close = server_close
        return server.remote_controls


def substrate(server):
    if getattr(server, 'v4_substrate', None) is None:
        from ..substrate.kernel import Substrate
        server.v4_substrate = Substrate(server)
    return server.v4_substrate


def skill_service(server):
    with _SKILL_SERVICE_LOCK:
        if getattr(server, 'skill_service', None) is None:
            from ..runtime.skill_service import SkillService
            server.skill_service = svc = SkillService(server)
            svc.start()
            close = getattr(server, 'server_close', None)
            if close is not None:                          # server shutdown stops the tick loop
                def server_close(*a, **k):
                    svc.close()
                    return close(*a, **k)
                server.server_close = server_close
        return server.skill_service


def executor(server):
    if getattr(server, 'runtime_executor', None) is None:
        server.runtime_executor = Executor(server)
    return server.runtime_executor


def _relay_permissions(server):
    out = {}
    reg = server.fabric_registry
    if reg is None:
        return out
    for rid, r in server.relays.relays.items():
        key = next((k for k, d in reg.devices.items() if r['device_key'] in d.get('handles', {}).values()), None)
        if key:
            out[key] = {'BLUETOOTH_SCAN': r['permissions'].get('BLUETOOTH_SCAN') is True, 'owner_enabled': r['permissions'].get('owner_enabled') is True}
    return out


def routes(server):
    reg = server.fabric_registry
    out = []
    for rid, r in server.relays.relays.items():
        key = next((k for k, d in (reg.devices.items() if reg else ()) if r['device_key'] in d.get('handles', {}).values()), '')
        led = getattr(server, 'relay_ledger', None)
        last = (led.routes.get(rid) or {}).get('last_success_at') if led else None
        out.append(RelayRoute('*', key, rid, 'ble', r['permissions'].get('BLUETOOTH_SCAN') is True,
                              r['permissions'].get('owner_enabled') is True, bool(r['online']), last))
    return out


def route_rows(server):
    led = getattr(server, 'relay_ledger', None)
    return [dict(to_json(r), status=led.route_status(r.relay_id, r.online) if led else 'UNKNOWN') for r in routes(server)]


def _explorer_data(server):
    """§6: assemble live exploration inputs. Auxiliary sources degrade to
    empty (exploration never 500s because fingerprints or probes are missing);
    statuses then conservatively downgrade (e.g. unprobed -> DISCOVERABLE)."""
    from ..fabric import capability_explorer as X
    from ..substrate import registry as R
    snap = server.fabric_snapshot
    try:
        sub = substrate(server)
    except Exception:
        sub = None
    fps = {}
    for d in snap['devices']:
        try:
            fps[d['key']] = sub.fingerprint(d['key']) if sub else None
        except Exception:
            fps[d['key']] = None
    try:
        probes = getattr(executor(server), 'probes', {}) or {}
    except Exception:
        probes = {}
    reg = getattr(server, 'fabric_registry', None)
    reg_devs = []
    for k, dv in (getattr(reg, 'devices', None) or {}).items():
        if isinstance(dv, dict):
            reg_devs.append({'key': k, 'category': dv.get('category'), 'label': dv.get('label', k)})
    try:
        perms = _relay_permissions(server)
    except Exception:
        perms = {}
    try:
        descs = capabilities.describe(snap, perms)
    except Exception:
        descs = []
    blocked = {}
    for x in descs:
        if getattr(x, 'verified', '') == 'BLOCKED':
            blocked.setdefault(x.device_key, []).extend(list(x.limitations or ()))
    return X.explore(snap['devices'], snap.get('links', []), R.catalog(), probes=probes,
                     fingerprints=fps, registry=reg_devs, blocked=blocked)


def _explorer_store(server):
    from ..runtime.state_store import StateStore
    return StateStore.for_server(server)


def _hardware_inspect(server, device):
    android = getattr(server, 'android', None)
    if android is None:
        return []
    handle = next(iter((device.get('handles') or {}).values()), None)
    if handle is None:
        return []
    try:
        rep = android.inspect(handle)
    except Exception:
        return []
    units = {'battery_percent': '%', 'storage_free_gb': 'GB', 'ram_total_gb': 'GB',
             'screen_timeout_seconds': 's'}
    out = []
    for e in rep.get('evidence', []):
        v = e.get('value')
        unit = units.get(e.get('key'), 'str' if isinstance(v, str) else 'bool' if isinstance(v, bool) else 'x')
        out.append({'name': e.get('key'), 'value': v, 'unit': unit, 'source': e.get('source', 'ADB'),
                    'observed_at': e.get('observed_at'), 'confidence': 'measured', 'availability': 'available'})
    return out


def _hardware_runner(server, key):
    try:
        actions = executor(server)._actions(key)
    except Exception:
        return None
    shell = getattr(actions, 'shell', None)
    return shell if callable(shell) else None


def _nvidia_runner():
    import subprocess

    def run(*argv):
        r = subprocess.run(list(argv), capture_output=True, text=True, timeout=15)
        if r.returncode != 0:
            raise OSError('nvidia-smi failed')
        return r.stdout
    return run


def _hardware_facts(server, only=None):
    from ..fabric import hardware_intel as H
    snap = server.fabric_snapshot
    devices = []
    for d in snap['devices']:
        if only is not None and d['key'] != only:
            continue
        metrics = {}
        if d.get('category') in ('phone', 'tv', 'watch', 'android', 'tablet'):
            for m in _hardware_inspect(server, d):
                metrics[m['name']] = m
            runner = _hardware_runner(server, d['key'])
            if runner is not None:
                for m in H.android_facts(runner):
                    metrics[m['name']] = m
        devices.append({'key': d['key'], 'category': d.get('category'), 'label': d.get('label', d['key']),
                        'metrics': list(metrics.values())})
    if only is None or only == 'pc':
        devices.append({'key': 'pc', 'category': 'pc', 'label': 'This PC',
                        'metrics': H.pc_facts(run=_nvidia_runner())})
    return {'devices': devices}


def _hardware_relays(server):
    import time as _time
    try:
        rows = route_rows(server)
    except Exception:
        return {}
    out = {}
    for r in rows:
        key = r.get('device_key') or r.get('key') or ''
        if not key:
            continue
        last = r.get('last_success_at')
        fresh = None
        if isinstance(last, (int, float)) and not isinstance(last, bool):
            fresh = max(0, int(_time.time() - last))
        prev = out.get(key, {})
        if prev.get('fresh_s') is None or (fresh is not None and fresh < prev['fresh_s']):
            out[key] = {'paired': True, 'fresh_s': fresh}
    return out


# ---------------- F90 wiring: route_intel / diagnose / transplant ----------------

def _route_intel(server):
    from ..fabric import route_intel as RI
    manager = getattr(server, 'relays', None)
    if manager is None or not callable(getattr(manager, 'eligible', None)):
        return None
    return RI.RouteIntel(manager)


def _ri_route(route):
    if route is None:
        return None
    return {'target': route.target, 'relay_id': route.relay_id,
            'hops': list(route.hops), 'rank': route.rank}


def _ri_record(record):
    return {'target': record.target, 'route': _ri_route(record.route),
            'command': record.command, 'outcome': record.outcome,
            'reply': record.reply, 'error': record.error}


def _ri_record_from(doc):
    """Rebuild a DispatchRecord from its JSON form for failover."""
    from ..fabric import route_intel as RI
    if not isinstance(doc, dict) or doc.get('outcome') not in RI.OUTCOMES:
        raise ValueError('record must be an object carrying a valid outcome')
    route = doc.get('route')
    if route is not None:
        if not isinstance(route, dict) or not route.get('relay_id'):
            raise ValueError('record.route must be an object carrying relay_id')
        route = RI.Route(target=doc.get('target', ''), relay_id=route['relay_id'],
                         hops=tuple(route.get('hops') or
                                    ('pc', route['relay_id'], doc.get('target', ''))),
                         rank=int(route.get('rank', 0)))
    command = doc.get('command')
    if command is not None and not isinstance(command, dict):
        raise ValueError('record.command must be an object')
    return RI.DispatchRecord(target=doc.get('target', ''), route=route,
                             command=command, outcome=doc['outcome'])


# Public transplant handles are same-process, localhost-only references (the id
# carries no authority); the store is still capped so a runaway caller cannot
# grow it without bound. Oldest-first eviction: evicted ids 404 loudly.
_TRANSPLANT_RUNS_MAX = 128


def _transplant_claim(server):
    """Server-unique public transplant id (per-request services restart at tx-0001)."""
    with _TRANSPLANT_LOCK:
        server.transplant_seq = getattr(server, 'transplant_seq', 0) + 1
        if getattr(server, 'transplant_runs', None) is None:
            server.transplant_runs = {}
        while len(server.transplant_runs) >= _TRANSPLANT_RUNS_MAX:
            server.transplant_runs.pop(next(iter(server.transplant_runs)))
        return 'tx-%04d' % server.transplant_seq


def _transplant_hold(server, tid):
    with _TRANSPLANT_LOCK:
        return (getattr(server, 'transplant_runs', None) or {}).get(tid)


def _pc_identity(server, device_key):
    reg = getattr(server, 'fabric_registry', None)
    dev = (reg.devices.get(device_key, {}) if reg else {}) or {}
    if not dev or dev.get('category') != 'computer':
        return None
    for i in dev.get('identifiers', []) or []:
        if getattr(i, 'strong', False):
            return i.value
    return None


def ai_providers(path, body=None):
    """Manually connected AI (src/ai/custom_provider.py). Keys go to the OS vault, never back out."""
    from ..ai import custom_provider as CP
    try:
        if body is None:
            doc = CP.load()
            return 200, {'active': doc['active'], 'paid_models_built_in': False,
                         'providers': [CP.public_view(e) for e in doc['providers']],
                         'kinds': list(CP.KINDS)}
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        if path == '/api/v2/ai/providers':
            allowed = {'name', 'kind', 'base_url', 'model', 'api_key_env', 'timeout_s', 'max_tokens',
                       'json_mode', 'api_key', 'activate'}
            if set(body) - allowed:
                return 400, {'error': 'unexpected fields: %s' % ', '.join(sorted(set(body) - allowed))}
            secret = body.get('api_key')
            entry = {k: v for k, v in body.items() if k not in ('api_key', 'activate')}
            clean = CP.validate(entry)
            if secret:
                CP.store_key(clean['name'], secret)
            CP.add(clean, activate=body.get('activate', True) is not False)
            return 200, {'provider': CP.public_view(clean), 'active': CP.load()['active']}
        name = body.get('name')
        if path == '/api/v2/ai/providers/activate':
            CP.set_active(name if name else None)
            return 200, {'active': CP.load()['active']}
        entry = CP.get(str(name or ''))
        if entry is None:
            return 404, {'error': 'unknown provider'}
        if path == '/api/v2/ai/providers/remove':
            return 200, {'removed': CP.remove(entry['name'])}
        if CP.execution(entry) != 'local' and body.get('consent') is not True:
            return 409, {'error': 'this provider is outside this PC: the test sends one fixed sentence '
                                  '("Reply with exactly: OK"); confirm with consent: true'}
        return 200, CP.test(entry)
    except CP.ProviderError as e:
        return 400, {'error': str(e)}


def _parse_query(query):
    if isinstance(query, dict):
        # In-process callers (CLI) pass already-parsed params; normalize scalars to parse_qs shape.
        return None, {k: (v if isinstance(v, list) else [v]) for k, v in query.items()}
    if not isinstance(query, str):
        return None, {}
    if len(query) > MAX_QUERY_BYTES:
        return (414, {'error': 'Query string too long'}), None
    try:
        return None, parse_qs(query, max_num_fields=MAX_QUERY_FIELDS)
    except ValueError:
        return (400, {'error': 'Too many query parameters'}), None


def get(server, path, query):
    if path == '/api/v2/ai/providers':
        return ai_providers(path)
    if path == '/api/v2/voice/oracle/status':
        from ..ai import oracle as Oracle
        st = Oracle.status()
        st['glasses_connected'] = bool(
            getattr(server, 'glasses_hub', None)
            or getattr(server, 'engo_bridge', None)
            or getattr(server, 'activelook', None)
        )
        return 200, st
    if path == '/api/v2/crowpanel/status':
        bridge = getattr(server, 'crowpanel_bridge', None)
        if bridge is None:
            return 200, {'enabled': False, 'port': None, 'crowpanel_ip': None, 'hub': None, 'health': None}
        hub = bridge.hub_summary()
        # The hub already carries the one health snapshot; do not build a second one.
        health = hub.get('health') if isinstance(hub, dict) else None
        if not isinstance(health, dict):
            health = bridge.health()
        return 200, {
            'enabled': True,
            'lan_listener': health['lan_listener'],
            'port': health['port'],
            'crowpanel_ip': health['crowpanel_ip'],
            'hub': hub,
            'health': health,
        }
    if path == '/api/v2/audio/status':
        from ..fabric import pc_audio as PA
        err, pq = _parse_query(query)
        if err is not None:
            return err
        host = (pq.get('host') or [None])[0] or None
        rid = (pq.get('relay_id') or [None])[0] or None
        try:
            pc_devs = PA.list_render_devices()
        except Exception:
            pc_devs = []
        active = getattr(server, 'audio_bridge', None)
        out = {
            'pc_devices': pc_devs,
            'stream': active.snapshot() if active is not None else {'running': False},
            'phone': None,
            'relay_error': None,
        }
        try:
            rkw = {'relay_id': rid, 'host': host}
            if getattr(server, 'relay_store', None) is not None:
                rkw['store'] = server.relay_store
            if getattr(server, 'relays', None) is not None:
                rkw['relays'] = server.relays
            rctx = PA.resolve_audio_relay(**rkw)
            out['relay_id'] = rctx['relay_id']
            out['relay_url'] = rctx['url']
            caps = set((rctx.get('status') or {}).get('capabilities') or ())
            if 'bt_audio' in caps:
                out['phone'] = PA.relay_call(rctx, 'bt_audio_status', {})
            else:
                out['phone'] = {'capabilities': sorted(caps), 'needs_companion_update': True}
        except Exception as exc:
            out['relay_error'] = str(exc)
        return 200, out
    if path == '/api/v2/smarthome/probe':
        import json as _json
        import socket
        mqtt_reachable = False
        try:
            with socket.create_connection(('127.0.0.1', 1883), timeout=0.25):
                mqtt_reachable = True
        except OSError:
            mqtt_reachable = False
        ha_configured = False
        ha_url_present = False
        ha = getattr(server, 'home_assistant', None)
        if ha is not None:
            ha_configured = True
            ha_url = getattr(ha, 'url', None)
            ha_url_present = isinstance(ha_url, str) and bool(ha_url.strip())
        else:
            cfg = None
            try:
                from ..adapters import home_assistant as ha_mod
                if callable(getattr(ha_mod, 'load_config', None)):
                    cfg = ha_mod.load_config()
            except Exception:
                cfg = None
            if isinstance(cfg, dict) and (cfg.get('url') or cfg.get('token')):
                ha_configured = True
                ha_url_present = isinstance(cfg.get('url'), str) and bool(cfg['url'].strip())
            else:
                try:
                    from .. import server as server_mod
                    cfg_path = server_mod._ha_config_path()
                    if cfg_path is not None and cfg_path.is_file():
                        raw_cfg = _json.loads(cfg_path.read_text(encoding='utf-8'))
                        if isinstance(raw_cfg, dict) and (raw_cfg.get('url') or raw_cfg.get('token')):
                            ha_configured = True
                            ha_url_present = isinstance(raw_cfg.get('url'), str) and bool(raw_cfg['url'].strip())
                except Exception:
                    pass
        return 200, {
            'ok': True,
            'mqtt_broker': {'reachable': mqtt_reachable, 'host': '127.0.0.1', 'port': 1883},
            'home_assistant': {
                'configured': ha_configured,
                'url_present': ha_url_present,
                'reachable': None,
            },
        }
    err, q = _parse_query(query)
    if err is not None:
        return err
    ex = executor(server)
    if path == '/api/v2/pc/full-control':
        from ..fabric import pc_consent as PC
        ident = _pc_identity(server, (q.get('device_key') or [''])[0])
        if ident is None:
            return 404, {'error': 'Unknown device'}
        store = getattr(server, 'pc_consent', None)
        return 200, {'device_key': (q.get('device_key') or [''])[0],
                     'enabled': bool(store and store.allowed(ident)),
                     'warning': PC.FULL_CONTROL_WARNING}
    if path == '/api/v2/contract':
        return 200, {'version': contract.CONTRACT_VERSION, 'schema': contract.schema()}
    if path == '/api/v2/primitives':
        return 200, {'primitives': [to_json(p) for p in PRIMITIVES.values()]}
    if path == '/api/v2/recovery':
        from ..fabric.session import SessionError
        try:
            return 200, to_json(ex.recovery())
        except SessionError as error:
            return 503, {'error': str(error)}
    if path == '/api/v2/events':
        try:
            since = int((q.get('since') or ['0'])[0])
        except ValueError:
            return 400, {'error': 'since must be an integer'}
        return 200, {'events': ex.events_since(since)}
    if path == '/api/v2/remote_controls':
        return 200, remote_controls(server).state()
    if path == '/api/v2/engo_watch_controls':
        from ..glasses import watch_controls as WC
        return 200, WC.watch_controls_status(server, lang=(q.get('lang') or ['en'])[0])
    if path == '/api/v2/command/tiers':
        from ..runtime import command as cmd
        return 200, cmd.tiers(server)
    if path == '/api/v2/command/context':
        from ..runtime import command as cmd
        sid = (q.get('session_id') or ['default'])[0] or 'default'
        return 200, cmd.get_context(server, session_id=sid)
    if path == '/api/v2/companion/commands':
        from ..runtime.companion_commands import companion_commands
        cc = companion_commands(server)
        if (q.get('poll') or [''])[0] == '1':
            cc.poll_once()
        return 200, {'pending': cc.list()}
    if path == '/api/v2/orchestration/status':
        from ..runtime import workflows as W
        from ..runtime.state_store import StateStore
        store = StateStore.for_server(server)
        if store is None:
            return 409, {'error': 'no state store on this server'}
        rec = W.StateStoreJournal(store).get((q.get('workflow_id') or [''])[0])
        if rec is None:
            return 404, {'error': 'unknown workflow id'}
        return 200, rec
    if path == '/api/v2/composer/catalog':
        from ..runtime import composer as comp
        return 200, comp.catalog()
    if path == '/api/v2/composer/summary':
        from ..runtime import composer as comp
        from ..runtime import workflows as W
        from ..runtime.state_store import StateStore
        store = StateStore.for_server(server)
        if store is None:
            return 409, {'error': 'no state store on this server'}
        rec = W.StateStoreJournal(store).get((q.get('workflow_id') or [''])[0])
        if rec is None:
            return 404, {'error': 'unknown workflow id'}
        return 200, comp.summarize(rec)
    if path == '/api/v2/companion_modules':
        from ..runtime import companion_modules as CM
        return 200, CM.state(server)
    if path == '/api/v2/control_profiles':
        from ..runtime import control_profiles as CP
        try:
            return 200, CP.state(server)
        except CP.ProfileError as e:
            return e.status, {'error': str(e)}
    if path == '/api/v2/device_names':
        from ..runtime import device_names as DN
        return 200, DN.api_state(server)
    if path == '/api/v2/device_profiles':
        from ..runtime import device_profiles as DP
        return 200, DP.api_state(server)
    if path == '/api/v2/whats_new':
        from ..runtime import whats_new as WN
        return 200, WN.api(q)
    if path == '/api/v2/companion/updates':
        from ..runtime import companion_update as CU
        return 200, CU.api_state(server)
    if path in ('/api/v2/custom_ui', '/api/v2/custom_ui/schema'):
        from ..runtime import custom_ui as UI
        try:
            return 200, (UI.schema() if path.endswith('/schema') else UI.state(server))
        except UI.UIError as e:
            return e.status, {'error': str(e)}
    if path == '/api/v2/dashboards/list':
        from ..runtime import dashboards as D
        from ..runtime.state_store import StateStore
        store = StateStore.for_server(server)
        if store is None:
            return 409, {'error': 'no state store on this server'}
        return 200, {'dashboards': D.DashStore(store).list()}
    if path == '/api/v2/skills':
        from ..runtime.routing import SKILLS
        return 200, {'skills': [{'skill_id': k, 'plain': v['plain'], 'targeted': v['targeted'], 'reversibility': v['reversibility'],
                                 'consent': v['consent'], 'input': v['input'], 'policy': router(server).policy(k)} for k, v in SKILLS.items()]}
    if path == '/api/v2/library':
        return 200, skill_service(server).state()
    if path == '/api/v2/skill_routes':
        from ..runtime.routing import RouteError
        try:
            return 200, router(server).skill_routes((q.get('skill') or [''])[0], (q.get('target') or [None])[0])
        except RouteError as e:
            return e.status, {'error': str(e), 'code': e.code}
    if path == '/api/v2/primitives/catalog':
        from ..substrate import kernel, registry
        return 200, {'contract_version': kernel.CONTRACT_VERSION, 'primitives': registry.catalog(), 'schema': kernel.CONTRACT}
    if path == '/api/v2/facts/signed':
        from ..substrate.kernel import SubstrateError
        try:
            s = substrate(server)
            key = (q.get('device') or [''])[0]
            return 200, {'device_fingerprint': s.fingerprint(key), 'facts': s.facts(key)}
        except SubstrateError as e:
            return e.status, {'error': str(e), 'code': e.code}
    if path == '/api/v2/workflows/receipts':
        return 200, {'receipts': list(workflows(server).receipts[-30:])}
    if path == '/api/v2/manifests/receipts':
        return 200, {'receipts': list(substrate(server).receipts[-50:])}
    if path == '/api/v2/onboarding/install-portal':
        return 200, install_portal_state(server, qr=True)
    if path == '/api/v2/onboarding':
        from ..fabric import agent_matrix, onboarding
        apk = getattr(server, 'companion_apk', None)
        portal = getattr(server, 'apk_portal', None)
        agent_dir = getattr(server, 'agent_dir', None) or 'artifacts/agent'
        matrix = [{k: v for k, v in m.items() if k != 'path'}
                  for m in agent_matrix.matrix_status(apk, agent_dir)]
        install = install_portal_state(server, qr=True)
        return 200, {'candidates': onboarding.candidates(server.fabric_snapshot, server.fabric_registry, bool(apk and apk.exists()),
                                                         install=install),
                     'discovered': server.fabric_snapshot is not None,
                     'apk_portal': portal.state() if portal else {'running': False},
                     'install_portal': install,
                     'agent_matrix': matrix,
                     'note': None if server.fabric_snapshot else 'Run discovery first: nothing is probed until you ask.'}
    if path == '/api/v2/catalog':
        from ..fabric import android_actions as aa
        from ..adapters import tuya_local as tl
        from ..adapters import home_assistant as ha_bridge
        return 200, {'android': {'actions': aa.ACTIONS, 'keys': sorted(aa.KEYS), 'tv_only_keys': sorted(aa.TV_ONLY),
                                 'settings': {k: {'range': v[2]} for k, v in aa.SETTINGS.items()},
                                 'primitives': ['device_capabilities', 'device_action', 'device_macro']},
                     'tuya_vacuum': {'commands': {k: list(v[1]) for k, v in tl.COMMANDS.items()}, 'settings': {k: list(v[1]) for k, v in tl.WRITABLE.items()},
                                     'primitives': ['tuya_command', 'tuya_setting', 'tuya_undo']},
                     'home_assistant': {'actions': {d: sorted(a) for d, a in ha_bridge.ACTIONS.items()},
                                        'refused_by_policy': ['unlock or open a lock', 'garage doors and gates', 'alarm systems'],
                                        'primitives': ['ha_set', 'ha_command', 'ha_undo']},
                     'windows_pc': {'primitives': ['pc_job'], 'shells': ['cmd', 'powershell']},
                     'note': 'Compose new features with device_macro (Android) or sequences of these primitives; every write needs owner consent.'}
    if path == '/api/v2/watches':
        return 200, {'watches': ex.watchers().list()}
    if path in ('/api/v2/timeline', '/api/v2/hypotheses'):
        tl = ex.timeline()
        tl.ingest_routes(route_rows(server))
        dev = (q.get('device') or [None])[0]
        try:
            since = int((q.get('since_s') or ['0'])[0]) or None
            window = int((q.get('window_s') or ['90'])[0])
        except ValueError:
            return 400, {'error': 'since_s and window_s must be integers'}
        if path == '/api/v2/timeline':
            return 200, {'entries': tl.rows(dev, since)}
        if not dev:
            return 400, {'error': 'device is required'}
        if not 10 <= window <= 600:
            return 400, {'error': 'window_s out of range'}
        from ..runtime import hypotheses
        return 200, hypotheses.analyze(tl.rows(), dev, window)
    if path == '/api/v2/routes':
        return 200, {'routes': route_rows(server)}
    if path == '/api/v2/relays/samples':
        gid = (q.get('id') or [''])[0]
        if not gid.startswith(('addr:', 'rot:')) or len(gid) > 40:
            return 400, {'error': 'id must be an advertiser id from /api/v2/relays'}
        try:
            since = int((q.get('since_s') or ['120'])[0])
        except ValueError:
            return 400, {'error': 'since_s must be an integer'}
        led = getattr(server, 'relay_ledger', None)
        return 200, {'id': gid, 'samples': led.samples(gid, min(max(since, 1), 3600)) if led else []}
    if path == '/api/v2/relays':
        snap = server.fabric_snapshot or {'devices': []}
        strong = [d['label'] for d in snap['devices'] if d['category'] != 'ble' and d.get('identifier_kinds')]
        led = getattr(server, 'relay_ledger', None)
        return 200, {'routes': route_rows(server), 'advertisers': led.advertisers(strong) if led else []}
    if path == '/api/v2/diagnosis':
        from ..fabric.session import SessionError
        from ..runtime.fabric_diagnosis import diagnose
        try:
            rec = to_json(ex.recovery())
        except SessionError as error:
            return 503, {'error': str(error)}
        return 200, {'findings': diagnose(server.fabric_snapshot, route_rows(server), rec)}
    if path == '/api/v2/route_intel':
        # Advisory enumeration only (pure read over RelayManager state; no snapshot needed).
        intel = _route_intel(server)
        if intel is None:
            return 409, {'error': 'no relay manager on this server'}
        target = (q.get('target') or [''])[0]
        try:
            found = intel.routes_for(target)
        except ValueError as e:
            return 400, {'error': str(e)}
        return 200, {'target': target.strip(), 'routes': [_ri_route(r) for r in found],
                     'selected': _ri_route(found[0] if found else None)}
    if path == '/api/v2/permissions/catalog':
        from ..fabric import permissions as P
        return 200, {'package': P.COMPANION_PKG, 'permissions': P.CATALOG,
                     'capability_map': P.CAPABILITY_MAP}
    snap = server.fabric_snapshot
    if snap is None:
        return 409, {'error': 'No graph yet; execute bounded_discovery first'}
    if path == '/api/v2/graph':
        ids = [DeviceIdentity(d['key'], d['category'], d['label'], tuple(sorted(d.get('identifier_kinds', ()))),
                              tuple(d.get('possibly_same_as', ()))) for d in snap['devices']]
        return 200, {'devices': [to_json(i) for i in ids], 'links': snap['links'], 'providers': snap.get('providers', {})}
    if path == '/api/v2/capabilities':
        descs = capabilities.describe(snap, _relay_permissions(server))
        dev = (q.get('device') or [None])[0]
        return 200, {'capabilities': [to_json(d) for d in descs if dev in (None, d.device_key)]}
    if path == '/api/v2/capabilities/explore':
        out = _explorer_data(server)
        dev = (q.get('device') or [None])[0]
        if dev is not None:
            out = {'devices': [d for d in out['devices'] if d['key'] == dev]}
        return 200, out
    if path == '/api/v2/capabilities/layouts':
        store = _explorer_store(server)
        if store is None:
            return 409, {'error': 'no state store on this server'}
        layouts = store.load().get('explorer_layouts', {})
        return 200, {'layouts': [{'layout_id': lid, 'name': l.get('name', lid),
                                  'version': l.get('version', 1),
                                  'widgets': len(l.get('widgets', []))} for lid, l in layouts.items()]}
    if path == '/api/v2/capabilities/render':
        from ..fabric import capability_explorer as X
        lid = (q.get('layout') or [''])[0]
        if not lid:
            return 400, {'error': 'layout query param is required'}
        store = _explorer_store(server)
        if store is None:
            return 409, {'error': 'no state store on this server'}
        layout = store.load().get('explorer_layouts', {}).get(lid)
        if layout is None:
            return 404, {'error': 'unknown layout'}
        try:
            return 200, X.render_layout(layout, _explorer_data(server))
        except X.ExplorerError as e:
            return 409, {'error': 'saved layout failed validation: %s' % e}
    if path == '/api/v2/facts':
        dev = (q.get('device') or [''])[0]
        d = next((x for x in snap['devices'] if x['key'] == dev), None)
        if d is None:
            return 404, {'error': 'Unknown device'}
        # observed_at is the time of the observation whose value is returned, never the device's last_seen.
        source = (q.get('source') or [None])[0]
        if source is None:
            facts = [EvidenceFact(dev, name, f['value'], tuple(f['sources']), f.get('observed_at') or '', bool(f['verified']))
                     for name, f in sorted(d.get('facts', {}).items())]
        else:
            # Source-specific view: only what this one source reported, with its own value and time (no aggregation).
            reg = server.fabric_registry
            if reg is None or dev not in reg.devices:
                return 409, {'error': 'Graph changed during the read; run discovery again'}
            facts = [EvidenceFact(dev, name, o.value, (o.source,), o.observed_at, bool(o.verified))
                     for name, by_src in sorted(reg.devices[dev]['observations'].items()) for o in [by_src.get(source)] if o is not None]
        return 200, {'device': dev, 'facts': [to_json(f) for f in facts]}
    if path == '/api/v2/hardware/facts':
        dev = (q.get('device') or [None])[0]
        return 200, _hardware_facts(server, only=dev)
    if path == '/api/v2/permissions/state':
        from ..fabric import permissions as P
        dev = (q.get('device') or [None])[0]
        devices = [d for d in snap['devices'] if dev in (None, d['key'])]
        if dev is not None and not devices:
            return 404, {'error': 'Unknown device'}
        out = []
        for d in devices:
            if d.get('category') not in ('phone', 'tv', 'watch', 'android', 'tablet'):
                out.append({'key': d['key'], 'supported': False, 'note': 'android only in v1'})
                continue
            runner = _hardware_runner(server, d['key'])
            if runner is None:
                out.append({'key': d['key'], 'supported': False, 'note': 'no shell runner for that device'})
                continue
            sdk = _perm_sdk(runner)
            out.append({'key': d['key'], 'category': d.get('category'), 'label': d.get('label', d['key']),
                        'supported': True, 'sdk': sdk, 'states': P.verify_all(runner, sdk=sdk)})
        return 200, {'devices': out}
    return 404, {'error': 'Not found'}


def voice(server, path, body):
    from ..ai import voice_intent, voice_stt

    # ------------------------------------------------------------------
    # VoiceAI Oracle: STT + LLM answer → glasses HUD in one round-trip
    # Accepts: {"audio_b64": "<pcm16 base64>", "language": "fr"|"en"}
    #       OR {"transcript": "<already-transcribed text>"}
    # Returns: {"query_class", "answer", "latency_ms", "source", "transcript"}
    # ------------------------------------------------------------------
    if path == '/api/v2/voice/oracle':
        from ..ai import oracle as Oracle
        import base64, binascii
        transcript = None

        if 'transcript' in body and isinstance(body['transcript'], str):
            # Fast path: phone already did STT, skip local STT
            transcript = body['transcript'][:400]
        elif 'audio_b64' in body and isinstance(body.get('audio_b64'), str):
            # Full path: decode PCM and run local STT first
            try:
                pcm = base64.b64decode(body['audio_b64'], validate=True)
            except (binascii.Error, ValueError):
                return 400, {'error': 'invalid audio_b64'}
            from ..ai import stt_local
            try:
                if not stt_local.available():
                    raise voice_stt.STTBlocked('local STT not installed')
                result = stt_local.transcribe_pcm(bytes(pcm), body.get('language', 'fr'))
                transcript = result.get('transcript', '')
            except voice_stt.STTBlocked as e:
                return 409, {'error': str(e), 'hint': 'pass transcript directly'}
            except Exception as e:
                return 503, {'error': f'STT failed: {type(e).__name__}'}
        else:
            return 400, {'error': 'audio_b64 or transcript required'}

        if not transcript or not transcript.strip():
            return 200, {'query_class': 'GENERAL', 'answer': '', 'latency_ms': 0,
                         'source': 'empty', 'transcript': ''}

        mic_source = body.get('mic_source') if isinstance(body.get('mic_source'), str) else 'phone_mic'
        if body.get('partial') is True:
            # Speculative web pre-fetch + fast live transcript preview without running LLM
            Oracle.prefetch_web(transcript)
            pushed = Oracle.push_oracle_to_hud(
                server, {'transcript': transcript}, mic_source=mic_source, partial=True
            )
            return 200, {'status': 'listening', 'transcript': transcript,
                         'mic_source': mic_source, 'hud_pushed': pushed}

        answer_data = Oracle.oracle_answer(transcript)
        answer_data['mic_source'] = mic_source
        answer_data['hud_pushed'] = Oracle.push_oracle_to_hud(
            server, answer_data, mic_source=mic_source, partial=False
        )
        bridge = getattr(server, 'crowpanel_bridge', None)
        if bridge is not None and answer_data.get('answer'):
            try:
                bridge.push_reply(answer_data['answer'], sync_hub=False)
            except Exception:
                pass
        return 200, answer_data

    if path == '/api/v2/voice/intent':
        if set(body) - {'text', 'lang', 'session_id', 'reset_context'} or 'text' not in body:
            return 400, {'error': 'text plus optional lang, session_id, reset_context'}
        from ..runtime import conversation_context as CC
        hint = body.get('lang')
        hint = hint if hint in ('fr', 'en') else None
        snap = server.fabric_snapshot or {'devices': []}
        raw_devs = snap.get('devices')
        snap_devs = list(raw_devs.values()) if isinstance(raw_devs, dict) else list(raw_devs or ())
        store = CC.for_server(server)
        sid = body.get('session_id') or CC.DEFAULT_SESSION_ID
        if body.get('reset_context'):
            store.clear(sid)
        active = (store.summary(sid) or {}).get('active')
        prior_device = (
            {'key': active['device_key'], 'category': active.get('category'), 'label': active.get('label')}
            if isinstance(active, dict) and active.get('device_key')
            else None
        )
        res = voice_intent.compile_intent(
            body['text'],
            [{'key': d['key'], 'category': d['category'], 'label': d.get('label'), 'room': d.get('room')}
             for d in snap_devs if isinstance(d, dict) and d.get('key')],
            lang_hint=hint,
            prior_device=prior_device,
        )
        if isinstance(res, dict):
            if res.get('outcome') == 'resolved' and res.get('device_key'):
                dev = next((d for d in snap_devs if isinstance(d, dict) and d.get('key') == res['device_key']), None)
                if dev is not None:
                    try:
                        store.record_resolved(
                            sid,
                            None,
                            [CC.extract_device_record(dev, skill_id=res.get('primitive_id') or '')],
                        )
                    except Exception:
                        pass
            res.setdefault('session_id', sid)
        return 200, res
    if set(body) - {'audio_b64', 'language'} or not isinstance(body.get('audio_b64'), str):
        return 400, {'error': 'audio_b64 required'}
    import base64, binascii
    try:
        pcm = base64.b64decode(body['audio_b64'], validate=True)
    except (binascii.Error, ValueError):
        return 400, {'error': 'invalid audio'}
    # Local-only: on-device STT costs nothing and keeps audio home. There is no cloud STT.
    from ..ai import stt_local
    try:
        if not stt_local.available():
            raise voice_stt.STTBlocked('local STT model not installed on this PC')
        try:
            return 200, stt_local.transcribe_pcm(bytes(pcm), body.get('language', 'fr'))
        except voice_stt.STTBlocked:
            raise
        except Exception as e:
            raise OSError(f'local STT failed ({type(e).__name__})') from e
    except voice_stt.STTBlocked as e:
        return 409, {'error': str(e), 'fallback': 'type the command instead'}
    except OSError as e:
        return 503, {'error': f'local STT unavailable ({type(e).__name__})', 'fallback': 'type the command instead'}


def agent_key():
    """The agent pre-shared key (OS vault entry windows-bridge-psk, else OPENBRIDGE_WINDOWS_PSK), read on demand."""
    import os
    try:
        from ..fabric.credential_vault import Vault
        key = Vault().get('windows-bridge-psk')
    except Exception:
        key = None
    return key or os.environ.get('OPENBRIDGE_WINDOWS_PSK') or None


def install_portal_state(server, qr=False):
    portal = getattr(server, 'install_portal', None)
    if portal is None:
        return {'running': False, 'url': None, 'visits': []}
    return portal.state(qr=qr)


def install_portal(server, body):
    """Start or stop the LAN install page (src/fabric/install_portal.py). Owner-only: the local UI's CSRF token."""
    from ..fabric.install_portal import DEFAULT_MINUTES, MAX_MINUTES, InstallPortal
    from ..fabric.mdns import default_scope, lan_interface_ip
    if set(body) - {'minutes', 'stop', 'approve', 'refuse'}:
        return 400, {'error': 'Unexpected fields'}
    old = getattr(server, 'install_portal', None)
    for field, ok in (('approve', True), ('refuse', False)):
        if field in body:
            if not isinstance(body[field], str) or not old or not old.running():
                return 400, {'error': f'{field} needs the id of a pending request on a running install page'}
            if old.decide(body[field], ok) is None:
                return 409, {'error': 'That request is no longer pending' + ('' if not ok or old._psk() else
                                                                             ' (or this PC has no agent key)')}
            return 200, old.state(qr=True)
    if body.get('stop') is True:
        if old:
            old.stop()
        return 200, {'running': False, 'url': None, 'visits': old.visit_list() if old else []}
    minutes = body.get('minutes', DEFAULT_MINUTES)
    if not isinstance(minutes, int) or isinstance(minutes, bool) or not 1 <= minutes <= MAX_MINUTES:
        return 400, {'error': f'minutes must be a whole number from 1 to {MAX_MINUTES}'}
    if old and old.running():
        return 200, old.state(qr=True)
    ip = lan_interface_ip(default_scope())
    if not ip:
        return 409, {'error': 'No private LAN interface found on this PC'}
    try:
        server.install_portal = InstallPortal(ip, server.companion_apk, getattr(server, 'agent_dir', None) or 'artifacts/agent',
                                              minutes=minutes, psk_provider=agent_key,
                                              agent_listening=getattr(server, 'windows_bridge', None) is not None).start()
    except (ValueError, OSError) as e:
        return 409, {'error': f'Cannot open the install page: {type(e).__name__}'}
    return 200, server.install_portal.state(qr=True)


def apk_portal(server, body):
    from ..fabric.apk_portal import ApkPortal
    from ..fabric import agent_matrix
    from ..fabric.mdns import default_scope, lan_interface_ip
    if set(body) - {'minutes', 'stop', 'artifact'}:
        return 400, {'error': 'Unexpected fields'}
    old = getattr(server, 'apk_portal', None)
    if body.get('stop') is True:
        if old:
            old.stop()
        return 200, {'running': False}
    if old and old.running():
        return 200, old.state()
    artifact_id = body.get('artifact')
    serve_path, filename, content_type, url_path = server.companion_apk, None, None, None
    if artifact_id is not None:
        if not isinstance(artifact_id, str):
            return 400, {'error': 'artifact must be an entry id'}
        agent_dir = getattr(server, 'agent_dir', None) or 'artifacts/agent'
        hit = next((m for m in agent_matrix.matrix_status(server.companion_apk, agent_dir)
                    if m['id'] == artifact_id), None)
        if hit is None:
            return 400, {'error': f'Unknown artifact: {artifact_id[:32]}'}
        if 'path' not in hit:
            return 409, {'error': hit['reason']}
        serve_path, filename, content_type = hit['path'], hit['filename'], hit['content_type']
        url_path = '/' + hit['filename']
    ip = lan_interface_ip(default_scope())
    if not ip:
        return 409, {'error': 'No private LAN interface found on this PC'}
    try:
        server.apk_portal = ApkPortal(serve_path, ip, body.get('minutes', 10), filename=filename,
                                      content_type=content_type, url_path=url_path).start()
    except FileNotFoundError as e:
        if artifact_id is not None:
            return 409, {'error': str(e)}
        return 409, {'error': 'Companion APK not built on this PC (python -m dev.build_companion)'}
    except (ValueError, OSError) as e:
        return 409, {'error': f'Cannot open the LAN download: {type(e).__name__}'}
    return 200, server.apk_portal.state() | {'artifact': artifact_id}


def workflows(server):
    if getattr(server, 'v4_workflows', None) is None:
        from ..substrate.workflow import Workflows
        server.v4_workflows = Workflows(substrate(server))
    return server.v4_workflows


def _idem_seen(server):
    seen = getattr(server, 'http_idem_keys', None)
    if seen is None:
        with _HTTP_IDEM_INIT_LOCK:
            seen = getattr(server, 'http_idem_keys', None)
            if seen is None:
                seen = server.http_idem_keys = {}
                server.http_idem_lock = threading.Lock()
    return seen


def _idem_begin(server, key, fingerprint=None):
    """Claim an idempotency key: None when this call owns it, else (status, body).

    A DONE key bound to a different fingerprint is INVOCATION_ID_REUSED (the
    caller's request was never handled), not DUPLICATE_REQUEST (mirrors routing)."""
    import time as _t
    from ..runtime.state_store import StateStore, StateError
    store = StateStore.for_server(server)
    if store is not None:
        try:
            claimed, row = store.claim_invocation('http-v2', key, _t.time())
        except StateError as e:
            return {'status': 503, 'body': {'error': '%s: %s' % (e.code, e)}}
        if claimed:
            return None
        if row['state'] == 'DONE':
            if fingerprint is not None and row.get('fingerprint') is not None and row['fingerprint'] != fingerprint:
                return {'status': 409, 'body': {'error': 'INVOCATION_ID_REUSED: this idempotency_key was already used for a different request; use a fresh key'}}
            return {'status': 409, 'body': {'error': 'DUPLICATE_REQUEST: this idempotency_key was already handled'}}
        return {'status': 409, 'body': {'error': 'UNCERTAIN_OUTCOME: this idempotency_key is already running elsewhere or was interrupted; use a fresh key'}}
    seen = _idem_seen(server)
    with server.http_idem_lock:
        now = _t.monotonic()
        for k in [k for k, v in seen.items() if v[0] == 'DONE' and now - v[1] > 600]:
            del seen[k]
        prior = seen.get(key, (None, 0, None))
        if prior[0] == 'DONE':
            if fingerprint is not None and prior[2] is not None and prior[2] != fingerprint:
                return {'status': 409, 'body': {'error': 'INVOCATION_ID_REUSED: this idempotency_key was already used for a different request; use a fresh key'}}
            return {'status': 409, 'body': {'error': 'DUPLICATE_REQUEST: this idempotency_key was already handled'}}
        if prior[0] == 'EXECUTING':
            return {'status': 409, 'body': {'error': 'UNCERTAIN_OUTCOME: this idempotency_key is already running; use a fresh key'}}
        if len(seen) >= 4096:
            victim = next((k for k, v in seen.items() if v[0] == 'DONE'), None)
            if victim is None:
                return {'status': 503, 'body': {'error': 'STATE_JOURNAL_FULL: idempotency cache is full of running keys'}}
            del seen[victim]
        seen[key] = ('EXECUTING', now, fingerprint)
        return None


def _idem_fingerprint(primitive_id, device_key, params):
    import hashlib
    import json as _json
    canon = _json.dumps({'primitive': primitive_id, 'device': device_key, 'params': params},
                        sort_keys=True, default=str, separators=(',', ':'))
    return hashlib.sha256(canon.encode()).hexdigest()


def _idem_finish(server, key, fingerprint):
    from ..runtime.state_store import StateStore, StateError
    import time as _t
    store = StateStore.for_server(server)
    if store is not None:
        try:
            store.finish_invocation('http-v2', key, fingerprint, _t.time())
        except StateError:
            pass   # leftover EXECUTING fails closed: retries refuse as uncertain, never re-dispatch
        return
    with server.http_idem_lock:
        _idem_seen(server)[key] = ('DONE', _t.monotonic(), fingerprint)


def _perm_sdk(runner):
    try:
        return int((runner('getprop', 'ro.build.version.sdk') or '').strip())
    except Exception:
        return None


def post(server, path, body):
    if path.startswith('/api/v2/ai/providers'):
        return ai_providers(path, body if body is not None else {})
    if path in ('/api/v2/permissions/open', '/api/v2/permissions/recheck') and isinstance(body, dict):
        from ..fabric import permissions as P
        if server.fabric_snapshot is None:
            return 409, {'error': 'No graph yet; execute bounded_discovery first'}
        key = body.get('device', '')
        d = next((x for x in server.fabric_snapshot['devices'] if x['key'] == key), None)
        if d is None:
            return 404, {'error': 'Unknown device'}
        entry = next((e for e in P.CATALOG if e['id'] == body.get('permission', '')), None)
        if entry is None:
            return 400, {'error': 'unknown permission'}
        runner = _hardware_runner(server, key)
        if runner is None:
            return 409, {'error': 'no shell runner for that device'}
        if path == '/api/v2/permissions/recheck':
            return 200, P.verify_one(runner, entry['id'], sdk=_perm_sdk(runner))
        if body.get('consent') is not True:
            return 400, {'error': 'consent: true is required'}
        argv = P.grant_command(entry, P.COMPANION_PKG) or P.intent_command(entry, P.COMPANION_PKG)
        if argv is None:
            return 400, {'error': 'no open action for this permission (in-app only)'}
        try:
            text = runner(*argv)
        except Exception as e:
            return 409, {'error': 'command failed: %s' % e}
        return 200, {'argv': argv, 'output': (text or '')[:500]}
    if path in ('/api/v2/hardware/rank', '/api/v2/hardware/bench') and isinstance(body, dict):
        from ..fabric import hardware_intel as H
        if server.fabric_snapshot is None:
            return 409, {'error': 'No graph yet; execute bounded_discovery first'}
        if path == '/api/v2/hardware/rank':
            try:
                devs = _hardware_facts(server)['devices']
                if isinstance(body.get('devices'), list):
                    want = set(body['devices'])
                    devs = [d for d in devs if d['key'] in want]
                return 200, H.rank(body.get('task', ''), devs, relays=_hardware_relays(server))
            except H.HardwareError as e:
                return 400, {'error': str(e)}
        if body.get('consent') is not True:
            return 400, {'error': 'consent: true is required (benchmarks consume resources)'}
        kind = body.get('kind', '')
        kw = {}
        if kind == 'cpu_loop' and body.get('iterations') is not None:
            kw['iterations'] = body.get('iterations')
        if kind == 'disk_write' and body.get('megabytes') is not None:
            kw['megabytes'] = body.get('megabytes')
        if kind == 'device_rtt':
            if body.get('attempts') is not None:
                kw['attempts'] = body.get('attempts')
            runner = _hardware_runner(server, body.get('device', ''))
            if runner is None:
                return 409, {'error': 'no shell runner for that device'}
            kw['runner'] = runner
        try:
            return 200, H.microbench(kind, consent=True, **kw)
        except H.HardwareError as e:
            return 400, {'error': str(e)}
    if path in ('/api/v2/orchestration/run', '/api/v2/orchestration/approve', '/api/v2/orchestration/cancel') and isinstance(body, dict):
        import secrets as _secrets
        from ..runtime import workflows as W
        from ..runtime.state_store import StateStore
        store = StateStore.for_server(server)
        if store is None:
            return 409, {'error': 'no state store on this server'}
        journal = W.StateStoreJournal(store)
        try:
            if path == '/api/v2/orchestration/run':
                wid = body.get('workflow_id') or ('wf-' + _secrets.token_hex(6))
                return 200, W.run(body, router(server), journal, wid)
            if path == '/api/v2/orchestration/approve':
                if not isinstance(body.get('consent'), bool):
                    return 400, {'error': 'consent must be an explicit boolean (true approves, false denies)'}
                return 200, W.approve(str(body.get('workflow_id', '')), str(body.get('step_id', '')),
                                      body['consent'], router(server), journal)
            return 200, W.cancel(str(body.get('workflow_id', '')), journal)
        except W.WorkflowError as e:
            return 400, {'error': str(e)}
    if path == '/api/v2/composer/compose' and isinstance(body, dict):
        # Dry run: deterministic allow/refuse per step, no dispatch, no consent needed.
        from ..runtime import composer as comp
        snap = getattr(server, 'fabric_snapshot', None) or {}
        devices = snap.get('devices', []) if isinstance(snap, dict) else []
        try:
            if not isinstance(body.get('proposal'), dict):
                raise comp.ComposerError('proposal must be an object with steps[1..8]')
            prop = comp.proposal_from_doc(body['proposal'])
            return 200, comp.compose(prop, devices, router(server))
        except comp.ComposerError as e:
            return 400, {'error': str(e)}
    if path == '/api/v2/companion_modules':
        from ..runtime import companion_modules as CM
        from ..fabric.relay import RelayError
        if body.get('consent') is not True or not isinstance(body.get('enabled'), bool):
            return 400, {'error': 'send {relay_id, module, enabled: true|false, consent: true}'}
        try:
            return 200, CM.set_module(server, str(body.get('relay_id', '')), str(body.get('module', '')), body['enabled'])
        except ValueError as e:
            return 400, {'error': str(e)}
        except RelayError as e:
            return 502, {'error': str(e)}
    if path.startswith('/api/v2/custom_ui/'):
        from ..runtime import custom_ui as UI
        handler = {'validate': UI.api_validate, 'import': UI.api_import, 'export': UI.api_export}.get(path.rsplit('/', 1)[1])
        if handler is None:
            return 404, {'error': 'unknown custom_ui route'}
        try:
            return 200, handler(server, body)
        except UI.CP.ProfileError as e:
            return e.status, {'error': str(e)}
        except OSError as e:
            return 409, {'error': f'Custom UI folder: {e.strerror or e}'}
    if path == '/api/v2/device_names':
        from ..runtime import device_names as DN
        try:
            return 200, DN.api_set(server, body)
        except DN.NameError_ as e:
            return e.status, {'error': str(e)}
        except Exception as e:  # noqa: BLE001 - state store errors
            return 409, {'error': str(e)}
    if path == '/api/v2/companion/update':
        from ..runtime import companion_update as CU
        try:
            return 202, CU.api_update(server, body)
        except CU.UpdateError as e:
            return e.status, {'error': str(e)}
    if path.startswith('/api/v2/control_profiles/'):
        from ..runtime import control_profiles as CP
        from ..runtime.remote_controls import RemoteControlError
        from ..fabric.relay import RelayError
        from ..runtime import custom_ui as UI
        handler = {'save': CP.save, 'delete': CP.delete, 'apply': CP.apply,
                   'capture': CP.capture, 'clear': CP.clear, 'generate': UI.generate,
                   'live': UI.api_live, 'device_edit': UI.api_device_edit}.get(path.rsplit('/', 1)[1])
        if handler is None:
            return 404, {'error': 'unknown control_profiles route'}
        try:
            return 200, handler(server, body)
        except CP.ProfileError as e:
            return e.status, {'error': str(e)}
        except RemoteControlError as e:
            return e.status, {'error': str(e)}
        except RelayError as e:
            return 502, {'error': str(e)}
    if path.startswith('/api/v2/dashboards/') and isinstance(body, dict):
        from ..runtime import dashboards as D
        from ..runtime.remote_controls import RemoteControlError
        from ..runtime.state_store import StateStore
        store = StateStore.for_server(server)
        if store is None:
            return 409, {'error': 'no state store on this server'}
        journal = D.DashStore(store)
        rc = remote_controls(server)
        try:
            if path == '/api/v2/dashboards/create':
                return 200, D.create(rc, str(body.get('relay_id', '')), str(body.get('area', '')),
                                     str(body.get('target', '')), body.get('consent'))
            if path == '/api/v2/dashboards/patch':
                return 200, D.patch(rc, str(body.get('relay_id', '')), body.get('add') or (),
                                    body.get('remove') or (), body.get('consent'))
            if path == '/api/v2/dashboards/save':
                journal.save(str(body.get('relay_id', '')), str(body.get('name', '')),
                             D.defs(rc, str(body.get('relay_id', ''))))
                return 200, {'saved': body.get('name')}
            if path == '/api/v2/dashboards/load':
                return 200, D.load(journal, rc, str(body.get('name', '')),
                                   body.get('relay_id') or None, body.get('consent'))
            if path == '/api/v2/dashboards/delete':
                journal.delete(str(body.get('name', '')))
                return 200, {'deleted': body.get('name')}
            if path == '/api/v2/dashboards/restore':
                return 200, {'restored': D.restore_on_reconnect(rc, journal,
                                                                str(body.get('relay_id', '')))}
            return 404, {'error': 'unknown dashboards route'}
        except D.DashboardError as e:
            return 400, {'error': str(e)}
        except RemoteControlError as e:
            return e.status, {'error': str(e)}
    if path.startswith('/api/v2/migrate/') and isinstance(body, dict):
        from ..runtime import migrate as M
        try:
            if path == '/api/v2/migrate/propose':
                return 200, M.propose(server, body.get('text'), source=body.get('source'),
                                      target=body.get('target'), match=body.get('match'))
            if path == '/api/v2/migrate/apply':
                return 200, M.apply(server, body.get('proposal'), body.get('consent'))
            if path == '/api/v2/migrate/rollback':
                return 200, M.rollback(server, body.get('receipt'), body.get('consent'))
            return 404, {'error': 'unknown migrate route'}
        except M.MigrationError as e:
            out = {'error': str(e)}
            if e.receipt is not None:
                out['receipt'] = e.receipt
            return e.status, out
    if path.startswith('/api/v2/route_intel/') and isinstance(body, dict):
        from ..fabric import route_intel as RI
        intel = _route_intel(server)
        if intel is None:
            return 409, {'error': 'no relay manager on this server'}
        down = body.get('down') or ()
        if not isinstance(down, (list, tuple)) or any(not isinstance(r, str) for r in down):
            return 400, {'error': 'down must be a list of relay ids'}
        capability = body.get('capability', RI.CAPABILITY)
        if not isinstance(capability, str) or not capability:
            return 400, {'error': 'capability must be a non-empty string'}
        try:
            if path == '/api/v2/route_intel/dispatch':
                op = body.get('op', 'get_status')
                params = body.get('params')
                relay_id = body.get('relay_id')
                if not isinstance(op, str) or not op:
                    return 400, {'error': 'op must be a non-empty string'}
                if op not in RI.READ_OPS and body.get('consent') is not True:
                    return 403, {'error': 'mutating route_intel op %r needs consent: true' % op}
                if params is not None and not isinstance(params, dict):
                    return 400, {'error': 'params must be an object'}
                if relay_id is not None and not isinstance(relay_id, str):
                    return 400, {'error': 'relay_id must be a string'}
                return 200, _ri_record(intel.dispatch(
                    body.get('target', ''), op, params=params, capability=capability,
                    down=down, relay_id=relay_id))
            if path == '/api/v2/route_intel/failover':
                target = body.get('target')
                if target is not None and not isinstance(target, str):
                    return 400, {'error': 'target must be a string'}
                return 200, _ri_record(intel.failover(
                    _ri_record_from(body.get('record')), target=target,
                    capability=capability, down=down))
            if path == '/api/v2/route_intel/simulate_loss':
                lost = body.get('lost_relay', '')
                if not isinstance(lost, str) or not lost:
                    return 400, {'error': 'lost_relay must be a non-empty string'}
                sim = intel.simulate_loss(body.get('target', ''), lost,
                                          capability=capability, down=down)
                return 200, {'target': sim.target, 'lost': _ri_route(sim.lost),
                             'alternate': _ri_route(sim.alternate),
                             'remaining': [_ri_route(r) for r in sim.remaining]}
            return 404, {'error': 'unknown route_intel route'}
        except RI.UncertainOutcome as e:
            return 409, {'error': str(e)}
        except ValueError as e:
            return 400, {'error': str(e)}
    if path == '/api/v2/diagnose' and isinstance(body, dict):
        # Owner why-questions over an observed-facts bundle (src/fabric/diagnostics.py).
        # Deliberately distinct from src/runtime/diagnostics.py (per-device fact
        # readers feeding primitives): this layer consumes observed facts and answers
        # questions; it never touches devices. Deterministic mode: the stub proposer
        # quotes findings verbatim, so the explanation holds observed values only.
        from ..fabric import diagnostics as FD
        try:
            report = FD.diagnose(body.get('question', ''), body.get('bundle', {}),
                                 FD.DeterministicStubProposer(), device=body.get('device'))
        except FD.DiagnosticError as e:
            return 400, {'error': str(e)}
        return 200, dict(report, mode='deterministic')
    if path.startswith('/api/v2/transplant/') and isinstance(body, dict):
        from ..forge import transplant as T
        if path == '/api/v2/transplant/run':
            if body.get('consent') is not True:
                return 409, {'error': 'OWNER_CONSENT_REQUIRED'}
            companions = body.get('companions')
            links = body.get('links')
            primitive_ids = body.get('primitive_ids')
            manifest = body.get('manifest')
            model_run = body.get('model_run')
            facts_required = body.get('facts_required')
            expires_at = body.get('expires_at')
            grants = body.get('required_grants', ['observe', 'read'])
            if (not isinstance(companions, dict) or not companions
                    or any(not isinstance(c, dict) for c in companions.values())):
                return 400, {'error': 'companions must be a non-empty object of objects'}
            if not isinstance(links, list) or any(not isinstance(l, dict) for l in links):
                return 400, {'error': 'links must be a list of objects'}
            schemas = body.get('schemas')
            sources = body.get('sources')
            required = body.get('required')
            if schemas is not None and (not isinstance(schemas, dict)
                    or any(not isinstance(v, dict) for v in schemas.values())):
                return 400, {'error': 'schemas must be an object of objects'}
            if sources is not None and (not isinstance(sources, list)
                    or any(not isinstance(s, str) for s in sources)):
                return 400, {'error': 'sources must be a list of strings'}
            if required is not None and (not isinstance(required, dict)
                    or any(not isinstance(v, list) for v in required.values())):
                return 400, {'error': 'required must be an object of lists'}
            for key in ('source_capability_id', 'target_id', 'intent', 'target_category', 'title'):
                if not isinstance(body.get(key), str) or not body.get(key):
                    return 400, {'error': '%s must be a non-empty string' % key}
            if not isinstance(primitive_ids, (list, tuple)) or not primitive_ids \
                    or any(not isinstance(p, str) for p in primitive_ids):
                return 400, {'error': 'primitive_ids must be a non-empty list of strings'}
            if not isinstance(manifest, dict):
                return 400, {'error': 'manifest must be an object'}
            if (not isinstance(model_run, dict) or not model_run.get('model')
                    or not model_run.get('run_id')):
                return 400, {'error': 'model_run must carry model and run_id'}
            if not isinstance(facts_required, list):
                return 400, {'error': 'facts_required must be a list'}
            if not isinstance(expires_at, (int, float)) or isinstance(expires_at, bool):
                return 400, {'error': 'expires_at must be a number'}
            if not isinstance(grants, (list, tuple)) or any(not isinstance(g, str) for g in grants):
                return 400, {'error': 'required_grants must be a list of strings'}
            # Deterministic proposal (stub, surfaced in the report), real simulated-only
            # dispatcher; no substrate: transplant companions are simulated-only and not
            # registry devices, so kernel compile cannot bind them (module reports 'skipped').
            svc = T.TransplantService(dict(companions), list(links),
                                      T.DeterministicStubProposer(),
                                      T.SimulatedDispatcher(), substrate=None)
            try:
                out = svc.transplant(
                    body['source_capability_id'], body['target_id'], body['intent'],
                    body.get('bundle', {}), list(primitive_ids), manifest, model_run,
                    body['title'], facts_required, expires_at, body['target_category'],
                    required_grants=list(grants), schemas=schemas,
                    sources=sources, required=required,
                    consent=True)
            except T.TransplantError as e:
                return 400, {'error': str(e)}
            except ValueError as e:
                return 400, {'error': str(e)}
            public = _transplant_claim(server)
            with _TRANSPLANT_LOCK:
                server.transplant_runs[public] = {'svc': svc, 'tid': out['transplant_id']}
            return 200, dict(out, transplant_id=public)
        held = _transplant_hold(server, body.get('transplant_id', ''))
        if held is None:
            return 404, {'error': 'unknown transplant'}
        try:
            if path == '/api/v2/transplant/revoke':
                return 200, dict(held['svc'].revoke(held['tid']),
                                 transplant_id=body['transplant_id'])
            if path == '/api/v2/transplant/report':
                return 200, {'transplant_id': body['transplant_id'],
                             'report': held['svc'].report(held['tid'])}
            if path == '/api/v2/transplant/get':
                return 200, dict(held['svc'].get(held['tid']),
                                 transplant_id=body['transplant_id'])
            return 404, {'error': 'unknown transplant route'}
        except T.TransplantError as e:
            return (404 if str(e) == 'UNKNOWN_TRANSPLANT' else 400), {'error': str(e)}
    if path.startswith('/api/v2/workflows/') and isinstance(body, dict):
        from ..substrate.kernel import SubstrateError
        w = workflows(server)
        try:
            if path == '/api/v2/workflows/grant':           # owner path only (CSRF + Origin enforced by the server)
                return 200, {'wgrant': w.issue_grant(body.get('workflow'), body.get('bindings'), body.get('consent'), body.get('ttl_s', 900))}
            if path == '/api/v2/workflows/revoke':
                w.revoke(str(body.get('wgrant_id', '')))
                return 200, {'revoked': body.get('wgrant_id')}
            if path == '/api/v2/workflows/run':
                return 200, w.run(body.get('workflow'), body.get('wgrant'), body.get('bindings'), body.get('operation_id'))
        except SubstrateError as e:
            return e.status, dict({'error': str(e), 'code': e.code}, **e.extra)
    if path.startswith('/api/v2/manifests/') and isinstance(body, dict):
        from ..substrate.kernel import SubstrateError
        s = substrate(server)
        try:
            if path == '/api/v2/manifests/compile':          # dry run: no side effect, no grant
                c = s.compile(body.get('manifest'), body.get('facts') or [], body.get('inputs'))
                return 200, {k: v for k, v in c.items() if k != 'device_key'}
            if path == '/api/v2/manifests/grant':            # owner path only (CSRF + Origin enforced by the server)
                g, c = s.issue_grant(body.get('manifest'), body.get('facts') or [], body.get('consent'), body.get('max_uses', 1), body.get('ttl_s', 900))
                return 200, {'grant': g, 'manifest_hash': c['manifest_hash'], 'permissions': c['permissions'], 'effects': c['effects']}
            if path == '/api/v2/manifests/revoke':
                s.revoke(str(body.get('grant_id', '')))
                return 200, {'revoked': body.get('grant_id')}
            if path == '/api/v2/manifests/ui_install':
                return 200, s.install_ui_plan(body)
            if path == '/api/v2/manifests/invoke':
                return 200, s.invoke(body.get('manifest'), body.get('grant'), body.get('facts') or [], body.get('request') or {})
        except SubstrateError as e:
            return e.status, dict({'error': str(e), 'code': e.code}, **e.extra)
    if path == '/api/v2/command/context/reset':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        if set(body) - {'session_id'}:
            return 400, {'error': 'unexpected fields: %s' % ', '.join(sorted(set(body) - {'session_id'}))}
        sid = body.get('session_id')
        if sid is not None and not isinstance(sid, str):
            return 400, {'error': 'session_id must be a string'}
        from ..runtime import command as cmd
        try:
            return 200, cmd.reset_context(server, session_id=sid or 'default')
        except cmd.CommandError as e:
            return e.status, {'error': str(e)}
    if path in ('/api/v2/command/parse', '/api/v2/command/approve', '/api/v2/command/execute') and isinstance(body, dict):
        import inspect
        from ..runtime import command as cmd
        try:
            if path == '/api/v2/command/parse':
                return 200, cmd.parse_request(server, body)
            sid = body.get('session_id') or 'default'
            if path == '/api/v2/command/approve':
                params = inspect.signature(cmd.approve).parameters
                if 'session_id' in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
                    return 200, cmd.approve(server, body.get('intent'), session_id=sid)
                return 200, cmd.approve(server, body.get('intent'))
            params = inspect.signature(cmd.execute).parameters
            if 'session_id' in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
                return 200, cmd.execute(server, body.get('intent'), body.get('consent', False),
                                        body.get('preview'), session_id=sid)
            return 200, cmd.execute(server, body.get('intent'), body.get('consent', False),
                                    body.get('preview'))
        except cmd.CommandError as e:
            return e.status, {'error': str(e)}
    if path == '/api/v2/remote_controls':
        from ..runtime.remote_controls import RemoteControlError
        from ..fabric.relay import RelayError
        try:
            return 200, remote_controls(server).set_controls(body)
        except RemoteControlError as e:
            return e.status, {'error': str(e)}
        except RelayError as e:
            return 409, {'error': str(e)}
    if path == '/api/v2/remote_controls/skills':
        from ..runtime.remote_controls import RemoteControlError
        from ..fabric.relay import RelayError
        try:
            return 200, remote_controls(server).set_skill_controls(body)
        except RemoteControlError as e:
            return e.status, {'error': str(e)}
        except RelayError as e:
            return 409, {'error': str(e)}
    if path == '/api/v2/engo_watch_controls' and isinstance(body, dict):
        from ..glasses import watch_controls as WC
        from ..runtime.remote_controls import RemoteControlError
        from ..fabric.relay import RelayError
        if set(body) - {'action', 'page', 'relay_id', 'lang', 'consent'} or body.get('consent') is not True:
            return 400, {'error': 'consent: true is required; allowed fields: action, page, relay_id, lang'}
        action = str(body.get('action') or 'show')
        if action not in ('show', 'hide', 'toggle', 'switch_page'):
            return 400, {'error': 'action must be show|hide|toggle|switch_page'}
        page = str(body.get('page') or 'main')
        if page not in WC.PAGE_IDS:
            return 400, {'error': f'page must be one of {WC.PAGE_IDS}'}
        try:
            if action == 'hide':
                return 200, WC.hide_watch_controls(server, relay_id=body.get('relay_id'))
            if action == 'toggle':
                det = WC.detect_watches(server)
                if not det['paired_watches']:
                    raise LookupError('No Wear OS watch paired')
                rid = body.get('relay_id') or det['paired_watches'][0]['relay_id']
                cur = (getattr(server, '_engo_watch_pages', None) or {}).get(rid)
                if cur and 'page' not in body:
                    return 200, WC.hide_watch_controls(server, relay_id=rid)
                return 200, WC.show_watch_controls(server, relay_id=rid, page=page, lang=body.get('lang'))
            return 200, WC.show_watch_controls(server, relay_id=body.get('relay_id'), page=page, lang=body.get('lang'))
        except LookupError as e:
            return 404, {'error': str(e)}
        except RemoteControlError as e:
            return e.status, {'error': str(e)}
        except RelayError as e:
            return 409, {'error': str(e)}
    if path == '/api/v2/remote_controls/invoke':
        from ..runtime.remote_controls import RemoteControlError
        try:
            if not isinstance(body, dict) or body.get('consent') is not True:
                return 400, {'error': 'relay_id, control_id and consent: true are required'}
            return 200, remote_controls(server).invoke_now(body.get('relay_id'), body.get('control_id'))
        except RemoteControlError as e:
            return e.status, {'error': str(e)}
    if path == '/api/v2/remote_controls/full_control':
        from ..runtime.remote_controls import RemoteControlError
        try:
            if not isinstance(body, dict) or not isinstance(body.get('blocked'), bool) or body.get('consent') is not True:
                return 400, {'error': 'relay_id, blocked: bool and consent: true are required'}
            return 200, remote_controls(server).set_full_control_block(body.get('relay_id'), body.get('blocked'))
        except RemoteControlError as e:
            return e.status, {'error': str(e)}
    if path in ('/api/v2/skill_policy', '/api/v2/skill_arm', '/api/v2/skill_invoke') and isinstance(body, dict):
        from ..runtime.routing import RouteError
        r = router(server)
        try:
            out = {'/api/v2/skill_policy': r.set_policy, '/api/v2/skill_arm': r.arm, '/api/v2/skill_invoke': r.invoke}[path](body)
        except RouteError as e:
            return e.status, {'error': str(e), 'code': e.code}
        return (409 if isinstance(out, dict) and out.get('state') == 'BLOCKED' else 200), out
    if path in ('/api/v2/capabilities/layouts', '/api/v2/capabilities/followup') and isinstance(body, dict):
        import secrets
        from ..fabric import capability_explorer as X
        store = _explorer_store(server)
        if store is None:
            return 409, {'error': 'no state store on this server'}
        if path == '/api/v2/capabilities/layouts':
            try:
                if body.get('draft'):
                    layout = X.draft_layout(_explorer_data(server), (body.get('name') or 'Untitled layout')[:80])
                else:
                    layout = X.validate_layout({'schema_version': 1, 'name': (body.get('name') or 'Untitled layout')[:80],
                                                'version': 1, 'origin': 'user', 'widgets': body.get('widgets', [])})
            except X.ExplorerError as e:
                return 400, {'error': str(e)}
            lid = 'lay-' + secrets.token_hex(4)
            layout = dict(layout, layout_id=lid)
            store.update_layouts(lambda m: m.__setitem__(lid, layout))
            return 200, {'layout_id': lid, 'version': 1, 'widgets': len(layout['widgets'])}
        lid = body.get('layout_id', '')
        saved = store.load().get('explorer_layouts', {}).get(lid)
        if saved is None:
            return 404, {'error': 'unknown layout'}
        if body.get('expected_version') is None:
            return 400, {'error': 'expected_version is required'}
        try:
            op, args = ((body.get('op'), body.get('args', {})) if body.get('op')
                        else X.parse_followup(body.get('text', '')))
            layout = X.followup(saved, op, args or {}, body.get('expected_version'),
                                explored=_explorer_data(server))
        except X.ExplorerError as e:
            if str(e) == 'VERSION_CONFLICT':
                return 409, {'error': 'layout changed; reload and retry'}
            return 400, {'error': str(e)}
        layout = dict(layout, layout_id=lid)
        store.update_layouts(lambda m: m.__setitem__(lid, layout))
        return 200, layout
    if path == '/api/v2/crowpanel/ask' and isinstance(body, dict):
        bridge = getattr(server, 'crowpanel_bridge', None)
        if bridge is None:
            return 503, {'error': 'CrowPanel bridge not enabled (--crowpanel-bridge)'}
        res = bridge.handle_ask(body)
        status = int(res.pop('_http_status', 200 if res.get('ok') else 400))
        return status, res
    if path == '/api/v2/crowpanel/execute' and isinstance(body, dict):
        bridge = getattr(server, 'crowpanel_bridge', None)
        if bridge is None:
            return 503, {'error': 'CrowPanel bridge not enabled (--crowpanel-bridge)'}
        res = bridge.handle_execute(body)
        return (200 if res.get('ok') else 400), res
    if path.startswith('/api/v2/audio/') and isinstance(body, dict):
        import threading
        from ..fabric import pc_audio as PA
        from ..fabric import relay as fabric_relay
        allowed_keys = {
            '/api/v2/audio/stream/stop': {'host', 'relay_id'},
            '/api/v2/audio/bt-scan': {'host', 'relay_id', 'seconds'},
            '/api/v2/audio/bt-connect': {'host', 'relay_id', 'address', 'name_hint', 'open_settings', 'use_cdm'},
            '/api/v2/audio/stream/start': {'host', 'relay_id', 'device_id', 'rate', 'channels', 'require_bt'},
        }.get(path)
        if allowed_keys is None:
            return 404, {'error': 'Operation unavailable'}
        extra = set(body) - allowed_keys
        if extra:
            return 400, {'error': f'Unexpected parameter(s): {", ".join(sorted(extra))}'}
        rid = body.get('relay_id')
        host = body.get('host')
        if (rid is not None and not isinstance(rid, str)) or (host is not None and not isinstance(host, str)):
            return 400, {'error': 'relay_id and host must be strings'}
        rkw = {'relay_id': rid, 'host': host}
        if getattr(server, 'relay_store', None) is not None:
            rkw['store'] = server.relay_store
        if getattr(server, 'relays', None) is not None:
            rkw['relays'] = server.relays

        lock = getattr(server, '_audio_bridge_lock', None)
        if lock is None:
            lock = threading.Lock()
            try:
                server._audio_bridge_lock = lock
            except Exception:
                pass

        if path == '/api/v2/audio/bt-scan':
            sec = body.get('seconds', 8)
            if isinstance(sec, bool) or not isinstance(sec, int) or not (1 <= sec <= 30):
                return 400, {'error': 'seconds must be an integer between 1 and 30'}
        elif path == '/api/v2/audio/bt-connect':
            for flag in ('open_settings', 'use_cdm'):
                if flag in body and not isinstance(body[flag], bool):
                    return 400, {'error': f'{flag} must be a boolean'}
            for sk in ('address', 'name_hint'):
                if body.get(sk) is not None and not isinstance(body[sk], str):
                    return 400, {'error': f'{sk} must be a string'}
        elif path == '/api/v2/audio/stream/start':
            rate = body.get('rate', PA.DEFAULT_RATE)
            channels = body.get('channels', PA.DEFAULT_CHANNELS)
            require_bt = body.get('require_bt', True)
            dev_id = body.get('device_id')
            if dev_id is not None and not isinstance(dev_id, str):
                return 400, {'error': 'device_id must be a string'}
            if isinstance(rate, bool) or not isinstance(rate, int) or rate not in (44100, 48000):
                return 400, {'error': 'rate must be 44100 or 48000'}
            if isinstance(channels, bool) or not isinstance(channels, int) or channels not in (1, 2):
                return 400, {'error': 'channels must be 1 or 2'}
            if not isinstance(require_bt, bool):
                return 400, {'error': 'require_bt must be a boolean'}

        try:
            if path == '/api/v2/audio/stream/stop':
                with lock:
                    active = getattr(server, 'audio_bridge', None)
                    if active is not None:
                        snap = active.stop()
                        server.audio_bridge = None
                        return 200, snap
                rctx = PA.resolve_audio_relay(**rkw)
                return 200, PA.relay_call(rctx, 'audio_stream_stop', {})
            rctx = PA.resolve_audio_relay(**rkw)
            if path == '/api/v2/audio/bt-scan':
                sec = body.get('seconds', 8)
                return 200, PA.relay_call(rctx, 'bt_audio_scan', {'seconds': sec}, timeout=float(sec) + 12.0)
            if path == '/api/v2/audio/bt-connect':
                p = {}
                if body.get('address'):
                    p['address'] = body['address'].upper()
                if body.get('name_hint'):
                    p['name_hint'] = body['name_hint']
                if 'open_settings' in body:
                    p['open_settings'] = body['open_settings']
                if 'use_cdm' in body:
                    p['use_cdm'] = body['use_cdm']
                return 200, PA.relay_call(rctx, 'bt_audio_connect', p, timeout=20.0)
            if path == '/api/v2/audio/stream/start':
                with lock:
                    active = getattr(server, 'audio_bridge', None)
                    if active is not None and active.running:
                        return 200, active.snapshot()
                    sess = PA.AudioBridgeSession(
                        rctx,
                        device_id=dev_id,
                        rate=rate,
                        channels=channels,
                        require_bt=require_bt,
                    )
                    try:
                        snap = sess.start()
                    except Exception:
                        try:
                            sess.stop()
                        except Exception:
                            pass
                        raise
                    server.audio_bridge = sess
                    return 200, snap
        except (PA.AudioBridgeError, fabric_relay.RelayError, ValueError, OSError) as exc:
            return 409, {'error': str(exc)}
    if path == '/api/v2/onboarding/apk-portal' and isinstance(body, dict):
        return apk_portal(server, body)
    if path == '/api/v2/onboarding/install-portal' and isinstance(body, dict):
        return install_portal(server, body)
    if path.startswith('/api/v2/voice/') and isinstance(body, dict):
        return voice(server, path, body)
    if path == '/api/v2/recovery/acknowledge' and isinstance(body, dict):
        from ..fabric.session import SessionError
        if set(body) - {'transaction_id', 'consent'} or not isinstance(body.get('transaction_id'), str) or body.get('consent') is not True:
            return 400, {'error': 'transaction_id and consent: true are required'}
        try:
            if not executor(server).acknowledge(body['transaction_id']):
                recovery = executor(server).recovery()
                if recovery.blocked_reason.startswith('STATE_'):
                    return 503, {'error': recovery.blocked_reason, 'recovery': to_json(recovery)}
                return 404, {'error': 'No unresolved transaction with this id'}
            return 200, to_json(executor(server).recovery())
        except SessionError as error:
            return 503, {'error': str(error)}
    if path == '/api/v2/pc/full-control' and isinstance(body, dict):
        from ..fabric import pc_consent as PC
        if set(body) - {'device_key', 'enable', 'confirm'} \
                or not isinstance(body.get('device_key'), str) \
                or not isinstance(body.get('enable'), bool):
            return 400, {'error': 'device_key, enable and (to enable) confirm:true are required'}
        ident = _pc_identity(server, body['device_key'])
        if ident is None:
            return 404, {'error': 'Unknown device'}
        store = getattr(server, 'pc_consent', None)
        if store is None:
            return 503, {'error': 'no consent store on this server'}
        try:
            store.set(ident, body['enable'], confirm=body.get('confirm') is True)
        except PC.ConsentError as e:
            return 400, {'error': str(e)}
        return 200, {'device_key': body['device_key'], 'enabled': store.allowed(ident)}
    if path in ('/api/v2/library/approve', '/api/v2/library/run', '/api/v2/library/enable',
                '/api/v2/library/remove') and isinstance(body, dict):
        from ..runtime.skill_library import SkillError
        if body.get('consent') is not True:
            return 400, {'error': 'consent: true is required'}
        svc = skill_service(server)
        try:
            if path == '/api/v2/library/approve':
                return 200, {'skill': svc.lib.approve(body.get('id', ''))}
            if path == '/api/v2/library/run':
                return 200, {'run': svc.lib.run(body.get('id', ''), actor='owner:app')}
            if path == '/api/v2/library/enable':
                if not isinstance(body.get('enabled'), bool):
                    return 400, {'error': 'id, enabled: bool and consent: true are required'}
                svc.lib.set_enabled(body.get('id', ''), body['enabled'])
                return 200, {'id': body.get('id', ''), 'enabled': body['enabled']}
            svc.lib.remove(body.get('id', ''))
            return 200, {'removed': body.get('id', '')}
        except SkillError as e:
            if str(e) == 'unknown skill':
                return 404, {'error': 'unknown skill'}
            return 400, {'error': str(e)}
    if path == '/api/v2/tuya/qr-start':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        if set(body) - {'user_code'}:
            return 400, {'error': 'unexpected fields: %s' % ', '.join(sorted(set(body) - {'user_code'}))}
        user_code = body.get('user_code')
        if not isinstance(user_code, str) or not user_code.strip():
            return 400, {'error': 'user_code is required'}
        clean_uc = user_code.strip()
        from ..adapters import tuya_qr
        try:
            res = tuya_qr.start_qr_session(clean_uc)
        except tuya_qr.MissingDependencyError as e:
            return 409, {'error': str(e), 'code': e.code}
        except ValueError as e:
            return 400, {'error': tuya_qr._redact(str(e), clean_uc)}
        except Exception as e:
            return 502, {'error': tuya_qr._redact(str(e), clean_uc)}
        out = {'ok': True}
        for k in ('session_id', 'qr_svg', 'expires_in_s', 'pairing_tip'):
            if k in res:
                out[k] = res[k]
        return 200, out
    if path == '/api/v2/tuya/qr-poll':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        if set(body) - {'session_id'}:
            return 400, {'error': 'unexpected fields: %s' % ', '.join(sorted(set(body) - {'session_id'}))}
        session_id = body.get('session_id')
        if not isinstance(session_id, str) or not session_id.strip():
            return 400, {'error': 'session_id is required'}
        from ..adapters import tuya_qr
        res = tuya_qr.poll_qr_session(session_id.strip())
        if not isinstance(res, dict):
            return 502, {'error': 'invalid poll response'}
        if res.get('status') == 'linked':
            server.tuya = None
            server.tuya_devices = None
        out = {'ok': res.get('status') in ('pending', 'linked')}
        for k in ('status', 'expires_in_s', 'count', 'pairing_tip', 'error'):
            if k in res:
                out[k] = res[k]
        if isinstance(res.get('devices'), list):
            out['devices'] = [
                {dk: dv for dk, dv in dev.items()
                 if dk not in ('local_key', 'localKey', 'access_token', 'user_code')}
                for dev in res['devices'] if isinstance(dev, dict)
            ]
        return 200, out
    if path == '/api/v2/windows-bridge/toggle':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        if set(body) - {'enabled', 'consent'}:
            return 400, {'error': 'unexpected fields: %s' % ', '.join(sorted(set(body) - {'enabled', 'consent'}))}
        if not isinstance(body.get('enabled'), bool):
            return 400, {'error': 'enabled must be a boolean'}
        if body.get('consent') is not True:
            return 403, {'error': 'explicit consent: true is required'}
        from .. import server as server_mod
        with _WINDOWS_BRIDGE_LOCK:
            if not body['enabled']:
                server_mod.stop_windows_bridge(server)
                return 200, {
                    'ok': True,
                    'enabled': False,
                    'psk_configured': bool(agent_key()),
                    'sealed': True,
                    'port': None,
                }
            existing = getattr(server, 'windows_bridge', None)
            if existing is not None:
                return 200, {
                    'ok': True,
                    'enabled': True,
                    'psk_configured': bool(agent_key()),
                    'sealed': bool(getattr(existing, 'require_sealed', True)),
                    'port': getattr(existing, 'port', 9876),
                }
            import inspect
            import secrets as _secrets
            from ..fabric.credential_vault import Vault
            psk = agent_key()
            if not psk:
                psk = _secrets.token_urlsafe(32)
                try:
                    Vault().set('windows-bridge-psk', psk)
                except Exception as e:
                    return 503, {'error': f'Cannot store bridge key in vault: {type(e).__name__}'}
            params = inspect.signature(server_mod.start_windows_bridge).parameters
            kw = {}
            if 'psk' in params:
                kw['psk'] = psk
            if 'force_sealed' in params:
                kw['force_sealed'] = True
            if 'require_sealed' in params:
                kw['require_sealed'] = True
            if 'bind_ip' in params and params['bind_ip'].default is inspect.Parameter.empty:
                from ..fabric.mdns import default_scope, lan_interface_ip
                kw['bind_ip'] = lan_interface_ip(default_scope())
            try:
                if 'server' in params and params['server'].kind == inspect.Parameter.KEYWORD_ONLY:
                    started = server_mod.start_windows_bridge(9876, server=server, **kw)
                else:
                    started = server_mod.start_windows_bridge(server, **kw)
            except (ValueError, OSError) as e:
                return 409, {'error': f'Cannot start Windows bridge: {type(e).__name__}'}
            bridge = getattr(server, 'windows_bridge', None)
            if bridge is None and started and not isinstance(started, bool):
                bridge = started
            if bridge is None or started is False:
                return 409, {'error': 'Cannot start Windows bridge (no private LAN interface)'}
            return 200, {
                'ok': True,
                'enabled': True,
                'psk_configured': True,
                'sealed': bool(getattr(bridge, 'require_sealed', True)),
                'port': getattr(bridge, 'port', 9876),
            }
    if path != '/api/v2/execute' or not isinstance(body, dict):
        return 404, {'error': 'Operation unavailable'}
    allowed = {'primitive_id', 'device_key', 'params', 'consent', 'idempotency_key'}
    if set(body) - allowed:
        return 400, {'error': 'Unexpected fields'}
    key = body.get('idempotency_key')
    if key is not None and (not isinstance(key, str) or not key or len(key) > 96):
        return 400, {'error': 'idempotency_key must be a non-empty string of at most 96 characters'}
    binding = _idem_fingerprint(body.get('primitive_id'), body.get('device_key'), body.get('params') or {}) if key is not None else None
    if key is not None:
        refused = _idem_begin(server, key, binding)
        if refused is not None:
            return refused['status'], refused['body']
    r = executor(server).execute(body.get('primitive_id'), body.get('device_key'), body.get('params') or {}, body.get('consent') is True)
    if key is not None:
        _idem_finish(server, key, binding)
    status = 200 if r['state'] not in ('BLOCKED',) else 409
    return status, r


def reader(server):
    """Trusted in-process GET client for internal consumers (e.g. Capability Forge's RuntimeV1Provider).
    Same handlers as HTTP, no network hop; raises on non-200 so callers fail closed."""
    from urllib.parse import urlsplit
    def read_json(path):
        u = urlsplit(path)
        if not u.path.startswith('/api/v2/') or u.path not in GET_ROUTES:
            raise PermissionError('not a v2 read route')
        status, body = get(server, u.path, u.query)
        if status != 200:
            raise LookupError(body.get('error', status))
        return body
    return read_json
