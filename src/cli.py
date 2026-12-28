"""OpenBridge CLI: the same core as the GUI, from a terminal.

In-process mode builds the real server core (adapters, router, executor,
journal) without serving HTTP; every handler calls the same functions as
the GUI's /api/v2 routes, so parity holds by construction. Client mode
(--server URL) talks HTTP to a running server for cross-process state.

Headless-safe: only stdlib + src.* imports. No GUI dependency is loaded.
"""
import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.request import Request, build_opener, HTTPSHandler, HTTPRedirectHandler, ProxyHandler
from urllib.error import URLError, HTTPError

from .fabric.netguard import shared_tls_context
from .fabric.atomic_write import write_text_atomic
from .runtime._paths import top_package

CLI_VERSION = 1
NAME = 'OpenBridge'
EXIT = {'ok': 0, 'internal': 1, 'args': 2, 'dep': 3, 'auth': 4, 'permission': 5,
        'device': 6, 'timeout': 7, 'inference': 8, 'verify': 9, 'uncertain': 10,
        'cancelled': 11}
PRIVILEGED = {'approvals approve', 'workflows run', 'capabilities publish',
              'capabilities revoke', 'sessions undo', 'devices pair'}


class _NoRedirect(HTTPRedirectHandler):
    """Refuse redirects like every other adapter opener: endpoints are operator-configured,
    and a 302 must not silently carry a probe or call to another target."""

    def redirect_request(self, *args, **kwargs):
        return None


class CliError(Exception):
    def __init__(self, exit_name, code, message, data=None):
        super().__init__(message)
        self.exit_name = exit_name
        self.code = code
        self.data = data or {}


def private_root():
    base = os.environ.get('LOCALAPPDATA') or str(Path.home() / '.local' / 'share')
    return Path(base) / 'OpenBridge'


def evidence_dir(args):
    if getattr(args, 'evidence_dir', None):
        return Path(args.evidence_dir)
    return Path(os.environ.get('OPENBRIDGE_EVIDENCE_DIR') or (private_root() / 'evidence'))


# ---------------- output ----------------

def _human(data, indent=0):
    pad = '  ' * indent
    if isinstance(data, dict):
        lines = []
        for key in sorted(data):
            value = data[key]
            if isinstance(value, (dict, list)) and value:
                lines.append('%s%s:' % (pad, key))
                lines.extend(_human(value, indent + 1))
            else:
                lines.append('%s%s: %s' % (pad, key, value))
        return lines
    if isinstance(data, list):
        lines = []
        for item in data:
            if isinstance(item, (dict, list)):
                lines.append('%s-' % pad)
                lines.extend(_human(item, indent + 1))
            else:
                lines.append('%s- %s' % (pad, item))
        return lines
    return ['%s%s' % (pad, data)]


def emit(args, command, ok, data, error=None):
    if getattr(args, 'quiet', False) and ok:
        return
    if getattr(args, 'json', False):
        doc = {'cli_version': CLI_VERSION, 'command': command, 'ok': ok, 'data': data,
               'error': error}
        sys.stdout.write(json.dumps(doc, default=str) + '\n')
    elif ok:
        for line in _human(data):
            sys.stdout.write(line + '\n')
    else:
        sys.stderr.write('error [%s]: %s\n' % (error['code'], error['message']))


def fail(args, command, exc):
    emit(args, command, False, exc.data, {'code': exc.code, 'message': str(exc)})
    return EXIT[exc.exit_name]


# ---------------- core access ----------------

class Core:
    """One in-process server core per CLI invocation (never served)."""

    def __init__(self):
        self.server = None

    def __enter__(self):
        from .server import create_server
        self.server = create_server(0)
        return self.server

    def __exit__(self, *exc):
        try:
            if self.server is not None:
                self.server.server_close()
        except (OSError, ValueError):
            pass
        return False


def api_get(args, server, path, query=None):
    if getattr(args, 'server_url', None):
        return http_call(args, 'GET', path, query or {})
    from .runtime import api_v2
    return api_v2.get(server, path, query or {})


def api_post(args, server, path, body):
    if getattr(args, 'server_url', None):
        return http_call(args, 'POST', path, body)
    from .runtime import api_v2
    return api_v2.post(server, path, body)


def http_call(args, method, path, body):
    url = getattr(args, 'server_url').rstrip('/') + path
    data = None
    if method == 'POST':
        data = json.dumps(body).encode()
    req = Request(url, data=data, headers={'Content-Type': 'application/json'}, method=method)
    timeout = getattr(args, 'timeout', None) or 30
    try:
        with build_opener(ProxyHandler({}), _NoRedirect(), HTTPSHandler(context=shared_tls_context())).open(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode('utf-8'))
    except HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode('utf-8'))
        except ValueError:
            return e.code, {'error': 'HTTP %s' % e.code}
    except (URLError, socket.timeout, TimeoutError) as e:
        raise CliError('device', 'SERVER_UNREACHABLE', 'Server %s unreachable: %s'
                       % (getattr(args, 'server_url'), e))


def check_status(status, body):
    if status == 200:
        return body
    if status in (400, 404):
        raise CliError('args', 'BAD_REQUEST', body.get('error', 'bad request'))
    if status in (401, 403):
        raise CliError('auth', 'FORBIDDEN', body.get('error', 'forbidden'))
    if status == 409:
        raise CliError('permission', 'BLOCKED', body.get('error', 'blocked'))
    raise CliError('internal', 'CORE_ERROR', body.get('error', 'status %s' % status))


# ---------------- model probes ----------------

def manifest_endpoints():
    from urllib.parse import urlsplit
    from .ai import registry
    try:
        pairs = sorted(registry.load())
    except registry.RegistryInvalid:
        return {}
    out = {}
    for model, endpoint in pairs:
        bare = urlsplit(endpoint).path in ('', '/')
        # Prefer the bare-host entry when a model has several endpoints.
        if model not in out or bare:
            out[model] = endpoint
    return out


def registry_allows(model, endpoint):
    from .ai import registry
    try:
        return (model, endpoint) in registry.load()
    except registry.RegistryInvalid:
        return False


def tags_probe(endpoint, timeout=3):
    """Real /api/tags probe. Returns (reachable, [model ids]). Never raises."""
    try:
        req = Request(endpoint + '/api/tags', method='GET')
        with build_opener(ProxyHandler({}), _NoRedirect(), HTTPSHandler(context=shared_tls_context())).open(req, timeout=timeout) as resp:
            doc = json.loads(resp.read().decode('utf-8'))
        models = [m.get('name', '') for m in doc.get('models', [])]
        return True, models
    except Exception:
        return False, []


def connected_ai():
    """The owner's active manually connected AI (public view, no secret), or None."""
    from .ai import custom_provider
    try:
        return custom_provider.public_view(custom_provider.active())
    except Exception:
        return None


def custom_availability(avail=None):
    entry = connected_ai()
    out = dict(avail or {})
    out.update({'custom': entry is not None, 'custom_model': entry['model'] if entry else None,
                'custom_execution': entry['execution'] if entry else None})
    return out


def local_availability():
    from .ai.local_meta import MODEL_ID as LLAMA_ID, LOCAL_ENDPOINT as LLAMA_EP
    from .ai.glimmer import GLIMMER_ID, GLIMMER_ENDPOINT
    endpoints = manifest_endpoints()
    fast_ep = endpoints.get(LLAMA_ID, LLAMA_EP)
    qual_ep = endpoints.get(GLIMMER_ID, GLIMMER_ENDPOINT)
    fast_up, fast_models = tags_probe(fast_ep)
    qual_up, qual_models = tags_probe(qual_ep)
    return {'local_fast': fast_up and any(LLAMA_ID.split(':')[0] in m for m in fast_models),
            'local_quality': qual_up and any('glimmer' in m.lower() for m in qual_models),
            'endpoints': {'LOCAL-FAST': fast_ep, 'LOCAL-QUALITY': qual_ep},
            'reachable': {'LOCAL-FAST': fast_up, 'LOCAL-QUALITY': qual_up}}


class OllamaClient:
    """Minimal pinned chat client implementing the forge generate() contract.

    LOCAL-* tiers use the pinned local models; CUSTOM uses the owner's connected AI."""

    def __init__(self, temperature=0):
        self.temperature = temperature

    def _generate_custom(self, prompt, opts):
        from .ai import custom_provider
        entry = custom_provider.active()
        if entry is None:
            return False, {'status': 'CUSTOM_PROVIDER_MISSING', 'reason': 'connect an AI with `openbridge ai add`'}
        try:
            text, raw = custom_provider.ProviderTransport(entry).chat(
                [{'role': 'user', 'content': prompt}], json_mode=False)
        except custom_provider.ProviderError as e:
            return False, {'status': 'INFERENCE_FAILED', 'reason': str(e)[:160]}
        usage = raw.get('usage', {}) if isinstance(raw, dict) else {}
        return True, {'text': text, 'model': entry['model'], 'usage': usage if isinstance(usage, dict) else {}}

    def generate(self, tier, prompt, opts):
        from .ai.local_meta import MODEL_ID as LLAMA_ID
        from .ai.glimmer import GLIMMER_ID
        avail = local_availability()
        if tier == 'CUSTOM':
            return self._generate_custom(prompt, opts)
        model = {'LOCAL-FAST': LLAMA_ID, 'LOCAL-QUALITY': GLIMMER_ID}.get(tier)
        if model is None:
            return False, {'status': 'TIER_REJECTED', 'reason': 'unknown tier'}
        endpoint = avail['endpoints'][tier]
        if not avail['reachable'][tier]:
            return False, {'status': 'MODEL_NOT_FOUND', 'reason': endpoint + ' unreachable'}
        if not registry_allows(model, endpoint):
            return False, {'status': 'MODEL_BLOCKED',
                           'reason': 'endpoint not in runtime manifest'}
        payload = {'model': model, 'stream': False, 'think': False,
                   'messages': [{'role': 'user', 'content': prompt}],
                   'options': {'temperature': self.temperature, 'num_predict': 2048}}
        try:
            req = Request(endpoint + '/api/chat', data=json.dumps(payload).encode(),
                          headers={'Content-Type': 'application/json'}, method='POST')
            max_s = (opts or {}).get('max_s', 120)
            with build_opener(ProxyHandler({}), _NoRedirect(), HTTPSHandler(context=shared_tls_context())).open(req, timeout=max_s) as resp:
                doc = json.loads(resp.read().decode('utf-8'))
        except Exception as e:
            return False, {'status': 'INFERENCE_FAILED', 'reason': str(e)[:120]}
        text = (doc.get('message') or {}).get('content', '')
        return True, {'text': text, 'usage': {'eval_count': doc.get('eval_count'),
                                             'total_duration_ns': doc.get('total_duration_ns')}}


# ---------------- pending approvals ----------------

def pending_path():
    return private_root() / 'cli_pending.json'


class _FileLock:
    """Cross-process exclusive lock (concurrent GUI/CLI clients)."""

    def __init__(self, path):
        self.path = path
        self.handle = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = open(self.path, 'a+b')
        try:
            import msvcrt
            self.handle.seek(0)
            msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
        except (ImportError, OSError):
            try:
                import fcntl
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except (ImportError, OSError):
                pass
        return self.handle

    def __exit__(self, *exc):
        try:
            try:
                import msvcrt
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            except (ImportError, OSError):
                try:
                    import fcntl
                    fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
                except (ImportError, OSError):
                    pass
        finally:
            try:
                self.handle.close()
            except OSError:
                pass
        return False


_PENDING_THREAD_LOCK = threading.Lock()


def pending_load():
    try:
        return json.loads(pending_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def pending_save(rows):
    path = pending_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(rows, indent=1))


def pending_mutate(func):
    """Atomic read-modify-write of the pending store (threads + processes)."""
    with _PENDING_THREAD_LOCK:
        with _FileLock(pending_path().with_suffix('.lock')):
            rows = pending_load()
            result = func(rows)
            pending_save(rows)
            return result


def preview_hash(preview):
    return hashlib.sha256(json.dumps(preview, sort_keys=True, default=str).encode()).hexdigest()[:16]


def require_consent(args, expected_hash, label):
    if getattr(args, 'yes', False):
        raise CliError('permission', 'CONSENT_REQUIRED',
                       '--yes cannot bypass mandatory consent for %s; pass --consent %s'
                       % (label, expected_hash))
    if getattr(args, 'consent', None) != expected_hash:
        raise CliError('permission', 'CONSENT_REQUIRED',
                       '%s needs explicit preview-bound consent: re-run with --consent %s'
                       % (label, expected_hash))


# ---------------- version / doctor / init ----------------

def cmd_version(args):
    from . import __version__
    from .runtime import edition
    return {'name': NAME, 'version': __version__, 'edition': edition.current(), 'cli_version': CLI_VERSION,
            'python': platform.python_version(),
            'platform': '%s %s' % (platform.system(), platform.machine()), 'core': 'ok'}


def cmd_edition(args):
    """Which edition runs (demo = public downloads, public models only; full = from source)."""
    from .runtime import edition
    return edition.describe()


def cmd_init(args):
    root = private_root()
    created = []
    for path in (root, evidence_dir(args), root / 'capabilities'):
        if not path.exists():
            path.mkdir(parents=True, exist_ok=True)
            created.append(str(path))
    return {'private_root': str(root), 'evidence_dir': str(evidence_dir(args)), 'created': created}


def _backup_error(exc):
    exit_name = 'args' if exc.code == 'BACKUP_NOT_FOUND' else 'verify'
    return CliError(exit_name, exc.code, exc.message)


def cmd_backup(args):
    """Export the private-root state JSON files to one verified zip (secrets never included)."""
    from datetime import datetime
    from .runtime import config_backup
    out = Path(args.out) if getattr(args, 'out', None) else Path.cwd() / (
        'openbridge-config-backup-%s.zip' % datetime.now().strftime('%Y%m%d-%H%M%S'))
    try:
        manifest = config_backup.build_backup(private_root(), out)
    except config_backup.BackupError as exc:
        raise _backup_error(exc)
    return {'backup': str(out), 'format_version': manifest['format_version'],
            'openbridge_version': manifest['openbridge_version'],
            'files': [entry['name'] for entry in manifest['files']],
            'bytes': sum(entry['size'] for entry in manifest['files']),
            'excluded': manifest['excluded']}


def cmd_restore(args):
    """Restore a config backup after verifying it and getting preview-bound consent.

    First call (no --consent) prints the preview and refuses; re-run with the
    printed --consent hash to write. The current state is snapshotted first
    and put back if any write fails.
    """
    from .runtime import config_backup
    zip_path = Path(args.path)
    try:
        manifest = config_backup.inspect_backup(zip_path)
    except config_backup.BackupError as exc:
        raise _backup_error(exc)
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    preview = {'backup_sha256': digest, 'files': sorted(e['name'] for e in manifest['files']),
               'target_root': str(private_root()), 'created_at': manifest.get('created_at'),
               'from_version': manifest.get('openbridge_version')}
    consent_hash = preview_hash(preview)
    try:
        require_consent(args, consent_hash, 'restore')
    except CliError as exc:
        if exc.code == 'CONSENT_REQUIRED' and not getattr(args, 'yes', False):
            # The hash must survive terminal copy-paste: give the whole command
            # on its own short line instead of burying the hash mid-sentence.
            raise CliError(exc.exit_name, exc.code,
                           'restore overwrites the state files listed in the preview above; re-run with:\n'
                           '  openbridge restore %s --consent %s' % (zip_path, consent_hash),
                           exc.data)
        raise
    try:
        result = config_backup.restore_backup(zip_path, private_root())
    except config_backup.BackupError as exc:
        raise _backup_error(exc)
    result.update({'preview': preview})
    return result


def cmd_doctor(args):
    from .runtime.readiness import REQUIRED, collect

    def _mqtt_loopback_up():
        try:
            with socket.create_connection(('127.0.0.1', 1883), timeout=0.3):
                return True
        except Exception:
            return False

    def _server_reachable(url):
        if not url:
            return False
        try:
            req = Request(str(url).rstrip('/') + '/api/session', method='GET')
            with build_opener(ProxyHandler({}), _NoRedirect(),
                              HTTPSHandler(context=shared_tls_context())).open(req, timeout=1.5) as resp:
                return 200 <= getattr(resp, 'status', 200) < 400
        except Exception:
            return False

    avail = local_availability()
    probes = {}
    try:
        with Core():
            probes['core'] = 'READY'
    except Exception:
        probes['core'] = 'INVALID'
    probes['os'] = 'READY' if platform.system() in ('Windows', 'Linux', 'Darwin') else 'INCOMPATIBLE'
    probes['local_fast'] = 'READY' if avail['local_fast'] else 'MODEL_NOT_FOUND'
    probes['local_quality'] = 'READY' if avail['local_quality'] else 'MODEL_NOT_FOUND'
    probes['custom_ai'] = 'READY' if connected_ai() else 'MISSING'
    devices_ready = (bool(shutil.which('adb'))
                     or _mqtt_loopback_up()
                     or _server_reachable(getattr(args, 'server_url', None)))
    probes['devices'] = 'READY' if devices_ready else 'MISSING'
    try:
        dest = evidence_dir(args)
        dest.mkdir(parents=True, exist_ok=True)
        probe = dest / '.writetest'
        probe.write_text('ok', encoding='utf-8')
        probe.unlink()
        probes['evidence'] = 'READY'
        free_gb = shutil.disk_usage(str(dest)).free / 1e9
        probes['storage'] = 'READY' if free_gb >= 1.0 else 'INSUFFICIENT_RESOURCES'
    except OSError:
        probes['evidence'] = 'INVALID'
        probes['storage'] = 'NOT_TESTED'
    report = collect(probes)
    split = collect(probes, required=REQUIRED)
    report['required_global'] = split['global']
    report['required'] = split['required']
    report['optional'] = split['optional']
    report['detail'] = {'endpoints': avail['endpoints'], 'os': platform.system(),
                        'evidence_dir': str(evidence_dir(args))}
    hints = {
        'core': 'Core failed to initialize; verify your Python install and run `openbridge init`.',
        'os': 'OpenBridge requires Windows, Linux, or macOS.',
        'local_fast': 'Local fast model missing: run `ollama pull llama3.2:3b-instruct-q4_K_M` or register a local llama-server via `openbridge ai add`.',
        'local_quality': 'Local quality model missing: run `ollama pull llama3.2:3b-instruct-q4_K_M` or register a local llama-server via `openbridge ai add`.',
        'custom_ai': 'No custom AI connected: add a provider with `openbridge ai add`.',
        'devices': 'No device bridge ready: install Android platform-tools (https://developer.android.com/tools/releases/platform-tools) for adb or run `openbridge devices discover`.',
        'evidence': 'Evidence directory is not writable: check permissions or pass `--evidence-dir PATH`.',
        'storage': 'Low disk space (<1 GB free): free disk space on the evidence drive.',
    }
    report['next_steps'] = [hints[k] for k, v in probes.items() if v != 'READY' and k in hints]
    return report


# ---------------- models ----------------

def official_model_status():
    """OpenBridge's own command model: installed, and the pinned version (digest)?"""
    from .ai import own_model
    from .runtime import edition
    from .runtime.nl_router import OllamaIntentTransport
    if not edition.own_model_allowed():
        return {'model': own_model.MODEL_ID, 'version': own_model.VERSION, 'edition': 'demo', 'installed': False,
                'role': 'not part of the demo edition: the public Llama 3.2 3B (or no model) is used instead',
                'install': None}
    up, models = tags_probe(own_model.ENDPOINT)
    present = own_model.MODEL_ID in models
    pinned = present and OllamaIntentTransport(own_model.MODEL_ID, own_model.ENDPOINT, digest=own_model.MODEL_DIGEST).ready()
    return {'model': own_model.MODEL_ID, 'version': own_model.VERSION, 'base': own_model.BASE,
            'languages': list(own_model.LANGUAGES), 'endpoint': own_model.ENDPOINT, 'reachable': up,
            'installed': present, 'pinned_digest_match': bool(pinned),
            'role': 'understands requests (ask, the app, Companion voice, ha say); Llama 3.2 3B takes over when absent',
            'install': None if present else 'see docs/AI_TRAINING.md (build the adapter, then `ollama create openbridge-intent`)'}


def cmd_models_list(args):
    from .ai import registry
    avail = local_availability()
    try:
        manifest = [{'model_id': m, 'endpoint': e} for m, e in sorted(registry.load())]
    except registry.RegistryInvalid:
        manifest = []
    from .runtime import edition
    return {'edition': edition.describe(), 'official_command_model': official_model_status(),
            'pinned': sorted(registry.BUILT_IN_MODELS), 'manifest': manifest,
            'paid_models_built_in': False, 'connected_ai': connected_ai(),
            'availability': {'local_fast': avail['local_fast'],
                             'local_quality': avail['local_quality'],
                             'custom': connected_ai() is not None}}


def cmd_models_status(args):
    from .ai.router import TIERS
    avail = local_availability()
    return {'tiers': list(TIERS), 'official_command_model': official_model_status(),
            'availability': {'local_fast': avail['local_fast'],
                             'local_quality': avail['local_quality'],
                             'custom': connected_ai() is not None},
            'connected_ai': connected_ai()}


def _tiny_chat(endpoint, model, prompt, timeout):
    payload = {'model': model, 'stream': False, 'think': False,
               'messages': [{'role': 'user', 'content': prompt}],
               'options': {'temperature': 0, 'num_predict': 128}}
    req = Request(endpoint + '/api/chat', data=json.dumps(payload).encode(),
                  headers={'Content-Type': 'application/json'}, method='POST')
    start = time.monotonic()
    with build_opener(ProxyHandler({}), _NoRedirect(), HTTPSHandler(context=shared_tls_context())).open(req, timeout=timeout) as resp:
        doc = json.loads(resp.read().decode('utf-8'))
    elapsed = time.monotonic() - start
    text = (doc.get('message') or {}).get('content', '')
    return {'text': text[:200], 'seconds': round(elapsed, 2),
            'eval_count': doc.get('eval_count'), 'model': doc.get('model')}


def cmd_models_test(args):
    from .ai.local_meta import MODEL_ID as LLAMA_ID
    provider = getattr(args, 'provider', 'local') or 'local'
    if provider in ('custom', 'connected'):
        return cmd_ai_test(args)
    if provider != 'local':
        raise CliError('args', 'BAD_PROVIDER', 'provider must be local or custom (no paid model is built in)')
    avail = local_availability()
    ep = avail['endpoints']['LOCAL-FAST']
    up, models = tags_probe(ep)
    data = {'provider': 'local', 'endpoint': ep, 'reachable': up, 'tags': models,
            'pinned_present': avail['local_fast']}
    if getattr(args, 'deep', False):
        if not avail['local_fast']:
            raise CliError('inference', 'MODEL_NOT_FOUND', 'LOCAL-FAST pinned model not served.')
        try:
            data['generation'] = _tiny_chat(ep, LLAMA_ID, 'Reply with exactly: OK',
                                            getattr(args, 'timeout', None) or 120)
        except Exception as e:
            raise CliError('inference', 'INFERENCE_FAILED', 'Local generation failed: %s' % e)
    if not up:
        raise CliError('inference', 'MODEL_NOT_FOUND', 'Local endpoint %s unreachable.' % ep,
                       data=data)
    return data


def cmd_models_benchmark(args):
    from .ai.local_meta import MODEL_ID as LLAMA_ID
    from .ai.glimmer import GLIMMER_ID
    avail = local_availability()
    rows = []
    for tier, model in (('LOCAL-FAST', LLAMA_ID), ('LOCAL-QUALITY', GLIMMER_ID)):
        ep = avail['endpoints'][tier]
        key = 'local_fast' if tier == 'LOCAL-FAST' else 'local_quality'
        if not avail[key]:
            rows.append({'tier': tier, 'status': 'MODEL_NOT_FOUND', 'endpoint': ep})
            continue
        samples = []
        try:
            for _ in range(3):
                samples.append(_tiny_chat(ep, model, 'Reply with exactly: OK',
                                          getattr(args, 'timeout', None) or 180)['seconds'])
        except Exception as e:
            rows.append({'tier': tier, 'status': 'INFERENCE_FAILED', 'reason': str(e)[:120]})
            continue
        rows.append({'tier': tier, 'status': 'READY', 'endpoint': ep, 'n': 3,
                     'seconds': samples, 'mean_s': round(sum(samples) / len(samples), 2)})
    rows.append({'tier': 'CUSTOM', 'status': 'SKIPPED',
                 'reason': 'your connected AI is never benchmarked automatically: use `openbridge ai test`'})
    return {'rows': rows, 'note': 'n=3 tiny generations; not statistically meaningful'}


# ---------------- ai (manually connected providers) ----------------

def cmd_ai_list(args):
    from .ai import custom_provider as CP
    try:
        doc = CP.load()
    except CP.ProviderError as e:
        raise CliError('args', 'PROVIDERS_INVALID', str(e))
    return {'active': doc['active'], 'paid_models_built_in': False, 'file': str(CP.default_path()),
            'providers': [CP.public_view(e) for e in doc['providers']]}


