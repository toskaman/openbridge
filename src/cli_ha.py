"""Home Assistant bridge and Tuya local CLI handlers extracted from ``cli.py``.

Headless-safe: only stdlib + lazy relative imports (the package is `src` in a checkout, `openbridge` once
installed). Shared helpers (such as ``CliError`` and monkeypatchable hooks) are resolved lazily via the running
``cli`` module to avoid circular imports while keeping attribute patching on it transparent.
"""
import sys

from .runtime._paths import top_package


def _cli():
    """The `cli` module that is running: `__main__` for `python -m src.cli` or `python -m openbridge.cli`.

    Importing it a second time would give another CliError class, and the command line would report INTERNAL."""
    name = top_package() + '.cli'
    main_mod = sys.modules.get('__main__')
    if (
        main_mod is not None
        and getattr(getattr(main_mod, '__spec__', None), 'name', None) == name
        and hasattr(main_mod, 'CliError')
    ):
        return main_mod
    mod = sys.modules.get(name)
    if mod is not None:
        return mod
    from . import cli
    return cli


# ---------------- home assistant bridge ----------------

def _ha_client(args):
    from .adapters import home_assistant as HA
    cli = _cli()
    try:
        return HA.HomeAssistant.from_config()
    except HA.HABlocked as e:
        raise cli.CliError('auth', 'HA_NOT_CONNECTED', str(e))


def cmd_ha_connect(args):
    """Link a Home Assistant instance. The token comes from a prompt (OS vault) or an env var, never from argv."""
    from .adapters import home_assistant as HA
    cli = _cli()
    try:
        cfg = HA.save_config(getattr(args, 'url', ''), getattr(args, 'token_env', None))
    except HA.HABlocked as e:
        raise cli.CliError('args', 'HA_URL_INVALID', str(e))
    if getattr(args, 'store_token', False):
        import getpass
        from .fabric.credential_vault import Vault, VaultUnavailable
        try:
            Vault().put(HA.SECRET_NAME, getpass.getpass('Home Assistant long-lived access token (kept in the OS vault): ').strip())
        except VaultUnavailable as e:
            raise cli.CliError('dep', 'VAULT_UNAVAILABLE', '%s; use --token-env instead' % e)
    out = {'url': cfg['url'], 'token_env': cfg['token_env'], 'file': str(HA.config_path())}
    try:
        out['check'] = HA.HomeAssistant.from_config(cfg).ping()
    except (HA.HABlocked, HA.HAError) as e:
        out['check'] = {'ok': False, 'reason': str(e)}
    out['next'] = 'openbridge ha devices'
    return out


def _load_ha_mqtt_bridge():
    cli = _cli()
    for name in ('fabric.ha_mqtt_bridge', 'adapters.ha_mqtt_bridge', 'adapters.ha_mqtt', 'bridges.ha_mqtt_bridge',
                 'bridges.ha_mqtt', 'adapters.home_assistant'):
        mod_name = '%s.%s' % (top_package(), name)
        try:
            mod = __import__(mod_name, fromlist=['HaMqttBridge'])
        except ModuleNotFoundError as e:
            if e.name and mod_name.startswith(e.name):
                continue
            raise
        if hasattr(mod, 'HaMqttBridge'):
            return mod, getattr(mod, 'HaMqttBridge')
    raise cli.CliError('dep', 'HA_MQTT_UNAVAILABLE', 'HaMqttBridge adapter module not found')


def _load_build_tuya_device(tuya_local, ha_mqtt_mod=None):
    for obj in (tuya_local, ha_mqtt_mod):
        if obj is not None and hasattr(obj, 'build_tuya_device'):
            return getattr(obj, 'build_tuya_device')
    for name in ('devices.tuya', 'adapters.tuya', 'fabric.tuya'):
        mod_name = '%s.%s' % (top_package(), name)
        try:
            mod = __import__(mod_name, fromlist=['build_tuya_device'])
        except ModuleNotFoundError as e:
            if e.name and mod_name.startswith(e.name):
                continue
            raise
        if hasattr(mod, 'build_tuya_device'):
            return getattr(mod, 'build_tuya_device')
    return None


