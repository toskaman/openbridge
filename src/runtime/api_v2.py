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
              '/api/v2/voice/stt/status',
              '/api/v2/companion_modules',
              '/api/v2/engo_watch_controls',
              '/api/v2/crowpanel/status',
              '/api/v2/audio/status',
              '/api/v2/automations',
              '/api/v2/blueprints',
              '/api/v2/history',
              '/api/v2/energy',
              '/api/v2/audit',
              '/api/v2/fleet',
              '/api/v2/tuya/devices',
              '/api/v2/smarthome/probe',
              '/api/v2/automations/upcoming',
              '/api/v2/skill_packs/suggest',
              '/api/v2/nl/feedback')
POST_ROUTES = ('/api/v2/ai/providers', '/api/v2/ai/providers/test', '/api/v2/ai/providers/remove', '/api/v2/ai/providers/activate', '/api/v2/hardware/rank', '/api/v2/hardware/bench', '/api/v2/permissions/open', '/api/v2/permissions/recheck', '/api/v2/workflows/grant', '/api/v2/workflows/run', '/api/v2/workflows/revoke', '/api/v2/manifests/ui_install', '/api/v2/manifests/compile', '/api/v2/manifests/grant', '/api/v2/manifests/revoke', '/api/v2/manifests/invoke', '/api/v2/remote_controls', '/api/v2/remote_controls/invoke',
              '/api/v2/remote_controls/full_control', '/api/v2/skill_policy', '/api/v2/skill_arm', '/api/v2/skill_invoke', '/api/v2/onboarding/apk-portal', '/api/v2/onboarding/install-portal', '/api/v2/execute', '/api/v2/recovery/acknowledge', '/api/v2/voice/intent', '/api/v2/voice/transcribe', '/api/v2/voice/stt/install', '/api/v2/command/parse', '/api/v2/command/approve', '/api/v2/command/execute', '/api/v2/capabilities/layouts', '/api/v2/capabilities/followup', '/api/v2/orchestration/run', '/api/v2/orchestration/approve', '/api/v2/orchestration/cancel', '/api/v2/dashboards/create', '/api/v2/control_profiles/save', '/api/v2/control_profiles/delete', '/api/v2/control_profiles/apply', '/api/v2/control_profiles/capture', '/api/v2/control_profiles/clear', '/api/v2/control_profiles/generate', '/api/v2/control_profiles/live', '/api/v2/control_profiles/device_edit', '/api/v2/custom_ui/validate', '/api/v2/custom_ui/import', '/api/v2/custom_ui/export', '/api/v2/companion/update', '/api/v2/device_names', '/api/v2/dashboards/patch', '/api/v2/dashboards/save', '/api/v2/dashboards/load', '/api/v2/dashboards/delete', '/api/v2/dashboards/restore', '/api/v2/migrate/propose', '/api/v2/migrate/apply', '/api/v2/migrate/rollback', '/api/v2/composer/compose', '/api/v2/route_intel/dispatch', '/api/v2/route_intel/failover', '/api/v2/route_intel/simulate_loss', '/api/v2/diagnose', '/api/v2/transplant/run', '/api/v2/transplant/revoke', '/api/v2/transplant/report', '/api/v2/transplant/get',
 '/api/v2/pc/full-control',
 '/api/v2/library/approve', '/api/v2/library/run', '/api/v2/library/enable', '/api/v2/library/remove',
 '/api/v2/remote_controls/skills',
 '/api/v2/voice/oracle', '/api/v2/companion_modules', '/api/v2/engo_watch_controls', '/api/v2/crowpanel/ask', '/api/v2/crowpanel/execute',
 '/api/v2/audio/bt-scan', '/api/v2/audio/bt-connect', '/api/v2/audio/stream/start', '/api/v2/audio/stream/stop',
 '/api/v2/command/context/reset',
 '/api/v2/automations', '/api/v2/automations/trigger',
 '/api/v2/automations/validate', '/api/v2/automations/enable', '/api/v2/automations/pause', '/api/v2/automations/favorite',
 '/api/v2/automations/script/validate', '/api/v2/automations/script/parse', '/api/v2/automations/script/export', '/api/v2/automations/script/autocomplete',
 '/api/v2/composer/revise', '/api/v2/composer/compose_automation',
 '/api/v2/nl/feedback',
 '/api/v2/history/record',
 '/api/v2/fleet/enroll', '/api/v2/fleet/heartbeat', '/api/v2/fleet/ota',
 '/api/v2/tuya/scan', '/api/v2/tuya/link', '/api/v2/tuya/cloud-import', '/api/v2/tuya/unlink',
 '/api/v2/tuya/qr-start', '/api/v2/tuya/qr-poll',
 '/api/v2/ha/publish-mqtt',
 '/api/v2/windows-bridge/toggle')


import threading
_ROUTER_INIT_LOCK = threading.Lock()
_REMOTE_CONTROL_INIT_LOCK = threading.Lock()
_HTTP_IDEM_INIT_LOCK = threading.Lock()
_TRANSPLANT_LOCK = threading.Lock()
_SKILL_SERVICE_LOCK = threading.Lock()
_DATA_DIR_LOCK = threading.Lock()
_AUTOMATION_INIT_LOCK = threading.Lock()
_TIMESERIES_INIT_LOCK = threading.Lock()
_AUDIT_INIT_LOCK = threading.Lock()
_FLEET_INIT_LOCK = threading.Lock()
_RBAC_INIT_LOCK = threading.Lock()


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


def _runtime_data_dir(server):
    import os
    import tempfile
    from pathlib import Path
    with _DATA_DIR_LOCK:
        raw = (
            getattr(server, 'state_dir', None)
            or getattr(server, 'data_dir', None)
            or os.environ.get('OPENBRIDGE_DATA_DIR')
        )
        if raw:
            p = Path(raw).expanduser().resolve()
            p.mkdir(parents=True, exist_ok=True)
            return p
        td = getattr(server, '_v2_runtime_tempdir', None)
        if td is None:
            td = tempfile.TemporaryDirectory(prefix='openbridge-runtime-')
            server._v2_runtime_tempdir = td
            close = getattr(server, 'server_close', None)
            if close is not None:
                def server_close(*a, **k):
                    try:
                        td.cleanup()
                    except Exception:
                        pass
                    return close(*a, **k)
                server.server_close = server_close
        return Path(td.name)


def automation_engine(server):
    with _AUTOMATION_INIT_LOCK:
        eng = getattr(server, 'automation_engine', None)
        if eng is None:
            from .automations import AutomationEngine
            trace_path = _runtime_data_dir(server) / 'automation_traces.sqlite'
            eng = AutomationEngine(trace_path=trace_path)
            rtr = getattr(server, 'skill_router', None)
            if rtr is None:
                try:
                    rtr = router(server)
                except Exception:
                    rtr = None
            if rtr is not None and hasattr(eng, 'build_routed_executor'):
                try:
                    routed_exec = eng.build_routed_executor(rtr)
                    if hasattr(eng, 'set_executor'):
                        eng.set_executor(routed_exec)
                    elif hasattr(eng, 'executor') and eng.executor is None:
                        eng.executor = routed_exec
                    elif hasattr(eng, '_executor') and eng._executor is None:
                        eng._executor = routed_exec
                except Exception:
                    pass
            try:
                ex = executor(server)
                watchers_attr = getattr(ex, 'watchers', None)
                watchers = watchers_attr() if callable(watchers_attr) else watchers_attr
                if watchers is not None and hasattr(watchers, 'bind_automation_engine'):
                    watchers.bind_automation_engine(eng)
            except Exception:
                pass
            server.automation_engine = eng
            close = getattr(server, 'server_close', None)
            if close is not None:
                def server_close(*a, **k):
                    eng.close()
                    return close(*a, **k)
                server.server_close = server_close
        return eng


def timeseries_store(server):
    with _TIMESERIES_INIT_LOCK:
        store = getattr(server, 'timeseries_store', None)
        if store is None:
            from .timeseries import TimeSeriesStore
            db_path = _runtime_data_dir(server) / 'timeseries.sqlite'
            store = TimeSeriesStore(db_path)
            server.timeseries_store = store
            close = getattr(server, 'server_close', None)
            if close is not None:
                def server_close(*a, **k):
                    store.close()
                    return close(*a, **k)
                server.server_close = server_close
        return store


def _rbac_env_enabled():
    import os
    return os.environ.get('OB_RBAC_ENABLED', '').strip().lower() in ('1', 'true', 'yes', 'on')


def _is_rbac_enabled(server):
    if _rbac_env_enabled():
        return True
    pol = getattr(server, 'rbac_policy', None)
    return bool(pol is not None and getattr(pol, 'enabled', False))


def audit_log(server):
    with _AUDIT_INIT_LOCK:
        log = getattr(server, 'audit_log', None)
        if log is None:
            from .audit_log import AuditLog
            log_path = _runtime_data_dir(server) / 'audit.jsonl'
            log = AuditLog(log_path)
            server.audit_log = log
        return log


def fleet_manager(server):
    with _FLEET_INIT_LOCK:
        mgr = getattr(server, 'fleet_manager', None)
        if mgr is None:
            from .fleet import FleetManager
            state_path = _runtime_data_dir(server) / 'fleet_state.json'
            mgr = FleetManager(state_path)
            server.fleet_manager = mgr
        return mgr


def rbac_policy(server):
    with _RBAC_INIT_LOCK:
        pol = getattr(server, 'rbac_policy', None)
        if pol is None:
            from .rbac import RbacPolicy
            pol = RbacPolicy(enabled=_rbac_env_enabled())
            server.rbac_policy = pol
        return pol


def api_token_store(server):
    with _RBAC_INIT_LOCK:
        store = getattr(server, 'api_token_store', None)
        if store is None:
            from .rbac import ApiTokenStore
            store_path = _runtime_data_dir(server) / 'api_tokens.json'
            store = ApiTokenStore(store_path)
            server.api_token_store = store
        return store


def _header_get(headers, name):
    if not headers:
        return None
    if hasattr(headers, 'get'):
        val = headers.get(name)
        if val is not None:
            return val
    target = name.lower()
    items = headers.items() if hasattr(headers, 'items') else ()
    for k, v in items:
        if str(k).lower() == target:
            return v
    return None