def cmd_ai_add(args):
    """Connect a model/API by hand. The key comes from a prompt (OS vault) or an env var, never from argv."""
    from .ai import custom_provider as CP
    entry = {'name': getattr(args, 'name', None) or '', 'kind': getattr(args, 'kind', None) or 'openai',
             'base_url': getattr(args, 'base_url', None) or '', 'model': getattr(args, 'model', None) or '',
             'api_key_env': getattr(args, 'api_key_env', None),
             'timeout_s': getattr(args, 'timeout_s', None) or CP.DEFAULT_TIMEOUT_S,
             'max_tokens': getattr(args, 'max_tokens', None) or CP.DEFAULT_MAX_TOKENS,
             'json_mode': bool(getattr(args, 'json_mode', False))}
    try:
        clean = CP.validate(entry)
        if getattr(args, 'store_key', False):
            import getpass
            CP.store_key(clean['name'], getpass.getpass('API key for %s (kept in the OS vault): ' % clean['name']))
        CP.add(clean, activate=not getattr(args, 'no_activate', False))
    except CP.ProviderError as e:
        raise CliError('args', 'PROVIDER_INVALID', str(e))
    view = CP.public_view(clean)
    return {'provider': view, 'active': CP.load()['active'],
            'next': 'openbridge ai test %s%s' % (clean['name'], '' if view['execution'] == 'local'
                                                 else ' --consent ALLOW-REMOTE')}


def cmd_ai_remove(args):
    from .ai import custom_provider as CP
    name = getattr(args, 'name', '')
    if CP.get(name) is None:
        raise CliError('args', 'UNKNOWN_PROVIDER', 'No connected AI named %r.' % name)
    return {'removed': CP.remove(name), 'active': CP.load()['active']}


def cmd_ai_use(args):
    from .ai import custom_provider as CP
    name = getattr(args, 'name', None)
    try:
        CP.set_active(None if name in (None, '', 'none') else name)
    except CP.ProviderError as e:
        raise CliError('args', 'UNKNOWN_PROVIDER', str(e))
    return {'active': CP.load()['active']}


def cmd_ai_test(args):
    from .ai import custom_provider as CP
    name = getattr(args, 'name', None)
    entry = CP.get(name) if name else CP.active()
    if entry is None:
        raise CliError('args', 'CUSTOM_PROVIDER_MISSING', 'No connected AI: add one with `openbridge ai add`.')
    if CP.execution(entry) != 'local' and getattr(args, 'consent', None) not in ('ALLOW-REMOTE', 'ALLOW-CLOUD'):
        raise CliError('permission', 'CONSENT_REQUIRED',
                       '%s is outside this PC; the test sends one fixed sentence. Re-run with --consent ALLOW-REMOTE.'
                       % entry['name'])
    try:
        return CP.test(entry)
    except CP.ProviderError as e:
        raise CliError('inference', 'INFERENCE_FAILED', str(e))


# ---------------- learning, creation and device links (through Home Assistant devices) ----------------

def _ha_fabric(args):
    """(ha, registry, executor, learner, entity->key) with every receipt fed to the device learner."""
    from types import SimpleNamespace
    from .fabric.discovery import install_salt
    from .fabric.home_assistant_ingest import ingest_home_assistant
    from .fabric.registry import Registry
    from .runtime.device_learning import Learner
    from .runtime.primitives import Executor
    ha = _ha_client(args)
    reg = Registry()
    rep_ = ingest_home_assistant(reg, ha, install_salt())
    if rep_.get('status') != 'OK':
        raise CliError('device', 'HA_UNAVAILABLE', 'Home Assistant unavailable (%s)' % rep_.get('detail', ''))
    learner = Learner()
    ex = Executor(SimpleNamespace(fabric_registry=reg, fabric_snapshot=reg.snapshot(),
                                  fabric_adapters=lambda p=None: {'home_assistant': ha}))
    keys = {d['ha_entity']: k for k, d in reg.devices.items() if d.get('ha_entity')}
    set_actions = ('turn_on', 'turn_off', 'set_brightness', 'set_color_temp', 'set_color', 'set_volume',
                   'set_mute', 'set_temperature', 'set_mode', 'set_speed')

    def latency_hint(entity_id, action):
        # Learned p95 latency of this action on this device stretches its read-back window (slow devices).
        prof = learner.action_profile(keys.get(entity_id), ('ha_set:' if action in set_actions else 'ha_command:') + action)
        return (prof or {}).get('latency_p95_s')
    ha.latency_hint = latency_hint
    _quality_listener(ha, learner, keys)
    return ha, reg, ex, learner, keys


def _quality_listener(ha, learner, keys):
    """If the owner turned quality reports on, count each receipt by device model and firmware (no names, no ids)."""
    from .runtime.quality_reports import Quality
    q = Quality()
    if not q.enabled:
        return None
    info = ha.device_info(list(keys))
    entity_of = {k: e for e, k in keys.items()}
    learner.listeners.append(lambda receipt, category, action:
                             q.observe(info.get(entity_of.get(receipt.get('device_key'))), category, action, receipt))
    return q


def _learned(learner, reg, receipt, key, action):
    learner.observe_receipt(dict(receipt, device_key=key), category=reg.devices[key]['category'], action=action)


def cmd_ha_soak(args):
    """Long real test: every controllable device, every allowed action, many cycles; changes are undone."""
    import random
    import time as _t
    from .adapters import home_assistant as HA
    if getattr(args, 'consent', None) != 'ALLOW':
        raise CliError('permission', 'CONSENT_REQUIRED', 'The soak test changes devices (and undoes them). Re-run with --consent ALLOW.')
    ha, reg, ex, learner, keys = _ha_fabric(args)
    rng = random.Random(getattr(args, 'seed', 7))
    values = {'set_brightness': (5, 100), 'set_color_temp': (2700, 5000), 'set_color': (0, 360),
              'set_volume': (0, 100), 'set_mute': (0, 1), 'set_temperature': (16, 26), 'set_speed': (0, 100)}
    SET = ('turn_on', 'turn_off', 'set_brightness', 'set_color_temp', 'set_color', 'set_volume', 'set_mute',
           'set_temperature', 'set_mode', 'set_speed')
    stats, t0, reasons, acked = {}, _t.time(), {}, 0
    plan, attrs_by_eid = [], {}
    only = set(getattr(args, 'entity', None) or ())
    for s in ha.states():
        if only and s['entity_id'] not in only:
            continue                      # real homes: test only the devices the owner listed
        attrs_by_eid[s['entity_id']] = s.get('attributes') or {}
        for a in HA.actions_for(s):
            if a in ('open', 'close', 'stop') and not getattr(args, 'include_covers', False):
                continue
            plan.append((s['entity_id'], a))
    for cycle in range(int(getattr(args, 'cycles', 3))):
        rng.shuffle(plan)
        for eid, a in plan:
            key = keys.get(eid)
            if key is None:
                continue
            params = {'action': a}
            if a in values:
                lo, hi = values[a]
                params['value'] = rng.randint(lo, hi)
            elif a == 'set_mode':
                modes = [m for m in (attrs_by_eid.get(eid, {}).get('hvac_modes') or []) if m in HA.HVAC_MODES]
                if not modes:
                    continue               # nothing honest to try on this device
                params['mode'] = rng.choice(modes)
            prim = 'ha_set' if a in SET else 'ha_command'
            r = ex.execute(prim, key, params, consent=True)
            _learned(learner, reg, r, key, '%s:%s' % (prim, a))
            row = stats.setdefault(prim + ':' + a, {'runs': 0, 'verified': 0, 'blocked': 0, 'other': 0, 'undo_exact': 0, 'undo_runs': 0})
            row['runs'] += 1
            row['verified' if r['verified'] else 'blocked' if r['state'] == 'BLOCKED' else 'other'] += 1
            if not r['verified']:
                why = ((r['errors'][0] if r['errors'] else r['state'])[:60] + ' | ' + eid.split('.')[0])
                reasons[why] = reasons.get(why, 0) + 1
            if not r['verified'] and r['state'] != 'BLOCKED' and r.get('transaction_id'):
                # The soak is the owner here: it reads the device back and acknowledges the outcome,
                # so one demo quirk cannot fill the recovery backlog for the rest of the run.
                try:
                    if ha.confirm(eid, a, params.get('value', params.get('mode')))['verified']:
                        row['verified_late'] = row.get('verified_late', 0) + 1
                    if ex.acknowledge(r['transaction_id']):
                        acked += 1
                except Exception:
                    pass
            if prim == 'ha_set' and r['verified']:
                u = ex.execute('ha_undo', key, {}, consent=True)
                _learned(learner, reg, u, key, 'ha_undo')
                row['undo_runs'] += 1
                row['undo_exact'] += 1 if u['state'] == 'REVERTED' else 0
    total = sum(r['runs'] for r in stats.values())
    ok = sum(r['verified'] for r in stats.values())
    undo = sum(r['undo_runs'] for r in stats.values())
    return {'cycles': int(getattr(args, 'cycles', 3)), 'actions': total, 'verified': ok,
            'verified_pct': round(100 * ok / max(1, total), 1),
            'undo_exact_pct': round(100 * sum(r['undo_exact'] for r in stats.values()) / max(1, undo), 1),
            'duration_s': round(_t.time() - t0, 1), 'by_action': stats,
            'learned': learner.report()['proven_actions'], 'acknowledged_after_readback': acked,
            'verified_late': sum(r.get('verified_late', 0) for r in stats.values()),
            'not_verified_reasons': dict(sorted(reasons.items(), key=lambda kv: -kv[1])[:15])}


def cmd_learn_reset(args):
    from .runtime.device_learning import Learner
    if getattr(args, 'consent', None) != 'ALLOW':
        raise CliError('permission', 'CONSENT_REQUIRED', 'This forgets everything OpenBridge learned. Re-run with --consent ALLOW.')
    l = Learner()
    n = len(l.devices)
    l.devices = {}
    l._save()
    return {'forgotten_devices': n}


def cmd_learn_report(args):
    from .runtime.device_learning import Learner
    rep_ = Learner().report()
    if getattr(args, 'summary', False):
        rep_['devices'] = [{'device': d['device'], 'category': d['category'], 'reliability': d['reliability'],
                            'proven': sorted(a for a, p in d['actions'].items() if p['proven'])} for d in rep_['devices']]
    return rep_


def cmd_create_suggest(args):
    from .runtime.device_learning import suggest_recipes
    ha, reg, ex, learner, keys = _ha_fabric(args)
    ideas = suggest_recipes(reg, learner, limit=int(getattr(args, 'limit', 12)))
    inv = {v: k for k, v in keys.items()}
    for n, i in enumerate(ideas, 1):
        i['n'] = n
        i['when']['entity'] = inv.get(i['when']['device'])
        i['then']['entity'] = inv.get(i['then']['device'])
    out = {'ideas': ideas, 'count': len(ideas),
           'next': 'openbridge links add --when ENTITY --state STATE --then ENTITY --action ACTION [--value N]'}
    want = getattr(args, 'save', None)
    if want is not None:
        if want == 'all':
            chosen = ideas
        else:
            try:
                idx = int(want) - 1
            except (TypeError, ValueError):
                idx = -1
            if not 0 <= idx < len(ideas):
                raise CliError('args', 'SUGGESTION_UNKNOWN', '--save takes all or one idea number (1-%d)' % len(ideas))
            chosen = [ideas[idx]]
        lib = _skill_library(args)[0]
        out['saved'] = [_skill_call(lib.from_suggestion, i)['id'] for i in chosen]
        out['next'] = 'openbridge skills list / approve; saved ideas arrive unapproved'
    return out


def _links(args, need_fabric=True):
    from .runtime.device_links import Links
    if need_fabric:
        ha, reg, ex, learner, keys = _ha_fabric(args)
        return Links(ex, learner=learner), ha, reg, keys
    return Links(None), None, None, None


def cmd_links_add(args):
    from .runtime.device_links import LinkError
    links, ha, reg, keys = _links(args)
    for e in (args.when, args.then):
        if e not in keys:
            raise CliError('args', 'HA_UNKNOWN_ENTITY', 'No listed Home Assistant device %r.' % e)
    SET = ('turn_on', 'turn_off', 'set_brightness', 'set_color_temp', 'set_color', 'set_volume', 'set_mute',
           'set_temperature', 'set_mode', 'set_speed')
    params = {'action': args.action}
    if getattr(args, 'value', None) is not None:
        params['value'] = args.value
    if getattr(args, 'mode', None) is not None:
        params['mode'] = args.mode
    if args.action == 'set_mode' and 'mode' not in params:
        raise CliError('args', 'LINK_INVALID', 'set_mode needs --mode (off, heat, cool, auto, dry, fan_only)')
    try:
        link = links.add(keys[args.when], args.state, keys[args.then], 'ha_set' if args.action in SET else 'ha_command', params,
                         title=getattr(args, 'title', '') or '%s %s -> %s %s' % (args.when, args.state, args.then, args.action),
                         cooldown_s=getattr(args, 'cooldown', 30))
    except LinkError as e:
        raise CliError('args', 'LINK_INVALID', str(e))
    return {'link': link, 'next': 'openbridge links approve %s --consent ALLOW' % link['id']}


def cmd_links_approve(args):
    from .runtime.device_links import LinkError
    if getattr(args, 'consent', None) != 'ALLOW':
        raise CliError('permission', 'CONSENT_REQUIRED', 'Approving a link lets it act on its own. Re-run with --consent ALLOW.')
    links = _links(args, need_fabric=False)[0]
    try:
        return {'link': links.approve(args.id)}
    except LinkError as e:
        raise CliError('args', 'LINK_UNKNOWN', str(e))


def cmd_links_list(args):
    links = _links(args, need_fabric=False)[0]
    return {'links': list(links.links.values())}


def cmd_links_remove(args):
    from .runtime.device_links import LinkError
    links = _links(args, need_fabric=False)[0]
    try:
        links.remove(args.id)
    except LinkError as e:
        raise CliError('args', 'LINK_UNKNOWN', str(e))
    return {'removed': args.id}


def cmd_links_watch(args):
    """Run the link engine on live Home Assistant states for a while; every firing goes through the gate."""
    import time as _t
    links, ha, reg, keys = _links(args)
    end = _t.time() + float(getattr(args, 'seconds', 60))
    events, ticks = [], 0
    while _t.time() < end:
        states = {keys[s['entity_id']]: s.get('state') for s in ha.states() if s['entity_id'] in keys}
        events += links.tick(states)
        ticks += 1
        _t.sleep(float(getattr(args, 'interval', 2)))
    by = {}
    for e in events:
        by[e['result']] = by.get(e['result'], 0) + 1
    return {'ticks': ticks, 'events': events[-50:], 'by_result': by}


# ---------------- skill library and skill packs (no AI model needed to run) ----------------

def _skill_library(args, need_fabric=False):
    from .runtime.skill_library import Library
    if need_fabric:
        ha, reg, ex, learner, keys = _ha_fabric(args)
        return Library(ex, learner=learner), reg, keys
    return Library(None), None, None


def _skill_call(fn, *a):
    from .runtime.skill_library import SkillError
    from .runtime.skill_packs import PackError
    try:
        return fn(*a)
    except (SkillError, PackError) as e:
        raise CliError('args', 'SKILL_INVALID', str(e))


def cmd_skills_list(args):
    return {'skills': _skill_library(args)[0].summary()}


def cmd_skills_show(args):
    lib = _skill_library(args)[0]
    r = _skill_call(lib._get, args.id)
    return {'skill': dict(r, approved=lib.is_approved(r))}


def cmd_skills_approve(args):
    if getattr(args, 'consent', None) != 'ALLOW':
        raise CliError('permission', 'CONSENT_REQUIRED',
                       'Approving a skill lets it act (on a button, a schedule or a device change). Re-run with --consent ALLOW.')
    return {'skill': _skill_call(_skill_library(args)[0].approve, args.id)}


def cmd_skills_run(args):
    lib = _skill_library(args, need_fabric=True)[0]
    return {'run': _skill_call(lib.run, args.id)}


def cmd_skills_remove(args):
    _skill_call(_skill_library(args)[0].remove, args.id)
    return {'removed': args.id}


def cmd_skills_export(args):
    import json as _json
    lib = _skill_library(args)[0]
    lib._save()                       # keeps this install's signing key, so its own files import as trusted
    bundle = _skill_call(lib.export, args.ids or None)
    Path(args.out).write_text(_json.dumps(bundle, indent=1), encoding='utf-8')
    return {'file': args.out, 'skills': len(bundle['skills']), 'note': 'approvals are never exported'}