def _build_ha_mqtt_bridge(HaMqttBridge, devices, host, port, username, password):
    import inspect
    sig = inspect.signature(HaMqttBridge)
    params = sig.parameters
    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    kwargs = {}
    if 'devices' in params or has_var_kw:
        kwargs['devices'] = devices
    if 'host' in params or has_var_kw:
        kwargs['host'] = host
    if 'port' in params or has_var_kw:
        kwargs['port'] = port
    if 'username' in params or has_var_kw:
        kwargs['username'] = username
    elif 'user' in params:
        kwargs['user'] = username
    if 'password' in params or has_var_kw:
        kwargs['password'] = password
    bridge = HaMqttBridge(**kwargs)
    if 'devices' not in kwargs and hasattr(bridge, 'add_device'):
        for dev in devices:
            bridge.add_device(dev)
    return bridge


def _ha_mqtt_dry_run_configs(bridge, ha_mqtt_mod=None):
    import inspect
    cli = _cli()
    for method_name in ('discovery_configs', 'discovery_messages', 'discovery_payloads', 'build_discovery', 'preview'):
        fn = getattr(bridge, method_name, None)
        if callable(fn):
            return fn()
    for method_name in ('publish_discovery', 'publish'):
        fn = getattr(bridge, method_name, None)
        if callable(fn):
            sig = inspect.signature(fn)
            if 'dry_run' in sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            ):
                return fn(dry_run=True)
    if ha_mqtt_mod is not None and callable(getattr(ha_mqtt_mod, 'build_discovery_configs', None)):
        devs = getattr(bridge, '_device_list', None)
        if devs is None:
            devs = list(getattr(bridge, 'devices', {}).values())
        return ha_mqtt_mod.build_discovery_configs(devs)
    raise cli.CliError('device', 'HA_MQTT_PREVIEW_UNSUPPORTED', 'HaMqttBridge does not expose discovery preview configs')


def cmd_ha_publish_mqtt(args):
    from .adapters import tuya_local
    cli = _cli()
    host = getattr(args, 'host', '127.0.0.1') or '127.0.0.1'
    port = int(getattr(args, 'port', 1883))
    username = getattr(args, 'username', None)
    password = getattr(args, 'password', None)
    dry_run = bool(getattr(args, 'dry_run', False))
    serve = bool(getattr(args, 'serve', False))

    try:
        ha_mqtt_mod, HaMqttBridge = cli._load_ha_mqtt_bridge()
    except cli.CliError:
        raise
    except Exception as e:
        raise cli.CliError('dep', 'HA_MQTT_UNAVAILABLE', str(e))

    links = tuya_local.owner_links() or []
    builder = cli._load_build_tuya_device(tuya_local, ha_mqtt_mod)
    devices = [builder(link) for link in links] if builder else list(links)

    try:
        bridge = cli._build_ha_mqtt_bridge(HaMqttBridge, devices, host, port, username, password)
        if dry_run:
            configs = cli._ha_mqtt_dry_run_configs(bridge, ha_mqtt_mod)
            return {
                'dry_run': True,
                'host': host,
                'port': port,
                'devices': len(devices),
                'configs': configs,
            }
        pub_fn = (
            getattr(bridge, 'publish_discovery', None)
            or getattr(bridge, 'publish', None)
            or getattr(bridge, 'publish_all', None)
        )
        if not callable(pub_fn):
            raise cli.CliError('device', 'HA_MQTT_PUBLISH_UNSUPPORTED', 'HaMqttBridge has no publish method')
        published = pub_fn()
        if serve:
            try:
                bridge.serve()
            except KeyboardInterrupt:
                if hasattr(bridge, 'stop') and callable(bridge.stop):
                    bridge.stop()
        return {
            'dry_run': False,
            'host': host,
            'port': port,
            'devices': len(devices),
            'published': published,
            'served': serve,
        }
    except cli.CliError:
        raise
    except Exception as e:
        raise cli.CliError('device', 'HA_MQTT_FAILED', str(e))