def _extract_auth_token(headers):
    auth = _header_get(headers, 'Authorization')
    if isinstance(auth, str):
        stripped = auth.strip()
        if stripped.lower().startswith('bearer '):
            tok = stripped[7:].strip()
            if tok:
                return tok
    for key in ('X-API-Key', 'X-OpenBridge-Token'):
        val = _header_get(headers, key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def _authenticate_headers(server, headers):
    import os
    from .rbac import JwtVerificationError, OidcJwtVerifier, TokenVerificationError

    raw_token = _extract_auth_token(headers)
    if not raw_token:
        return None, (401, {
            'error': 'Authentication required',
            'code': 'UNAUTHORIZED',
            'reason': 'missing_credentials',
        })

    if raw_token.count('.') == 2:
        verifier = getattr(server, 'oidc_verifier', None)
        if verifier is None:
            secret = os.environ.get('OB_OIDC_HS256_SECRET') or os.environ.get('OB_JWT_HS256_SECRET')
            if secret:
                verifier = OidcJwtVerifier(hs256_secret=secret)
        if verifier is not None:
            try:
                return verifier.verify(raw_token), None
            except JwtVerificationError as e:
                return None, (401, {
                    'error': str(e),
                    'code': 'UNAUTHORIZED',
                    'reason': 'invalid_jwt',
                })

    try:
        return api_token_store(server).authenticate(raw_token), None
    except TokenVerificationError as e:
        return None, (401, {
            'error': str(e),
            'code': 'UNAUTHORIZED',
            'reason': 'invalid_token',
        })


def _rbac_action_for_get(path):
    if path == '/api/v2/audit':
        return 'audit:read'
    if path == '/api/v2/fleet':
        return 'fleet:read'
    if path in ('/api/v2/history', '/api/v2/energy'):
        return 'history:read'
    if path in ('/api/v2/automations', '/api/v2/automations/upcoming', '/api/v2/skill_packs/suggest', '/api/v2/nl/feedback'):
        return 'read'
    return 'read'


def _rbac_action_for_post(path):
    if path == '/api/v2/fleet/enroll':
        return 'fleet:manage'
    if path == '/api/v2/fleet/heartbeat':
        return 'node:heartbeat'
    if path == '/api/v2/fleet/ota':
        return 'ota:deploy'
    if path in (
        '/api/v2/automations',
        '/api/v2/automations/validate',
        '/api/v2/automations/enable',
        '/api/v2/automations/pause',
        '/api/v2/automations/favorite',
        '/api/v2/automations/script/validate',
        '/api/v2/automations/script/parse',
        '/api/v2/automations/script/export',
        '/api/v2/automations/script/autocomplete',
        '/api/v2/composer/compose_automation',
    ):
        return 'automation:write'
    if path == '/api/v2/automations/trigger':
        return 'automation:run'
    if path in ('/api/v2/command/approve', '/api/v2/orchestration/approve', '/api/v2/library/approve'):
        return 'plan:approve'
    if path in ('/api/v2/workflows/grant', '/api/v2/manifests/grant'):
        return 'consent:grant'
    if path in ('/api/v2/workflows/revoke', '/api/v2/manifests/revoke'):
        return 'consent:revoke'
    if path in ('/api/v2/composer/revise', '/api/v2/nl/feedback'):
        return 'action:execute'
    return 'action:execute'


def check_rbac(server, headers, action, resource=None):
    """Optional RBAC guard: active only when OB_RBAC_ENABLED=1 or server.rbac_policy.enabled=True.
    Returns None when allowed, or (401|403, error_body) when denied."""
    if not _is_rbac_enabled(server):
        return None

    principal, auth_err = _authenticate_headers(server, headers)
    if auth_err is not None:
        audit_log(server).record(
            'anonymous',
            'none',
            action,
            str(resource or action),
            'deny',
            {'reason': auth_err[1].get('reason', 'unauthorized')},
        )
        return auth_err

    pol = rbac_policy(server)
    if not pol.enabled:
        from .rbac import RbacPolicy
        pol = RbacPolicy(enabled=True, role_permissions=pol.role_permissions)

    decision = pol.authorize(principal, action, resource=resource)
    if not decision.allowed:
        role_str = ','.join(sorted(principal.roles)) or 'none'
        audit_log(server).record(
            principal.subject,
            role_str,
            action,
            str(resource or action),
            'deny',
            {'reason': decision.reason, 'auth_method': principal.auth_method},
        )
        return 403, {
            'error': f'Forbidden: {decision.reason}',
            'code': 'FORBIDDEN',
            'reason': decision.reason,
            'action': action,
        }
    return None


def _audit_actor(server, headers):
    if _is_rbac_enabled(server) and headers:
        principal, err = _authenticate_headers(server, headers)
        if err is None and principal is not None:
            return principal.subject, (','.join(sorted(principal.roles)) or 'none')
    return 'loopback-owner', 'owner'


def _is_finite_number(val):
    import math
    return not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(val)


def _snapshot_devices(server):
    snap = getattr(server, 'fabric_snapshot', None) or {}
    if not isinstance(snap, dict):
        return []
    raw = snap.get('devices', [])
    if isinstance(raw, dict):
        return list(raw.values())
    return list(raw or ())


def _nl_feedback_path(server):
    explicit = getattr(server, 'nl_feedback_path', None)
    if explicit is not None:
        return explicit
    return _runtime_data_dir(server) / 'nl_plan_feedback.jsonl'


def _automation_error_response(err):
    code = getattr(err, 'code', None)
    detail = getattr(err, 'detail', None)
    if code == 'not_found' or (code is None and 'unknown run_id' in str(err)):
        status = 404
    elif code in ('running', 'consent_required', 'rbac_denied', 'forbidden', 'draft_errors', 'MISSING_DEPENDENCY'):
        status = 409
    else:
        status = 400
    payload = {'error': str(err)}
    if code is not None:
        payload['code'] = code
    if detail is not None:
        payload['detail'] = detail
    return status, payload


def _serialize_automation(auto):
    return {
        'automation_id': auto.automation_id,
        'name': auto.name,
        'enabled': auto.enabled,
        'dry_run': auto.dry_run,
        'rollback_on_error': auto.rollback_on_error,
        'blueprint_id': auto.blueprint_id,
        'triggers': auto.triggers,
        'conditions': auto.conditions,
        'actions': auto.actions,
        'scope': getattr(auto, 'scope', 'household'),
        'owner': getattr(auto, 'owner', 'owner'),
        'paused': bool(getattr(auto, 'paused', False)),
        'favorite': bool(getattr(auto, 'favorite', False)),
        'consent_granted': bool(getattr(auto, 'consent_granted', False)),
        'draft_errors': list(getattr(auto, 'draft_errors', None) or []),
        'timezone_name': getattr(auto, 'timezone_name', None),
        'latitude': getattr(auto, 'latitude', None),
        'longitude': getattr(auto, 'longitude', None),
        'source': getattr(auto, 'source', None),
        'script_source': getattr(auto, 'script_source', None),
    }


def _serialize_blueprint(bp):
    params = {}
    for pname, spec in bp.parameters.items():
        params[pname] = {
            'type': spec.param_type,
            'required': spec.required,
            'default': spec.default,
            'description': spec.description,
            'min_value': spec.min_value,
            'max_value': spec.max_value,
            'choices': list(spec.choices) if spec.choices is not None else None,
        }
    return {
        'blueprint_id': bp.blueprint_id,
        'name': bp.name,
        'description': bp.description,
        'parameters': params,
        'triggers': bp.triggers,
        'conditions': bp.conditions,
        'actions': bp.actions,
    }


def _parse_float_param(q, name, default):
    raw = (q.get(name) or [None])[0]
    if raw is None or raw == '':
        return default, None
    try:
        return float(raw), None
    except ValueError:
        return None, f'{name} must be a number'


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
        secret = None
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
            if secret is not None and not isinstance(secret, str):
                return 400, {'error': 'api_key must be a string'}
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
        return 200, _scrub_secret_keys(CP.test(entry), secret)
    except CP.ProviderError as e:
        return 400, {'error': _redact_secrets(str(e), secret)}
    except Exception:
        return 500, {'error': 'provider operation failed'}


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


import re as _re

_REDACT_BEARER_RE = _re.compile(r'Bearer\s+[^\s"\']+', _re.I)
_REDACT_QUERY_KEY_RE = _re.compile(r'([?&](?:api_?)?key=)[^&\s"\']+', _re.I)
_REDACT_TOKEN_PREFIX_RE = _re.compile(
    r'\b(?:sk-[A-Za-z0-9_-]{8,}|AIza[0-9A-Za-z_-]{20,}|gsk_[A-Za-z0-9_-]{10,}|hf_[A-Za-z0-9_-]{10,})'
)
_SECRET_KEY_EXACT = frozenset({
    'local_key', 'api_secret', 'api_key', 'apikey', 'password', 'secret',
    'token', 'access_token', 'refresh_token', 'authorization', 'client_secret',
})
_SECRET_KEY_SUFFIXES = ('_secret', '_token', '_api_key', '_apikey', '_password', '_local_key')


def _is_secret_key(key):
    low = str(key).lower()
    if low.startswith('has_'):
        return False
    return low in _SECRET_KEY_EXACT or low.endswith(_SECRET_KEY_SUFFIXES)


def _redact_secrets(text, *secrets):
    out = str(text or '')
    for sec in secrets:
        if isinstance(sec, str) and sec:
            out = out.replace(sec, '[REDACTED]')
    out = _REDACT_BEARER_RE.sub('Bearer [REDACTED]', out)
    out = _REDACT_QUERY_KEY_RE.sub(r'\1[REDACTED]', out)
    out = _REDACT_TOKEN_PREFIX_RE.sub('[REDACTED]', out)
    return out


def _scrub_secret_keys(obj, *secrets):
    if isinstance(obj, dict):
        return {
            k: _scrub_secret_keys(v, *secrets)
            for k, v in obj.items()
            if not _is_secret_key(k)
        }
    if isinstance(obj, list):
        return [_scrub_secret_keys(v, *secrets) for v in obj]
    if isinstance(obj, str):
        return _redact_secrets(obj, *secrets)
    return obj


def _tuya_public_device(entry):
    if not isinstance(entry, dict):
        return {
            'device_id': '',
            'ip': '',
            'profile': '',
            'version': '',
            'label': '',
            'source': '',
        }
    ver = entry.get('version')
    return {
        'device_id': str(entry.get('device_id') or ''),
        'ip': str(entry.get('ip') or ''),
        'profile': entry.get('profile') if entry.get('profile') is not None else '',
        'version': str(ver) if ver is not None else '',
        'label': str(entry.get('label') or entry.get('name') or ''),
        'source': str(entry.get('source') or ''),
    }


def _build_tuya_device(tuya_mod, link):
    import inspect
    fn = tuya_mod.build_tuya_device
    try:
        params = list(inspect.signature(fn).parameters.values())
    except (TypeError, ValueError):
        return fn(link)
    if len(params) == 1 and params[0].kind in (
        inspect.Parameter.POSITIONAL_ONLY,
        inspect.Parameter.POSITIONAL_OR_KEYWORD,
    ):
        return fn(link)
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params):
        if params and params[0].name in ('link', 'entry', 'cfg', 'config', 'spec', 'device'):
            return fn(link)
        return fn(**link)
    param_names = {p.name for p in params}
    if 'device_id' in param_names and 'local_key' in param_names:
        kw = {k: v for k, v in link.items() if k in param_names}
        return fn(**kw)
    return fn(link)