def cmd_skills_import(args):
    import json as _json
    try:
        bundle = _json.loads(Path(args.file).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        raise CliError('args', 'SKILL_INVALID', 'cannot read %s: %s' % (args.file, e))
    return _skill_call(_skill_library(args)[0].import_bundle, bundle)


def cmd_skills_packs(args):
    from .runtime import skill_packs as P
    return {'packs': [P.summary(p, args.lang) for p in P.available()]}


def cmd_skills_pack_show(args):
    from .runtime import skill_packs as P
    return {'pack': P.summary(_skill_call(P.get, args.id), args.lang)}


def cmd_skills_pack_check(args):
    from .runtime import skill_packs as P
    try:
        return {'pack': P.check_file(args.file)}
    except (OSError, ValueError) as e:
        raise CliError('args', 'PACK_INVALID', str(e))


def cmd_skills_install_pack(args):
    """Install a pack on this home's devices: roles -> Home Assistant entities. The skills arrive unapproved."""
    from .runtime import skill_packs as P
    pack = _skill_call(P.get, args.id)
    lib, reg, keys = _skill_library(args, need_fabric=True)
    devices = {k: {'category': d.get('category'), 'label': d.get('label')} for k, d in reg.devices.items()}
    given = {}
    for item in args.map or []:
        role, _, entity = item.partition('=')
        if role not in pack['roles'] or entity not in keys:
            raise CliError('args', 'PACK_MAP', 'Use --map ROLE=ENTITY with a role of this pack (%s) and a listed entity.'
                           % ', '.join(pack['roles']))
        given[role] = keys[entity]
    mapping, missing, ambiguous = P.auto_map(pack, devices, given)
    if missing or ambiguous:
        by_key = {v: k for k, v in keys.items()}
        raise CliError('args', 'PACK_ROLES', 'Choose a device for each role with --map ROLE=ENTITY. Missing: %s. To choose: %s'
                       % (', '.join(missing) or 'none',
                          '; '.join('%s = %s' % (r, ' | '.join(by_key.get(k, k) for k in c)) for r, c in ambiguous.items()) or 'none'))
    ids = _skill_call(P.install, lib, pack, devices, mapping, args.lang)
    return {'installed': ids, 'pack': pack['id'],
            'next': 'review each skill with `openbridge skills show ID`, then `openbridge skills approve ID --consent ALLOW`'}


# ---------------- quality reports (off unless the owner turns them on; never sent) ----------------

def cmd_quality_status(args):
    from .runtime.quality_reports import Quality
    q = Quality()
    return {'enabled': q.enabled, 'consent': q.consent, 'months': sorted(q.months),
            'kept': 'counts per manufacturer, model, firmware, category and action, on this PC only'}


def cmd_quality_enable(args):
    from .runtime.quality_reports import Quality
    if getattr(args, 'consent', None) != 'ALLOW':
        raise CliError('permission', 'CONSENT_REQUIRED',
                       'Quality reports count, per device model and firmware, how often actions succeed. Nothing is sent; '
                       'you choose whether to export and share a month. Re-run with --consent ALLOW.')
    return {'consent': Quality().enable()}


def cmd_quality_disable(args):
    from .runtime.quality_reports import Quality
    return {'consent': Quality().disable(forget=args.forget), 'forgotten': bool(args.forget)}


def _quality_out(report, args):
    from .runtime import quality_reports as QR
    if getattr(args, 'markdown', None):
        Path(args.markdown).write_text(QR.markdown(report), encoding='utf-8')
    return {'report': report, 'markdown': getattr(args, 'markdown', None)}


def cmd_quality_report(args):
    from .runtime.quality_reports import Quality, QualityError
    try:
        return _quality_out(Quality().report(args.month), args)
    except QualityError as e:
        raise CliError('args', 'QUALITY_INVALID', str(e))


def cmd_quality_export(args):
    import json as _json
    from .runtime.quality_reports import Quality, QualityError
    try:
        doc = Quality().export(args.month)
    except QualityError as e:
        raise CliError('args', 'QUALITY_INVALID', str(e))
    Path(args.out).write_text(_json.dumps(doc, indent=1), encoding='utf-8')
    return {'file': args.out, 'month': doc['month'], 'rows': len(doc['rows']), 'contains': doc['contains']}


def cmd_quality_merge(args):
    """For a device maker: merge the exports owners chose to send into one report with firmware regressions."""
    import json as _json
    from .runtime import quality_reports as QR
    try:
        docs = [_json.loads(Path(f).read_text(encoding='utf-8')) for f in args.files]
        return _quality_out(QR.build_report(docs), args)
    except (OSError, ValueError) as e:
        raise CliError('args', 'QUALITY_INVALID', str(e))


# ---------------- partner integration kit ----------------

def cmd_partner_new(args):
    """Scaffold a device integration: adapter, emulator, graph entry, passing tests, checklist."""
    from . import partner_kit, partner_kit_api
    spec = None
    if getattr(args, 'from_openapi', None):
        try:
            spec = partner_kit_api.api_spec(json.loads(Path(args.from_openapi).read_text(encoding='utf-8')))
        except (OSError, ValueError) as e:      # SpecError is a ValueError, like a JSON error
            raise CliError('args', 'PARTNER_KIT', 'cannot use %s: %s' % (args.from_openapi, e))
    try:
        out = partner_kit.generate(args.name, title=getattr(args, 'title', None) or (spec or {}).get('title'),
                                   category=getattr(args, 'category', None) or 'device',
                                   dry_run=bool(getattr(args, 'dry_run', False)), spec=spec)
    except partner_kit.KitError as e:
        raise CliError('args', 'PARTNER_KIT', str(e))
    if spec is not None:
        out['mapped'] = {'read': sorted(spec['read']['fields']), 'settings': sorted(spec['writable']),
                         'commands': sorted(spec['commands']), 'refused': sorted(spec['policy']), 'skipped': spec['skipped']}
    return out


# ---------------- home assistant bridge ----------------

def _ha_client(args):
    from .adapters import home_assistant as HA
    try:
        return HA.HomeAssistant.from_config()
    except HA.HABlocked as e:
        raise CliError('auth', 'HA_NOT_CONNECTED', str(e))


def cmd_ha_connect(args):
    """Link a Home Assistant instance. The token comes from a prompt (OS vault) or an env var, never from argv."""
    from .adapters import home_assistant as HA
    try:
        cfg = HA.save_config(getattr(args, 'url', ''), getattr(args, 'token_env', None))
    except HA.HABlocked as e:
        raise CliError('args', 'HA_URL_INVALID', str(e))
    if getattr(args, 'store_token', False):
        import getpass
        from .fabric.credential_vault import Vault, VaultUnavailable
        try:
            Vault().put(HA.SECRET_NAME, getpass.getpass('Home Assistant long-lived access token (kept in the OS vault): ').strip())
        except VaultUnavailable as e:
            raise CliError('dep', 'VAULT_UNAVAILABLE', '%s; use --token-env instead' % e)
    out = {'url': cfg['url'], 'token_env': cfg['token_env'], 'file': str(HA.config_path())}
    try:
        out['check'] = HA.HomeAssistant.from_config(cfg).ping()
    except (HA.HABlocked, HA.HAError) as e:
        out['check'] = {'ok': False, 'reason': str(e)}
    out['next'] = 'openbridge ha devices'
    return out


def _load_ha_mqtt_bridge():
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
    raise CliError('dep', 'HA_MQTT_UNAVAILABLE', 'HaMqttBridge adapter module not found')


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
    raise CliError('device', 'HA_MQTT_PREVIEW_UNSUPPORTED', 'HaMqttBridge does not expose discovery preview configs')


def cmd_ha_publish_mqtt(args):
    from .adapters import tuya_local
    host = getattr(args, 'host', '127.0.0.1') or '127.0.0.1'
    port = int(getattr(args, 'port', 1883))
    username = getattr(args, 'username', None)
    password = getattr(args, 'password', None)
    dry_run = bool(getattr(args, 'dry_run', False))
    serve = bool(getattr(args, 'serve', False))

    try:
        ha_mqtt_mod, HaMqttBridge = _load_ha_mqtt_bridge()
    except CliError:
        raise
    except Exception as e:
        raise CliError('dep', 'HA_MQTT_UNAVAILABLE', str(e))

    links = tuya_local.owner_links() or []
    builder = _load_build_tuya_device(tuya_local, ha_mqtt_mod)
    devices = [builder(link) for link in links] if builder else list(links)

    try:
        bridge = _build_ha_mqtt_bridge(HaMqttBridge, devices, host, port, username, password)
        if dry_run:
            configs = _ha_mqtt_dry_run_configs(bridge, ha_mqtt_mod)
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
            raise CliError('device', 'HA_MQTT_PUBLISH_UNSUPPORTED', 'HaMqttBridge has no publish method')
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
    except CliError:
        raise
    except Exception as e:
        raise CliError('device', 'HA_MQTT_FAILED', str(e))


def _sanitize_tuya_link(link):
    return {k: v for k, v in dict(link).items() if k != 'local_key'}


def _resolve_tuya_target(target, links):
    q = str(target or '').strip()
    if not links:
        raise CliError('device', 'TUYA_NOT_LINKED', 'no Tuya devices linked')
    if not q:
        raise CliError('args', 'TUYA_TARGET_EMPTY', 'target is required')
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
            raise CliError('args', 'TUYA_TARGET_AMBIGUOUS', 'ambiguous Tuya target %r: %s' % (target, names))
    raise CliError('device', 'TUYA_TARGET_NOT_FOUND', 'no linked Tuya device matches %r' % (target,))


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
    st = None
    for fn_name in ('status', 'read_status', 'read_dps'):
        fn = getattr(tuya_local, fn_name, None)
        if callable(fn):
            st = fn(link)
            break
    if st is None:
        builder = _load_build_tuya_device(tuya_local)
        if builder is not None:
            dev = builder(link)
            for fn_name in ('status', 'read'):
                fn = getattr(dev, fn_name, None)
                if callable(fn):
                    st = fn()
                    break
    return bool(_tuya_extract_power(st, link.get('profile'), tuya_local))


def _tuya_set_countdown(tuya_local, link, seconds):
    import inspect
    fn = getattr(tuya_local, 'set_reversible', None)
    if callable(fn):
        sig = inspect.signature(fn)
        params = list(sig.parameters.values())
        if params and params[0].name in ('key', 'name', 'setting'):
            if 'link' in sig.parameters:
                return fn('countdown_s', int(seconds), link=link)
            return fn('countdown_s', int(seconds), link)
        return fn(link, 'countdown_s', int(seconds))
    builder = _load_build_tuya_device(tuya_local)
    if builder is not None:
        dev = builder(link)
        if hasattr(dev, 'set_reversible') and callable(dev.set_reversible):
            return dev.set_reversible('countdown_s', int(seconds))
    raise CliError('device', 'TUYA_TIMER_UNSUPPORTED', 'set_reversible("countdown_s", ...) is not available')


def cmd_tuya_scan(args):
    from .adapters import tuya_local
    raw_timeout = getattr(args, 'timeout', None)
    timeout = 4.0 if raw_timeout is None else float(raw_timeout)
    if timeout <= 0:
        raise CliError('args', 'TUYA_SCAN_TIMEOUT', 'timeout must be positive')
    try:
        found = tuya_local.scan_lan(timeout=timeout)
    except Exception as e:
        raise CliError('device', 'TUYA_SCAN_FAILED', str(e))
    linked_ids = {str(d.get('device_id', '')) for d in (tuya_local.owner_links() or [])}
    devices = []
    for item in found or []:
        entry = _sanitize_tuya_link(item)
        entry['linked'] = str(entry.get('device_id', '')) in linked_ids
        devices.append(entry)
    return {'timeout_s': timeout, 'count': len(devices), 'devices': devices}


def cmd_tuya_list(args):
    from .adapters import tuya_local
    links = tuya_local.owner_links() or []
    devices = [_sanitize_tuya_link(d) for d in links]
    return {'count': len(devices), 'devices': devices}


def _cmd_tuya_power(args, action):
    from .adapters import tuya_local
    links = tuya_local.owner_links() or []
    link = _resolve_tuya_target(getattr(args, 'target', ''), links)
    try:
        if action == 'toggle':
            resolved_action = 'turn_off' if _tuya_is_on(tuya_local, link) else 'turn_on'
        else:
            resolved_action = action
        res = _tuya_run_command(tuya_local, link, resolved_action)
    except CliError:
        raise
    except Exception as e:
        raise CliError('device', 'TUYA_COMMAND_FAILED', str(e))
    return {
        'device_id': link.get('device_id'),
        'label': link.get('label'),
        'action': resolved_action,
        'result': res,
    }


def cmd_tuya_on(args):
    return _cmd_tuya_power(args, 'turn_on')


def cmd_tuya_off(args):
    return _cmd_tuya_power(args, 'turn_off')


def cmd_tuya_toggle(args):
    return _cmd_tuya_power(args, 'toggle')


def cmd_tuya_timer(args):
    from .adapters import tuya_local
    seconds = int(getattr(args, 'seconds', 0))
    if seconds < 0:
        raise CliError('args', 'TUYA_TIMER_INVALID', 'seconds must be >= 0')
    links = tuya_local.owner_links() or []
    link = _resolve_tuya_target(getattr(args, 'target', ''), links)
    try:
        res = _tuya_set_countdown(tuya_local, link, seconds)
    except CliError:
        raise
    except Exception as e:
        raise CliError('device', 'TUYA_TIMER_FAILED', str(e))
    return {
        'device_id': link.get('device_id'),
        'label': link.get('label'),
        'action': 'timer',
        'countdown_s': seconds,
        'result': res,
    }


def cmd_ha_status(args):
    from .adapters import home_assistant as HA
    cfg = HA.load_config()
    if not cfg:
        return {'connected': False, 'next': 'openbridge ha connect --url http://homeassistant.local:8123 --store-token'}
    try:
        ha = HA.HomeAssistant.from_config(cfg)
        ping = ha.ping()
        states = ha.states()
    except (HA.HABlocked, HA.HAError) as e:
        raise CliError('device', 'HA_UNAVAILABLE', str(e))
    by = {}
    for s in states:
        d = HA.domain_of(s['entity_id'])
        row = by.setdefault(d, {'devices': 0, 'controllable': 0})
        row['devices'] += 1
        row['controllable'] += 1 if HA.actions_for(s) else 0
    return {'connected': True, 'url': cfg['url'], 'home_assistant': ping['message'], 'domains': by,
            'status': 'verified on a real Home Assistant with demo devices; physical devices not yet tested'}


# ---------------- natural language on the home: `openbridge ha say "..."` ----------------

SAY_DOMAINS = {'home.turn_on': ('light', 'switch', 'fan', 'media_player'), 'home.turn_off': ('light', 'switch', 'fan', 'media_player'),
               'home.set_brightness': ('light',), 'home.set_temperature': ('climate',),
               'home.set_color_temp': ('light',), 'home.set_color': ('light',),
               'home.fan_speed': ('fan',), 'home.set_mode': ('climate',),
               'home.media_play': ('media_player',), 'home.media_pause': ('media_player',), 'home.media_volume': ('media_player',),
               'home.media_next': ('media_player',), 'home.media_previous': ('media_player',), 'home.media_mute': ('media_player',),
               'home.cover_open': ('cover',), 'home.cover_close': ('cover',), 'home.cover_stop': ('cover',),
               'home.lock': ('lock',), 'home.vacuum_start': ('vacuum',), 'home.vacuum_dock': ('vacuum',),
               'home.vacuum_pause': ('vacuum',),
               'home.undo': ('light', 'switch', 'fan', 'media_player', 'climate')}
GENERIC = {'light', 'lights', 'lamp', 'lamps', 'the', 'smart', 'device', 'speaker', 'thermostat', 'heating', 'plug',
           'blinds', 'shutters', 'curtains', 'door', 'player', 'media', 'lumiere', 'lumieres', 'lampe', 'lampes',
           'volet', 'volets', 'store', 'stores', 'rideau', 'rideaux', 'prise', 'prises', 'chauffage', 'porte',
           'enceinte', 'ventilateur', 'le', 'la', 'les', 'de', 'du', 'des'}
REF_DOMAIN = {
    'tv': ('media_player',), 'tele': ('media_player',), 'television': ('media_player',),
    'speaker': ('media_player',), 'speakers': ('media_player',), 'enceinte': ('media_player',),
    'enceintes': ('media_player',), 'sonos': ('media_player',),
    'vacuum': ('vacuum',), 'vacuum cleaner': ('vacuum',), 'aspirateur': ('vacuum',),
    'aspirateurs': ('vacuum',), 'robot': ('vacuum',), 'robots': ('vacuum',),
    'robot vacuum': ('vacuum',),
    'front door': ('lock',), 'back door': ('lock',), 'lock': ('lock',), 'locks': ('lock',),
    'door': ('lock',), 'doors': ('lock',), 'serrure': ('lock',), 'serrures': ('lock',),
    'porte': ('lock',), 'portes': ('lock',),
    'heating': ('climate',), 'chauffage': ('climate',), 'thermostat': ('climate',),
    'thermostats': ('climate',), 'radiateur': ('climate',), 'radiateurs': ('climate',),
    'heater': ('climate',), 'heaters': ('climate',),
    'air conditioning': ('climate',), 'air conditioner': ('climate',), 'air con': ('climate',),
    'ac': ('climate',), 'clim': ('climate',), 'climatisation': ('climate',),
    'blinds': ('cover',), 'blind': ('cover',), 'shutters': ('cover',), 'shutter': ('cover',),
    'curtains': ('cover',), 'curtain': ('cover',), 'cover': ('cover',), 'covers': ('cover',),
    'volet': ('cover',), 'volets': ('cover',), 'store': ('cover',), 'stores': ('cover',),
    'rideau': ('cover',), 'rideaux': ('cover',),
    'lumiere': ('light',), 'lumieres': ('light',), 'light': ('light',), 'lights': ('light',),
    'lampe': ('light',), 'lampes': ('light',), 'lamp': ('light',), 'lamps': ('light',),
    'ampoule': ('light',), 'ampoules': ('light',), 'bulb': ('light',), 'bulbs': ('light',),
    'ceiling light': ('light',), 'ceiling lights': ('light',),
    'plafonnier': ('light',), 'eclairage': ('light',),
    'ventilateur': ('fan',), 'ventilateurs': ('fan',), 'ventilo': ('fan',), 'fan': ('fan',),
    'fans': ('fan',), 'prise': ('switch',), 'prises': ('switch',), 'multiprise': ('switch',),
    'plug': ('switch',), 'plugs': ('switch',), 'socket': ('switch',), 'sockets': ('switch',),
    'switch': ('switch',), 'switches': ('switch',),
}

_REF_ARTICLES = frozenset({'the', 'a', 'an', 'le', 'la', 'les', 'l', 'du', 'de', 'des'})


def _ref_key(ref):
    words = _fold_text(ref or '').split()
    while words and words[0] in _REF_ARTICLES:
        words.pop(0)
    return ' '.join(words)

HA_SAY_CONTEXT_TTL_S = 15 * 60
_HA_POWER_DOMAINS = ('light', 'switch', 'fan', 'media_player')
_HA_COVER_NOUNS = {'volet', 'volets', 'store', 'stores', 'rideau', 'rideaux', 'blind', 'blinds', 'shutter', 'shutters', 'curtain', 'curtains'}
_HA_PLURAL_COVER_NOUNS = {'volets', 'stores', 'rideaux', 'blinds', 'shutters', 'curtains'}
_HA_LIGHT_NOUNS = {'lumiere', 'lumieres', 'lampe', 'lampes', 'light', 'lights', 'lamp', 'lamps'}
_HA_ALL_WORDS = {'all', 'every', 'tous', 'toutes'}
_HA_FERME_WORDS = {'ferme', 'fermer', 'fermes'}
_HA_OUVRE_WORDS = {'ouvre', 'ouvrir', 'ouvres'}
_HA_ETEINS_WORDS = {'eteins', 'eteindre', 'eteint', 'coupe', 'couper'}
_HA_ALLUME_WORDS = {'allume', 'allumer', 'allumes'}
_HA_FR_HINTS = {'le', 'la', 'les', 'de', 'du', 'des', 'allume', 'eteins', 'eteindre', 'mets', 'ferme', 'fermer',
                'ouvre', 'ouvrir', 'quand', 'stp', 'baisse', 'monte', 'coupe', 'propose', 'appareils', 'lumiere',
                'lumieres', 'lampe', 'volet', 'volets', 'store', 'stores', 'rideau', 'rideaux', 'porte', 'chauffage',
                'verrouille', 'premier', 'premiere', 'deuxieme', 'seconde', 'troisieme', 'celle', 'celui', 'tous', 'toutes'}
_HA_CLARIF_STOP = {'le', 'la', 'les', 'l', 'du', 'de', 'des', 'un', 'une', 'celle', 'celui', 'numero', 'num', 'n',
                   'the', 'one', 'number', 'option', 'please', 'stp', 'svp', 'plait'}
_HA_NEW_CMD_VERBS = {'allume', 'allumer', 'eteins', 'eteindre', 'ferme', 'fermer', 'ouvre', 'ouvrir',
                     'mets', 'mettre', 'baisse', 'baisser', 'monte', 'monter', 'coupe', 'couper',
                     'turn', 'switch', 'set', 'dim', 'open', 'close', 'lock', 'play', 'pause', 'stop', 'start'}
_HA_ORDINALS = {
    '1': 0, '1st': 0, '1er': 0, '1ere': 0, 'first': 0, 'premier': 0, 'premiere': 0,
    '2': 1, '2nd': 1, '2e': 1, '2eme': 1, 'second': 1, 'seconde': 1, 'deuxieme': 1,
    '3': 2, '3rd': 2, '3e': 2, '3eme': 2, 'third': 2, 'troisieme': 2,
    '4': 3, '4th': 3, '4e': 3, '4eme': 3, 'fourth': 3, 'quatrieme': 3,
    '5': 4, '5th': 4, '5e': 4, '5eme': 4, 'fifth': 4, 'cinquieme': 4,
    'last': -1, 'dernier': -1, 'derniere': -1,
}
_FR_PRONOUN_RE = re.compile(
    r'\b(?:ferme|fermer|ouvre|ouvrir|eteins|eteindre|allume|allumer|coupe|couper|'
    r'mets|mettre|baisse|baisser|monte|monter|arrete|arreter|stoppe|stopper|'
    r'pause|reprends|regle|regler)[-\s]+(?:la|le|les|l)\b'
    r'(?!\s+(?:lumiere|lumieres|lampe|lampes|volet|volets|store|stores|rideau|rideaux|'
    r'tv|tele|television|chauffage|thermostat|ventilateur|prise|prises|porte|'
    r'musique|son|volume|enceinte|aspirateur|salon|cuisine|chambre|bureau|salle|couloir|entree|garage|jardin))'
)
_EN_PRONOUN_RE = re.compile(
    r'\b(?:turn|switch|shut|close|open|dim|set|mute|unmute|pause|play|stop|lock|start)\s+'
    r'(?:it|them|that|this)\b|\b(?:that one|the same one)\b'
)


def _fold_text(text):
    import unicodedata
    norm = unicodedata.normalize('NFKD', text or '')
    return ''.join(c for c in norm if unicodedata.category(c) != 'Mn').lower()


def _words_of(text):
    return set(''.join(c if c.isalnum() else ' ' for c in _fold_text(text)).split())


def _match_entities(states, target, domains):
    """HA entities for one router target: a category ("all the lights") or all best name matches within the allowed domains."""
    pool = [s for s in states if s['entity_id'].split('.', 1)[0] in domains]
    if target.get('kind') == 'category':
        cat = {'light': 'light', 'lights': 'light', 'lumiere': 'light', 'lumieres': 'light',
               'plug': 'switch', 'switch': 'switch', 'prise': 'switch', 'prises': 'switch',
               'fan': 'fan', 'ventilateur': 'fan',
               'cover': 'cover', 'blinds': 'cover', 'shutters': 'cover', 'curtains': 'cover',
               'volet': 'cover', 'volets': 'cover', 'store': 'cover', 'stores': 'cover',
               'rideau': 'cover', 'rideaux': 'cover'}.get(_fold_text(target.get('ref')).strip())
        if cat:
            return [s['entity_id'] for s in pool if s['entity_id'].startswith(cat + '.')][:16]
        return []
    ref_raw = (target.get('ref') or '').strip()
    want = _words_of(ref_raw)
    if not want:
        return []
    ref_domains = REF_DOMAIN.get(_ref_key(ref_raw))
    match_pool = [s for s in pool if s['entity_id'].split('.', 1)[0] in ref_domains] if ref_domains else pool
    if any(s['entity_id'] == ref_raw for s in match_pool):
        return [ref_raw]
    best, score = [], 0
    for s in match_pool:
        name = _words_of((s.get('attributes') or {}).get('friendly_name')) | _words_of(s['entity_id'].split('.', 1)[1].replace('_', ' '))
        near = lambda w: any(w == n or (min(len(w), len(n)) >= 3 and (w.startswith(n) or n.startswith(w))) for n in name)
        hit = sum(2 for w in want - GENERIC if near(w)) + sum(1 for w in want & GENERIC if near(w))
        if hit > score:
            best, score = [s['entity_id']], hit
        elif hit == score and hit:
            best.append(s['entity_id'])
    if score == 0 and match_pool and ref_domains:
        # "the TV", "the heating": the household's default device of that kind (first by id), never a random one.
        # A known kind (REF_DOMAIN) never falls back to another domain, so "TV" cannot pick a light.
        return sorted((s['entity_id'] for s in match_pool), key=lambda e: ('living' not in e and 'tv' not in e, e))[:1]
    return sorted(best) if score else []


def _ha_say_context_path(args=None):
    env_path = os.environ.get('OPENBRIDGE_HA_SAY_CONTEXT')
    if env_path:
        return Path(env_path)
    try:
        from .adapters import home_assistant as HA
        base = Path(HA.config_path()).parent
    except Exception:
        base = private_root()
    session = getattr(args, 'session', None)
    if session and session != 'default':
        safe = re.sub(r'[^a-zA-Z0-9_.-]+', '_', str(session))[:48]
        return base / ('ha_say_context_%s.json' % safe)
    return base / 'ha_say_context.json'


def _ha_say_context_load(args=None):
    path = _ha_say_context_path(args)
    try:
        doc = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(doc, dict):
        return {}
    try:
        updated = float(doc.get('updated_at', 0))
    except (TypeError, ValueError):
        return {}
    if time.time() - updated > HA_SAY_CONTEXT_TTL_S:
        return {}
    return doc


def _ha_say_context_save(doc, args=None):
    if getattr(args, 'no_context', False):
        return
    path = _ha_say_context_path(args)
    payload = dict(doc)
    payload['updated_at'] = time.time()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=1), encoding='utf-8')
    except OSError:
        pass


def _ha_say_context_clear(args=None):
    path = _ha_say_context_path(args)
    try:
        path.unlink()
    except OSError:
        pass


def _ha_candidate_rows(states, entity_ids=None):
    by_id = {s['entity_id']: s for s in states}
    ids = entity_ids if entity_ids is not None else sorted(by_id)
    rows = []
    for eid in ids:
        s = by_id.get(eid)
        if s is None:
            continue
        fname = (s.get('attributes') or {}).get('friendly_name') or eid
        rows.append({'entity_id': eid, 'domain': eid.split('.', 1)[0], 'friendly_name': fname})
    return rows


def _ha_clarification_question(candidates, lang):
    if not candidates:
        if lang == 'fr':
            return 'Quel appareil voulez-vous contrôler ? (Aucun appareil compatible trouvé.)'
        return 'Which device do you want to control? (No compatible device found.)'
    parts = []
    for idx, c in enumerate(candidates[:8], 1):
        if c['friendly_name'] and c['friendly_name'] != c['entity_id']:
            parts.append('%d. %s (%s)' % (idx, c['friendly_name'], c['entity_id']))
        else:
            parts.append('%d. %s' % (idx, c['entity_id']))
    if lang == 'fr':
        return 'Quel appareil voulez-vous ? %s' % ', '.join(parts)
    return 'Which device do you mean? %s' % ', '.join(parts)


def _resolve_clarification_reply(text, pending):
    candidates = (pending or {}).get('candidates') or []
    if not candidates:
        return []
    raw = (text or '').strip()
    folded = _fold_text(raw).strip()
    words = _words_of(raw)
    for c in candidates:
        if c['entity_id'].lower() == raw.lower() or c['entity_id'].lower() in raw.lower().split():
            return [c['entity_id']]
    m = re.match(r'^#?(\d+)$', folded)
    if m:
        idx = int(m.group(1)) - 1
        return [candidates[idx]['entity_id']] if 0 <= idx < len(candidates) else []
    if words & _HA_NEW_CMD_VERBS:
        return []
    if (words & (_HA_ALL_WORDS | {'both'})) or 'les deux' in folded:
        return [c['entity_id'] for c in candidates]
    for w in words:
        if w in _HA_ORDINALS:
            idx = _HA_ORDINALS[w]
            if -len(candidates) <= idx < len(candidates):
                return [candidates[idx]['entity_id']]
    meaningful = words - _HA_CLARIF_STOP
    if not meaningful:
        return []
    best, score = [], 0
    for c in candidates:
        cname = _words_of(c.get('friendly_name')) | _words_of(c['entity_id'].split('.', 1)[-1].replace('_', ' '))
        near = lambda w: any(w == n or (min(len(w), len(n)) >= 3 and (w.startswith(n) or n.startswith(w))) for n in cname)
        hit = sum(1 for w in meaningful if near(w))
        if hit > score:
            best, score = [c['entity_id']], hit
        elif hit == score and hit:
            best.append(c['entity_id'])
    return best if (score and len(best) == 1) else []


def _call_detect_reference(nf, text, lang):
    fn = getattr(nf, 'detect_reference', None)
    if not callable(fn):
        return None
    try:
        import inspect
        params = list(inspect.signature(fn).parameters.values())
        if len(params) >= 2:
            return fn(text, lang)
        return fn(text)
    except Exception:
        try:
            return fn(text)
        except Exception:
            return None


def _ref_detected(res):
    if res is None:
        return False
    if isinstance(res, bool):
        return res
    if isinstance(res, (tuple, list)):
        return bool(res[0]) if res else False
    if isinstance(res, dict):
        for key in ('detected', 'is_followup', 'is_reference', 'has_reference', 'matched'):
            if key in res:
                return bool(res[key])
        return bool(res)
    return bool(res)


def _call_resolve_followup(nf, text, lang, last_intent, active_device, ctx):
    fn = getattr(nf, 'resolve_followup', None)
    if not callable(fn):
        return None
    try:
        import inspect
        sig = inspect.signature(fn)
        mapping = {
            'text': text, 'utterance': text, 'query': text, 'prompt': text,
            'lang': lang, 'language': lang,
            'prior': last_intent, 'prior_intent': last_intent, 'last_intent': last_intent,
            'previous': last_intent, 'prev_intent': last_intent,
            'active_device': active_device, 'device': active_device, 'active_entity': active_device,
            'context': ctx, 'ctx': ctx, 'session': ctx, 'state': ctx,
        }
        kwargs = {}
        ok = True
        for name, param in sig.parameters.items():
            if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                continue
            if name in mapping:
                kwargs[name] = mapping[name]
            elif param.default is inspect.Parameter.empty:
                ok = False
                break
        if ok and kwargs:
            return fn(**kwargs)
        return fn(text, last_intent)
    except Exception:
        return None


def _map_colloquial_skill(words, domain=None, current_skill=None):
    """Map colloquial French 'ferme'/'ouvre' to domain-appropriate HA skills."""
    has_ferme = bool(words & _HA_FERME_WORDS)
    has_ouvre = bool(words & _HA_OUVRE_WORDS)
    has_eteins = bool(words & _HA_ETEINS_WORDS)
    has_allume = bool(words & _HA_ALLUME_WORDS)
    has_cover_noun = bool(words & _HA_COVER_NOUNS)
    has_light_noun = bool(words & _HA_LIGHT_NOUNS)
    if has_ferme:
        if has_cover_noun or domain == 'cover':
            return 'home.cover_close'
        if has_light_noun or domain in _HA_POWER_DOMAINS:
            return 'home.turn_off'
        return current_skill or 'home.turn_off'
    if has_ouvre:
        if has_cover_noun or domain == 'cover':
            return 'home.cover_open'
        if has_light_noun or domain in _HA_POWER_DOMAINS:
            return 'home.turn_on'
        return current_skill or 'home.turn_on'
    if has_eteins:
        return 'home.turn_off'
    if has_allume:
        return 'home.turn_on'
    return current_skill


def _infer_simple_followup_skill(text, folded_words, active_domain=None):
    """Infer parameterless HA skill for colloquial French/English follow-ups; returns (skill_id, verb_tag)."""
    if re.search(r'\d', text or ''):
        return None, None
    if folded_words & _HA_FERME_WORDS:
        return _map_colloquial_skill(folded_words, active_domain), 'ferme'
    if folded_words & _HA_OUVRE_WORDS:
        return _map_colloquial_skill(folded_words, active_domain), 'ouvre'
    if folded_words & _HA_ETEINS_WORDS:
        return 'home.turn_off', None
    if folded_words & _HA_ALLUME_WORDS:
        return 'home.turn_on', None
    folded = _fold_text(text)
    if re.search(r'\b(?:turn|switch|shut)\b.*\boff\b', folded):
        return 'home.turn_off', None
    if re.search(r'\b(?:turn|switch)\b.*\bon\b', folded):
        return 'home.turn_on', None
    if re.search(r'\bclose\b', folded):
        return ('home.turn_off' if active_domain in _HA_POWER_DOMAINS else 'home.cover_close'), 'ferme'
    if re.search(r'\bopen\b', folded):
        return ('home.turn_on' if active_domain in _HA_POWER_DOMAINS else 'home.cover_open'), 'ouvre'
    return None, None