def _sanitize_tuya_link(link):
    return {k: v for k, v in dict(link).items() if k != 'local_key'}


def _resolve_tuya_target(target, links):
    cli = _cli()
    q = str(target or '').strip()
    if not links:
        raise cli.CliError('device', 'TUYA_NOT_LINKED', 'no Tuya devices linked')
    if not q:
        raise cli.CliError('args', 'TUYA_TARGET_EMPTY', 'target is required')
    ql = q.lower()
    checks = (
        [d for d in links if str(d.get('device_id', '')).lower() == ql],
        [d for d in links if str(d.get('label', '')).strip().lower() == ql],
        [d for d in links if str(d.get('device_id', '')).lower().startswith(ql)],
        [d for d in links if str(d.get('label', '')).strip().lower().startswith(ql)],
    )
    for matches in checks:
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            names = ', '.join(
                '%s (%s)' % (m.get('device_id', '?'), m.get('label') or m.get('profile') or '')
                for m in matches
            )
            raise cli.CliError('args', 'TUYA_TARGET_AMBIGUOUS', 'ambiguous Tuya target %r: %s' % (target, names))
    raise cli.CliError('device', 'TUYA_TARGET_NOT_FOUND', 'no linked Tuya device matches %r' % (target,))


def _tuya_run_command(tuya_local, link, action):
    import inspect
    fn = tuya_local.command
    sig = inspect.signature(fn)
    params = list(sig.parameters.values())
    if params and params[0].name in ('action', 'name', 'cmd', 'command'):
        if 'link' in sig.parameters:
            return fn(action, link=link)
        return fn(action, link)
    return fn(link, action)


def _tuya_extract_power(st, profile_name, tuya_local):
    if not isinstance(st, dict):
        return None
    for container in (st, st.get('state')):
        if isinstance(container, dict):
            for key in ('power', 'on', 'switch', 'switch_1'):
                if key in container and container[key] is not None:
                    val = container[key]
                    if isinstance(val, bool):
                        return val
                    if isinstance(val, str):
                        return val.strip().lower() in ('on', 'true', '1')
    dps = st.get('dps')
    if isinstance(dps, dict):
        profile = getattr(tuya_local, 'PROFILES', {}).get(profile_name) or {}
        turn_on = (profile.get('commands') or {}).get('turn_on')
        if isinstance(turn_on, dict):
            for dp_id in turn_on:
                if str(dp_id) in dps and isinstance(dps[str(dp_id)], bool):
                    return dps[str(dp_id)]
        for fallback_dp in ('1', '20'):
            if fallback_dp in dps and isinstance(dps[fallback_dp], bool):
                return dps[fallback_dp]
    return None


def _tuya_is_on(tuya_local, link):
    cli = _cli()
    st = None
    for fn_name in ('status', 'read_status', 'read_dps'):
        fn = getattr(tuya_local, fn_name, None)
        if callable(fn):
            st = fn(link)
            break
    if st is None:
        builder = cli._load_build_tuya_device(tuya_local)
        if builder is not None:
            dev = builder(link)
            for fn_name in ('status', 'read'):
                fn = getattr(dev, fn_name, None)
                if callable(fn):
                    st = fn()
                    break
    return bool(cli._tuya_extract_power(st, link.get('profile'), tuya_local))


def _tuya_set_countdown(tuya_local, link, seconds):
    import inspect
    cli = _cli()
    fn = getattr(tuya_local, 'set_reversible', None)
    if callable(fn):
        sig = inspect.signature(fn)
        params = list(sig.parameters.values())
        if params and params[0].name in ('key', 'name', 'setting'):
            if 'link' in sig.parameters:
                return fn('countdown_s', int(seconds), link=link)
            return fn('countdown_s', int(seconds), link)
        return fn(link, 'countdown_s', int(seconds))
    builder = cli._load_build_tuya_device(tuya_local)
    if builder is not None:
        dev = builder(link)
        if hasattr(dev, 'set_reversible') and callable(dev.set_reversible):
            return dev.set_reversible('countdown_s', int(seconds))
    raise cli.CliError('device', 'TUYA_TIMER_UNSUPPORTED', 'set_reversible("countdown_s", ...) is not available')