def _cleanup_empty_tuya_file(tuya_mod):
    import inspect
    import json as _json
    from pathlib import Path
    if tuya_mod.owner_links():
        return
    candidates = []
    try:
        param = inspect.signature(tuya_mod.remove_link).parameters.get('path')
        if param is not None and isinstance(param.default, (str, Path)):
            candidates.append(Path(param.default))
    except (TypeError, ValueError):
        pass
    for fn_name in ('links_path', '_links_path', 'default_links_path', 'tuya_path'):
        fn = getattr(tuya_mod, fn_name, None)
        if callable(fn):
            try:
                val = fn()
                if isinstance(val, (str, Path)):
                    candidates.append(Path(val))
            except Exception:
                pass
    for attr in ('LINKS_PATH', 'TUYA_PATH', 'OWNER_PATH', 'DEFAULT_PATH', 'CONFIG_PATH', 'TUYA_FILE', 'LINK_FILE'):
        val = getattr(tuya_mod, attr, None)
        if isinstance(val, (str, Path)):
            candidates.append(Path(val))
    for p in candidates:
        try:
            if p.name != 'tuya.json' or not p.is_file():
                continue
            raw = _json.loads(p.read_text(encoding='utf-8'))
            if isinstance(raw, dict) and raw.get('devices') == [] and not raw.get('device_id'):
                p.unlink(missing_ok=True)
                return
        except Exception:
            continue


def _post_tuya_or_ha(server, path, body):
    if path == '/api/v2/tuya/scan':
        from ..adapters import tuya_local as TL
        payload = body if isinstance(body, dict) else {}
        raw_timeout = payload.get('timeout', 4.0)
        try:
            timeout = float(raw_timeout)
        except (TypeError, ValueError):
            return 400, {'error': 'timeout must be a number'}
        if timeout <= 0 or timeout > 30.0:
            return 400, {'error': 'timeout must be between 0 and 30 seconds'}
        try:
            scanned = TL.scan_lan(timeout=timeout) or []
        except Exception as e:
            return 502, {'error': f'Tuya LAN scan failed: {e}'}
        linked_ids = {
            str(d.get('device_id') or '').strip()
            for d in (TL.owner_links() or [])
            if isinstance(d, dict) and d.get('device_id')
        }
        devices = []
        for item in scanned:
            if not isinstance(item, dict):
                continue
            row = _scrub_secret_keys(item)
            dev_id = str(row.get('device_id') or row.get('id') or row.get('gwId') or '').strip()
            if dev_id and 'device_id' not in row:
                row['device_id'] = dev_id
            row['linked'] = bool(dev_id and dev_id in linked_ids)
            devices.append(row)
        return 200, {'ok': True, 'devices': devices, 'count': len(devices)}

    if path == '/api/v2/tuya/link':
        from ..adapters import tuya_local as TL
        if not isinstance(body, dict):
            return 400, {'error': 'JSON object body required'}
        device_id = str(body.get('device_id') or '').strip()
        local_key = str(body.get('local_key') or '').strip()
        if not device_id:
            return 400, {'error': 'device_id is required'}
        if len(local_key) != 16:
            return 400, {'error': 'local_key must be exactly 16 characters'}
        profile = str(body.get('profile') or 'tuya-switch-v1').strip() or 'tuya-switch-v1'
        label = str(body.get('label') or '').strip()
        ip = str(body.get('ip') or '').strip()
        version = str(body.get('version') or '').strip()
        verify = body.get('verify', True)
        if not isinstance(verify, bool):
            return 400, {'error': 'verify must be a boolean'}

        if not ip or ip.lower() == 'auto':
            try:
                scanned = TL.scan_lan() or []
            except Exception as e:
                return 502, {'error': f'Tuya LAN scan failed: {_redact_secrets(e, local_key)}'}
            match = None
            for item in scanned:
                if not isinstance(item, dict):
                    continue
                cand_id = str(item.get('device_id') or item.get('id') or item.get('gwId') or '').strip()
                if cand_id == device_id:
                    match = item
                    break
            if match is None or not str(match.get('ip') or '').strip():
                return 404, {'error': f'device {device_id} not found on LAN; provide ip explicitly'}
            ip = str(match['ip']).strip()
            if not version and match.get('version'):
                version = str(match['version']).strip()

        if not version:
            version = '3.3'

        entry = {
            'profile': profile,
            'device_id': device_id,
            'ip': ip,
            'local_key': local_key,
            'version': version,
        }
        if label:
            entry['label'] = label

        facts = None
        if verify:
            try:
                dev = _build_tuya_device(TL, entry)
                facts = dev.facts()
            except getattr(TL, 'TuyaBlocked', ValueError) as e:
                return 400, {'error': _redact_secrets(e, local_key)}
            except Exception as e:
                return 502, {'error': f'device verification failed: {_redact_secrets(e, local_key)}'}
            if isinstance(facts, dict) and facts.get('error'):
                return 502, {'error': f'device verification failed: {_redact_secrets(facts["error"], local_key)}'}

        try:
            TL.upsert_link(entry)
        except getattr(TL, 'TuyaBlocked', ValueError) as e:
            return 400, {'error': _redact_secrets(e, local_key)}
        except ValueError as e:
            return 400, {'error': _redact_secrets(e, local_key)}

        server.tuya = None
        saved = None
        try:
            for link in (TL.owner_links() or []):
                if isinstance(link, dict) and link.get('device_id') == device_id:
                    saved = link
                    break
        except Exception:
            saved = None
        resp = {
            'ok': True,
            'device': _tuya_public_device(saved if saved is not None else entry),
            'verified': verify,
        }
        if verify and facts is not None:
            resp['facts'] = _scrub_secret_keys(facts, local_key)
        return 200, resp

    if path == '/api/v2/tuya/cloud-import':
        import inspect
        from ..adapters import tuya_link as TLink
        from ..adapters import tuya_local as TL
        if not isinstance(body, dict):
            return 400, {'error': 'JSON object body required'}
        api_key = str(body.get('api_key') or '').strip()
        api_secret = str(body.get('api_secret') or '').strip()
        if not api_key or not api_secret:
            return 400, {'error': 'api_key and api_secret are required'}
        region = str(body.get('region') or 'eu').strip() or 'eu'
        known_device_id = str(body.get('known_device_id') or '').strip() or None
        verify = body.get('verify', True)
        if not isinstance(verify, bool):
            return 400, {'error': 'verify must be a boolean'}

        try:
            lan = TL.scan_lan() or []
        except Exception:
            lan = []
        lan_by_id = {}
        for item in lan:
            if not isinstance(item, dict):
                continue
            cid = str(item.get('device_id') or item.get('id') or item.get('gwId') or '').strip()
            if cid:
                lan_by_id[cid] = item

        fetch_kw = {
            'api_key': api_key,
            'api_secret': api_secret,
            'region': region,
            'lan_devices': lan,
        }
        if known_device_id:
            fetch_kw['known_device_id'] = known_device_id
        try:
            sig = inspect.signature(TLink.cloud_fetch_devices)
            has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
            if not has_var_kw:
                fetch_kw = {k: v for k, v in fetch_kw.items() if k in sig.parameters}
        except (TypeError, ValueError):
            pass

        try:
            fetched = TLink.cloud_fetch_devices(**fetch_kw) or []
        except ValueError as e:
            return 400, {'error': _redact_secrets(e, api_secret)}
        except Exception as e:
            return 502, {'error': f'Tuya cloud import failed: {_redact_secrets(e, api_secret)}'}

        imported = []
        skipped = []
        for item in fetched:
            if not isinstance(item, dict):
                continue
            dev_id = str(item.get('device_id') or item.get('id') or '').strip()
            local_key = str(item.get('local_key') or '').strip()
            profile = item.get('profile')
            label = str(item.get('label') or item.get('name') or '').strip()
            lan_hit = lan_by_id.get(dev_id) or {}
            ip = str(lan_hit.get('ip') or item.get('ip') or '').strip()
            version = str(lan_hit.get('version') or item.get('version') or '3.3').strip() or '3.3'

            if not dev_id:
                continue
            if not profile:
                skipped.append({'device_id': dev_id, 'label': label, 'reason': 'unsupported_profile'})
                continue
            if len(local_key) != 16:
                skipped.append({'device_id': dev_id, 'label': label, 'profile': profile, 'reason': 'invalid_local_key'})
                continue
            if not ip:
                skipped.append({'device_id': dev_id, 'label': label, 'profile': profile, 'reason': 'missing_ip'})
                continue

            entry = {
                'profile': profile,
                'device_id': dev_id,
                'ip': ip,
                'local_key': local_key,
                'version': version,
            }
            if label:
                entry['label'] = label

            try:
                TL.upsert_link(entry)
            except Exception as e:
                skipped.append({
                    'device_id': dev_id,
                    'label': label,
                    'profile': profile,
                    'reason': _redact_secrets(e, local_key, api_secret),
                })
                continue

            pub = _tuya_public_device(entry)
            if verify:
                try:
                    dev = _build_tuya_device(TL, entry)
                    facts = dev.facts()
                    if isinstance(facts, dict) and facts.get('error'):
                        pub['online'] = False
                        pub['verify_error'] = _redact_secrets(facts['error'], local_key, api_secret)
                    else:
                        pub['online'] = True
                except Exception as e:
                    pub['online'] = False
                    pub['verify_error'] = _redact_secrets(e, local_key, api_secret)
            imported.append(pub)

        server.tuya = None
        return 200, {
            'ok': True,
            'region': region,
            'imported': imported,
            'skipped': skipped,
            'count': len(imported),
        }

    if path == '/api/v2/tuya/unlink':
        from ..adapters import tuya_local as TL
        if not isinstance(body, dict):
            return 400, {'error': 'JSON object body required'}
        device_id = str(body.get('device_id') or '').strip()
        if not device_id:
            return 400, {'error': 'device_id is required'}
        removed = bool(TL.remove_link(device_id))
        if removed:
            _cleanup_empty_tuya_file(TL)
        server.tuya = None
        if not removed:
            return 404, {'ok': False, 'removed': False, 'device_id': device_id, 'error': f'device not linked: {device_id}'}
        return 200, {'ok': True, 'removed': True, 'device_id': device_id}

    if path == '/api/v2/tuya/qr-start':
        from ..adapters import tuya_qr as TQR
        if not isinstance(body, dict):
            return 400, {'error': 'JSON object body required'}
        user_code = str(body.get('user_code') or '').strip()
        if not user_code:
            return 400, {'error': 'user_code is required'}
        try:
            res = TQR.start_qr_session(user_code)
        except TQR.MissingDependencyError as e:
            return 409, {'error': str(e), 'code': e.code}
        except ValueError as e:
            return 400, {'error': _redact_secrets(e, user_code)}
        except Exception as e:
            return 502, {'error': f'Tuya QR start failed: {_redact_secrets(e, user_code)}'}
        return 200, {'ok': True, **res}

    if path == '/api/v2/tuya/qr-poll':
        from ..adapters import tuya_qr as TQR
        if not isinstance(body, dict):
            return 400, {'error': 'JSON object body required'}
        session_id = str(body.get('session_id') or '').strip()
        if not session_id:
            return 400, {'error': 'session_id is required'}
        res = TQR.poll_qr_session(session_id)
        if isinstance(res, dict) and res.get('status') == 'linked':
            if hasattr(server, 'tuya'):
                server.tuya = None
            if hasattr(server, 'tuya_devices'):
                server.tuya_devices = None
        return 200, res

    if path == '/api/v2/ha/publish-mqtt':
        from ..adapters import tuya_local as TL
        from ..fabric.ha_mqtt_bridge import HaMqttBridge, build_discovery_configs
        payload = body if isinstance(body, dict) else {}
        host = str(payload.get('host') or '127.0.0.1').strip() or '127.0.0.1'
        raw_port = payload.get('port', 1883)
        try:
            port = int(raw_port)
        except (TypeError, ValueError):
            return 400, {'error': 'port must be an integer'}
        if port < 1 or port > 65535:
            return 400, {'error': 'port must be between 1 and 65535'}
        username = payload.get('username')
        if username == '':
            username = None
        elif username is not None:
            username = str(username)
        password = payload.get('password')
        if password == '':
            password = None
        elif password is not None:
            password = str(password)
        dry_run = payload.get('dry_run', False)
        if not isinstance(dry_run, bool):
            return 400, {'error': 'dry_run must be a boolean'}

        links = TL.owner_links() or []
        switches = []
        for link in links:
            if not isinstance(link, dict):
                continue
            if link.get('profile') != 'tuya-switch-v1':
                continue
            dev = _build_tuya_device(TL, link)
            if link.get('label') and not getattr(dev, 'label', None):
                try:
                    dev.label = link['label']
                except Exception:
                    pass
            switches.append(dev)

        bridge = HaMqttBridge(
            switches,
            host=host,
            port=port,
            username=username,
            password=password,
        )
        if dry_run:
            configs = build_discovery_configs(switches)
            return 200, {
                'ok': True,
                'dry_run': True,
                'host': host,
                'port': port,
                'count': len(configs),
                'configs': configs,
            }
        try:
            configs = bridge.publish_discovery()
        except Exception as e:
            return 502, {'error': f'MQTT discovery publish failed: {_redact_secrets(e, password)}'}
        server.ha_mqtt_bridge = bridge
        return 200, {
            'ok': True,
            'dry_run': False,
            'host': host,
            'port': port,
            'count': len(configs),
            'configs': configs,
        }

    return 404, {'error': f'unknown route: {path}'}