def _ollama_intent(model, prompt, endpoint, timeout=120):
    from .runtime import nl_router as NR
    body = {'model': model, 'stream': False, 'format': NR.INTENT_SCHEMA, 'keep_alive': '15m',
            'options': {'temperature': 0, 'num_ctx': 4096},
            'messages': [{'role': 'system', 'content': 'Reply in English only as compact JSON matching the schema.'},
                         {'role': 'user', 'content': prompt}]}
    req = Request(endpoint.rstrip('/') + '/api/chat', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    with build_opener(ProxyHandler({}), _NoRedirect(), HTTPSHandler(context=shared_tls_context())).open(req, timeout=timeout) as r:
        return json.loads(json.loads(r.read())['message']['content'])


def cmd_ha_say(args):
    """Say it in plain English or French: OpenBridge's own model understands, the gate checks, Home Assistant acts."""
    import time as _t
    from .runtime import intent as I
    from .runtime import nl_router as NR
    from .runtime import skills as S
    try:
        from .runtime import nl_followup as NF
    except Exception:
        NF = None

    text, lang = args.text, getattr(args, 'lang', None) or 'auto'
    folded = _fold_text(text)
    folded_words = _words_of(text)
    if lang == 'auto':
        lang = 'fr' if (folded_words & _HA_FR_HINTS) else 'en'
    t0 = _t.perf_counter()

    no_ctx = bool(getattr(args, 'no_context', False))
    reset_ctx = bool(getattr(args, 'reset_context', False))
    if reset_ctx and not no_ctx:
        _ha_say_context_clear(args)
    ctx = {} if (no_ctx or reset_ctx) else _ha_say_context_load(args)
    last_intent = ctx.get('last_intent') if isinstance(ctx.get('last_intent'), dict) else None
    active_device = ctx.get('active_device') if isinstance(ctx.get('active_device'), dict) else None
    pending_clarif = ctx.get('pending_clarification') if isinstance(ctx.get('pending_clarification'), dict) else None

    doc = None
    explicit_followup = False
    followup_verb = None
    from_clarification = False

    # 1. Reply to a saved pending clarification (ordinal or distinguishing name)
    if pending_clarif:
        chosen = _resolve_clarification_reply(text, pending_clarif)
        if chosen:
            chosen_sid = pending_clarif.get('skill_id')
            pverb = pending_clarif.get('verb')
            if pverb in ('ferme', 'ouvre') and len(chosen) == 1:
                cdom = chosen[0].split('.', 1)[0]
                if pverb == 'ferme':
                    chosen_sid = 'home.cover_close' if cdom == 'cover' else 'home.turn_off'
                else:
                    chosen_sid = 'home.cover_open' if cdom == 'cover' else 'home.turn_on'
            doc = {'status': 'resolved', 'skill_id': chosen_sid,
                   'targets': [{'kind': 'device', 'ref': e} for e in chosen],
                   'params': dict(pending_clarif.get('params') or {}),
                   'clarifying_question': None, 'ambiguities': []}
            from_clarification = True

    # 2. Follow-up & colloquial French resolution via nl_followup + saved context
    if doc is None:
        nf_ref = _call_detect_reference(NF, text, lang) if NF is not None else None
        is_pronoun = bool(_FR_PRONOUN_RE.search(folded) or _EN_PRONOUN_RE.search(folded))
        has_cover_noun = bool(folded_words & _HA_COVER_NOUNS)
        has_light_noun = bool(folded_words & _HA_LIGHT_NOUNS)
        non_generic = folded_words - GENERIC - _HA_NEW_CMD_VERBS - {'on', 'off', 'to', 'a', 'au', 'aux', 'en', 'it', 'them', 'that', 'this'}
        is_bare_light = has_light_noun and not non_generic
        # Explicit cover noun ("ferme les volets") targets covers rather than a remembered non-cover device.
        if has_cover_noun and (not active_device or active_device.get('domain') != 'cover'):
            explicit_followup = False
        else:
            explicit_followup = is_pronoun or _ref_detected(nf_ref)

        if explicit_followup or (is_bare_light and active_device and active_device.get('domain') == 'light'):
            nf_raw = _call_resolve_followup(NF, text, lang, last_intent, active_device, ctx) if (NF is not None and (last_intent or active_device)) else None
            nf_doc = nf_raw.get('intent', nf_raw) if isinstance(nf_raw, dict) else None
            active_dom = (active_device or {}).get('domain')
            inferred_sid, followup_verb = _infer_simple_followup_skill(text, folded_words, active_dom)
            if isinstance(nf_doc, dict) and nf_doc.get('skill_id'):
                sid_cand = _map_colloquial_skill(folded_words, active_dom, nf_doc.get('skill_id'))
                doc = {'status': 'resolved', 'skill_id': sid_cand,
                       'targets': list(nf_doc.get('targets') or []),
                       'params': dict(nf_doc.get('params') or {}),
                       'clarifying_question': nf_doc.get('clarifying_question'),
                       'ambiguities': list(nf_doc.get('ambiguities') or [])}
                if active_device and active_dom in SAY_DOMAINS.get(sid_cand, ()):
                    doc['targets'] = [{'kind': 'device', 'ref': active_device['entity_id']}]
            elif inferred_sid:
                targets = [{'kind': 'device', 'ref': active_device['entity_id']}] if active_device else []
                doc = {'status': 'resolved', 'skill_id': inferred_sid, 'targets': targets,
                       'params': {}, 'clarifying_question': None, 'ambiguities': []}

    # 3. Standard NLU via Ollama intent model
    if doc is None:
        try:
            reply = _ollama_intent(args.intent_model, NR.build_prompt(text, lang), args.endpoint)
        except Exception as e:
            raise CliError('inference', 'MODEL_UNAVAILABLE', '%s: %s' % (type(e).__name__, str(e)[:160]))
        doc = NR._interpret(I.new_intent(text, lang), reply, 'local', args.intent_model)
        # Reconcile colloquial French verbs ("ferme"/"ouvre") and plural cover phrases ("les volets")
        if doc.get('skill_id'):
            active_dom = (active_device or {}).get('domain') if explicit_followup else None
            fixed_sid = _map_colloquial_skill(folded_words, active_dom, doc['skill_id'])
            if fixed_sid in SAY_DOMAINS:
                doc['skill_id'] = fixed_sid
        if (folded_words & _HA_PLURAL_COVER_NOUNS) and doc.get('skill_id') in ('home.cover_close', 'home.cover_open', 'home.cover_stop'):
            non_generic = folded_words - GENERIC - _HA_NEW_CMD_VERBS - {'on', 'off', 'to', 'a', 'au', 'aux'}
            if not non_generic:
                doc['targets'] = [{'kind': 'category', 'ref': 'cover'}]
                doc['status'] = 'resolved'

    out = {'text': text, 'lang': lang, 'understood_in_s': round(_t.perf_counter() - t0, 2),
           'intent': {k: doc.get(k) for k in ('status', 'skill_id', 'targets', 'params', 'clarifying_question', 'ambiguities')}}
    if doc.get('status') != 'resolved':
        if explicit_followup and doc.get('skill_id') in SAY_DOMAINS:
            doc['status'] = 'resolved'
            out['intent']['status'] = 'resolved'
        else:
            out['done'] = False
            return out
    sid = doc['skill_id']
    if sid == 'learn.report':
        from .runtime.device_learning import Learner
        rep_ = Learner().report()
        out.update(done=True, result={'devices': len(rep_['devices']), 'proven_actions': rep_['proven_actions']})
        return out
    if not sid.startswith(('home.', 'links.', 'create.')):
        out.update(done=False, note='understood; this skill runs through `openbridge ask` / the app, not the home bridge')
        return out
    ha, reg, ex, learner, keys = _ha_fabric(args)
    if sid == 'create.suggest':
        from .runtime.device_learning import suggest_recipes
        inv = {v: k for k, v in keys.items()}
        ideas = suggest_recipes(reg, learner, limit=5)
        out.update(done=True, result=[{'title': i['title'], 'when': inv.get(i['when']['device']), 'then': inv.get(i['then']['device'])}
                                      for i in ideas])
        return out
    all_states = ha.states()
    if sid == 'links.create':
        tg = doc['targets']
        p = doc['params']
        if len(tg) != 2 or not p.get('when_state') or not p.get('then_action'):
            out.update(done=False, note='a link needs a trigger device, a state, a target device and an action')
            return out
        trig = _match_entities(all_states, tg[0], REF_DOMAIN.get(_ref_key(tg[0].get('ref')), ('media_player', 'light', 'switch', 'lock', 'vacuum', 'cover', 'climate', 'fan')))
        action = p['then_action']
        tdom = {'set_brightness': ('light',), 'pause': ('media_player',), 'play': ('media_player',),
                'open': ('cover',), 'close': ('cover',)}.get(action, ('light', 'switch', 'fan', 'media_player'))
        tgt = _match_entities(all_states, tg[1], tdom)
        if not trig or not tgt:
            out.update(done=False, note='no Home Assistant device matches %r / %r' % (tg[0]['ref'], tg[1]['ref']))
            return out
        if len(trig) > 1 or len(tgt) > 1:
            amb = trig if len(trig) > 1 else tgt
            cands = _ha_candidate_rows(all_states, amb)
            q = _ha_clarification_question(cands, lang)
            out['intent'].update(status='needs_clarification', clarifying_question=q)
            out.update(done=False, status='needs_clarification', clarifying_question=q, candidates=cands)
            return out
        from .runtime.device_links import Links, LinkError
        params = {'action': action}
        if p.get('value') is not None:
            params['value'] = p['value']
        SET = ('turn_on', 'turn_off', 'set_brightness', 'set_color_temp', 'set_color', 'set_volume', 'set_mute',
               'set_temperature', 'set_mode', 'set_speed')
        try:
            link = Links(ex, learner=learner).add(keys[trig[0]], p['when_state'], keys[tgt[0]], 'ha_set' if action in SET else 'ha_command',
                                                 params, title=text[:80])
        except LinkError as e:
            out.update(done=False, note=str(e))
            return out
        out.update(done=True, result={'link': link['id'], 'when': trig[0], 'state': p['when_state'], 'then': tgt[0], 'params': params,
                                      'approved': False, 'next': 'openbridge links approve %s --consent ALLOW' % link['id']})
        return out

    from .adapters import home_assistant as HA
    action = S.get(sid)['params'].get('action')
    compat_states = [s for s in all_states
                     if s['entity_id'].split('.', 1)[0] in SAY_DOMAINS[sid]
                     and (not action or action in HA.actions_for(s))]

    def _needs_clarification(cands, verb_tag=None):
        q = _ha_clarification_question(cands, lang)
        pending_doc = {'skill_id': sid, 'params': dict(doc.get('params') or {}),
                       'lang': lang, 'text': text, 'candidates': cands}
        if verb_tag:
            pending_doc['verb'] = verb_tag
        _ha_say_context_save({'last_intent': last_intent, 'active_device': active_device,
                              'pending_clarification': pending_doc}, args)
        out['intent'].update(status='needs_clarification', clarifying_question=q)
        out.update(done=False, status='needs_clarification', clarifying_question=q, candidates=cands)
        return out

    def _compat_for_followup():
        if followup_verb == 'ferme':
            return [s for s in all_states
                    if (s['entity_id'].split('.', 1)[0] in _HA_POWER_DOMAINS and 'turn_off' in HA.actions_for(s))
                    or (s['entity_id'].split('.', 1)[0] == 'cover' and 'close' in HA.actions_for(s))]
        if followup_verb == 'ouvre':
            return [s for s in all_states
                    if (s['entity_id'].split('.', 1)[0] in _HA_POWER_DOMAINS and 'turn_on' in HA.actions_for(s))
                    or (s['entity_id'].split('.', 1)[0] == 'cover' and 'open' in HA.actions_for(s))]
        return compat_states

    ents = []
    if explicit_followup and not from_clarification:
        compat_ids = {s['entity_id'] for s in compat_states}
        if active_device and active_device.get('entity_id') in compat_ids:
            ents = [active_device['entity_id']]
        else:
            return _needs_clarification(_ha_candidate_rows(_compat_for_followup()), verb_tag=followup_verb)
    else:
        targets = doc.get('targets') or []
        allow_multi = bool(folded_words & _HA_ALL_WORDS)
        ambiguous_ids = []
        for t in targets:
            matched = _match_entities(compat_states, t, SAY_DOMAINS[sid])
            if t.get('kind') != 'category' and len(matched) > 1 and not allow_multi:
                ambiguous_ids += [e for e in matched if e not in ambiguous_ids]
            else:
                ents += [e for e in matched if e not in ents]
        if ambiguous_ids:
            return _needs_clarification(_ha_candidate_rows(compat_states, ambiguous_ids))
        if not ents:
            generic_only = (not targets) or all(not (_words_of(t.get('ref')) - GENERIC) for t in targets)
            if generic_only and active_device and active_device.get('entity_id') in {s['entity_id'] for s in compat_states}:
                ents = [active_device['entity_id']]
            elif generic_only and compat_states:
                return _needs_clarification(_ha_candidate_rows(compat_states))
            else:
                out.update(done=False, note='no Home Assistant device matches %s' % [t.get('ref') for t in targets])
                return out

    plan = S.resolve(sid, doc.get('params') or {})
    out['plan'] = {'primitive': plan['primitive_id'], 'params': plan['params'], 'entities': ents}
    if getattr(args, 'consent', None) != 'ALLOW':
        out.update(done=False, note='understood; add --consent ALLOW to act')
        return out
    receipts = []
    for e in ents:
        r = ex.execute(plan['primitive_id'], keys[e], dict(plan['params']), consent=True)
        _learned(learner, reg, r, keys[e], '%s:%s' % (plan['primitive_id'], plan['params'].get('action', 'undo')))
        receipts.append({'entity': e, 'state': r['state'], 'verified': r['verified'], 'before': r['before'], 'after': r['after'],
                         'errors': r['errors'][:1]})
    done = all(r['verified'] or r['state'] == 'REVERTED' for r in receipts)
    out.update(done=done, receipts=receipts)
    if done:
        saved_active = None
        if len(ents) == 1:
            e0 = ents[0]
            st0 = next((s for s in all_states if s['entity_id'] == e0), {})
            saved_active = {
                'entity_id': e0,
                'domain': e0.split('.', 1)[0],
                'friendly_name': (st0.get('attributes') or {}).get('friendly_name') or e0,
                'skill_id': sid,
            }
        saved_intent = {
            'status': 'resolved',
            'skill_id': sid,
            'targets': [{'kind': 'device', 'ref': e} for e in ents],
            'params': dict(doc.get('params') or {}),
            'lang': lang,
            'text': text,
        }
        _ha_say_context_save({'last_intent': saved_intent, 'active_device': saved_active,
                              'pending_clarification': None}, args)
    return out


def cmd_ha_devices(args):
    from .adapters import home_assistant as HA
    ha = _ha_client(args)
    try:
        states = ha.states()
    except HA.HAError as e:
        raise CliError('device', 'HA_UNAVAILABLE', str(e))
    rows = []
    for s in states:
        d = HA.domain_of(s['entity_id'])
        acts = sorted(HA.actions_for(s))
        rows.append({'entity': s['entity_id'], 'name': (s.get('attributes') or {}).get('friendly_name', ''),
                     'category': HA.CATEGORY[d], 'state': s.get('state'), 'actions': acts,
                     'policy': HA.policy_refusal(d, '*' if d == 'alarm_control_panel' else 'unlock' if d == 'lock' else 'open', s) or ''})
    return {'devices': rows, 'count': len(rows)}


def cmd_ha_do(args):
    """One action through the same gate as the app: typed primitive, consent, read-back, receipt."""
    from types import SimpleNamespace
    from .fabric.discovery import install_salt
    from .fabric.home_assistant_ingest import ingest_home_assistant
    from .fabric.registry import Registry
    from .runtime.primitives import Executor
    ha = _ha_client(args)
    reg = Registry()
    report = ingest_home_assistant(reg, ha, install_salt())
    if report.get('status') != 'OK':
        raise CliError('device', 'HA_UNAVAILABLE', 'Home Assistant unavailable (%s)' % report.get('detail', ''))
    key = next((k for k, d in reg.devices.items() if d.get('ha_entity') == args.entity), None)
    if key is None:
        raise CliError('args', 'HA_UNKNOWN_ENTITY', 'No listed Home Assistant device %r (see `openbridge ha devices`).' % args.entity)
    prim = 'ha_set' if args.action in ('turn_on', 'turn_off', 'set_brightness', 'set_color_temp', 'set_color',
                                                 'set_volume', 'set_mute', 'set_temperature', 'set_mode', 'set_speed') else 'ha_command'
    params = {'action': args.action}
    if getattr(args, 'value', None) is not None:
        params['value'] = args.value
    if getattr(args, 'mode', None) is not None:
        params['mode'] = args.mode
    ctx = SimpleNamespace(fabric_registry=reg, fabric_snapshot=reg.snapshot(), fabric_adapters=lambda p=None: {'home_assistant': ha})
    receipt = Executor(ctx).execute(prim, key, params, consent=getattr(args, 'consent', None) == 'ALLOW')
    if receipt['state'] == 'BLOCKED' and any(e.startswith('CONSENT_REQUIRED') for e in receipt['errors']):
        raise CliError('permission', 'CONSENT_REQUIRED', 'Re-run with --consent ALLOW to approve this one action.', receipt)
    return receipt


def cmd_ha_disconnect(args):
    from .adapters import home_assistant as HA
    from .fabric.credential_vault import Vault
    try:
        HA.config_path().unlink()
    except FileNotFoundError:
        pass
    Vault().delete(HA.SECRET_NAME)
    return {'connected': False}


# ---------------- mqtt ----------------

def _mqtt_client(args):
    import os
    from .adapters import mqtt as M
    pwd = None
    if getattr(args, 'password_env', None):
        pwd = os.environ.get(args.password_env)
        if not pwd:
            raise CliError('args', 'MQTT_NO_PASSWORD', 'password env var %r is empty or missing' % args.password_env)
    try:
        client = M.Client(getattr(args, 'host'), port=int(getattr(args, 'port', 1883) or 1883),
                          username=getattr(args, 'user', None), password=pwd)
    except M.MqttBlocked as e:
        raise CliError('args', 'MQTT_BAD_HOST', str(e))
    try:
        client.connect()
    except M.MqttError as e:
        raise CliError('device', 'MQTT_UNAVAILABLE', str(e))
    return client


def cmd_mqtt_discover(args):
    from .adapters import mqtt as M
    client = _mqtt_client(args)
    try:
        found = M.discover(client, seconds=float(getattr(args, 'seconds', 5.0) or 5.0))
    finally:
        client.close()
    return {'devices': found, 'count': len(found),
            'next': 'openbridge mqtt read --host HOST --family shelly_gen3_sensor|tasmota|shelly|z2m|z2m_sensor --id ID '
                    '(or `openbridge mqtt do --host HOST --family tasmota|shelly|z2m --id ID --action NAME [--value V] --consent ALLOW`)'}


def cmd_mqtt_read(args):
    from .adapters import mqtt as M
    desc = {'family': args.family}
    if args.family == 'tasmota':
        desc['topic'] = args.id
    elif args.family == 'shelly':
        desc['shelly_id'] = args.id
        desc['index'] = int(getattr(args, 'index', 0) or 0)
    elif args.family in ('z2m', 'z2m_sensor'):
        desc['name'] = args.id
    elif args.family == 'shelly_gen3_sensor':
        desc['prefix'] = args.id
        desc['shelly_id'] = args.id
    else:
        raise CliError('args', 'MQTT_UNKNOWN_FAMILY', 'family is tasmota, shelly, z2m, z2m_sensor or shelly_gen3_sensor')
    client = _mqtt_client(args)
    try:
        try:
            dev = M.open_device(client, desc)
        except M.MqttBlocked as e:
            raise CliError('args', 'MQTT_BAD_DEVICE', str(e))
        try:
            dev._ensure_subs()
            wait_s = float(getattr(args, 'seconds', 1.0) or 1.0)
            if wait_s > 0:
                client.spin(min(max(wait_s, 0.1), 15.0))
            facts = dev.facts()
        except M.MqttError as e:
            raise CliError('device', 'MQTT_FAILED', str(e))
        return {'family': args.family, 'id': args.id, 'facts': facts, 'read_only': not bool(dev.WRITABLE)}
    finally:
        client.close()


def cmd_mqtt_do(args):
    from .adapters import mqtt as M
    if getattr(args, 'consent', None) != 'ALLOW':
        raise CliError('permission', 'CONSENT_REQUIRED', 'Re-run with --consent ALLOW to approve this one action.')
    if args.family in ('shelly_gen3_sensor', 'z2m_sensor'):
        raise CliError('args', 'MQTT_REFUSED', 'MQTT sensor (%s) is read-only over MQTT; use `openbridge mqtt read`' % args.family)
    desc = {'family': args.family}
    if args.family == 'tasmota':
        desc['topic'] = args.id
    elif args.family == 'shelly':
        desc['shelly_id'] = args.id
        desc['index'] = int(getattr(args, 'index', 0) or 0)
    elif args.family == 'z2m':
        desc['name'] = args.id
    else:
        raise CliError('args', 'MQTT_UNKNOWN_FAMILY', 'family is tasmota, shelly, z2m, z2m_sensor or shelly_gen3_sensor')
    client = _mqtt_client(args)
    try:
        try:
            dev = M.open_device(client, desc)
        except M.MqttBlocked as e:
            raise CliError('args', 'MQTT_BAD_DEVICE', str(e))
        try:
            if args.action in dev.COMMANDS:
                return dev.command(args.action)
            value = args.value
            if value is not None:
                try:
                    value = float(value)
                    value = int(value) if value.is_integer() else value
                except (TypeError, ValueError):
                    pass
            return dev.set_reversible(args.action, value)
        except M.MqttBlocked as e:
            raise CliError('args', 'MQTT_REFUSED', str(e))
        except M.MqttError as e:
            raise CliError('device', 'MQTT_FAILED', str(e))
    finally:
        client.close()


# ---------------- devices ----------------

def snapshot_path():
    return private_root() / 'cli_snapshot.json'


def snapshot_load():
    try:
        return json.loads(snapshot_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'devices': []}


def snapshot_save(doc):
    path = snapshot_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(doc, indent=1))


def default_providers(args):
    raw = getattr(args, 'providers', None) or 'mdns,ssdp,android,tuya,home_assistant'
    providers = [p.strip() for p in raw.split(',') if p.strip()]
    allowed = {'mdns', 'ssdp', 'android', 'freebox', 'ble', 'tuya', 'home_assistant', 'shelly_ht_g3'}
    unknown = [p for p in providers if p not in allowed]
    if unknown:
        raise CliError('args', 'BAD_PROVIDERS', 'Unknown providers: %s' % ', '.join(unknown))
    return providers


def ensure_discovery(server, providers):
    """Same discovery the GUI server runs: fills snapshot + registry in-process."""
    from .fabric import discovery as D
    snap, reg = D.run(server.fabric_adapters(tuple(providers)), server.fabric_salt,
                      providers=tuple(providers))
    server.fabric_snapshot = snap
    server.fabric_registry = reg
    if 'android' in providers and hasattr(server, 'restore_relays'):
        try:
            server.restore_relays()
        except Exception:
            pass
    return snap


def cmd_devices_discover(args):
    providers = default_providers(args)
    with Core() as server:
        snap = ensure_discovery(server, providers)
    devices = snap.get('devices', []) if isinstance(snap, dict) else []
    doc = {'devices': devices, 'providers': providers, 'at': time.time()}
    snapshot_save(doc)
    return {'devices': devices, 'count': len(devices), 'providers': providers}


def cmd_devices_list(args):
    with Core() as server:
        status, body = api_get(args, server, '/api/v2/relays', {})
    known = snapshot_load().get('devices', [])
    return {'devices': known, 'count': len(known),
            'relays': body if status == 200 else {'error': 'unavailable'},
            'hint': 'run `devices discover` to refresh' if not known else ''}


def cmd_devices_inspect(args):
    device_id = getattr(args, 'device_id', '')
    for row in snapshot_load().get('devices', []):
        if str(row.get('id', '')) == device_id or str(row.get('label', '')) == device_id:
            return {'device': row}
    raise CliError('device', 'DEVICE_NOT_FOUND', 'Unknown device %r; run `devices discover`.' % device_id)