def cmd_tuya_scan(args):
    from .adapters import tuya_local
    cli = _cli()
    raw_timeout = getattr(args, 'timeout', None)
    timeout = 4.0 if raw_timeout is None else float(raw_timeout)
    if timeout <= 0:
        raise cli.CliError('args', 'TUYA_SCAN_TIMEOUT', 'timeout must be positive')
    try:
        found = tuya_local.scan_lan(timeout=timeout)
    except Exception as e:
        raise cli.CliError('device', 'TUYA_SCAN_FAILED', str(e))
    linked_ids = {str(d.get('device_id', '')) for d in (tuya_local.owner_links() or [])}
    devices = []
    for item in found or []:
        entry = cli._sanitize_tuya_link(item)
        entry['linked'] = str(entry.get('device_id', '')) in linked_ids
        devices.append(entry)
    return {'timeout_s': timeout, 'count': len(devices), 'devices': devices}


def cmd_tuya_list(args):
    from .adapters import tuya_local
    cli = _cli()
    links = tuya_local.owner_links() or []
    devices = [cli._sanitize_tuya_link(d) for d in links]
    return {'count': len(devices), 'devices': devices}


def _cmd_tuya_power(args, action):
    from .adapters import tuya_local
    cli = _cli()
    links = tuya_local.owner_links() or []
    link = cli._resolve_tuya_target(getattr(args, 'target', ''), links)
    try:
        if action == 'toggle':
            resolved_action = 'turn_off' if cli._tuya_is_on(tuya_local, link) else 'turn_on'
        else:
            resolved_action = action
        res = cli._tuya_run_command(tuya_local, link, resolved_action)
    except cli.CliError:
        raise
    except Exception as e:
        raise cli.CliError('device', 'TUYA_COMMAND_FAILED', str(e))
    return {
        'device_id': link.get('device_id'),
        'label': link.get('label'),
        'action': resolved_action,
        'result': res,
    }


def cmd_tuya_on(args):
    return _cli()._cmd_tuya_power(args, 'turn_on')


def cmd_tuya_off(args):
    return _cli()._cmd_tuya_power(args, 'turn_off')


def cmd_tuya_toggle(args):
    return _cli()._cmd_tuya_power(args, 'toggle')


def cmd_tuya_timer(args):
    from .adapters import tuya_local
    cli = _cli()
    seconds = int(getattr(args, 'seconds', 0))
    if seconds < 0:
        raise cli.CliError('args', 'TUYA_TIMER_INVALID', 'seconds must be >= 0')
    links = tuya_local.owner_links() or []
    link = cli._resolve_tuya_target(getattr(args, 'target', ''), links)
    try:
        res = cli._tuya_set_countdown(tuya_local, link, seconds)
    except cli.CliError:
        raise
    except Exception as e:
        raise cli.CliError('device', 'TUYA_TIMER_FAILED', str(e))
    return {
        'device_id': link.get('device_id'),
        'label': link.get('label'),
        'action': 'timer',
        'countdown_s': seconds,
        'result': res,
    }


def cmd_ha_status(args):
    from .adapters import home_assistant as HA
    cli = _cli()
    cfg = HA.load_config()
    if not cfg:
        return {'connected': False, 'next': 'openbridge ha connect --url http://homeassistant.local:8123 --store-token'}
    try:
        ha = HA.HomeAssistant.from_config(cfg)
        ping = ha.ping()
        states = ha.states()
    except (HA.HABlocked, HA.HAError) as e:
        raise cli.CliError('device', 'HA_UNAVAILABLE', str(e))
    by = {}
    for s in states:
        d = HA.domain_of(s['entity_id'])
        row = by.setdefault(d, {'devices': 0, 'controllable': 0})
        row['devices'] += 1
        row['controllable'] += 1 if HA.actions_for(s) else 0
    return {'connected': True, 'url': cfg['url'], 'home_assistant': ping['message'], 'domains': by,
            'status': 'verified on a real Home Assistant with demo devices; physical devices not yet tested'}