def _probe_smarthome(server):
    """Read-only, loopback-only smart-home probe: TCP 127.0.0.1:1883 (0.25s) + local HA config presence."""
    import json as _json
    import socket as _socket

    mqtt_reachable = False
    try:
        with _socket.create_connection(('127.0.0.1', 1883), timeout=0.25):
            mqtt_reachable = True
    except OSError:
        mqtt_reachable = False

    ha_adapter = getattr(server, 'home_assistant', None)
    ha_configured = ha_adapter is not None
    ha_url_present = False
    if ha_adapter is not None:
        for attr in ('url', 'base_url'):
            val = getattr(ha_adapter, attr, None)
            if isinstance(val, str) and val.strip():
                ha_url_present = True
                break

    cfg = None
    try:
        from ..adapters import home_assistant as _ha_mod
        loader = getattr(_ha_mod, 'load_config', None)
        if callable(loader):
            cfg = loader()
    except Exception:
        cfg = None

    if isinstance(cfg, dict) and cfg:
        ha_configured = True
        raw_url = cfg.get('url') or cfg.get('base_url')
        if isinstance(raw_url, str) and raw_url.strip():
            ha_url_present = True
    elif not ha_configured:
        try:
            from .. import server as _server_mod
            cfg_path = _server_mod._ha_config_path()
            if cfg_path.is_file():
                raw = _json.loads(cfg_path.read_text(encoding='utf-8'))
                if isinstance(raw, dict):
                    raw_url = raw.get('url') or raw.get('base_url')
                    if isinstance(raw_url, str) and raw_url.strip():
                        ha_url_present = True
                        ha_configured = True
        except Exception:
            pass

    return 200, {
        'ok': True,
        'mqtt_broker': {
            'reachable': mqtt_reachable,
            'host': '127.0.0.1',
            'port': 1883,
        },
        'home_assistant': {
            'configured': bool(ha_configured),
            'url_present': bool(ha_url_present),
            'reachable': None,
        },
    }


def _toggle_windows_bridge(server, body):
    """Consent-gated sealed-only toggle for the BridgeWindows master; never exposes raw PSK."""
    import os as _os
    import secrets as _secrets
    from .. import server as _server_mod
    from ..fabric.credential_vault import Vault

    if not isinstance(body, dict):
        return 400, {'error': 'JSON object body required'}
    allowed = {'enabled', 'consent', 'port'}
    extra = set(body) - allowed
    if extra:
        return 400, {'error': 'unexpected fields: %s' % ', '.join(sorted(extra))}
    if body.get('consent') is not True:
        return 403, {'error': 'explicit consent: true is required'}
    enabled = body.get('enabled')
    if not isinstance(enabled, bool):
        return 400, {'error': 'enabled must be a boolean'}
    port = body.get('port', 9876)
    if isinstance(port, bool) or not isinstance(port, int) or not (1 <= port <= 65535):
        return 400, {'error': 'port must be an integer between 1 and 65535'}

    vault = Vault()
    psk = None
    try:
        psk = vault.get('windows-bridge-psk')
    except Exception:
        psk = None
    if not psk:
        psk = _os.environ.get('OPENBRIDGE_WINDOWS_PSK') or None

    if not enabled:
        _server_mod.stop_windows_bridge(server)
        return 200, {
            'ok': True,
            'enabled': False,
            'psk_configured': bool(psk),
            'sealed': True,
            'port': None,
        }

    if not psk:
        psk = _secrets.token_urlsafe(32)
        setter = getattr(vault, 'set', None) or getattr(vault, 'put', None) or getattr(vault, 'store', None)
        if not callable(setter):
            return 503, {'error': 'credential vault unavailable for storing windows-bridge-psk'}
        try:
            setter('windows-bridge-psk', psk)
        except Exception as exc:
            return 503, {'error': f'failed to store windows-bridge-psk: {type(exc).__name__}'}

    try:
        bridge = _server_mod.start_windows_bridge(port=port, server=server, psk=psk, force_sealed=True)
    except Exception as exc:
        return 409, {'error': _redact_secrets(str(exc) or type(exc).__name__, psk)}

    actual_port = getattr(bridge, 'port', port)
    if isinstance(actual_port, bool) or not isinstance(actual_port, int):
        actual_port = port
    return 200, {
        'ok': True,
        'enabled': True,
        'psk_configured': True,
        'sealed': True,
        'port': actual_port,
    }