def cmd_devices_pair(args):
    device_id = getattr(args, 'device_id', '')
    with Core() as server:
        status, body = api_post(args, server, '/api/v2/onboarding/apk-portal', {})
    info = check_status(status, body) if isinstance(body, dict) else {}
    return {'device_id': device_id, 'paired': False, 'state': 'PENDING_ON_DEVICE_ACTION',
            'steps': ['connect the device to this PC (USB) or join it to this LAN',
                      'open the portal on the device and approve the pairing',
                      're-run `devices discover` to verify'],
            'portal': info}


def cmd_devices_status(args):
    with Core() as server:
        status, body = api_get(args, server, '/api/v2/relays/samples', {})
    if status != 200:
        status, body = api_get(args, server, '/api/v2/relays', {})
    return {'status': check_status(status, body)}


# ---------------- ask ----------------

def cmd_ask(args):
    from .runtime import command as cmdmod
    text = getattr(args, 'text', '')
    if not text.strip():
        raise CliError('args', 'EMPTY_REQUEST', 'ask needs a natural-language request.')
    prior = None
    prior_file = getattr(args, 'prior', None)
    if prior_file:
        prior = _read_json_file(prior_file, 'prior intent')
    req_body = {'text': text, 'lang': 'en', 'prior': prior}
    if getattr(args, 'no_context', False):
        req_body['session_id'] = '__cli_no_context__'
        req_body['reset_context'] = True
    elif not prior_file:
        req_body['session_id'] = getattr(args, 'session', None) or 'default'
        if getattr(args, 'reset_context', False):
            req_body['reset_context'] = True
    with Core() as server:
        ensure_discovery(server, default_providers(args))
        try:
            parsed = cmdmod.parse_request(server, req_body)
        except cmdmod.CommandError as e:
            raise CliError('args', 'PARSE_FAILED', str(e))
        intent = parsed.get('intent', parsed) if isinstance(parsed, dict) else parsed
        understood_by = ((intent.get('provenance') or {}).get('model_id')) if isinstance(intent, dict) else None
        if not isinstance(intent, dict) or intent.get('status') != 'resolved':
            status = intent.get('status', 'unknown') if isinstance(intent, dict) else 'unknown'
            ambiguities = intent.get('ambiguities', []) if isinstance(intent, dict) else []
            return {'approval_required': False, 'resolved': False, 'status': status,
                    'ambiguities': ambiguities, 'understood_by': understood_by,
                    'need': 'a local model (LOCAL-FAST/QUALITY) or your connected AI (`openbridge ai add`) to resolve'}
        try:
            preview = cmdmod.approve(server, intent)
        except cmdmod.CommandError as e:
            raise CliError('permission', 'PREVIEW_BLOCKED', str(e))
    read_only = bool(isinstance(preview, dict) and preview.get('read_only'))
    if getattr(args, 'dry_run', False) or not read_only:
        rid = 'req-%s' % hashlib.sha256(text.encode()).hexdigest()[:12]
        entry = {'text': text, 'intent': intent, 'preview': preview,
                 'hash': preview_hash(preview), 'created': time.time()}

        def _add(rows):
            rows[rid] = entry
            return rid

        pending_mutate(_add)
        return {'approval_required': True, 'request_id': rid, 'understood_by': understood_by,
                'consent': preview_hash(preview), 'preview': preview,
                'next': 'approvals approve %s --consent %s' % (rid, preview_hash(preview))}
    with Core() as server:
        ensure_discovery(server, default_providers(args))
        try:
            result = cmdmod.execute(server, intent, True, preview)
        except cmdmod.CommandError as e:
            raise CliError('permission', 'EXECUTE_BLOCKED', str(e))
    return {'approval_required': False, 'preview': preview, 'result': result, 'understood_by': understood_by}


# ---------------- capabilities ----------------

def capabilities_dir():
    path = private_root() / 'capabilities'
    path.mkdir(parents=True, exist_ok=True)
    return path


def cmd_capabilities_list(args):
    from .runtime.primitives import PRIMITIVES
    stored = []
    for child in sorted(capabilities_dir().glob('*.json')):
        try:
            doc = json.loads(child.read_text(encoding='utf-8'))
        except ValueError:
            continue
        if not isinstance(doc, dict):
            continue
        stored.append({'id': child.stem, 'state': doc.get('state', 'candidate'),
                       'target': doc.get('target_category')})
    return {'capabilities': stored, 'primitives': sorted(PRIMITIVES)}


def cmd_capabilities_generate(args):
    from .ai.router import route, RoutingError
    from .forge import v4_synthesize as synth
    from .runtime.primitives import PRIMITIVES
    intent_text = getattr(args, 'intent', '') or ''
    target = getattr(args, 'target', '') or ''
    if not intent_text.strip() or not target.strip():
        raise CliError('args', 'MISSING_INPUT', 'generate needs --intent and --target.')
    tier = (getattr(args, 'model', None) or 'AUTO').upper().replace('_', '-')
    if tier in ('CLOUD-HIGH', 'CLOUD-MAX'):
        tier = 'CUSTOM'
    if tier not in ('AUTO', 'LOCAL-FAST', 'LOCAL-QUALITY', 'CUSTOM'):
        tier = 'AUTO'
    avail = local_availability()
    availability = custom_availability({'local_fast': avail['local_fast'],
                                        'local_quality': avail['local_quality']})
    privacy = 'allow-cloud' if getattr(args, 'consent', None) in ('ALLOW-REMOTE', 'ALLOW-CLOUD') else 'local-only'
    try:
        decision = route(tier, 'synthesis', availability, privacy=privacy, user_text=intent_text)
    except RoutingError as e:
        raise CliError('inference', 'ROUTING_BLOCKED', str(e))
    if decision['needs_cloud_consent']:
        raise CliError('permission', 'CONSENT_REQUIRED',
                       'Your connected AI is outside this PC: re-run with --consent ALLOW-REMOTE.')
    from .forge.v4_synthesize import validate_candidate, SynthError
    bundle = build_bundle(snapshot_load().get('devices', []), sorted(PRIMITIVES))
    prompt = synth.build_prompt(bundle, intent_text, sorted(PRIMITIVES), target)
    retries = max(0, int(getattr(args, 'retries', 0) or 0))
    temperature = float(getattr(args, 'temperature', 0) or 0)
    attempts = []
    candidate, usage = None, {}
    for attempt in range(retries + 1):
        temp = 0 if attempt == 0 else (temperature or 0.7)
        ok, body = OllamaClient(temperature=temp).generate(
            decision['tier'], prompt, {'max_s': getattr(args, 'timeout', None) or 180})
        if not ok:
            attempts.append({'attempt': attempt, 'temperature': temp, 'ok': False,
                             'reason': body.get('reason', body.get('status'))})
            continue
        try:
            doc, extracted = extract_json(body.get('text', ''))
        except (TypeError, ValueError):
            full = str(body.get('text', ''))
            attempts.append({'attempt': attempt, 'temperature': temp, 'ok': False,
                             'reason': 'not JSON', 'text_len': len(full),
                             'excerpt': full[:200], 'tail': full[-200:]})
            continue
        if isinstance(doc, dict):
            import secrets as _secrets
            doc = dict(doc)
            doc.setdefault('model_run_id', 'mr-' + _secrets.token_hex(8))
        try:
            candidate = validate_candidate(doc, sorted(PRIMITIVES), bundle=bundle)
        except SynthError as e:
            attempts.append({'attempt': attempt, 'temperature': temp, 'ok': False,
                             'reason': str(e)[:160],
                             'excerpt': json.dumps(doc)[:300] if isinstance(doc, dict) else ''})
            continue
        usage = body.get('usage', {})
        attempts.append({'attempt': attempt, 'temperature': temp, 'ok': True,
                         'extracted': extracted})
        break
    if candidate is None:
        raise CliError('verify', 'SCHEMA_REJECTED',
                       'All %d attempt(s) rejected: %s' % (len(attempts), attempts[-1].get('reason')),
                       data={'attempts': attempts})
    cid = 'cap-%s' % hashlib.sha256(json.dumps(candidate, sort_keys=True).encode()).hexdigest()[:12]
    stored = {'id': cid, 'state': 'candidate', 'candidate': candidate,
              'target_category': target, 'model_id': decision['model_id'],
              'routing': decision['reasons'], 'usage': usage, 'attempts': attempts}
    target = capabilities_dir() / (cid + '.json')
    write_text_atomic(target, json.dumps(stored, indent=1))
    return {'id': cid, 'state': 'candidate', 'model_id': decision['model_id'],
            'routing': decision['reasons'], 'digest': preview_hash(candidate),
            'attempts': len(attempts)}


def _capability_path(cid):
    path = capabilities_dir() / (cid + '.json')
    if not path.exists():
        raise CliError('args', 'NOT_FOUND', 'Unknown capability %r.' % cid)
    return path


def _load_capability_doc(path):
    try:
        doc = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise CliError('verify', 'INVALID_JSON',
                       'Capability %r is not valid JSON.' % path.stem)
    if not isinstance(doc, dict):
        raise CliError('verify', 'INVALID_DOCUMENT',
                       'Capability %r must be a JSON object.' % path.stem)
    return doc


def _validate_publish_candidate(candidate):
    from .runtime.primitives import PRIMITIVES

    def refuse(message):
        raise CliError('verify', 'INVALID_CANDIDATE', message)

    def bad_text(value, limit):
        return (not isinstance(value, str) or not value.strip()
                or len(value) > limit
                or any(ord(c) < 32 or ord(c) == 127 for c in value))

    if not isinstance(candidate, dict):
        refuse('Candidate must be a JSON object.')
    if type(candidate.get('schema_version')) is not int \
            or candidate.get('schema_version') != 1:
        refuse('Candidate schema_version must be integer 1.')
    if bad_text(candidate.get('candidate_id'), 64):
        refuse('Candidate candidate_id is missing or invalid.')
    for field in ('model_run_id', 'target_opaque_id'):
        if bad_text(candidate.get(field), 128):
            refuse('Candidate %s is missing or invalid.' % field)
    chain = candidate.get('primitive_chain')
    if not isinstance(chain, list) or not chain or len(chain) > 32:
        refuse('Candidate primitive_chain must be a list of 1 to 32 steps.')
    for step in chain:
        if not isinstance(step, dict) or set(step) != {'primitive_id', 'input'}:
            refuse('Each primitive_chain step needs primitive_id and input.')
        if not isinstance(step['primitive_id'], str) \
                or step['primitive_id'] not in PRIMITIVES:
            refuse('Unknown primitive %r.' % (step['primitive_id'],))
        if not isinstance(step['input'], dict):
            refuse('Each primitive_chain step input must be an object.')
    refs = candidate.get('evidence_refs')
    if not isinstance(refs, list) or not refs or len(refs) > 32:
        refuse('Candidate evidence_refs must be a list of 1 to 32 refs.')
    if any(bad_text(ref, 128) for ref in refs):
        refuse('Candidate evidence_refs hold an invalid ref.')
    if len(set(refs)) != len(refs):
        refuse('Candidate evidence_refs hold a duplicate ref.')
    grants = candidate.get('required_grants')
    if not isinstance(grants, list):
        refuse('Candidate required_grants must be a list.')
    if any(g not in ('read', 'observe', 'control') for g in grants):
        refuse('Candidate required_grants hold an unknown grant.')
    if len(set(grants)) != len(grants):
        refuse('Candidate required_grants hold a duplicate grant.')


def extract_json(text):
    """Parse the first JSON object in model output (fences tolerated).

    This only locates the object; the forge validator still decides.
    Returns (doc, extracted) where extracted=True if fences/prefix were stripped.
    """
    cleaned = re.sub(r'^```(?:json)?\s*', '', (text or '').strip())
    cleaned = re.sub(r'\s*```\s*$', '', cleaned)
    start = cleaned.find('{')
    if start < 0:
        raise ValueError('no JSON object')
    depth, in_str, esc = 0, False, False
    for i in range(start, len(cleaned)):
        ch = cleaned[i]
        if in_str:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return json.loads(cleaned[start:i + 1]), (start > 0 or cleaned != (text or '').strip())
    raise ValueError('unbalanced JSON object')


def build_bundle(snapshot_devices, primitive_ids, salt='cli'):
    """Value-free evidence bundle for synthesis: opaque ids + fact descriptors.

    Raw fact values never enter the bundle, so they never reach the model.
    """
    import secrets
    from .forge import v4_schemas as schemas
    level_scope = {'read': 'read', 'observe': 'observe', 'restore': 'control',
                   'control': 'control', 'write': 'control'}
    devices = []
    for row in snapshot_devices or []:
        key = str(row.get('key', row.get('label', '?')))
        opaque = 'opaque:' + hashlib.sha256((salt + key).encode()).hexdigest()[:16]
        scope = sorted({level_scope.get(c.get('level', ''), 'read')
                        for c in row.get('capabilities', [])} or {'read'})
        facts = []
        for name, fact in sorted((row.get('facts') or {}).items()):
            value = (fact or {}).get('value')
            sources = (fact or {}).get('sources') or ['unknown']
            facts.append({'fact_id': str(name)[:64], 'kind': str(name)[:64],
                          'value_class': type(value).__name__, 'source': str(sources[0])[:32],
                          'observed_at': time.time(),
                          'evidence_ref': 'opaque:' + hashlib.sha256(
                              (salt + key + str(name)).encode()).hexdigest()[:16]})
        devices.append({'opaque_id': opaque, 'category': str(row.get('category', 'unknown'))[:32],
                        'permission_scope': scope, 'facts': facts})
    bundle = {'schema_version': schemas.SCHEMA_VERSION,
              'bundle_id': 'bnd-' + secrets.token_hex(8),
              'observed_at': time.time(), 'devices': devices, 'relays': [],
              'primitives': sorted(primitive_ids),
              'registry_digest': hashlib.sha256(
                  json.dumps(devices, sort_keys=True, default=str).encode()).hexdigest()}
    return schemas.validate_bundle(bundle)


def cmd_capabilities_inspect(args):
    path = _capability_path(getattr(args, 'capability_id', ''))
    return {'capability': _load_capability_doc(path)}


def cmd_capabilities_publish(args):
    from .forge import v4_substrate as kernel
    path = _capability_path(getattr(args, 'capability_id', ''))
    doc = _load_capability_doc(path)
    if doc.get('state') == 'revoked':
        raise CliError('permission', 'REVOKED', 'Capability %r was revoked; it cannot publish.'
                       % path.stem)
    require_consent(args, preview_hash(doc.get('candidate', {})), 'capabilities publish')
    candidate = doc.get('candidate', {})
    _validate_publish_candidate(candidate)
    manifest = kernel.to_manifest(
        candidate,
        {'category': doc.get('target_category', 'unknown'),
         'device_fingerprint': candidate.get('target_opaque_id', '')},
        {'model': doc.get('model_id', 'unknown'),
         'run_id': candidate.get('model_run_id', 'mr-unknown')},
        title='cli: %s' % candidate.get('candidate_id', path.stem),
        permissions=candidate.get('required_grants', []),
        facts_required=candidate.get('evidence_refs', []),
        expires_at=time.time() + 86400)
    mirrored = [s['primitive_id'] for s in manifest.get('steps', [])]
    chained = [s['primitive_id'] for s in candidate.get('primitive_chain', [])]
    if mirrored != chained or not mirrored:
        raise CliError('verify', 'MANIFEST_MISMATCH', 'Manifest steps do not mirror the chain.')
    # No substrate kernel is merged (see v4_substrate docstring): the obv4.1
    # document is staged durably and honestly labeled pending-kernel.
    doc.update({'state': 'published-pending-kernel', 'manifest': manifest,
                'manifest_digest': preview_hash(manifest), 'published_at': time.time()})
    write_text_atomic(path, json.dumps(doc, indent=1))
    return {'id': path.stem, 'state': 'published-pending-kernel',
            'manifest_digest': doc['manifest_digest']}


def cmd_capabilities_revoke(args):
    path = _capability_path(getattr(args, 'capability_id', ''))
    doc = _load_capability_doc(path)
    doc.update({'state': 'revoked', 'revoked_at': time.time()})
    write_text_atomic(path, json.dumps(doc, indent=1))
    return {'id': path.stem, 'state': 'revoked'}


# ---------------- dashboards (model-generated panels) ----------------

def _ui_bindable():
    from .runtime.dashboards import BINDABLE_PATCH_SKILLS
    return BINDABLE_PATCH_SKILLS


def cmd_dashboards_propose(args):
    """Ask a pinned local Meta model to draft a control-panel patch.

    Read-only: discovery + inference + strict validation. Nothing is
    installed; install takes the saved patch file with explicit consent."""
    from .forge import v4_uidraft, v4_ui
    from .runtime import nl_plan, nl_router
    text = getattr(args, 'text', '') or ''
    if not text.strip():
        raise CliError('args', 'MISSING_INPUT', 'propose needs intent text.')
    model_id = getattr(args, 'model', None) or nl_router.TIERS['low'][0]
    endpoint = next((ep for mid, ep in nl_router.TIERS.values() if mid == model_id), None)
    if endpoint is None or endpoint.startswith('https://'):
        raise CliError('args', 'MODEL_NOT_PINNED',
                       'propose needs a pinned local Meta model (low/medium tier)')
    bindable = _ui_bindable()
    with Core() as server:
        snap = ensure_discovery(server, default_providers(args))
    devices = snap.get('devices', []) if isinstance(snap, dict) else []
    bundle = build_bundle(devices, list(bindable))
    prompt_devices = [{'label': row.get('label', '?'), 'category': bdev['category'],
                       'opaque_id': bdev['opaque_id']}
                      for row, bdev in zip(devices, bundle['devices'])]
    from .runtime.routing import SKILLS
    hints = {sid: nl_plan.param_hint(SKILLS[sid].get('input'))
             for sid in bindable if sid in SKILLS}
    prompt = v4_uidraft.build_ui_prompt(text, prompt_devices, bindable, hints=hints)
    ui_options = {'num_ctx': 4096, 'num_predict': 1024}
    if model_id == nl_router.TIERS['medium'][0]:
        # Pinned partial offload: full offload dies allocating a 3.7GB
        # pinned CUDA_Host buffer (01:34 + 01:40 500s); num_gpu=28 loads in
        # 21s on this host (14.9GB VRAM free, no lock-memory privilege).
        ui_options['num_gpu'] = 28
    transport = nl_plan.local_chat(model_id, endpoint,
                                   timeout=getattr(args, 'timeout', None) or 600,
                                   format=v4_ui.UI_RESPONSE_SCHEMA,
                                   options=ui_options)
    try:
        res = transport(prompt)
    except nl_plan.TransportError as e:
        raise CliError('inference', 'MODEL_UNAVAILABLE', str(e)[:200]) from None
    reply = res.get('content', '') if isinstance(res, dict) else res
    run = {'model_id': model_id, 'endpoint': endpoint,
           'reply_sha256': hashlib.sha256(reply.encode()).hexdigest()}
    try:
        doc, _ = extract_json(reply)
    except ValueError as e:
        if str(e) != 'no JSON object':
            raise CliError('inference', 'PATCH_REJECTED',
                           'Model reply is not a valid panel: %s' % (e,)) from None
        # No JSON at all reads as a refusal (§12): explicit, unrendered, uninstalled.
        return {'outcome': 'refusal', 'reason': 'model returned no JSON response',
                'offered_opaque_ids': [d['opaque_id'] for d in bundle['devices']],
                'devices': prompt_devices, 'primitives': sorted(bindable),
                'model_run': run, 'prompt_chars': len(prompt)}
    try:
        outcome, patch, detail, code = v4_ui.parse_response_full(doc, bindable)
    except v4_ui.UIError as e:
        raise CliError('inference', 'PATCH_REJECTED', 'Model reply is not a valid panel: %s' % (e,)) from None
    offered = [d['opaque_id'] for d in bundle['devices']]
    # Prompt-time label map: opaque ids salt rotating discovery keys, so the
    # patch-target label is unrecoverable later without this record.
    if outcome != 'proposal':
        key = 'clarifying_question' if outcome == 'clarification' else 'reason'
        out = {'outcome': outcome, key: detail, 'offered_opaque_ids': offered,
               'devices': prompt_devices, 'primitives': sorted(bindable),
               'model_run': run, 'prompt_chars': len(prompt)}
        if code:
            out['code'] = code
        return out
    return {'outcome': 'proposal', 'patch': patch, 'offered_opaque_ids': offered,
            'devices': prompt_devices,
            'primitives': sorted(bindable),
            'model_run': run,
            'prompt_chars': len(prompt)}


def _load_ui_patch_file(spec_file):
    if not spec_file:
        raise CliError('args', 'MISSING_INPUT', 'install needs --patch panel.json.')
    try:
        doc = json.loads(Path(spec_file).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        raise CliError('args', 'SPEC_UNREADABLE', 'Cannot read patch: %s' % e)
    if not isinstance(doc, dict) or not isinstance(doc.get('patch'), dict):
        raise CliError('args', 'SPEC_INVALID', 'Patch file must hold a {patch, offered_opaque_ids} object.')
    return doc


def cmd_dashboards_install(args):
    """Install a proposed panel on a Companion relay (consent-bound).

    Re-validates the patch, checks the patch target was an id actually
    offered at propose time (anti-hallucination), then installs through
    the trusted set_controls path with the owner-supplied target label
    resolved to the live device key at dispatch time."""
    from .forge import v4_ui
    from .runtime import api_v2
    from .runtime import dashboards as D
    from .runtime.remote_controls import RemoteControlError
    doc = _load_ui_patch_file(getattr(args, 'patch', None))
    bindable = _ui_bindable()
    try:
        patch = v4_ui.validate_patch(doc['patch'], bindable)
    except v4_ui.UIError as e:
        raise CliError('inference', 'PATCH_REJECTED', 'Panel failed validation: %s' % (e,)) from None
    offered = doc.get('offered_opaque_ids') or []
    if patch.get('target_opaque_id') not in offered:
        raise CliError('verify', 'PATCH_TARGET_UNKNOWN',
                       'Patch target %r was not an id offered at propose time.' % (patch.get('target_opaque_id'),))
    rid = getattr(args, 'relay', '') or ''
    target = getattr(args, 'target', '') or ''
    if not rid or not target:
        raise CliError('args', 'MISSING_INPUT', 'install needs --relay RID and --target label.')
    preview_controls = [{'label': w['label'], 'skill_id': w['binding_primitive'],
                         'params': w['params']} for w in patch['widgets']]
    preview = {'relay_id': rid, 'target': target, 'controls': preview_controls}
    require_consent(args, preview_hash(preview), 'dashboards install on %s' % rid)
    with Core() as server:
        ensure_discovery(server, default_providers(args))
        controls = api_v2.remote_controls(server)
        router = api_v2.router(server)
        try:
            state = D.install_patch(controls, rid, patch, target, bindable,
                                    consent=True, resolve_target=router.resolve_target)
        except D.DashboardError as e:
            raise CliError('inference', 'PATCH_REJECTED', str(e)[:200]) from None
        except RemoteControlError as e:
            raise CliError('device', 'INSTALL_FAILED', str(e)[:200]) from None
    return {'relay_id': rid, 'target': target, 'controls': preview_controls, 'state': state}


def cmd_dashboards_revoke(args):
    """Revoke every control on a relay (consent-bound); later presses are denied."""
    from .runtime import api_v2
    from .runtime.remote_controls import RemoteControlError
    rid = getattr(args, 'relay', '') or ''
    if not rid:
        raise CliError('args', 'MISSING_INPUT', 'revoke needs --relay RID.')
    preview = {'relay_id': rid, 'action': 'revoke-all'}
    require_consent(args, preview_hash(preview), 'dashboards revoke %s' % rid)
    with Core() as server:
        if hasattr(server, 'restore_relays'):
            try:
                server.restore_relays()
            except Exception:
                pass
        controls = api_v2.remote_controls(server)
        try:
            state = controls.set_controls({'relay_id': rid, 'controls': [], 'consent': True})
        except RemoteControlError as e:
            raise CliError('device', 'REVOKE_FAILED', str(e)[:200]) from None
    return {'relay_id': rid, 'revoked': True, 'state': state}


def cmd_dashboards_export(args):
    """Export a saved dashboard (or a relay's live panel) as a sealed bundle.

    Read-only: verifies the source, seals it with a sha256 digest, and writes
    (or prints) the bundle JSON. Targets travel as opaque hints only."""
    from .runtime import dashboards as D
    from .runtime import dashboard_port as P
    from .runtime.state_store import StateStore
    name = getattr(args, 'name', '') or ''
    rid = getattr(args, 'relay', '') or ''
    if not name:
        raise CliError('args', 'MISSING_INPUT', 'export needs --name BUNDLE_NAME.')
    if bool(getattr(args, 'saved', None)) == bool(rid):
        raise CliError('args', 'MISSING_INPUT',
                       'export needs exactly one of --saved NAME (stored dashboard) or --relay RID (live panel).')
    with Core() as server:
        ensure_discovery(server, default_providers(args))
        if rid:
            from .runtime import api_v2
            controls = api_v2.remote_controls(server)
            try:
                bundle = P.export_bundle(name=name, controls=D.defs(controls, rid))
            except P.PortError as e:
                raise CliError('args', 'EXPORT_FAILED', str(e)[:200]) from None
        else:
            store = D.DashStore(StateStore.for_server(server))
            try:
                bundle = P.export_bundle(store=store, name=getattr(args, 'saved'))
            except P.PortError as e:
                raise CliError('args', 'EXPORT_FAILED', str(e)[:200]) from None
            if bundle['name'] != name:
                # Re-seal under the requested bundle name (export, not edit).
                bundle = P.export_bundle(
                    name=name,
                    controls=[dict(c, target=c.get('target_hint'))
                              for c in bundle['controls']])
    text = json.dumps(bundle, indent=2, sort_keys=True, ensure_ascii=False)
    out = getattr(args, 'out', None)
    if out:
        try:
            Path(out).write_text(text, encoding='utf-8')
        except OSError as e:
            raise CliError('args', 'EXPORT_FAILED', 'Cannot write bundle: %s' % e)
        return {'bundle': bundle['name'], 'controls': len(bundle['controls']),
                'digest': bundle['integrity']['digest'], 'file': out}
    return {'bundle': bundle}


def cmd_dashboards_import(args):
    """Install a sealed dashboard bundle on a relay (consent-bound).

    Verifies the seal, resolves every target hint through the owner-supplied
    --target/--target-map, then installs through set_controls. --dry-run
    verifies + resolves and installs nothing."""
    from .runtime import api_v2
    from .runtime import dashboard_port as P
    from .runtime.remote_controls import RemoteControlError
    spec = getattr(args, 'bundle', None)
    if not spec:
        raise CliError('args', 'MISSING_INPUT', 'import needs --bundle panel-bundle.json.')
    try:
        bundle = json.loads(Path(spec).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        raise CliError('args', 'SPEC_UNREADABLE', 'Cannot read bundle: %s' % e)
    rid = getattr(args, 'relay', '') or ''
    if not rid:
        raise CliError('args', 'MISSING_INPUT', 'import needs --relay RID.')
    target = getattr(args, 'target', None) or None
    raw_map = getattr(args, 'target_map', None)
    try:
        target_map = json.loads(raw_map) if raw_map else None
    except ValueError as e:
        raise CliError('args', 'SPEC_INVALID', 'target-map is not JSON: %s' % e)
    if target_map is not None and not isinstance(target_map, dict):
        raise CliError('args', 'SPEC_INVALID', 'target-map must be a JSON object.')
    try:
        plan = P.dry_run(bundle, target=target, target_map=target_map)
    except P.PortError as e:
        raise CliError('verify', 'BUNDLE_REJECTED', str(e)[:200]) from None
    if getattr(args, 'dry_run', False):
        return {'relay_id': rid, 'dry_run': True, 'name': plan['name'],
                'controls': plan['controls'], 'targets': plan['targets'],
                'bundle_digest': plan['bundle_digest']}
    preview = {'relay_id': rid, 'bundle': plan['name'],
               'digest': plan['bundle_digest'], 'controls': plan['controls']}
    require_consent(args, preview_hash(preview), 'dashboards import on %s' % rid)
    save_as = getattr(args, 'save_as', None) or None
    with Core() as server:
        ensure_discovery(server, default_providers(args))
        controls = api_v2.remote_controls(server)
        router = api_v2.router(server)
        store = None
        if save_as:
            from .runtime import dashboards as D
            from .runtime.state_store import StateStore
            store = D.DashStore(StateStore.for_server(server))
        try:
            receipt = P.import_bundle(controls, rid, bundle, target=target,
                                      target_map=target_map, consent=True,
                                      resolve_target=router.resolve_target,
                                      store=store, save_as=save_as)
        except P.PortError as e:
            raise CliError('verify', 'BUNDLE_REJECTED', str(e)[:200]) from None
        except RemoteControlError as e:
            raise CliError('device', 'INSTALL_FAILED', str(e)[:200]) from None
    receipt.pop('state', None)
    return receipt


# ---------------- workflows ----------------

def workflow_store():
    from .runtime.state_store import StateStore
    from .runtime.workflows import StateStoreJournal
    path = private_root() / 'cli_workflows.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    return StateStoreJournal(StateStore(path))


def cmd_workflows_list(args):
    store = workflow_store()
    try:
        doc = store._s.load()
    except Exception:
        doc = {}
    rows = [{'workflow_id': k, 'status': v.get('status')}
            for k, v in sorted((doc.get('workflows') or {}).items())]
    return {'workflows': rows, 'dry_run': bool(getattr(args, 'dry_run', False))}


def cmd_workflows_plan(args):
    from .runtime.workflows import validate_workflow, WorkflowError
    text = getattr(args, 'text', '') or ''
    spec_file = getattr(args, 'file', None)
    model_run = None
    if spec_file:
        try:
            spec = json.loads(Path(spec_file).read_text(encoding='utf-8'))
        except (OSError, ValueError) as e:
            raise CliError('args', 'SPEC_UNREADABLE', 'Cannot read spec: %s' % e)
    elif text.strip():
        spec, model_run = _plan_from_text(args, text)
    else:
        raise CliError('args', 'MISSING_INPUT', 'plan needs request text or --file spec.json.')
    try:
        validate_workflow(spec)
    except WorkflowError as e:
        raise CliError('args', 'SPEC_INVALID', str(e)[:200])
    out = {'workflow_id': spec.get('workflow_id'), 'steps': len(spec.get('steps', [])),
           'valid': True, 'spec': spec}
    if model_run is not None:
        out['model_run'] = model_run
        out['consent'] = preview_hash(spec)
    return out


def _plan_from_text(args, text):
    from .runtime import nl_plan, nl_router
    model_id = getattr(args, 'model', None) or nl_router.TIERS['low'][0]
    endpoint = next((ep for mid, ep in nl_router.TIERS.values() if mid == model_id), None)
    if endpoint is None or endpoint.startswith('https://'):
        raise CliError('args', 'MODEL_NOT_PINNED',
                       'plan-text needs a pinned local Meta model (low/medium tier)')
    with Core() as server:
        snap = ensure_discovery(server, default_providers(args))
    devices = snap.get('devices', []) if isinstance(snap, dict) else []
    transport = nl_plan.local_chat(model_id, endpoint, timeout=getattr(args, 'timeout', None) or 180,
                                   format=nl_plan.PLAN_RESPONSE_SCHEMA)
    try:
        res = nl_plan.plan(text, devices, transport)
    except nl_plan.PlanError as e:
        raise CliError('inference', 'PLAN_REJECTED', str(e)[:300])
    res['spec']['workflow_id'] = 'wf-%s' % hashlib.sha256(text.encode()).hexdigest()[:12]
    return res['spec'], dict(res['model_run'], reply_sha256=res['reply_sha256'])


def cmd_workflows_run(args):
    from .runtime.workflows import run, WorkflowError
    from .runtime import api_v2
    if getattr(args, 'dry_run', False):
        try:
            planned = cmd_workflows_plan(args)
        except CliError:
            planned = {'workflow_id': getattr(args, 'workflow_id', '') or '', 'planned': False}
        planned['dry_run'] = True
        if planned.get('valid'):
            planned['consent'] = preview_hash(planned['spec'])
            planned['next'] = 'workflows run --file %s --consent %s' % (
                getattr(args, 'file', ''), planned['consent'])
        return planned
    spec_file = getattr(args, 'file', None)
    if spec_file:
        planned = cmd_workflows_plan(args)
        spec, wid = planned['spec'], planned['workflow_id']
    else:
        wid = getattr(args, 'workflow_id', '') or ''
        store = workflow_store()
        record = store.get(wid)
        if record is None or 'spec' not in record:
            raise CliError('args', 'NOT_FOUND',
                           'Unknown workflow %r; pass --file spec.json.' % wid)
        spec = record['spec']
    require_consent(args, preview_hash(spec), 'workflows run')
    prior = workflow_store().get(wid)
    if prior is not None:
        raise CliError('args', 'ALREADY_RECORDED',
                       'Workflow %r already ran (status %s); the engine never dispatches twice. '
                       'Use `workflows status %s` to inspect it, or a fresh workflow_id to re-run.'
                       % (wid, prior.get('status'), wid))
    with Core() as server:
        snap = ensure_discovery(server, default_providers(args))
        spec = _resolve_workflow_targets(spec, snap)
        try:
            result = run(spec, api_v2.router(server), workflow_store(), wid, actor='cli')
        except WorkflowError as e:
            raise CliError('permission', 'WORKFLOW_BLOCKED', str(e)[:200])
    return {'workflow_id': wid, 'result': result}


def _resolve_workflow_targets(spec, snap):
    """Validate targets against the live snapshot; labels stay labels.

    Keys rotate every discovery, so the spec keeps the stable label (and the
    consent hash stays valid across processes); dispatch resolves to the live
    key via Router.resolve_target. Stale keys are rejected, never guessed."""
    import copy
    from .runtime import nl_plan
    devices = snap.get('devices', []) if isinstance(snap, dict) else []
    by_key = {d.get('key') for d in devices}
    spec = copy.deepcopy(spec)
    for step in spec.get('steps', []):
        target = step.get('target', '')
        if target in by_key or target == 'fabric':
            continue
        try:
            label, _, disambiguated = nl_plan.resolve_target(target, devices)
        except nl_plan.PlanError as e:
            raise CliError('device', 'TARGET_UNRESOLVED',
                           '%s; use the exact label from `devices discover`.' % e)
        step['target'] = label
        if disambiguated:
            step['disambiguated'] = True
    return spec


def cmd_workflows_status(args):
    wid = getattr(args, 'workflow_id', '') or ''
    record = workflow_store().get(wid)
    if record is None:
        raise CliError('args', 'NOT_FOUND', 'Unknown workflow %r.' % wid)
    return {'workflow': record}


def _workflow_step_preview(wid, sid, step):
    return {'workflow_id': wid, 'step_id': sid, 'skill_id': step['skill_id'],
            'target': step['target'], 'params': step['params']}


def cmd_workflows_compose(args):
    from .runtime import api_v2, composer as comp, nl_plan, nl_router
    text = getattr(args, 'text', '') or ''
    if not text.strip():
        raise CliError('args', 'MISSING_INPUT', 'compose needs request text.')
    model_id = getattr(args, 'model', None) or nl_router.TIERS['low'][0]
    endpoint = next((ep for mid, ep in nl_router.TIERS.values() if mid == model_id), None)
    if endpoint is None or endpoint.startswith('https://'):
        raise CliError('args', 'MODEL_NOT_PINNED',
                       'compose-text needs a pinned local Meta model (low/medium tier)')
    with Core() as server:
        snap = ensure_discovery(server, default_providers(args))
        devices = snap.get('devices', []) if isinstance(snap, dict) else []
        transport = nl_plan.local_chat(model_id, endpoint,
                                       timeout=getattr(args, 'timeout', None) or 180,
                                       format=comp.COMPOSER_RESPONSE_SCHEMA)
        try:
            doc = comp.propose_and_compose(text, devices, api_v2.router(server), transport)
        except comp.ComposerError as e:
            raise CliError('inference', 'COMPOSE_REJECTED', str(e)[:300])
    out = {'composed': doc}
    if doc['refused'] == 0:
        try:
            spec = comp.to_workflow(doc)
        except comp.ComposerError as e:
            raise CliError('args', 'SPEC_INVALID', str(e)[:200])
        out['spec'] = spec
        out['consent'] = preview_hash(spec)
    return out


def cmd_workflows_summary(args):
    from .runtime import composer as comp
    wid = getattr(args, 'workflow_id', '') or ''
    record = workflow_store().get(wid)
    if record is None:
        raise CliError('args', 'NOT_FOUND', 'Unknown workflow %r.' % wid)
    return {'summary': comp.summarize(record)}


def cmd_workflows_approve(args):
    from .runtime.workflows import approve, WorkflowError
    from .runtime import api_v2
    wid = getattr(args, 'workflow_id', '') or ''
    sid = getattr(args, 'step_id', '') or ''
    allow = not bool(getattr(args, 'deny', False))
    store = workflow_store()
    record = store.get(wid)
    if record is None:
        raise CliError('args', 'NOT_FOUND', 'Unknown workflow %r.' % wid)
    if record.get('status') != 'waiting_approval':
        raise CliError('args', 'NOT_WAITING',
                       'Workflow %r is %s, not waiting_approval.' % (wid, record.get('status')))
    states = {s['id']: s for s in record.get('steps', [])}
    if states.get(sid, {}).get('state') != 'WAITING':
        raise CliError('args', 'STEP_NOT_WAITING',
                       'Step %r of workflow %r is not waiting for approval.' % (sid, wid))
    step = ((record.get('spec') or {}).get('steps') or {}).get(sid)
    if step is None:
        raise CliError('args', 'STEP_NOT_WAITING',
                       'Step %r of workflow %r is not waiting for approval.' % (sid, wid))
    preview = _workflow_step_preview(wid, sid, step)
    require_consent(args, preview_hash(preview),
                    'workflows approve %s %s (%s %s %s)' % (
                        wid, sid, step['skill_id'], step['target'], step['params']))
    with Core() as server:
        ensure_discovery(server, default_providers(args))
        try:
            record = approve(wid, sid, allow, api_v2.router(server), store, actor='cli')
        except WorkflowError as e:
            raise CliError('permission', 'WORKFLOW_BLOCKED', str(e)[:200])
    return {'workflow_id': wid, 'step_id': sid, 'allowed': allow,
            'preview': preview, 'record': record}


# ---------------- routes / diagnose / transplant (F90 wiring) ----------------

def _read_json_file(spec_file, what):
    try:
        return json.loads(Path(spec_file).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        raise CliError('args', 'SPEC_UNREADABLE', 'Cannot read %s: %s' % (what, e))


def cmd_routes_list(args):
    from urllib.parse import urlencode
    from .runtime import api_v2
    target = getattr(args, 'target', '') or ''
    if not target.strip():
        raise CliError('args', 'MISSING_INPUT', 'routes list needs --target.')
    with Core() as server:
        status, body = api_v2.get(server, '/api/v2/route_intel', urlencode({'target': target}))
    return check_status(status, body)


def cmd_routes_dispatch(args):
    from .fabric import route_intel as RI
    from .runtime import api_v2
    target = getattr(args, 'target', '') or ''
    if not target.strip():
        raise CliError('args', 'MISSING_INPUT', 'routes dispatch needs --target.')
    params = getattr(args, 'params', None)
    if params:
        try:
            params = json.loads(params)
        except ValueError as e:
            raise CliError('args', 'PARAMS_INVALID', 'Cannot parse --params JSON: %s' % e)
        if not isinstance(params, dict):
            raise CliError('args', 'PARAMS_INVALID', '--params must be a JSON object.')
    op = getattr(args, 'op', None) or 'get_status'
    consent = True
    if op not in RI.READ_OPS:
        preview = {'op': op, 'target': target, 'relay_id': getattr(args, 'relay', None),
                   'params': params}
        require_consent(args, preview_hash(preview), 'routes dispatch')
    with Core() as server:
        status, body = api_v2.post(server, '/api/v2/route_intel/dispatch', {
            'target': target, 'op': op, 'consent': consent,
            'params': params,
            'capability': getattr(args, 'capability', None) or 'ble_scan',
            'relay_id': getattr(args, 'relay', None)})
    return check_status(status, body)


def cmd_routes_simulate_loss(args):
    from .runtime import api_v2
    target = getattr(args, 'target', '') or ''
    lost = getattr(args, 'lost_relay', '') or ''
    if not target.strip() or not lost.strip():
        raise CliError('args', 'MISSING_INPUT',
                       'routes simulate-loss needs --target and --lost-relay.')
    with Core() as server:
        status, body = api_v2.post(server, '/api/v2/route_intel/simulate_loss',
                                   {'target': target, 'lost_relay': lost})
    return check_status(status, body)


def cmd_diagnose(args):
    from .runtime import api_v2
    question = getattr(args, 'question', '') or ''
    bundle_file = getattr(args, 'bundle', None)
    if not question.strip():
        raise CliError('args', 'MISSING_INPUT', 'diagnose needs --question.')
    if not bundle_file:
        raise CliError('args', 'MISSING_INPUT', 'diagnose needs --bundle facts.json.')
    bundle = _read_json_file(bundle_file, 'bundle')
    with Core() as server:
        status, body = api_v2.post(server, '/api/v2/diagnose',
                                   {'question': question, 'bundle': bundle,
                                    'device': getattr(args, 'device', None)})
    return check_status(status, body)


def cmd_transplant_run(args):
    from .runtime import api_v2
    request_file = getattr(args, 'request', None)
    if not request_file:
        raise CliError('args', 'MISSING_INPUT', 'transplant run needs --request plan.json.')
    req = _read_json_file(request_file, 'transplant request')
    if not isinstance(req, dict):
        raise CliError('args', 'SPEC_INVALID', 'Transplant request must be a JSON object.')
    require_consent(args, preview_hash(req), 'transplant run')
    with Core() as server:
        status, body = api_v2.post(server, '/api/v2/transplant/run', req)
    return check_status(status, body)


def cmd_migrate_propose(args):
    from .runtime import api_v2
    body = {'text': getattr(args, 'text', None), 'source': getattr(args, 'source', None),
            'target': getattr(args, 'target', None), 'match': getattr(args, 'match', None)}
    if not body['text'] and not (body['source'] and body['target']):
        raise CliError('args', 'MISSING_INPUT',
                       'migrate propose needs --text or --source + --target.')
    with Core() as server:
        status, resp = api_v2.post(server, '/api/v2/migrate/propose', body)
    return check_status(status, resp)


def cmd_migrate_apply(args):
    from .runtime import api_v2
    proposal_file = getattr(args, 'proposal', None)
    if not proposal_file:
        raise CliError('args', 'MISSING_INPUT', 'migrate apply needs --proposal proposal.json.')
    proposal = _read_json_file(proposal_file, 'migration proposal')
    if not isinstance(proposal, dict):
        raise CliError('args', 'SPEC_INVALID', 'Migration proposal must be a JSON object.')
    require_consent(args, preview_hash(proposal), 'migrate apply')
    with Core() as server:
        status, resp = api_v2.post(server, '/api/v2/migrate/apply',
                                   {'proposal': proposal, 'consent': True})
    return check_status(status, resp)


def cmd_migrate_rollback(args):
    from .runtime import api_v2
    receipt_file = getattr(args, 'receipt', None)
    if not receipt_file:
        raise CliError('args', 'MISSING_INPUT', 'migrate rollback needs --receipt receipt.json.')
    receipt = _read_json_file(receipt_file, 'migration receipt')
    if not isinstance(receipt, dict):
        raise CliError('args', 'SPEC_INVALID', 'Migration receipt must be a JSON object.')
    require_consent(args, preview_hash(receipt), 'migrate rollback')
    with Core() as server:
        status, resp = api_v2.post(server, '/api/v2/migrate/rollback',
                                   {'receipt': receipt, 'consent': True})
    return check_status(status, resp)


# ---------------- approvals ----------------

def cmd_approvals_list(args):
    rows = [{'request_id': k, 'text': v.get('text'), 'hash': v.get('hash'),
             'created': v.get('created')} for k, v in sorted(pending_load().items())]
    return {'approvals': rows}


def cmd_approvals_approve(args):
    from .runtime import command as cmdmod
    rid = getattr(args, 'request_id', '') or ''
    consent = getattr(args, 'consent', None)
    if getattr(args, 'yes', False):
        raise CliError('permission', 'CONSENT_REQUIRED',
                       '--yes cannot bypass mandatory consent for approvals approve.')

    def _claim(rows):
        if rid not in rows:
            return None
        return rows.pop(rid)

    pending = pending_mutate(_claim)
    if pending is None:
        raise CliError('permission', 'NOT_FOUND',
                       'Unknown request %r; consent is still required for any approval.' % rid)
    if consent != pending['hash']:
        def _restore(rows):
            rows[rid] = pending
            return rid

        pending_mutate(_restore)
        raise CliError('permission', 'CONSENT_REQUIRED',
                       'approvals approve needs explicit preview-bound consent: re-run with '
                       '--consent %s' % pending['hash'])
    with Core() as server:
        ensure_discovery(server, default_providers(args))
        try:
            result = cmdmod.execute(server, pending['intent'], True, pending['preview'])
        except cmdmod.CommandError as e:
            def _restore(rows):
                rows[rid] = pending
                return rid

            pending_mutate(_restore)
            raise CliError('permission', 'EXECUTE_BLOCKED', str(e))
    return {'request_id': rid, 'executed': True, 'result': result}


def cmd_approvals_deny(args):
    rid = getattr(args, 'request_id', '') or ''

    def _deny(rows):
        if rid not in rows:
            return False
        del rows[rid]
        return True

    if not pending_mutate(_deny):
        raise CliError('args', 'NOT_FOUND', 'Unknown request %r.' % rid)
    return {'request_id': rid, 'denied': True}


# ---------------- sessions ----------------

def session_journal():
    from .fabric.session import SessionJournal
    path = private_root() / 'cli_sessions.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text('[]', encoding='utf-8')
    return SessionJournal(path)


def _journal_open_changes(journal):
    from .fabric.session import SessionError
    try:
        return journal.open_changes()
    except SessionError:
        raise CliError('internal', 'SESSION_CORRUPT', 'Session journal is corrupt; preserve %s for review.' % journal.path)


def _journal_close(journal, sid, state, detail=''):
    from .fabric.session import SessionError
    try:
        journal.close(sid, state, detail)
    except SessionError:
        raise CliError('internal', 'SESSION_CORRUPT', 'Session journal is corrupt; preserve %s for review.' % journal.path)


def cmd_sessions_list(args):
    return {'sessions': _journal_open_changes(session_journal())}


def cmd_sessions_inspect(args):
    sid = getattr(args, 'session_id', '') or ''
    for row in _journal_open_changes(session_journal()):
        if str(row.get('id', '')) == sid:
            return {'session': row}
    raise CliError('args', 'NOT_FOUND', 'Unknown session %r.' % sid)


def cmd_sessions_undo(args):
    from .fabric.session import restore
    sid = getattr(args, 'session_id', '') or ''
    journal = session_journal()
    target = None
    for row in _journal_open_changes(journal):
        if str(row.get('id', '')) == sid:
            target = row
    if target is None:
        raise CliError('args', 'NOT_FOUND', 'Unknown session %r.' % sid)
    require_consent(args, sid, 'sessions undo')
    with Core() as server:
        try:
            outcome = restore(target, server.android)
        except Exception as e:
            raise CliError('uncertain', 'UNDO_UNCERTAIN', 'Restore outcome uncertain: %s' % e)
    _journal_close(journal, sid, 'reverted')
    return {'session_id': sid, 'outcome': outcome}


# ---------------- evidence ----------------

def cmd_evidence_list(args):
    dest = evidence_dir(args)
    rows = []
    if dest.exists():
        for child in sorted(dest.glob('*')):
            if child.name.startswith('.'):
                continue
            rows.append({'name': child.name, 'bytes': child.stat().st_size if child.is_file() else 0})
    return {'evidence_dir': str(dest), 'artifacts': rows}


def cmd_evidence_verify(args):
    sid = getattr(args, 'session_id', '') or ''
    dest = evidence_dir(args)
    manifest = dest / (sid + '.sha256')
    if not manifest.exists():
        raise CliError('verify', 'MANIFEST_MISSING', 'No manifest for session %r.' % sid)
    failures = []
    for line in manifest.read_text(encoding='utf-8').splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        digest, name = parts
        blob = dest / name
        if not blob.exists():
            failures.append(name + ': missing')
            continue
        actual = hashlib.sha256(blob.read_bytes()).hexdigest()
        if actual != digest:
            failures.append(name + ': hash mismatch')
    if failures:
        raise CliError('verify', 'VERIFY_FAILED', '; '.join(failures[:5]))
    return {'session_id': sid, 'verified': True}


def cmd_evidence_export(args):
    sid = getattr(args, 'session_id', '') or ''
    dest = evidence_dir(args)
    dest.mkdir(parents=True, exist_ok=True)
    journal = session_journal()
    payload = {'session_id': sid, 'exported_at': time.time(),
               'open_changes': _journal_open_changes(journal), 'snapshot': snapshot_load()}
    blob = dest / (sid + '.json')
    blob.write_text(json.dumps(payload, indent=1), encoding='utf-8')
    digest = hashlib.sha256(blob.read_bytes()).hexdigest()
    (dest / (sid + '.sha256')).write_text('%s  %s\n' % (digest, blob.name), encoding='utf-8')
    return {'session_id': sid, 'exported': str(blob), 'sha256': digest}


# ---------------- test suites ----------------

def _row(name, ok, detail=''):
    return {'check': name, 'ok': bool(ok), 'detail': str(detail)[:160]}


def cmd_test_smoke(args):
    rows = []
    try:
        with Core():
            rows.append(_row('core_init', True))
    except Exception as e:
        rows.append(_row('core_init', False, e))
    try:
        report = cmd_doctor(args)
        rows.append(_row('doctor', report['global'] in ('READY', 'BLOCKED', 'NOT_TESTED'),
                         report['global']))
    except Exception as e:
        rows.append(_row('doctor', False, e))
    avail = local_availability()
    rows.append(_row('local_probe_attempted', True, str(avail['reachable'])))
    failed = [r for r in rows if not r['ok']]
    if failed:
        raise CliError('verify', 'SMOKE_FAILED', '; '.join(r['check'] for r in failed))
    return {'rows': rows}


def cmd_test_integrations(args):
    rows = []
    with Core() as server:
        for path in ('/api/v2/primitives/catalog', '/api/v2/relays', '/api/v2/contract'):
            try:
                status, body = api_get(args, server, path, {})
                rows.append(_row('GET ' + path, status == 200, 'status %s' % status))
            except CliError as e:
                rows.append(_row('GET ' + path, False, e))
        try:
            status, body = api_post(args, server, '/api/v2/command/parse',
                                    {'text': 'list connected devices', 'lang': 'en'})
            rows.append(_row('POST command/parse', status in (200, 400), 'status %s' % status))
        except CliError as e:
            rows.append(_row('POST command/parse', False, e))
    failed = [r for r in rows if not r['ok']]
    if failed:
        raise CliError('verify', 'INTEGRATIONS_FAILED', '; '.join(r['check'] for r in failed))
    return {'rows': rows}


def cmd_test_hardware(args):
    rows = []
    adb = shutil.which('adb')
    rows.append(_row('adb_present', bool(adb), adb or 'install platform-tools'))
    if adb:
        try:
            proc = subprocess.run([adb, 'devices'], capture_output=True, text=True, timeout=15)
            lines = [ln for ln in proc.stdout.splitlines()[1:] if ln.strip()]
            attached = [ln for ln in lines if ln.endswith('device')]
            rows.append(_row('adb_devices', True, '%d attached' % len(attached)))
            for ln in attached[:8]:
                rows.append(_row('device ' + ln.split()[0], True, 'device'))
        except Exception as e:
            rows.append(_row('adb_devices', False, e))
    if not [r for r in rows if r['check'].startswith('device ')]:
        raise CliError('device', 'NO_DEVICES', 'No hardware attached; connect a device or boot the AVD.')
    return {'rows': rows}


def cmd_test_models(args):
    rows = []
    avail = local_availability()
    rows.append(_row('local_fast', avail['local_fast'], str(avail['endpoints']['LOCAL-FAST'])))
    rows.append(_row('local_quality', avail['local_quality'],
                     str(avail['endpoints']['LOCAL-QUALITY'])))
    ai = connected_ai()
    rows.append(_row('connected_ai', ai is not None,
                     ('%s (%s, %s)' % (ai['name'], ai['model'], ai['execution'])) if ai else 'CUSTOM_PROVIDER_MISSING'))
    if not (avail['local_fast'] or avail['local_quality'] or ai):
        raise CliError('inference', 'NO_MODELS', 'No local model and no connected AI.')
    return {'rows': rows}


def cmd_test_jury(args):
    rows = []
    for name, fn in (('smoke', cmd_test_smoke), ('integrations', cmd_test_integrations),
                     ('hardware', cmd_test_hardware), ('models', cmd_test_models)):
        try:
            fn(args)
            rows.append(_row(name, True))
        except CliError as e:
            rows.append(_row(name, False, '%s: %s' % (e.code, e)))
    failed = [r for r in rows if not r['ok']]
    verdict = 'GO' if not failed else 'CONDITIONAL (%s)' % ', '.join(r['check'] for r in failed)
    return {'rows': rows, 'verdict': verdict}


# ---------------- judge demo / serve / agent ----------------

def cmd_judge_demo(args):
    from .runtime.readiness import REQUIRED, collect, plain_line
    args.session_id = getattr(args, 'session_id', None) or 'judge-demo'
    steps = []
    report = cmd_doctor(args)
    split = collect(report['features'], required=REQUIRED)
    need, extra = split['required'], split['optional']
    ready = sum(1 for v in need.values() if v == 'READY')
    if split['global'] == 'READY':
        missing = [n for n, v in sorted(extra.items()) if v != 'READY']
        say = 'Ready for the offline demo: %d/%d required checks passed.' % (ready, len(need))
        if missing:
            say += ' Optional extras missing (%s); the demo continues without them.' % (
                ', '.join(plain_line(n, extra[n]) for n in missing))
        else:
            say += ' All optional extras present too.'
    else:
        bad = [n for n, v in sorted(need.items()) if v != 'READY']
        say = 'Demo blocked: required checks failing (%s).' % (
            ', '.join(plain_line(n, need[n]) for n in bad))
    steps.append({'step': 'doctor', 'required': split['global'], 'overall': report['global'],
                  'say': say})
    found = cmd_devices_discover(args)
    noun = 'device' if found['count'] == 1 else 'devices'
    steps.append({'step': 'discover', 'count': found['count'],
                  'say': 'Found %d %s nearby (read-only scan, nothing was changed).'
                         % (found['count'], noun)})
    caps = cmd_capabilities_list(args)
    steps.append({'step': 'capabilities', 'primitives': len(caps['primitives']),
                  'say': '%d built-in device actions available.' % len(caps['primitives'])})
    exported = cmd_evidence_export(args)
    steps.append({'step': 'evidence_export', 'sha256': exported['sha256'][:16],
                  'say': 'Saved the demo evidence file (sha %s).' % exported['sha256'][:16]})
    verified = cmd_evidence_verify(args)
    steps.append({'step': 'evidence_verify', 'verified': verified['verified'],
                  'say': 'Evidence file verified: nothing was modified.'})
    from .runtime import edition
    info = edition.describe()
    steps.append({'step': 'edition', 'edition': info['edition'],
                  'say': 'OpenBridge %s edition: %s.' % (info['edition'], info['models'])})
    verdict = 'DEMO_COMPLETE' if split['global'] == 'READY' else 'DEMO_BLOCKED'
    return {'steps': steps, 'verdict': verdict}


def cmd_demo(args):
    """Offline demo, no hardware needed (same flow as the older `judge demo`)."""
    args.session_id = getattr(args, 'session_id', None) or 'demo'
    return cmd_judge_demo(args)


def _serve_model_broker(args):
    """Pinned local Meta model for `openbridge serve --local-meta`; None keeps it off."""
    if not getattr(args, 'local_meta', False):
        return None
    from .server import local_model_broker
    return local_model_broker()


def cmd_serve(args):
    from . import server as server_mod
    port = int(getattr(args, 'port', None) or 18765)
    stop = threading.Event()

    def _handler(signum, frame):
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handler)
        except (OSError, ValueError):
            pass
    # Same server as `python -m src.server`: saved pairings, PC consent and remembered adb devices are loaded, so a
    # Companion paired from one entry point is there from the other (they used to differ: no pairings here).
    from contextlib import nullcontext
    factory = server_mod.create_server if os.environ.get('OPENBRIDGE_SERVE_EPHEMERAL') == '1' else server_mod.owner_server
    _crowpanel_lifecycle = getattr(server_mod, '_crowpanel_lifecycle', None) or (lambda _srv: nullcontext())
    broker = _serve_model_broker(args)
    try:
        server_ctx = (factory(port, broker=broker) if factory is server_mod.owner_server
                      else factory(port, model_broker=broker))
    except OSError as error:
        message = server_mod.port_in_use_message(port, error)
        if message is None:
            raise
        raise CliError('dep', 'PORT_IN_USE', message) from None
    with server_ctx as server, _crowpanel_lifecycle(server):
        from .runtime import command_drain
        command_drain.start(server)   # Companion typed/spoken orders -> parse -> report back
        if factory is server_mod.owner_server:
            from .runtime import companion_update
            companion_update.start_auto_update(server)   # an outdated attached Companion is always updated
        sys.stderr.write('%s (headless=%s)\n' % (server_mod.banner(server), bool(getattr(args, 'headless', False))))
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.2},
                                  daemon=True)
        thread.start()
        while not stop.wait(0.2):
            pass
        server.shutdown()
        thread.join(timeout=5)
    return {'served': True, 'port': port}