def get(server, path, query, headers=None):
    denied = check_rbac(server, headers, _rbac_action_for_get(path), resource=path)
    if denied is not None:
        return denied
    if path == '/api/v2/ai/providers':
        return ai_providers(path)
    if path == '/api/v2/tuya/devices':
        from ..adapters import tuya_local as TL
        links = TL.owner_links() or []
        devices = [_tuya_public_device(d) for d in links]
        return 200, {'ok': True, 'devices': devices, 'count': len(devices)}
    if path == '/api/v2/smarthome/probe':
        return _probe_smarthome(server)
    if path == '/api/v2/voice/oracle/status':
        from ..ai import oracle as Oracle
        st = Oracle.status()
        st['glasses_connected'] = bool(
            getattr(server, 'glasses_hub', None)
            or getattr(server, 'engo_bridge', None)
            or getattr(server, 'activelook', None)
        )
        return 200, st
    if path == '/api/v2/voice/stt/status':
        from ..ai import stt_local
        return 200, stt_local.status()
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
    if path == '/api/v2/skill_packs/suggest':
        from ..runtime import skill_packs as SP
        lang = (q.get('lang') or ['en'])[0] or 'en'
        raw_devs = _snapshot_devices(server)
        dev_map = ({d['key']: d for d in raw_devs if isinstance(d, dict) and d.get('key')}
                   if isinstance(raw_devs, list) else (raw_devs or {}))
        return 200, {'suggestions': SP.suggest(dev_map, lang=lang)}
    if path == '/api/v2/nl/feedback':
        from ..runtime import nl_plan as NLP
        try:
            limit = int((q.get('limit') or ['50'])[0])
        except ValueError:
            return 400, {'error': 'limit must be an integer'}
        if not 1 <= limit <= 500:
            return 400, {'error': 'limit must be between 1 and 500'}
        return 200, {'feedback': NLP.list_plan_feedback(limit=limit, path=_nl_feedback_path(server))}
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
        def _tuya_setting_spec(spec):
            if isinstance(spec, tuple) and len(spec) == 3 and spec[0] == 'range':
                return {'range': [spec[1], spec[2]]}
            return list(spec)
        sw_prof = tl.PROFILES.get('tuya-switch-v1', {})
        return 200, {'android': {'actions': aa.ACTIONS, 'keys': sorted(aa.KEYS), 'tv_only_keys': sorted(aa.TV_ONLY),
                                 'settings': {k: {'range': v[2]} for k, v in aa.SETTINGS.items()},
                                 'primitives': ['device_capabilities', 'device_action', 'device_macro']},
                     'tuya_vacuum': {'commands': {k: list(v[1]) for k, v in tl.COMMANDS.items()}, 'settings': {k: list(v[1]) for k, v in tl.WRITABLE.items()},
                                     'primitives': ['tuya_command', 'tuya_setting', 'tuya_undo']},
                     'tuya_switch': {'profile': 'tuya-switch-v1',
                                     'commands': {k: list(v[1]) for k, v in sw_prof.get('commands', {}).items()},
                                     'settings': {k: _tuya_setting_spec(v[1]) for k, v in sw_prof.get('writable', {}).items()},
                                     'primitives': ['tuya_command', 'tuya_setting', 'tuya_undo']},
                     'tuya_profiles': {pid: {'commands': {k: list(v[1]) for k, v in p.get('commands', {}).items()},
                                             'settings': {k: _tuya_setting_spec(v[1]) for k, v in p.get('writable', {}).items()}}
                                       for pid, p in tl.PROFILES.items()},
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
    if path == '/api/v2/automations':
        eng = automation_engine(server)
        aid = (q.get('automation_id') or [None])[0] or None
        scope_filter = (q.get('scope') or [None])[0] or None
        fav_filter = None
        fav_raw = (q.get('favorite') or [None])[0]
        if fav_raw is not None and fav_raw != '':
            low = str(fav_raw).strip().lower()
            if low in ('1', 'true', 'yes', 'on'):
                fav_filter = True
            elif low in ('0', 'false', 'no', 'off'):
                fav_filter = False
            else:
                return 400, {'error': 'favorite must be a boolean'}
        try:
            limit = int((q.get('limit') or ['50'])[0])
        except ValueError:
            return 400, {'error': 'limit must be an integer'}
        if not 1 <= limit <= 500:
            return 400, {'error': 'limit must be between 1 and 500'}
        with eng._lock:
            autos = [
                _serialize_automation(a)
                for a in eng._automations.values()
                if (aid is None or a.automation_id == aid)
                and (scope_filter is None or getattr(a, 'scope', 'household') == scope_filter)
                and (fav_filter is None or bool(getattr(a, 'favorite', False)) is fav_filter)
            ]
        traces = [t.to_dict() for t in eng.list_traces(automation_id=aid, limit=limit)]
        return 200, {'automations': autos, 'traces': traces, 'upcoming': eng.upcoming(limit=5)}
    if path == '/api/v2/automations/upcoming':
        eng = automation_engine(server)
        try:
            limit = int((q.get('limit') or ['5'])[0])
        except ValueError:
            return 400, {'error': 'limit must be an integer'}
        if not 1 <= limit <= 500:
            return 400, {'error': 'limit must be between 1 and 500'}
        horizon_s, err_msg = _parse_float_param(q, 'horizon_s', 86400.0)
        if err_msg or not _is_finite_number(horizon_s) or horizon_s <= 0:
            return 400, {'error': 'horizon_s must be a positive number'}
        now_ts, err_msg = _parse_float_param(q, 'now', None)
        if err_msg or (now_ts is not None and not _is_finite_number(now_ts)):
            return 400, {'error': 'now must be a finite number'}
        return 200, {'upcoming': eng.upcoming(limit=limit, horizon_s=horizon_s, now=now_ts)}
    if path == '/api/v2/blueprints':
        eng = automation_engine(server)
        return 200, {'blueprints': [_serialize_blueprint(bp) for bp in eng.list_blueprints()]}
    if path == '/api/v2/history':
        import time as _time
        from .timeseries import TimeSeriesError
        entity_id = (q.get('entity_id') or [''])[0]
        metric = (q.get('metric') or [''])[0]
        if not entity_id or not metric:
            return 400, {'error': 'entity_id and metric are required'}
        now = _time.time()
        end_ts, err_msg = _parse_float_param(q, 'end_ts', now)
        if err_msg:
            return 400, {'error': err_msg}
        start_ts, err_msg = _parse_float_param(q, 'start_ts', end_ts - 86400.0)
        if err_msg:
            return 400, {'error': err_msg}
        bucket = (q.get('bucket') or ['hour'])[0] or 'hour'
        try:
            series = timeseries_store(server).query_series(entity_id, metric, start_ts, end_ts, bucket=bucket)
        except TimeSeriesError as e:
            return 400, {'error': str(e)}
        return 200, {
            'entity_id': entity_id,
            'metric': metric,
            'start_ts': start_ts,
            'end_ts': end_ts,
            'bucket': bucket,
            'series': series,
        }
    if path == '/api/v2/energy':
        import time as _time
        from .timeseries import TimeSeriesError
        now = _time.time()
        end_ts, err_msg = _parse_float_param(q, 'end_ts', now)
        if err_msg:
            return 400, {'error': err_msg}
        start_ts, err_msg = _parse_float_param(q, 'start_ts', end_ts - 86400.0)
        if err_msg:
            return 400, {'error': err_msg}
        bucket = (q.get('bucket') or ['day'])[0] or 'day'
        try:
            return 200, timeseries_store(server).energy_summary(start_ts, end_ts, bucket=bucket)
        except TimeSeriesError as e:
            return 400, {'error': str(e)}
    if path == '/api/v2/audit':
        fmt = ((q.get('format') or ['json'])[0] or 'json').lower()
        if fmt not in ('json', 'syslog', 'otlp'):
            return 400, {'error': "format must be 'json', 'syslog', or 'otlp'"}
        actor_filter = (q.get('actor') or [None])[0] or None
        action_filter = (q.get('action') or [None])[0] or None
        limit_raw = (q.get('limit') or [None])[0]
        limit = None
        if limit_raw not in (None, ''):
            try:
                limit = int(limit_raw)
            except ValueError:
                return 400, {'error': 'limit must be an integer'}
            if not 1 <= limit <= 5000:
                return 400, {'error': 'limit must be between 1 and 5000'}
        log = audit_log(server)
        ver = log.verify_chain()
        chain = {
            'valid': ver.valid,
            'entries_checked': ver.entries_checked,
            'head_hash': ver.head_hash,
            'error_seq': ver.error_seq,
            'error_reason': ver.error_reason,
        }
        if fmt == 'syslog':
            return 200, {
                'format': 'syslog',
                'messages': log.export_syslog_rfc5424(),
                'chain': chain,
            }
        if fmt == 'otlp':
            otlp = log.export_otlp_logs()
            return 200, {
                'format': 'otlp',
                'resourceLogs': otlp['resourceLogs'],
                'chain': chain,
            }
        entries = [e.to_dict() for e in log.read_entries(actor=actor_filter, action=action_filter, limit=limit)]
        return 200, {
            'format': 'json',
            'entries': entries,
            'chain': chain,
        }
    if path == '/api/v2/fleet':
        mgr = fleet_manager(server)
        site_filter = (q.get('site_id') or [None])[0] or None
        status_filter = (q.get('status') or [None])[0] or None
        timeout_raw = (q.get('offline_timeout_s') or [None])[0]
        if timeout_raw not in (None, ''):
            timeout_s, err_msg = _parse_float_param(q, 'offline_timeout_s', 120.0)
            if err_msg or timeout_s is None or timeout_s < 0:
                return 400, {'error': 'offline_timeout_s must be a non-negative number'}
            mgr.detect_offline_nodes(timeout_seconds=timeout_s)
        nodes = mgr.list_nodes(site_id=site_filter, status=status_filter)
        all_nodes = mgr.list_nodes(site_id=site_filter)
        counts = {'total': len(all_nodes), 'online': 0, 'degraded': 0, 'offline': 0}
        for node in all_nodes:
            counts[node.status] = counts.get(node.status, 0) + 1
        if counts['total'] == 0:
            overall = 'empty'
        elif counts['offline'] > 0 or counts['degraded'] > 0:
            overall = 'degraded'
        else:
            overall = 'healthy'
        return 200, {
            'nodes': [n.to_dict() for n in nodes],
            'sites': mgr.list_sites(),
            'health': {
                'status': overall,
                'counts': counts,
            },
        }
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
    if path == '/api/v2/voice/stt/install':
        from ..ai import stt_local
        try:
            installed = bool(stt_local.install_tiny_model())
        except voice_stt.STTBlocked as e:
            return 409, {'error': str(e), 'status': stt_local.status()}
        try:
            stt_local.prewarm()
        except Exception:
            pass
        return 200, {'installed': installed, 'status': stt_local.status()}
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


# Looked up as dict keys all over the v2 handlers: a list or an object there is a malformed request, whatever the route.
_IDENTIFIERS = ('id', 'relay_id', 'skill_id', 'primitive_id', 'layout_id', 'transplant_id', 'form_factor', 'question',
                'task')


def post(server, path, body, headers=None):
    denied = check_rbac(server, headers, _rbac_action_for_post(path), resource=path)
    if denied is not None:
        return denied
    if path.startswith('/api/v2/ai/providers'):
        return ai_providers(path, body if body is not None else {})
    if not isinstance(body, dict):
        return 400, {'error': 'body must be a JSON object'}
    for field in _IDENTIFIERS:
        if isinstance(body.get(field), (list, dict)):
            return 400, {'error': field + ' must be a string'}
    if path in (
        '/api/v2/tuya/scan',
        '/api/v2/tuya/link',
        '/api/v2/tuya/cloud-import',
        '/api/v2/tuya/unlink',
        '/api/v2/tuya/qr-start',
        '/api/v2/tuya/qr-poll',
        '/api/v2/ha/publish-mqtt',
    ):
        return _post_tuya_or_ha(server, path, body)
    if path == '/api/v2/windows-bridge/toggle':
        return _toggle_windows_bridge(server, body)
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
                actor, _role = _audit_actor(server, headers)
                principal = None
                if _is_rbac_enabled(server) and headers:
                    _p, _err = _authenticate_headers(server, headers)
                    if _err is None and _p is not None:
                        principal = _p
                scope = body.get('scope', 'household')
                if not isinstance(scope, str) or not scope:
                    return 400, {'error': 'scope must be a non-empty string'}
                owner = body.get('owner')
                if owner is not None and not isinstance(owner, str):
                    return 400, {'error': 'owner must be a string'}
                return 200, W.run(
                    body,
                    router(server),
                    journal,
                    wid,
                    actor=actor,
                    scope=scope,
                    owner=owner,
                    principal=principal,
                )
            if path == '/api/v2/orchestration/approve':
                if not isinstance(body.get('consent'), bool):
                    return 400, {'error': 'consent must be an explicit boolean (true approves, false denies)'}
                return 200, W.approve(str(body.get('workflow_id', '')), str(body.get('step_id', '')),
                                      body['consent'], router(server), journal)
            return 200, W.cancel(str(body.get('workflow_id', '')), journal)
        except W.WorkflowPermissionError as e:
            return 403, {'error': str(e)}
        except W.WorkflowError as e:
            return 400, {'error': str(e)}
    if path == '/api/v2/composer/compose' and isinstance(body, dict):
        # Dry run: deterministic allow/refuse per step, no dispatch, no consent needed.
        from ..runtime import composer as comp
        devices = _snapshot_devices(server)
        try:
            if not isinstance(body.get('proposal'), dict):
                raise comp.ComposerError('proposal must be an object with steps[1..8]')
            prop = comp.proposal_from_doc(body['proposal'])
            return 200, comp.compose(prop, devices, router(server))
        except comp.ComposerError as e:
            return 400, {'error': str(e)}
    if path == '/api/v2/composer/revise':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from ..runtime import composer as comp
        devices = _snapshot_devices(server)
        try:
            composed = body.get('composed')
            if not isinstance(composed, dict):
                raise comp.ComposerError('composed must be an object')
            edits = body.get('edits')
            if edits is None:
                raise comp.ComposerError('edits is required')
            kw = {}
            if 'policy' in body and body['policy'] is not None:
                kw['policy'] = body['policy']
            return 200, comp.revise_composed(composed, edits, devices, router(server), **kw)
        except comp.ComposerError as e:
            return 400, {'error': str(e)}
    if path == '/api/v2/composer/compose_automation':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from ..runtime import composer as comp
        devices = _snapshot_devices(server)
        try:
            raw_prop = body.get('proposal')
            if raw_prop is None and 'steps' in body:
                raw_prop = body
            if not isinstance(raw_prop, dict):
                raise comp.ComposerError('proposal must be an object with steps[1..8]')
            prop = comp.proposal_from_doc(raw_prop)
            res = comp.compose_automation(
                prop,
                devices,
                router(server),
                triggers=body.get('triggers'),
                conditions=body.get('conditions'),
                name=body.get('name'),
                description=body.get('description') or '',
                scope=body.get('scope', 'household'),
                owner=body.get('owner') or 'owner',
                timezone_name=body.get('timezone_name') or body.get('timezone') or 'UTC',
                policy=body.get('policy'),
            )
            if isinstance(res, dict):
                if isinstance(res.get('automation'), dict):
                    res['automation']['enabled'] = False
                    res['automation']['consent_granted'] = False
                    if 'enabled' in res:
                        res['enabled'] = False
                    if 'consent_granted' in res:
                        res['consent_granted'] = False
                else:
                    res['enabled'] = False
                    res['consent_granted'] = False
            return 200, res
        except comp.ComposerError as e:
            return 400, {'error': str(e)}
    if path == '/api/v2/nl/feedback':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from ..runtime import nl_plan as NLP
        plan_id = body.get('plan_id') if 'plan_id' in body else body.get('utterance')
        if not isinstance(plan_id, str) or not plan_id.strip():
            return 400, {'error': 'plan_id (or utterance) must be a non-empty string'}
        rating = body.get('rating') if 'rating' in body else body.get('verdict')
        if rating not in ('up', 'down'):
            return 400, {'error': "rating (or verdict) must be 'up' or 'down'"}
        comment = body.get('comment', '')
        if comment is None:
            comment = ''
        elif not isinstance(comment, str):
            return 400, {'error': 'comment must be a string'}
        reason_code = body.get('reason_code')
        if reason_code is not None and not isinstance(reason_code, str):
            return 400, {'error': 'reason_code must be a string'}
        try:
            entry = NLP.record_plan_feedback(
                plan_id.strip(),
                rating,
                comment=comment,
                reason_code=reason_code,
                path=_nl_feedback_path(server),
            )
            return 200, {'ok': True, 'feedback': entry}
        except ValueError as e:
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
        for field in ('text', 'source', 'target', 'match'):
            if path == '/api/v2/migrate/propose' and not isinstance(body.get(field), (str, type(None))):
                return 400, {'error': field + ' must be a string'}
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
            if not isinstance(body.get('name'), (str, type(None))):
                return 400, {'error': 'name must be a string'}
            if body.get('draft') and server.fabric_snapshot is None:
                return 409, {'error': 'No graph yet; execute bounded_discovery first'}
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
    if path == '/api/v2/automations':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        import secrets as _secrets
        from .automations import Automation, AutomationError
        eng = automation_engine(server)
        op = body.get('op') or body.get('action')
        actor, role = _audit_actor(server, headers)
        try:
            if op in ('delete', 'remove') or body.get('delete') is True:
                aid = body.get('automation_id')
                if not isinstance(aid, str) or not aid:
                    return 400, {'error': 'automation_id is required'}
                if not eng.remove_automation(aid):
                    return 404, {'error': 'unknown automation'}
                return 200, {'deleted': True, 'automation_id': aid}
            if op in ('enable', 'disable', 'set_enabled') or (
                op is None
                and 'enabled' in body
                and 'triggers' not in body
                and 'actions' not in body
                and 'blueprint_id' not in body
                and 'script' not in body
                and 'script_source' not in body
            ):
                aid = body.get('automation_id')
                if not isinstance(aid, str) or not aid:
                    return 400, {'error': 'automation_id is required'}
                if op == 'enable':
                    enabled_val = True
                elif op == 'disable':
                    enabled_val = False
                else:
                    enabled_val = body.get('enabled')
                    if not isinstance(enabled_val, bool):
                        return 400, {'error': 'enabled must be a boolean'}
                if 'consent' in body and not isinstance(body['consent'], bool):
                    return 400, {'error': 'consent must be a boolean'}
                prev_consent = None
                changed_consent = False
                try:
                    if enabled_val and body.get('consent') is True:
                        with eng._lock:
                            target = eng._automations.get(aid)
                            if target is not None:
                                prev_consent = getattr(target, 'consent_granted', False)
                                target.consent_granted = True
                                changed_consent = True
                    auto = eng.set_enabled(aid, enabled_val, actor=actor, role=role)
                except AutomationError:
                    if changed_consent:
                        with eng._lock:
                            target = eng._automations.get(aid)
                            if target is not None:
                                target.consent_granted = prev_consent
                    raise
                return 200, {'automation': _serialize_automation(auto)}
            for flag in ('enabled', 'dry_run', 'rollback_on_error', 'paused', 'favorite', 'draft', 'consent'):
                if flag in body and not isinstance(body[flag], bool):
                    return 400, {'error': f'{flag} must be a boolean'}
            if body.get('name') is not None and not isinstance(body.get('name'), str):
                return 400, {'error': 'name must be a string'}
            if op == 'instantiate' or (op is None and 'blueprint_id' in body):
                bp_id = body.get('blueprint_id')
                if not isinstance(bp_id, str) or not bp_id:
                    return 400, {'error': 'blueprint_id is required'}
                aid = body.get('automation_id') or ('auto-' + _secrets.token_hex(4))
                inputs = body.get('inputs') if 'inputs' in body else (body.get('params') or {})
                name = body.get('name')
                if name and hasattr(eng, 'ensure_unique_name'):
                    unique = eng.ensure_unique_name(name, exclude_id=aid)
                    if isinstance(unique, str):
                        name = unique
                auto = eng.instantiate_blueprint(
                    bp_id,
                    aid,
                    inputs,
                    register=True,
                    name=name,
                    enabled=body.get('enabled', True),
                    dry_run=body.get('dry_run', False),
                    rollback_on_error=body.get('rollback_on_error', False),
                )
                return 200, {'automation': _serialize_automation(auto)}
            if op in (None, 'create', 'register', 'upsert'):
                aid = body.get('automation_id') or ('auto-' + _secrets.token_hex(4))
                if not isinstance(aid, str) or not aid:
                    return 400, {'error': 'automation_id must be a non-empty string'}
                draft = body.get('draft', False)
                consent_granted = body.get('consent') is True
                tz_name = body.get('timezone_name') if 'timezone_name' in body else body.get('timezone')
                if tz_name is not None and not isinstance(tz_name, str):
                    return 400, {'error': 'timezone_name must be a string'}
                lat = body.get('latitude')
                lon = body.get('longitude')
                if lat is not None and not _is_finite_number(lat):
                    return 400, {'error': 'latitude must be a finite number'}
                if lon is not None and not _is_finite_number(lon):
                    return 400, {'error': 'longitude must be a finite number'}
                for sk in ('scope', 'owner', 'source', 'script_source'):
                    if body.get(sk) is not None and not isinstance(body.get(sk), str):
                        return 400, {'error': f'{sk} must be a string'}
                extra_kw = {'consent_granted': consent_granted}
                if body.get('scope') is not None:
                    extra_kw['scope'] = body['scope']
                if body.get('owner') is not None:
                    extra_kw['owner'] = body['owner']
                elif _is_rbac_enabled(server):
                    extra_kw['owner'] = actor
                if 'paused' in body:
                    extra_kw['paused'] = body['paused']
                if 'favorite' in body:
                    extra_kw['favorite'] = body['favorite']
                if tz_name is not None:
                    extra_kw['timezone_name'] = tz_name
                if lat is not None:
                    extra_kw['latitude'] = float(lat)
                if lon is not None:
                    extra_kw['longitude'] = float(lon)
                if body.get('source') is not None:
                    extra_kw['source'] = body['source']
                if body.get('script_source') is not None:
                    extra_kw['script_source'] = body['script_source']

                raw_script = body.get('script') if 'script' in body else (
                    body.get('script_source') if ('triggers' not in body and 'actions' not in body) else None
                )
                if raw_script is not None and 'triggers' not in body and 'actions' not in body:
                    if not isinstance(raw_script, str):
                        return 400, {'error': 'script must be a string'}
                    from ..runtime import script_editor as SE
                    devices = _snapshot_devices(server)
                    with eng._lock:
                        existing_names = [
                            a.name for a in eng._automations.values()
                            if a.automation_id != aid and getattr(a, 'name', None)
                        ]
                    parsed = SE.parse_script(
                        raw_script,
                        devices=devices,
                        router=router(server),
                        existing_names=existing_names,
                    )
                    draft_obj = parsed.get('draft') if isinstance(parsed, dict) and 'draft' in parsed else parsed
                    auto_obj = SE.draft_to_automation(draft_obj)
                    auto_obj.automation_id = aid
                    if body.get('name'):
                        auto_obj.name = body['name']
                    if auto_obj.name and hasattr(eng, 'ensure_unique_name'):
                        unique = eng.ensure_unique_name(auto_obj.name, exclude_id=aid)
                        if isinstance(unique, str):
                            auto_obj.name = unique
                    auto_obj.enabled = body.get('enabled', False if draft else auto_obj.enabled)
                    auto_obj.dry_run = body.get('dry_run', auto_obj.dry_run)
                    auto_obj.rollback_on_error = body.get('rollback_on_error', auto_obj.rollback_on_error)
                    extra_kw.setdefault('script_source', raw_script)
                    for k, v in extra_kw.items():
                        setattr(auto_obj, k, v)
                    if draft:
                        auto = eng.register_draft(auto_obj, devices=devices)
                    else:
                        auto = eng.register_automation(auto_obj)
                    return 200, {'automation': _serialize_automation(auto)}

                triggers = body.get('triggers', []) if draft else body.get('triggers')
                actions = body.get('actions', []) if draft else body.get('actions')
                conditions = body.get('conditions', [])
                if not isinstance(triggers, list) or not isinstance(actions, list) or not isinstance(conditions, list):
                    return 400, {'error': 'triggers, actions and optional conditions must be lists'}
                name = body.get('name') or ''
                if name and hasattr(eng, 'ensure_unique_name'):
                    unique = eng.ensure_unique_name(name, exclude_id=aid)
                    if isinstance(unique, str):
                        name = unique
                auto_obj = Automation(
                    automation_id=aid,
                    triggers=triggers,
                    actions=actions,
                    conditions=conditions,
                    name=name,
                    enabled=body.get('enabled', False if draft else True),
                    dry_run=body.get('dry_run', False),
                    rollback_on_error=body.get('rollback_on_error', False),
                    **extra_kw,
                )
                if draft:
                    auto = eng.register_draft(auto_obj, devices=_snapshot_devices(server))
                else:
                    auto = eng.register_automation(auto_obj)
                return 200, {'automation': _serialize_automation(auto)}
            return 400, {'error': f'unsupported op: {op!r}'}
        except ValueError as e:          # AutomationError, or a script that cannot be read
            return _automation_error_response(e)
    if path == '/api/v2/automations/validate':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from .automations import Automation, AutomationError
        eng = automation_engine(server)
        devices = _snapshot_devices(server)
        try:
            spec = body['automation'] if isinstance(body.get('automation'), dict) else body
            if (
                'automation_id' in spec
                and 'triggers' not in spec
                and 'actions' not in spec
                and isinstance(spec.get('automation_id'), str)
                and spec['automation_id']
            ):
                with eng._lock:
                    auto_obj = eng._automations.get(spec['automation_id'])
                if auto_obj is None:
                    return 404, {'error': 'unknown automation', 'code': 'not_found'}
            else:
                triggers = spec.get('triggers', [])
                actions = spec.get('actions', [])
                conditions = spec.get('conditions', [])
                if not isinstance(triggers, list) or not isinstance(actions, list) or not isinstance(conditions, list):
                    return 400, {'error': 'triggers, actions and optional conditions must be lists'}
                tz_name = spec.get('timezone_name') if 'timezone_name' in spec else spec.get('timezone')
                if tz_name is not None and not isinstance(tz_name, str):
                    return 400, {'error': 'timezone_name must be a string'}
                lat = spec.get('latitude')
                lon = spec.get('longitude')
                if lat is not None and not _is_finite_number(lat):
                    return 400, {'error': 'latitude must be a finite number'}
                if lon is not None and not _is_finite_number(lon):
                    return 400, {'error': 'longitude must be a finite number'}
                extra_kw = {'consent_granted': spec.get('consent') is True}
                for sk in ('scope', 'owner', 'source', 'script_source'):
                    if spec.get(sk) is not None:
                        if not isinstance(spec[sk], str):
                            return 400, {'error': f'{sk} must be a string'}
                        extra_kw[sk] = spec[sk]
                if tz_name is not None:
                    extra_kw['timezone_name'] = tz_name
                if lat is not None:
                    extra_kw['latitude'] = float(lat)
                if lon is not None:
                    extra_kw['longitude'] = float(lon)
                auto_obj = Automation(
                    automation_id=str(spec.get('automation_id') or 'validate-preview'),
                    triggers=triggers,
                    actions=actions,
                    conditions=conditions,
                    name=str(spec.get('name') or ''),
                    enabled=bool(spec.get('enabled', False)),
                    dry_run=bool(spec.get('dry_run', False)),
                    rollback_on_error=bool(spec.get('rollback_on_error', False)),
                    **extra_kw,
                )
            res = eng.validate_automation_detailed(auto_obj, devices=devices)
            if isinstance(res, dict):
                return 200, res
            errs = list(res or ())
            return 200, {'valid': len(errs) == 0, 'errors': errs}
        except AutomationError as e:
            return _automation_error_response(e)
    if path == '/api/v2/automations/enable':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from .automations import AutomationError
        eng = automation_engine(server)
        aid = body.get('automation_id')
        if not isinstance(aid, str) or not aid:
            return 400, {'error': 'automation_id is required'}
        enabled_val = body.get('enabled', True)
        if not isinstance(enabled_val, bool):
            return 400, {'error': 'enabled must be a boolean'}
        if 'consent' in body and not isinstance(body['consent'], bool):
            return 400, {'error': 'consent must be a boolean'}
        actor, role = _audit_actor(server, headers)
        prev_consent = None
        changed_consent = False
        try:
            if enabled_val:
                if body.get('consent') is False:
                    raise AutomationError(
                        f'consent required to enable automation {aid!r}',
                        code='consent_required',
                    )
                with eng._lock:
                    target = eng._automations.get(aid)
                    if target is not None:
                        if body.get('consent') is True:
                            prev_consent = getattr(target, 'consent_granted', False)
                            target.consent_granted = True
                            changed_consent = True
                        elif not getattr(target, 'consent_granted', False):
                            raise AutomationError(
                                f'consent required to enable automation {aid!r}',
                                code='consent_required',
                            )
            auto = eng.set_enabled(aid, enabled_val, actor=actor, role=role)
            return 200, {'automation': _serialize_automation(auto)}
        except AutomationError as e:
            if changed_consent:
                with eng._lock:
                    target = eng._automations.get(aid)
                    if target is not None:
                        target.consent_granted = prev_consent
            return _automation_error_response(e)
    if path == '/api/v2/automations/pause':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from .automations import AutomationError
        eng = automation_engine(server)
        aid = body.get('automation_id')
        if not isinstance(aid, str) or not aid:
            return 400, {'error': 'automation_id is required'}
        paused_val = body.get('paused', True)
        if not isinstance(paused_val, bool):
            return 400, {'error': 'paused must be a boolean'}
        actor, role = _audit_actor(server, headers)
        try:
            auto = eng.set_paused(aid, paused_val, actor=actor, role=role)
            return 200, {'automation': _serialize_automation(auto)}
        except AutomationError as e:
            return _automation_error_response(e)
    if path == '/api/v2/automations/favorite':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from .automations import AutomationError
        eng = automation_engine(server)
        aid = body.get('automation_id')
        if not isinstance(aid, str) or not aid:
            return 400, {'error': 'automation_id is required'}
        fav_val = body.get('favorite', True)
        if not isinstance(fav_val, bool):
            return 400, {'error': 'favorite must be a boolean'}
        try:
            auto = eng.set_favorite(aid, fav_val)
            return 200, {'automation': _serialize_automation(auto)}
        except AutomationError as e:
            return _automation_error_response(e)
    if path == '/api/v2/automations/script/parse':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from ..runtime import script_editor as SE
        from .automations import AutomationError
        text = body.get('script') if 'script' in body else body.get('text')
        if not isinstance(text, str):
            return 400, {'error': 'text or script string is required'}
        eng = automation_engine(server)
        exclude_id = body.get('exclude_id') if isinstance(body.get('exclude_id'), str) else None
        with eng._lock:
            existing_names = [
                a.name for a in eng._automations.values()
                if a.automation_id != exclude_id and getattr(a, 'name', None)
            ]
        devices = _snapshot_devices(server)
        try:
            parsed = SE.parse_script(text, devices=devices, router=router(server), existing_names=existing_names)
            if body.get('save') is True or body.get('register') is True:
                draft_obj = parsed.get('draft') if isinstance(parsed, dict) and 'draft' in parsed else parsed
                auto_obj = SE.draft_to_automation(draft_obj)
                auto_obj.consent_granted = body.get('consent') is True
                auto_obj.enabled = False
                if body.get('draft') is True or (isinstance(parsed, dict) and (parsed.get('draft_errors') or parsed.get('errors'))):
                    saved = eng.register_draft(auto_obj, devices=devices)
                else:
                    saved = eng.register_automation(auto_obj)
                out = dict(parsed) if isinstance(parsed, dict) else {'draft': parsed}
                out['automation'] = _serialize_automation(saved)
                return 200, out
            if isinstance(parsed, dict):
                return 200, parsed
            if hasattr(parsed, 'to_dict'):
                return 200, parsed.to_dict()
            return 200, {'draft': parsed}
        except AutomationError as e:
            return _automation_error_response(e)
        except ValueError as e:
            return _automation_error_response(e)
    if path == '/api/v2/automations/script/validate':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from ..runtime import script_editor as SE
        from .automations import AutomationError
        text = body.get('script') if 'script' in body else body.get('text')
        if not isinstance(text, str):
            return 400, {'error': 'text or script string is required'}
        eng = automation_engine(server)
        exclude_id = body.get('exclude_id') if isinstance(body.get('exclude_id'), str) else None
        with eng._lock:
            existing_names = [
                a.name for a in eng._automations.values()
                if a.automation_id != exclude_id and getattr(a, 'name', None)
            ]
        try:
            res = SE.validate_script(
                text,
                devices=_snapshot_devices(server),
                router=router(server),
                existing_names=existing_names,
            )
            if isinstance(res, dict):
                return 200, res
            if hasattr(res, 'to_dict'):
                return 200, res.to_dict()
            return 200, {'result': res}
        except AutomationError as e:
            return _automation_error_response(e)
        except ValueError as e:
            return _automation_error_response(e)
    if path == '/api/v2/automations/script/export':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from ..runtime import script_editor as SE
        from .automations import AutomationError
        eng = automation_engine(server)
        devices = _snapshot_devices(server)
        try:
            aid = body.get('automation_id')
            if isinstance(aid, str) and aid and 'automation' not in body and 'triggers' not in body and 'actions' not in body:
                with eng._lock:
                    target = eng._automations.get(aid)
                if target is None:
                    return 404, {'error': 'unknown automation', 'code': 'not_found'}
                out = SE.dump_script(target, devices=devices)
                if isinstance(out, dict):
                    return 200, out
                return 200, {'automation_id': aid, 'script': out, 'text': out}
            target = body.get('automation') if isinstance(body.get('automation'), dict) else (
                body if ('triggers' in body or 'actions' in body or 'name' in body) else None
            )
            if target is None:
                return 400, {'error': 'automation_id or automation object is required'}
            out = SE.dump_script(target, devices=devices)
            if isinstance(out, dict):
                return 200, out
            return 200, {'script': out, 'text': out}
        except AutomationError as e:
            return _automation_error_response(e)
        except ValueError as e:
            return _automation_error_response(e)
    if path == '/api/v2/automations/script/autocomplete':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from ..runtime import script_editor as SE
        text = body.get('script') if 'script' in body else body.get('text', '')
        if not isinstance(text, str):
            return 400, {'error': 'text or script must be a string'}
        cursor = body.get('cursor')
        if cursor is not None and (isinstance(cursor, bool) or not isinstance(cursor, int) or cursor < 0):
            return 400, {'error': 'cursor must be a non-negative integer'}
        try:
            res = SE.autocomplete_script(
                text,
                cursor=cursor,
                devices=_snapshot_devices(server),
                router=router(server),
            )
            if isinstance(res, dict):
                return 200, res
            items = list(res or ())
            return 200, {'suggestions': items, 'items': items}
        except ValueError as e:
            return _automation_error_response(e)
    if path == '/api/v2/automations/trigger':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        import math as _math
        from .automations import AutomationError
        eng = automation_engine(server)
        try:
            if (
                body.get('undo') is True
                or body.get('op') == 'undo'
                or body.get('action') == 'undo'
                or 'undo_run_id' in body
            ):
                run_id = body.get('run_id') or body.get('undo_run_id')
                if not isinstance(run_id, str) or not run_id:
                    return 400, {'error': 'run_id is required for undo'}
                trace = eng.undo_run(run_id)
                return 200, {'trace': trace.to_dict()}
            dry_run = body.get('dry_run')
            if dry_run is not None and not isinstance(dry_run, bool):
                return 400, {'error': 'dry_run must be a boolean'}
            ts = body.get('ts')
            if ts is not None and (
                isinstance(ts, bool) or not isinstance(ts, (int, float)) or not _math.isfinite(ts)
            ):
                return 400, {'error': 'ts must be a finite number'}
            if 'automation_id' in body:
                aid = body.get('automation_id')
                if not isinstance(aid, str) or not aid:
                    return 400, {'error': 'automation_id must be a non-empty string'}
                payload = body.get('payload')
                if payload is None:
                    payload = {}
                elif not isinstance(payload, dict):
                    return 400, {'error': 'payload must be an object'}
                with eng._lock:
                    auto = eng._automations.get(aid)
                    if auto is None:
                        return 404, {'error': 'unknown automation'}
                    now = eng._clock() if ts is None else float(ts)
                    trace = eng._execute_automation(
                        auto,
                        trigger_type='manual',
                        trigger_payload=payload,
                        now=now,
                        dry_run=dry_run,
                    )
                return 200, {'trace': trace.to_dict()}
            if body.get('tick') is True:
                traces = eng.tick(now=ts, dry_run=dry_run)
                return 200, {'traces': [t.to_dict() for t in traces]}
            if 'event_type' in body:
                ev = body.get('event_type')
                if not isinstance(ev, str) or not ev:
                    return 400, {'error': 'event_type must be a non-empty string'}
                traces = eng.emit_event(
                    ev,
                    entity_id=body.get('entity_id'),
                    device_id=body.get('device_id'),
                    payload=body.get('payload'),
                    ts=ts,
                    dry_run=dry_run,
                )
                return 200, {'traces': [t.to_dict() for t in traces]}
            if 'entity_id' in body and ('state' in body or 'new_state' in body):
                eid = body.get('entity_id')
                if not isinstance(eid, str) or not eid:
                    return 400, {'error': 'entity_id must be a non-empty string'}
                new_state = body['new_state'] if 'new_state' in body else body['state']
                traces = eng.emit_state(eid, new_state, ts=ts, dry_run=dry_run)
                return 200, {'traces': [t.to_dict() for t in traces]}
            return 400, {'error': 'automation_id or undo + run_id is required'}
        except AutomationError as e:
            return _automation_error_response(e)
    if path == '/api/v2/history/record':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from .timeseries import TimeSeriesError
        rec_type = body.get('type')
        if rec_type is not None and rec_type not in ('metric', 'energy'):
            return 400, {'error': "type must be 'metric' or 'energy'"}
        store = timeseries_store(server)
        try:
            is_energy = rec_type == 'energy' or (
                rec_type is None and ('source_id' in body or 'kwh' in body)
            )
            if is_energy:
                row_id = store.record_energy(
                    source_id=body.get('source_id'),
                    kind=body.get('kind'),
                    kwh=body.get('kwh'),
                    tariff_per_kwh=body.get('tariff_per_kwh', 0.0),
                    ts=body.get('ts'),
                )
                return 200, {'recorded': 'energy', 'id': row_id}
            row_id = store.record_metric(
                entity_id=body.get('entity_id'),
                metric=body.get('metric'),
                value=body.get('value'),
                unit=body.get('unit', ''),
                ts=body.get('ts'),
                tags=body.get('tags'),
            )
            return 200, {'recorded': 'metric', 'id': row_id}
        except (TimeSeriesError, ValueError) as e:
            return 400, {'error': str(e)}
    if path == '/api/v2/fleet/enroll':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from .fleet import EnrollmentError
        mgr = fleet_manager(server)
        actor, role = _audit_actor(server, headers)
        op = body.get('op') or body.get('action')
        now = body.get('now')
        if now is not None and not _is_finite_number(now):
            return 400, {'error': 'now must be a finite number'}
        if op == 'create_token' or (
            op is None and 'token' not in body and 'raw_token' not in body and 'node_id' not in body
        ):
            site_id = body.get('site_id')
            if not isinstance(site_id, str) or not site_id:
                return 400, {'error': 'site_id is required'}
            ttl_seconds = body.get('ttl_seconds', 900.0)
            if not _is_finite_number(ttl_seconds) or ttl_seconds <= 0:
                return 400, {'error': 'ttl_seconds must be a positive number'}
            allowed_tags = body.get('allowed_tags')
            if allowed_tags is not None and (
                not isinstance(allowed_tags, list) or any(not isinstance(t, str) for t in allowed_tags)
            ):
                return 400, {'error': 'allowed_tags must be a list of strings'}
            metadata = body.get('metadata')
            if metadata is not None and not isinstance(metadata, dict):
                return 400, {'error': 'metadata must be an object'}
            raw_token, tok = mgr.create_enrollment_token(
                site_id,
                ttl_seconds=float(ttl_seconds),
                allowed_tags=allowed_tags,
                metadata=metadata,
                now=now,
            )
            audit_log(server).record(
                actor, role, 'fleet:enroll_token', site_id, 'allow', {'token_id': tok.token_id}
            )
            return 200, {'token': raw_token, 'enrollment_token': tok.to_dict()}
        if op not in (None, 'enroll'):
            return 400, {'error': f'unsupported op: {op!r}'}
        raw_token = body.get('token') if 'token' in body else body.get('raw_token')
        node_id = body.get('node_id')
        hostname = body.get('hostname')
        version = body.get('version')
        for field_name, val in (
            ('token', raw_token),
            ('node_id', node_id),
            ('hostname', hostname),
            ('version', version),
        ):
            if not isinstance(val, str) or not val:
                return 400, {'error': f'{field_name} is required'}
        site_id = body.get('site_id')
        if site_id is not None and not isinstance(site_id, str):
            return 400, {'error': 'site_id must be a string'}
        tags = body.get('tags')
        if tags is not None and (not isinstance(tags, list) or any(not isinstance(t, str) for t in tags)):
            return 400, {'error': 'tags must be a list of strings'}
        metadata = body.get('metadata')
        if metadata is not None and not isinstance(metadata, dict):
            return 400, {'error': 'metadata must be an object'}
        try:
            node = mgr.enroll_node(
                raw_token,
                node_id=node_id,
                hostname=hostname,
                version=version,
                site_id=site_id,
                tags=tags,
                metadata=metadata,
                now=now,
            )
        except EnrollmentError as e:
            audit_log(server).record(actor, role, 'fleet:enroll', node_id, 'deny', {'error': str(e)})
            return 400, {'error': str(e)}
        audit_log(server).record(
            actor, role, 'fleet:enroll', node.node_id, 'allow',
            {'site_id': node.site_id, 'version': node.active_version},
        )
        return 200, {'node': node.to_dict()}
    if path == '/api/v2/fleet/heartbeat':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        from .fleet import FleetError
        node_id = body.get('node_id')
        if not isinstance(node_id, str) or not node_id:
            return 400, {'error': 'node_id is required'}
        health_ok = body.get('health_ok', True)
        if not isinstance(health_ok, bool):
            return 400, {'error': 'health_ok must be a boolean'}
        metrics = body.get('metrics')
        if metrics is not None and not isinstance(metrics, dict):
            return 400, {'error': 'metrics must be an object'}
        version = body.get('version')
        if version is not None and not isinstance(version, str):
            return 400, {'error': 'version must be a string'}
        now = body.get('now')
        if now is not None and not _is_finite_number(now):
            return 400, {'error': 'now must be a finite number'}
        try:
            node = fleet_manager(server).record_heartbeat(
                node_id,
                health_ok=health_ok,
                metrics=metrics,
                version=version,
                now=now,
            )
        except FleetError as e:
            return 404, {'error': str(e)}
        return 200, {'node': node.to_dict()}
    if path == '/api/v2/fleet/ota':
        if not isinstance(body, dict):
            return 400, {'error': 'body must be an object'}
        import base64 as _b64
        import binascii as _binascii
        from .fleet import FleetError, OtaBundle, OtaStateError, OtaVerificationError
        mgr = fleet_manager(server)
        actor, role = _audit_actor(server, headers)
        op = body.get('op') or body.get('action') or 'create'
        now = body.get('now')
        if now is not None and not _is_finite_number(now):
            return 400, {'error': 'now must be a finite number'}
        try:
            if op in ('create', 'deploy'):
                node_id = body.get('node_id')
                if not isinstance(node_id, str) or not node_id:
                    return 400, {'error': 'node_id is required'}
                bundle_raw = body.get('bundle')
                if not isinstance(bundle_raw, dict):
                    return 400, {'error': 'bundle must be an object'}
                try:
                    bundle = OtaBundle.from_dict(bundle_raw)
                except (KeyError, TypeError, ValueError) as e:
                    return 400, {'error': f'invalid bundle: {e}'}
                if 'payload_b64' in body:
                    if not isinstance(body['payload_b64'], str):
                        return 400, {'error': 'payload_b64 must be a string'}
                    try:
                        payload_bytes = _b64.b64decode(body['payload_b64'], validate=True)
                    except (_binascii.Error, ValueError):
                        return 400, {'error': 'invalid payload_b64'}
                elif 'payload' in body:
                    raw_payload = body['payload']
                    if isinstance(raw_payload, str):
                        payload_bytes = raw_payload.encode('utf-8')
                    elif isinstance(raw_payload, (bytes, bytearray)):
                        payload_bytes = bytes(raw_payload)
                    else:
                        return 400, {'error': 'payload must be a string or bytes'}
                else:
                    return 400, {'error': 'payload_b64 or payload is required'}
                verify_key = body['verify_key'] if 'verify_key' in body else getattr(server, 'ota_verify_key', None)
                if verify_key is None:
                    return 400, {'error': 'verify_key is required'}
                allow_hmac = body.get('allow_hmac_fallback', False)
                if not isinstance(allow_hmac, bool):
                    return 400, {'error': 'allow_hmac_fallback must be a boolean'}
                dep = mgr.create_ota_deployment(
                    node_id,
                    bundle,
                    payload_bytes,
                    verify_key,
                    allow_hmac_fallback=allow_hmac,
                    now=now,
                )
                audit_log(server).record(
                    actor, role, 'fleet:ota_create', node_id, 'allow',
                    {'deployment_id': dep.deployment_id, 'version': bundle.version},
                )
            elif op == 'stage':
                dep_id = body.get('deployment_id')
                if not isinstance(dep_id, str) or not dep_id:
                    return 400, {'error': 'deployment_id is required'}
                dep = mgr.stage_ota(dep_id, now=now)
                audit_log(server).record(actor, role, 'fleet:ota_stage', dep.node_id, 'allow', {'deployment_id': dep_id})
            elif op == 'activate':
                dep_id = body.get('deployment_id')
                if not isinstance(dep_id, str) or not dep_id:
                    return 400, {'error': 'deployment_id is required'}
                dep = mgr.activate_ota(dep_id, now=now)
                audit_log(server).record(actor, role, 'fleet:ota_activate', dep.node_id, 'allow', {'deployment_id': dep_id})
            elif op == 'health':
                dep_id = body.get('deployment_id')
                if not isinstance(dep_id, str) or not dep_id:
                    return 400, {'error': 'deployment_id is required'}
                healthy = body.get('healthy')
                if not isinstance(healthy, bool):
                    return 400, {'error': 'healthy must be a boolean'}
                reason = body.get('reason', '')
                if not isinstance(reason, str):
                    return 400, {'error': 'reason must be a string'}
                dep = mgr.report_ota_health(dep_id, healthy=healthy, reason=reason, now=now)
                audit_log(server).record(
                    actor, role, 'fleet:ota_health', dep.node_id,
                    'allow' if healthy else 'warn',
                    {'deployment_id': dep_id, 'state': dep.state, 'reason': dep.rollback_reason},
                )
            else:
                return 400, {'error': f'unsupported op: {op!r}'}
            node = mgr.get_node(dep.node_id)
            return 200, {'deployment': dep.to_dict(), 'node': node.to_dict() if node is not None else None}
        except OtaVerificationError as e:
            audit_log(server).record(
                actor, role, 'fleet:ota_create', str(body.get('node_id') or ''), 'deny', {'error': str(e)}
            )
            return 400, {'error': str(e), 'code': 'OTA_VERIFICATION_FAILED'}
        except OtaStateError as e:
            return 409, {'error': str(e), 'code': 'OTA_STATE_ERROR'}
        except FleetError as e:
            return (404 if 'Unknown ' in str(e) else 400), {'error': str(e)}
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