def qr_text(text):
    """QR code drawn with Unicode half blocks, for a terminal (dark modules as spaces on a light quiet zone)."""
    from .runtime import qr
    m = qr.matrix(text)
    n = len(m)
    cell = lambda r, c: 0 <= r < n and 0 <= c < n and m[r][c]
    rows = []
    for r in range(-2, n + 2, 2):
        rows.append(''.join(' ' if cell(r, c) and cell(r + 1, c) else '\u2584' if cell(r, c) else '\u2580' if cell(r + 1, c)
                            else '\u2588' for c in range(-2, n + 2)))
    return '\n'.join(rows)


def cmd_install_page(args):
    """Open the LAN install page on its own (no full server): one address the new device opens in its browser."""
    from .fabric.install_portal import DEFAULT_PORT, InstallPortal, MAX_MINUTES
    from .fabric.mdns import default_scope, lan_interface_ip
    minutes = int(getattr(args, 'minutes', None) or 30)
    if not 1 <= minutes <= MAX_MINUTES:
        raise CliError('args', 'BAD_MINUTES', f'--minutes must be between 1 and {MAX_MINUTES}')
    ip = getattr(args, 'ip', None) or lan_interface_ip(default_scope())
    if not ip:
        raise CliError('device', 'NO_LAN', 'No private LAN interface found on this PC')
    apk = os.environ.get('OPENBRIDGE_COMPANION_APK', 'artifacts/companion/openbridge-companion.apk')
    agent_dir = os.environ.get('OPENBRIDGE_AGENT_DIR', 'artifacts/agent')
    stop = threading.Event()

    def _handler(signum, frame):
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handler)
        except (OSError, ValueError):
            pass

    import queue
    asks = queue.Queue()

    def on_event(kind, visit):
        if kind == 'enroll':
            asks.put(visit['ip'] if visit else None)
        if visit and not getattr(args, 'json', False):
            what = {'download': 'downloaded ' + (visit['downloads'][-1]['id'] if visit.get('downloads') else ''),
                    'enroll': 'asks to connect', 'approved': 'approved', 'refused': 'refused',
                    'delivered': 'received its connection file'}.get(kind, 'opened the page')
            line = '  %s  %-15s %s: %s\n' % (time.strftime('%H:%M:%S'), visit['ip'], visit.get('summary'), what)
            try:
                line.encode(getattr(sys.stderr, 'encoding', None) or 'ascii')
            except (UnicodeEncodeError, LookupError):
                line = line.replace('\u00b7', '|')
            sys.stderr.write(line)

    try:
        from .runtime.api_v2 import agent_key
        portal = InstallPortal(ip, apk, agent_dir, minutes=minutes, port=int(getattr(args, 'port', None) or DEFAULT_PORT),
                               agent_listening=not getattr(args, 'no_agent', False), on_event=on_event,
                               psk_provider=agent_key).start()
    except (ValueError, OSError) as e:
        raise CliError('device', 'INSTALL_PAGE', 'Cannot open the install page: %s' % e)
    staged = [b for b in portal.state()['builds'] if b['staged']]
    if not getattr(args, 'json', False):
        sys.stderr.write('\nOpenBridge install page: %s\n\n' % portal.url)
        block = qr_text(portal.url)
        try:
            block.encode(getattr(sys.stderr, 'encoding', None) or 'ascii')
            sys.stderr.write(block + '\n\n')
        except (UnicodeEncodeError, LookupError):
            pass   # a console without Unicode block characters (stderr would print escapes): the address is enough
        sys.stderr.write('Open it on the new device (same network). It closes in %d min; Ctrl+C closes it now.\n' % minutes)
        sys.stderr.write('Builds ready: %s\n\n' % (', '.join(b['id'] for b in staged) or 'none staged yet (see docs/INSTALL_PAGE.md)'))
    interactive = sys.stdin.isatty() and not getattr(args, 'json', False)
    try:
        while portal.running() and not stop.is_set():
            try:
                asks.get(timeout=0.5)
            except queue.Empty:
                continue
            for r in [x for x in portal.enrollment_list() if x['status'] == 'pending']:
                if not interactive:
                    sys.stderr.write('  %s asks to connect (code %s): approve it in OpenBridge\n' % (r['ip'], r['code']))
                    continue
                try:
                    yes = input('\n  Connect %s at %s to OpenBridge? It shows the code %s. [y/N] '
                                % (r['summary'], r['ip'], r['code'])).strip().lower() in ('y', 'yes', 'o', 'oui')
                except EOFError:
                    yes = False
                portal.decide(r['id'], yes)
    finally:
        visits = portal.visit_list()
        portal.stop()
    return {'url': portal.url, 'minutes': minutes, 'visits': visits}


def cmd_agent_start(args):
    from . import server as server_mod
    port = int(getattr(args, 'port', None) or 9876)
    stop = threading.Event()

    def _handler(signum, frame):
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handler)
        except (OSError, ValueError):
            pass
    bridge = server_mod.start_windows_bridge(port)
    sys.stderr.write('Bridge agent listener on port %s (graceful shutdown armed)\n' % port)
    try:
        while not stop.wait(0.2):
            pass
    finally:
        try:
            bridge.close()
        except Exception:
            pass
    return {'agent': 'stopped', 'port': port}


def _audio_pick_pc_device(spec):
    from .fabric import pc_audio as PA
    if not spec:
        return None
    devs = PA.list_render_devices()
    for d in devs:
        if d['id'] == spec or spec.lower() in d['name'].lower():
            return d['id']
    raise CliError('device', 'AUDIO_DEVICE_NOT_FOUND', f'PC playback device not found: {spec}')


def cmd_audio_devices(args):
    from .fabric import pc_audio as PA
    from .fabric import relay as fabric_relay
    out = {'pc_devices': PA.list_render_devices(), 'phone': None}
    try:
        rctx = PA.resolve_audio_relay(relay_id=getattr(args, 'relay', None), host=getattr(args, 'host', None))
        out['relay_id'] = rctx['relay_id']
        out['relay_url'] = rctx['url']
        caps = set((rctx.get('status') or {}).get('capabilities') or ())
        if 'bt_audio' in caps:
            out['phone'] = PA.relay_call(rctx, 'bt_audio_status', {})
        else:
            out['phone'] = {'capabilities': sorted(caps), 'needs_companion_update': True}
    except (PA.AudioBridgeError, fabric_relay.RelayError, OSError) as exc:
        out['relay_error'] = str(exc)
    return out


def cmd_audio_bt_scan(args):
    from .fabric import pc_audio as PA
    from .fabric import relay as fabric_relay
    try:
        rctx = PA.resolve_audio_relay(relay_id=getattr(args, 'relay', None), host=getattr(args, 'host', None))
        sec = max(1, min(15, int(getattr(args, 'seconds', 8))))
        res = PA.relay_call(rctx, 'bt_audio_scan', {'seconds': sec}, timeout=float(sec) + 12.0)
        return {'relay_id': rctx['relay_id'], 'relay_url': rctx['url'], **res}
    except (PA.AudioBridgeError, fabric_relay.RelayError, OSError) as exc:
        raise CliError('device', 'BT_AUDIO_SCAN_FAILED', str(exc))


def cmd_audio_bt_connect(args):
    from .fabric import pc_audio as PA
    from .fabric import relay as fabric_relay
    try:
        rctx = PA.resolve_audio_relay(relay_id=getattr(args, 'relay', None), host=getattr(args, 'host', None))
        p = {}
        if getattr(args, 'address', None):
            p['address'] = str(args.address).upper()
        if getattr(args, 'name', None):
            p['name_hint'] = str(args.name)
        if getattr(args, 'open_settings', False):
            p['open_settings'] = True
        if getattr(args, 'cdm', False):
            p['use_cdm'] = True
        res = PA.relay_call(rctx, 'bt_audio_connect', p, timeout=20.0)
        return {'relay_id': rctx['relay_id'], 'relay_url': rctx['url'], **res}
    except (PA.AudioBridgeError, fabric_relay.RelayError, OSError) as exc:
        raise CliError('device', 'BT_AUDIO_CONNECT_FAILED', str(exc))


def cmd_audio_stream(args):
    from .fabric import pc_audio as PA
    from .fabric import relay as fabric_relay
    stop = threading.Event()

    def _handler(signum, frame):
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handler)
        except (OSError, ValueError):
            pass

    try:
        rctx = PA.resolve_audio_relay(relay_id=getattr(args, 'relay', None), host=getattr(args, 'host', None))
        dev_id = _audio_pick_pc_device(getattr(args, 'device', None))
        sess = PA.AudioBridgeSession(
            rctx,
            device_id=dev_id,
            rate=int(getattr(args, 'rate', PA.DEFAULT_RATE)),
            channels=2,
            require_bt=not bool(getattr(args, 'allow_phone_speaker', False)),
        )
        snap = sess.start()
    except (PA.AudioBridgeError, fabric_relay.RelayError, OSError) as exc:
        raise CliError('device', 'AUDIO_STREAM_FAILED', str(exc))

    dur = float(getattr(args, 'seconds', 0) or 0)
    if not getattr(args, 'json', False):
        a2dp = snap.get('stream_info', {}).get('a2dp_devices') or []
        sys.stderr.write(
            'Streaming PC audio (%s) -> %s (%s) [BT=%s] — Ctrl+C to stop\n'
            % (snap.get('pc_device'), snap.get('relay_id'), snap.get('relay_url'), ', '.join(a2dp) or 'waiting')
        )
    deadline = (time.monotonic() + dur) if dur > 0 else None
    try:
        while not stop.wait(0.25):
            if not sess.running:
                break
            if deadline is not None and time.monotonic() >= deadline:
                break
    finally:
        final = sess.stop()
    return final


def cmd_audio_stop(args):
    from .fabric import pc_audio as PA
    from .fabric import relay as fabric_relay
    try:
        rctx = PA.resolve_audio_relay(relay_id=getattr(args, 'relay', None), host=getattr(args, 'host', None))
        return PA.relay_call(rctx, 'audio_stream_stop', {})
    except (PA.AudioBridgeError, fabric_relay.RelayError, OSError) as exc:
        raise CliError('device', 'AUDIO_STOP_FAILED', str(exc))


def cmd_audio_pair(args):
    from .fabric import pc_audio as PA
    from .fabric import relay as fabric_relay
    try:
        direct = getattr(args, 'direct', False)
        code = getattr(args, 'code', None)
        start_only = getattr(args, 'start_only', False)
        if direct:
            if code or start_only:
                raise PA.AudioBridgeError('Cannot combine --direct with --code or --start-only')
            return PA.pair_lan_direct(host=getattr(args, 'host', None))
        if code:
            pending = PA.load_pending_pair(clear=True)
            if pending is None:
                raise PA.AudioBridgeError('No pending LAN pairing found or code expired; run without --code first.')
            return PA.pair_lan_finish(pending, code)
        pending = PA.pair_lan_start(host=getattr(args, 'host', None))
        if start_only:
            PA.save_pending_pair(pending)
            decl = pending['hello'].get('declared') or {}
            return {
                'state': 'CODE_SHOWN_ON_DEVICE',
                'relay_id': pending['hello']['relay_id'],
                'relay_url': pending['url'],
                'app_version': decl.get('app_version'),
                'capabilities': decl.get('capabilities', []),
                'direct_sync': bool(pending.get('direct_sync')),
            }
        if pending.get('direct_sync'):
            sys.stderr.write('Direct Sync enabled on device (next time you can use --direct).\n')
        sys.stderr.write('Code affiche sur OpenBridge Companion (%s) : ' % pending['url'])
        sys.stderr.flush()
        entered = sys.stdin.readline().strip()
        if not entered:
            raise PA.AudioBridgeError('No pairing code entered')
        return PA.pair_lan_finish(pending, entered)
    except (PA.AudioBridgeError, fabric_relay.RelayError, OSError) as exc:
        raise CliError('device', 'AUDIO_PAIR_FAILED', str(exc))


# ---------------- argument parsing ----------------

def _globals(parser, leaf=False):
    # Leaf parsers use SUPPRESS so flags given before the subcommand survive.
    kw = {'default': argparse.SUPPRESS} if leaf else {}
    parser.add_argument('--json', action='store_true', **kw)
    parser.add_argument('--quiet', action='store_true', **kw)
    parser.add_argument('--verbose', action='store_true', **kw)
    parser.add_argument('--no-color', action='store_true', **kw)
    parser.add_argument('--timeout', type=float, **({} if leaf else {'default': None}), **kw)
    parser.add_argument('--model', **({} if leaf else {'default': None}), **kw)
    parser.add_argument('--provider', **({} if leaf else {'default': None}), **kw)
    parser.add_argument('--session', **({} if leaf else {'default': None}), **kw)
    parser.add_argument('--evidence-dir', **({} if leaf else {'default': None}), **kw)
    parser.add_argument('--dry-run', action='store_true', **kw)
    parser.add_argument('--yes', action='store_true', **kw)
    parser.add_argument('--consent', **({} if leaf else {'default': None}), **kw)
    parser.add_argument('--providers', **({} if leaf else {'default': None}), **kw)
    parser.add_argument('--server', dest='server_url', **({} if leaf else {'default': None}), **kw,
                        help='client mode: http://127.0.0.1:PORT of a running server')
    return parser


def build_parser():
    parser = _globals(argparse.ArgumentParser(prog='openbridge', description='OpenBridge CLI'))
    parser.add_argument('--version', action='store_true')
    subs = parser.add_subparsers(dest='command')

    def leaf(parent, name, func, command_name):
        leaf_parser = parent.add_parser(name)
        _globals(leaf_parser, leaf=True)
        leaf_parser.set_defaults(func=func, command_name=command_name)
        return leaf_parser

    leaf(subs, 'version', cmd_version, 'version')
    leaf(subs, 'edition', cmd_edition, 'edition')
    leaf(subs, 'doctor', cmd_doctor, 'doctor')
    leaf(subs, 'init', cmd_init, 'init')
    backup_parser = leaf(subs, 'backup', cmd_backup, 'backup')
    backup_parser.add_argument('--out', default=None,
                               help='backup zip path (default: ./openbridge-config-backup-<stamp>.zip)')
    restore_parser = leaf(subs, 'restore', cmd_restore, 'restore')
    restore_parser.add_argument('path', help='config backup zip made by `openbridge backup`')

    models = subs.add_parser('models')
    model_subs = models.add_subparsers(dest='models_command')
    leaf(model_subs, 'list', cmd_models_list, 'models list')
    leaf(model_subs, 'status', cmd_models_status, 'models status')
    test_parser = leaf(model_subs, 'test', cmd_models_test, 'models test')
    test_parser.add_argument('--deep', action='store_true')
    leaf(model_subs, 'benchmark', cmd_models_benchmark, 'models benchmark')

    ai = subs.add_parser('ai', help='connect your own model or API by hand (no paid model is built in)')
    ai_subs = ai.add_subparsers(dest='ai_command')
    leaf(ai_subs, 'list', cmd_ai_list, 'ai list')
    ai_add = leaf(ai_subs, 'add', cmd_ai_add, 'ai add')
    ai_add.add_argument('--name', required=True, help='short id, e.g. lmstudio, openrouter')
    ai_add.add_argument('--kind', choices=['openai', 'ollama'], default='openai',
                        help='openai = any OpenAI-compatible /chat/completions server; ollama = /api/chat')
    ai_add.add_argument('--base-url', required=True, help='e.g. http://127.0.0.1:1234/v1 or https://openrouter.ai/api/v1')
    ai_add.add_argument('--api-key-env', default=None, help='name of the environment variable holding the key')
    ai_add.add_argument('--store-key', action='store_true', help='prompt for the key and keep it in the OS vault')
    ai_add.add_argument('--timeout-s', type=int, default=None)
    ai_add.add_argument('--max-tokens', type=int, default=None)
    ai_add.add_argument('--json-mode', action='store_true', help='send response_format=json_object (if supported)')
    ai_add.add_argument('--no-activate', action='store_true')
    ai_rm = leaf(ai_subs, 'remove', cmd_ai_remove, 'ai remove')
    ai_rm.add_argument('name')
    ai_use = leaf(ai_subs, 'use', cmd_ai_use, 'ai use')
    ai_use.add_argument('name', help='provider name, or "none" to disconnect')
    ai_test = leaf(ai_subs, 'test', cmd_ai_test, 'ai test')
    ai_test.add_argument('name', nargs='?')

    from .glasses.cli import register as register_glasses
    register_glasses(subs, leaf)

    audio = subs.add_parser('audio', help='PC music audio -> phone Wi-Fi -> Bluetooth earbuds')
    audio_subs = audio.add_subparsers(dest='audio_command')
    for sub_name, sub_fn, sub_label in (
        ('devices', cmd_audio_devices, 'audio devices'),
        ('pair', cmd_audio_pair, 'audio pair'),
        ('bt-scan', cmd_audio_bt_scan, 'audio bt-scan'),
        ('bt-connect', cmd_audio_bt_connect, 'audio bt-connect'),
        ('stream', cmd_audio_stream, 'audio stream'),
        ('stop', cmd_audio_stop, 'audio stop'),
    ):
        p = leaf(audio_subs, sub_name, sub_fn, sub_label)
        p.add_argument('--relay', default=None, help='paired phone relay id')
        p.add_argument('--host', default=None, help='phone Wi-Fi IP (e.g. 192.168.1.40)')
        if sub_name == 'pair':
            p.add_argument('--code', default=None, help='6-digit pairing code shown on phone after --start-only')
            p.add_argument('--start-only', action='store_true', help='show code on phone and save pending pairing for 120 s')
            p.add_argument('--direct', action='store_true', help='Pair directly without typing a code (requires prior pairing + direct sync enabled on device)')
        elif sub_name == 'bt-scan':
            p.add_argument('--seconds', type=int, default=8, help='scan duration 1-15 s')
        elif sub_name == 'bt-connect':
            p.add_argument('--address', default=None, help='Bluetooth MAC AA:BB:CC:DD:EE:FF')
            p.add_argument('--name', default=None, help='earbuds name hint')
            p.add_argument('--open-settings', action='store_true', help='open Android Bluetooth settings on phone if OS requires tap')
            p.add_argument('--cdm', action='store_true', help='open Android CompanionDeviceManager pairing picker')
        elif sub_name == 'stream':
            p.add_argument('--device', default=None, help='PC playback device name/id (default: Windows default output)')
            p.add_argument('--rate', type=int, default=48000, choices=[44100, 48000])
            p.add_argument('--allow-phone-speaker', action='store_true', help='allow phone speaker if Bluetooth earbuds are not yet connected')
            p.add_argument('--seconds', type=float, default=0, help='stream for N seconds (0 = until Ctrl+C)')

    learn = subs.add_parser('learn', help='what OpenBridge learned about each device')
    learn_subs = learn.add_subparsers(dest='learn_command')
    lr = leaf(learn_subs, 'report', cmd_learn_report, 'learn report')
    lr.add_argument('--summary', action='store_true')
    leaf(learn_subs, 'reset', cmd_learn_reset, 'learn reset')

    create = subs.add_parser('create', help='new cross-device features from proven capabilities')
    create_subs = create.add_subparsers(dest='create_command')
    cs = leaf(create_subs, 'suggest', cmd_create_suggest, 'create suggest')
    cs.add_argument('--limit', type=int, default=12)
    cs.add_argument('--save', nargs='?', const='all', default=None, metavar='N',
                    help='save ideas as skill proposals: all, or one 1-based number (they arrive unapproved)')

    links = subs.add_parser('links', help='devices that talk to each other')
    links_subs = links.add_subparsers(dest='links_command')
    la = leaf(links_subs, 'add', cmd_links_add, 'links add')
    la.add_argument('--when', required=True, help='trigger entity, e.g. media_player.living_room')
    la.add_argument('--state', required=True, help='trigger state, e.g. playing')
    la.add_argument('--then', required=True, help='target entity')
    la.add_argument('--action', required=True)
    la.add_argument('--value', type=float, default=None)
    la.add_argument('--mode', default=None, help='hvac mode for set_mode')
    la.add_argument('--title', default='')
    la.add_argument('--cooldown', type=int, default=30)
    lap = leaf(links_subs, 'approve', cmd_links_approve, 'links approve')
    lap.add_argument('id')
    leaf(links_subs, 'list', cmd_links_list, 'links list')
    lrm = leaf(links_subs, 'remove', cmd_links_remove, 'links remove')
    lrm.add_argument('id')
    lw = leaf(links_subs, 'watch', cmd_links_watch, 'links watch')
    lw.add_argument('--seconds', type=float, default=60)
    lw.add_argument('--interval', type=float, default=2)

    skills = subs.add_parser('skills', help='saved features that run with no AI model, and ready-made skill packs')
    skills_subs = skills.add_subparsers(dest='skills_command')
    leaf(skills_subs, 'list', cmd_skills_list, 'skills list')
    for name, func in (('show', cmd_skills_show), ('approve', cmd_skills_approve), ('run', cmd_skills_run),
                       ('remove', cmd_skills_remove)):
        leaf(skills_subs, name, func, 'skills ' + name).add_argument('id')
    sex = leaf(skills_subs, 'export', cmd_skills_export, 'skills export')
    sex.add_argument('ids', nargs='*')
    sex.add_argument('--out', required=True)
    leaf(skills_subs, 'import', cmd_skills_import, 'skills import').add_argument('file')
    leaf(skills_subs, 'packs', cmd_skills_packs, 'skills packs').add_argument('--lang', default='en', choices=['en', 'fr'])
    sps = leaf(skills_subs, 'pack-show', cmd_skills_pack_show, 'skills pack-show')
    sps.add_argument('id')
    sps.add_argument('--lang', default='en', choices=['en', 'fr'])
    leaf(skills_subs, 'pack-check', cmd_skills_pack_check, 'skills pack-check').add_argument('file')
    sip = leaf(skills_subs, 'install-pack', cmd_skills_install_pack, 'skills install-pack')
    sip.add_argument('id')
    sip.add_argument('--map', action='append', help='ROLE=ENTITY, e.g. robot=vacuum.kitchen (repeat per role)')
    sip.add_argument('--lang', default='en', choices=['en', 'fr'])

    quality = subs.add_parser('quality', help='quality reports by device model and firmware (opt-in, never sent)')
    quality_subs = quality.add_subparsers(dest='quality_command')
    leaf(quality_subs, 'status', cmd_quality_status, 'quality status')
    leaf(quality_subs, 'enable', cmd_quality_enable, 'quality enable')
    leaf(quality_subs, 'disable', cmd_quality_disable, 'quality disable').add_argument('--forget', action='store_true')
    qrep = leaf(quality_subs, 'report', cmd_quality_report, 'quality report')
    qrep.add_argument('--month', default=None, help='YYYY-MM (default: this month)')
    qrep.add_argument('--markdown', default=None, help='also write the report as Markdown to this file')
    qex = leaf(quality_subs, 'export', cmd_quality_export, 'quality export')
    qex.add_argument('--month', default=None)
    qex.add_argument('--out', required=True)
    qm = leaf(quality_subs, 'merge', cmd_quality_merge, 'quality merge')
    qm.add_argument('files', nargs='+')
    qm.add_argument('--markdown', default=None)

    partner = subs.add_parser('partner', help='partner integration kit')
    partner_subs = partner.add_subparsers(dest='partner_command')
    partner_new = leaf(partner_subs, 'new', cmd_partner_new, 'partner new')
    partner_new.add_argument('name', help='device name, e.g. "Acme Lamp"')
    partner_new.add_argument('--title', default=None, help='display name (defaults to the name)')
    partner_new.add_argument('--category', default='device', help='short category: lamp, plug, glasses, robot...')
    partner_new.add_argument('--from-openapi', default=None, metavar='FILE',
                             help="generate from the device's OpenAPI 3 description (JSON): settings, commands, emulator, tests")

    ha = subs.add_parser('ha', help='Home Assistant bridge')
    ha_subs = ha.add_subparsers(dest='ha_command')
    ha_connect = leaf(ha_subs, 'connect', cmd_ha_connect, 'ha connect')
    ha_connect.add_argument('--url', required=True, help='e.g. http://homeassistant.local:8123')
    ha_connect.add_argument('--token-env', default=None, help='environment variable holding the long-lived access token')
    ha_connect.add_argument('--store-token', action='store_true', help='prompt for the token and keep it in the OS vault')
    leaf(ha_subs, 'status', cmd_ha_status, 'ha status')
    leaf(ha_subs, 'devices', cmd_ha_devices, 'ha devices')
    ha_do = leaf(ha_subs, 'do', cmd_ha_do, 'ha do')
    ha_do.add_argument('entity', help='entity id, e.g. light.living_room')
    ha_do.add_argument('action', help='turn_on, turn_off, set_brightness, set_color_temp, set_color, set_volume, set_mute, set_temperature, set_mode, set_speed, play, pause, next, previous, open, close, stop, lock, start, return_to_base')
    ha_do.add_argument('--value', type=float, default=None)
    ha_do.add_argument('--mode', default=None, help='hvac mode for set_mode (off, heat, cool, auto, dry, fan_only)')
    leaf(ha_subs, 'disconnect', cmd_ha_disconnect, 'ha disconnect')
    ha_say = leaf(ha_subs, 'say', cmd_ha_say, 'ha say')
    ha_say.add_argument('text', help='a request in English or French, e.g. "dim the kitchen lights to 30%%"')
    ha_say.add_argument('--lang', default='auto', choices=['auto', 'en', 'fr'])
    ha_say.add_argument('--intent-model', dest='intent_model', default='openbridge-intent:latest',
                        help="Ollama model that understands OpenBridge commands (default: OpenBridge's own model)")
    ha_say.add_argument('--endpoint', default='http://127.0.0.1:11434')
    ha_say.add_argument('--no-context', action='store_true',
                        help='ignore saved HA conversation context for this turn')
    ha_say.add_argument('--reset-context', action='store_true',
                        help='clear saved HA conversation context before understanding')
    ha_soak = leaf(ha_subs, 'soak', cmd_ha_soak, 'ha soak')
    ha_soak.add_argument('--cycles', type=int, default=3)
    ha_soak.add_argument('--seed', type=int, default=7)
    ha_soak.add_argument('--include-covers', action='store_true')
    ha_soak.add_argument('--entity', action='append', default=[],
                         help='only test this entity (repeat); recommended on a real home, e.g. --entity light.desk')
    ha_pub = leaf(ha_subs, 'publish-mqtt', cmd_ha_publish_mqtt, 'ha publish-mqtt')
    ha_pub.add_argument('--host', default='127.0.0.1', help='MQTT broker host (default: 127.0.0.1)')
    ha_pub.add_argument('--port', type=int, default=1883, help='MQTT broker port (default: 1883)')
    ha_pub.add_argument('--username', default=None, help='MQTT broker username')
    ha_pub.add_argument('--password', default=None, help='MQTT broker password')
    ha_pub.add_argument('--serve', action='store_true',
                        help='keep serving MQTT state/command loop until Ctrl+C')

    mqtt = subs.add_parser('mqtt', help='MQTT gateway: Tasmota, Shelly Gen1, Shelly Gen2+/Gen3 sensors, Zigbee2MQTT')
    mqtt_subs = mqtt.add_subparsers(dest='mqtt_command')
    mq_discover = leaf(mqtt_subs, 'discover', cmd_mqtt_discover, 'mqtt discover')
    mq_discover.add_argument('--host', required=True, help='LAN broker, e.g. 192.168.1.10')
    mq_discover.add_argument('--port', type=int, default=1883)
    mq_discover.add_argument('--user', default=None)
    mq_discover.add_argument('--password-env', default=None, help='env var holding the broker password (never on the command line)')
    mq_discover.add_argument('--seconds', type=float, default=5.0)
    mq_read = leaf(mqtt_subs, 'read', cmd_mqtt_read, 'mqtt read')
    mq_read.add_argument('--host', required=True, help='LAN broker, e.g. 192.168.1.10')
    mq_read.add_argument('--port', type=int, default=1883)
    mq_read.add_argument('--user', default=None)
    mq_read.add_argument('--password-env', default=None)
    mq_read.add_argument('--family', required=True, choices=['tasmota', 'shelly', 'z2m', 'z2m_sensor', 'shelly_gen3_sensor'])
    mq_read.add_argument('--id', required=True, help='topic (tasmota), Shelly id/prefix, or Zigbee2MQTT name')
    mq_read.add_argument('--index', type=int, default=0, help='Shelly Gen1 relay index')
    mq_read.add_argument('--seconds', type=float, default=1.0, help='bounded listen window for retained/live messages')
    mq_do = leaf(mqtt_subs, 'do', cmd_mqtt_do, 'mqtt do')
    mq_do.add_argument('--host', required=True)
    mq_do.add_argument('--port', type=int, default=1883)
    mq_do.add_argument('--user', default=None)
    mq_do.add_argument('--password-env', default=None)
    mq_do.add_argument('--family', required=True, choices=['tasmota', 'shelly', 'z2m', 'z2m_sensor', 'shelly_gen3_sensor'])
    mq_do.add_argument('--id', required=True, help='topic (tasmota), Shelly id/prefix, or Zigbee2MQTT name')
    mq_do.add_argument('--index', type=int, default=0, help='Shelly relay index')
    mq_do.add_argument('--action', required=True, help='power, brightness or toggle')
    mq_do.add_argument('--value', default=None, help='on, off or a number')

    tuya = subs.add_parser('tuya', help='Tuya local LAN devices (switches, sockets, vacuums)')
    tuya_subs = tuya.add_subparsers(dest='tuya_command')
    tuya_scan = leaf(tuya_subs, 'scan', cmd_tuya_scan, 'tuya scan')
    tuya_scan.set_defaults(timeout=4.0)
    leaf(tuya_subs, 'list', cmd_tuya_list, 'tuya list')
    tuya_on = leaf(tuya_subs, 'on', cmd_tuya_on, 'tuya on')
    tuya_on.add_argument('target', help='device_id, prefix, or case-insensitive label')
    tuya_off = leaf(tuya_subs, 'off', cmd_tuya_off, 'tuya off')
    tuya_off.add_argument('target', help='device_id, prefix, or case-insensitive label')
    tuya_toggle = leaf(tuya_subs, 'toggle', cmd_tuya_toggle, 'tuya toggle')
    tuya_toggle.add_argument('target', help='device_id, prefix, or case-insensitive label')
    tuya_timer = leaf(tuya_subs, 'timer', cmd_tuya_timer, 'tuya timer')
    tuya_timer.add_argument('target', help='device_id, prefix, or case-insensitive label')
    tuya_timer.add_argument('seconds', type=int, help='countdown duration in seconds (0 to cancel)')

    devices = subs.add_parser('devices')
    device_subs = devices.add_subparsers(dest='devices_command')
    discover_parser = leaf(device_subs, 'discover', cmd_devices_discover, 'devices discover')
    leaf(device_subs, 'list', cmd_devices_list, 'devices list')
    inspect_parser = leaf(device_subs, 'inspect', cmd_devices_inspect, 'devices inspect')
    inspect_parser.add_argument('device_id')
    pair_parser = leaf(device_subs, 'pair', cmd_devices_pair, 'devices pair')
    pair_parser.add_argument('device_id')
    leaf(device_subs, 'status', cmd_devices_status, 'devices status')

    routes = subs.add_parser('routes')
    route_subs = routes.add_subparsers(dest='routes_command')
    routes_list = leaf(route_subs, 'list', cmd_routes_list, 'routes list')
    routes_list.add_argument('--target', default=None)
    routes_dispatch = leaf(route_subs, 'dispatch', cmd_routes_dispatch, 'routes dispatch')
    routes_dispatch.add_argument('--target', default=None)
    routes_dispatch.add_argument('--op', default='get_status')
    routes_dispatch.add_argument('--params', default=None)
    routes_dispatch.add_argument('--capability', default='ble_scan')
    routes_dispatch.add_argument('--relay', default=None)
    routes_sim = leaf(route_subs, 'simulate-loss', cmd_routes_simulate_loss,
                      'routes simulate-loss')
    routes_sim.add_argument('--target', default=None)
    routes_sim.add_argument('--lost-relay', default=None)

    diagnose_parser = leaf(subs, 'diagnose', cmd_diagnose, 'diagnose')
    diagnose_parser.add_argument('--question', default=None)
    diagnose_parser.add_argument('--bundle', default=None)
    diagnose_parser.add_argument('--device', default=None)

    transplant = subs.add_parser('transplant')
    transplant_subs = transplant.add_subparsers(dest='transplant_command')
    transplant_run = leaf(transplant_subs, 'run', cmd_transplant_run, 'transplant run')
    transplant_run.add_argument('--request', default=None)

    migrate = subs.add_parser('migrate')
    migrate_subs = migrate.add_subparsers(dest='migrate_command')
    migrate_propose = leaf(migrate_subs, 'propose', cmd_migrate_propose, 'migrate propose')
    migrate_propose.add_argument('--text', default=None)
    migrate_propose.add_argument('--source', default=None)
    migrate_propose.add_argument('--target', default=None)
    migrate_propose.add_argument('--match', default=None)
    migrate_apply = leaf(migrate_subs, 'apply', cmd_migrate_apply, 'migrate apply')
    migrate_apply.add_argument('--proposal', default=None)
    migrate_rollback = leaf(migrate_subs, 'rollback', cmd_migrate_rollback, 'migrate rollback')
    migrate_rollback.add_argument('--receipt', default=None)

    ask_parser = leaf(subs, 'ask', cmd_ask, 'ask')
    ask_parser.add_argument('text')
    ask_parser.add_argument('--prior', default=None,
                            help='follow-up turn: prior resolved intent JSON file')
    for _act in ask_parser._actions:
        if '--session' in _act.option_strings:
            _act.help = "conversation session id for follow-up context (default: 'default')"
    ask_parser.add_argument('--no-context', action='store_true',
                            help='ignore saved conversation context for this turn')
    ask_parser.add_argument('--reset-context', action='store_true',
                            help='clear saved conversation context before parsing')

    caps = subs.add_parser('capabilities')
    cap_subs = caps.add_subparsers(dest='capabilities_command')
    leaf(cap_subs, 'list', cmd_capabilities_list, 'capabilities list')
    gen_parser = leaf(cap_subs, 'generate', cmd_capabilities_generate, 'capabilities generate')
    gen_parser.add_argument('--intent', default=None)
    gen_parser.add_argument('--target', default=None)
    gen_parser.add_argument('--retries', type=int, default=0)
    gen_parser.add_argument('--temperature', type=float, default=0)
    cap_inspect = leaf(cap_subs, 'inspect', cmd_capabilities_inspect, 'capabilities inspect')
    cap_inspect.add_argument('capability_id')
    cap_publish = leaf(cap_subs, 'publish', cmd_capabilities_publish, 'capabilities publish')
    cap_publish.add_argument('capability_id')
    cap_revoke = leaf(cap_subs, 'revoke', cmd_capabilities_revoke, 'capabilities revoke')
    cap_revoke.add_argument('capability_id')

    dash = subs.add_parser('dashboards')
    dash_subs = dash.add_subparsers(dest='dashboards_command')
    dash_propose = leaf(dash_subs, 'propose', cmd_dashboards_propose, 'dashboards propose')
    dash_propose.add_argument('text', nargs='?')
    dash_install = leaf(dash_subs, 'install', cmd_dashboards_install, 'dashboards install')
    dash_install.add_argument('--patch', default=None)
    dash_install.add_argument('--relay', default=None)
    dash_install.add_argument('--target', default=None)
    dash_revoke = leaf(dash_subs, 'revoke', cmd_dashboards_revoke, 'dashboards revoke')
    dash_revoke.add_argument('--relay', default=None)
    dash_export = leaf(dash_subs, 'export', cmd_dashboards_export, 'dashboards export')
    dash_export.add_argument('--name', default=None)
    dash_export.add_argument('--saved', default=None)
    dash_export.add_argument('--relay', default=None)
    dash_export.add_argument('--out', default=None)
    dash_import = leaf(dash_subs, 'import', cmd_dashboards_import, 'dashboards import')
    dash_import.add_argument('--bundle', default=None)
    dash_import.add_argument('--relay', default=None)
    dash_import.add_argument('--target', default=None)
    dash_import.add_argument('--target-map', default=None)
    dash_import.add_argument('--save-as', default=None)

    flows = subs.add_parser('workflows')
    flow_subs = flows.add_subparsers(dest='workflows_command')
    leaf(flow_subs, 'list', cmd_workflows_list, 'workflows list')
    plan_parser = leaf(flow_subs, 'plan', cmd_workflows_plan, 'workflows plan')
    plan_parser.add_argument('text', nargs='?')
    plan_parser.add_argument('--file', default=None)
    run_parser = leaf(flow_subs, 'run', cmd_workflows_run, 'workflows run')
    run_parser.add_argument('workflow_id', nargs='?')
    run_parser.add_argument('--file', default=None)
    status_parser = leaf(flow_subs, 'status', cmd_workflows_status, 'workflows status')
    status_parser.add_argument('workflow_id')
    compose_parser = leaf(flow_subs, 'compose', cmd_workflows_compose, 'workflows compose')
    compose_parser.add_argument('text', nargs='?')
    summary_parser = leaf(flow_subs, 'summary', cmd_workflows_summary, 'workflows summary')
    summary_parser.add_argument('workflow_id')
    flow_approve = leaf(flow_subs, 'approve', cmd_workflows_approve, 'workflows approve')
    flow_approve.add_argument('workflow_id')
    flow_approve.add_argument('step_id')
    flow_approve.add_argument('--deny', action='store_true')

    approvals = subs.add_parser('approvals')
    approval_subs = approvals.add_subparsers(dest='approvals_command')
    leaf(approval_subs, 'list', cmd_approvals_list, 'approvals list')
    approve_parser = leaf(approval_subs, 'approve', cmd_approvals_approve, 'approvals approve')
    approve_parser.add_argument('request_id')
    deny_parser = leaf(approval_subs, 'deny', cmd_approvals_deny, 'approvals deny')
    deny_parser.add_argument('request_id')

    sessions = subs.add_parser('sessions')
    session_subs = sessions.add_subparsers(dest='sessions_command')
    leaf(session_subs, 'list', cmd_sessions_list, 'sessions list')
    session_inspect = leaf(session_subs, 'inspect', cmd_sessions_inspect, 'sessions inspect')
    session_inspect.add_argument('session_id')
    session_undo = leaf(session_subs, 'undo', cmd_sessions_undo, 'sessions undo')
    session_undo.add_argument('session_id')

    evidence = subs.add_parser('evidence')
    evidence_subs = evidence.add_subparsers(dest='evidence_command')
    leaf(evidence_subs, 'list', cmd_evidence_list, 'evidence list')
    verify_parser = leaf(evidence_subs, 'verify', cmd_evidence_verify, 'evidence verify')
    verify_parser.add_argument('session_id')
    export_parser = leaf(evidence_subs, 'export', cmd_evidence_export, 'evidence export')
    export_parser.add_argument('session_id')

    tests = subs.add_parser('test')
    test_subs = tests.add_subparsers(dest='test_command')
    leaf(test_subs, 'smoke', cmd_test_smoke, 'test smoke')
    leaf(test_subs, 'integrations', cmd_test_integrations, 'test integrations')
    leaf(test_subs, 'hardware', cmd_test_hardware, 'test hardware')
    leaf(test_subs, 'models', cmd_test_models, 'test models')
    leaf(test_subs, 'jury', cmd_test_jury, 'test jury')

    judge = subs.add_parser('judge')
    judge_subs = judge.add_subparsers(dest='judge_command')
    leaf(judge_subs, 'demo', cmd_judge_demo, 'judge demo')
    leaf(subs, 'demo', cmd_demo, 'demo')

    serve_parser = leaf(subs, 'serve', cmd_serve, 'serve')
    serve_parser.add_argument('--port', type=int, default=18765)
    serve_parser.add_argument('--headless', action='store_true')
    serve_parser.add_argument('--local-meta', action='store_true',
                              help='Use the pinned local Llama 3.2 3B Meta model (Ollama 127.0.0.1:11437); no cloud fallback')

    page = leaf(subs, 'install-page', cmd_install_page, 'install-page')
    page.add_argument('--minutes', type=int, default=30, help='closes by itself after this many minutes (1-120)')
    page.add_argument('--port', type=int, default=8790, help='preferred port (another free port is used if taken)')
    page.add_argument('--ip', help='LAN address to listen on (default: this PC\'s private address)')
    page.add_argument('--no-agent', action='store_true', help='warn visitors that this PC does not accept agents yet')

    agent = subs.add_parser('agent')
    agent_subs = agent.add_subparsers(dest='agent_command')
    agent_start = leaf(agent_subs, 'start', cmd_agent_start, 'agent start')
    agent_start.add_argument('--port', type=int, default=9876)
    return parser


_PARSER = None


def main(argv=None):
    # Build the ~150-leaf parser tree once per process: argparse parsers are reusable across
    # parse_args calls (append actions copy their defaults), and in-process callers invoke
    # main() repeatedly (each rebuild cost ~0.05 s).
    global _PARSER
    if _PARSER is None:
        _PARSER = build_parser()
    parser = _PARSER
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return int(e.code or 0)
    if getattr(args, 'version', False) and not getattr(args, 'command', None):
        emit(args, 'version', True, cmd_version(args))
        return 0
    func = getattr(args, 'func', None)
    if func is None:
        parser.print_help(sys.stderr)
        return EXIT['args']
    command = getattr(args, 'command_name', getattr(args, 'command', ''))
    try:
        data = func(args)
    except CliError as e:
        return fail(args, command, e)
    except BrokenPipeError:
        return EXIT['cancelled']
    except Exception as e:  # never a traceback on stdout; JSON stays pure
        if getattr(args, 'verbose', False):
            import traceback
            traceback.print_exc()
        emit(args, command, False, {}, {'code': 'INTERNAL', 'message': '%s: %s'
                                                        % (type(e).__name__, e)})
        return EXIT['internal']
    emit(args, command, True, data)
    return 0


if __name__ == '__main__':
    sys.exit(main())
