# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 the OpenBridge author. Licensed under the Apache License, Version 2.0
# (LICENSES/Apache-2.0.txt). Standalone partner SDK — zero imports from AGPL OpenBridge core.
"""Out-of-process Partner Adapter Contract v1 (JSON-RPC 2.0 over stdio).

Standard library only; zero imports from AGPL OpenBridge core (`src.fabric.*`, etc.).
"""
from abc import ABC, abstractmethod
import copy
import json
import subprocess
import sys
import uuid

CONTRACT_VERSION = '1.0'
JSONRPC_VERSION = '2.0'
MAX_LINE_BYTES = 1048576

CONTRACT_METHODS = (
    'describe_capabilities',
    'get_state',
    'execute_action',
    'undo_action',
    'health_check',
)

# Standard JSON-RPC 2.0 error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

# Adapter Contract v1 server error codes
ERR_BLOCKED = -32001
ERR_UNAVAILABLE = -32002
ERR_UNDO_EMPTY = -32003
ERR_ACTION_FAILED = -32004


class AdapterContractError(Exception):
    """Base error raised across the out-of-process JSON-RPC 2.0 adapter contract."""

    def __init__(self, message, code=ERR_ACTION_FAILED, data=None):
        super().__init__(message)
        self.message = str(message)
        self.code = int(code)
        self.data = data


class AdapterBlockedError(AdapterContractError):
    """Action refused by allowlist or policy before side effects."""

    def __init__(self, message, data=None):
        super().__init__(message, code=ERR_BLOCKED, data=data)


class AdapterUnavailableError(AdapterContractError):
    """Adapter process or underlying device is unavailable."""

    def __init__(self, message, data=None):
        super().__init__(message, code=ERR_UNAVAILABLE, data=data)


class AdapterUndoError(AdapterContractError):
    """Nothing to undo or undo token not found."""

    def __init__(self, message, data=None):
        super().__init__(message, code=ERR_UNDO_EMPTY, data=data)


def _error_from_rpc(err):
    code = err.get('code', ERR_ACTION_FAILED) if isinstance(err, dict) else ERR_ACTION_FAILED
    msg = err.get('message', 'adapter error') if isinstance(err, dict) else str(err)
    data = err.get('data') if isinstance(err, dict) else None
    if code == ERR_BLOCKED:
        return AdapterBlockedError(msg, data=data)
    if code == ERR_UNAVAILABLE:
        return AdapterUnavailableError(msg, data=data)
    if code == ERR_UNDO_EMPTY:
        return AdapterUndoError(msg, data=data)
    return AdapterContractError(msg, code=code, data=data)


class PartnerAdapter(ABC):
    """Contract v1 interface implemented by out-of-process partner adapters."""

    @abstractmethod
    def describe_capabilities(self):
        """Return dict with contract_version, read, writable, commands, and policy."""

    @abstractmethod
    def get_state(self):
        """Return dict mapping readable field names to their current scalar values."""

    @abstractmethod
    def execute_action(self, action, params=None, idempotency_key=None):
        """Execute a reversible setting write (`params={'value': v}`) or momentary command."""

    @abstractmethod
    def undo_action(self, undo_id=None, setting=None):
        """Undo the latest reversible write (LIFO stack) or a specific setting/undo_id."""

    def health_check(self):
        """Return adapter liveness dict (`status` in ok|degraded|unavailable)."""
        return {'status': 'ok', 'contract_version': CONTRACT_VERSION}


def _rpc_error(req_id, code, message, data=None):
    err = {'code': int(code), 'message': str(message)}
    if data is not None:
        err['data'] = data
    return {'jsonrpc': JSONRPC_VERSION, 'id': req_id, 'error': err}


def dispatch_jsonrpc(adapter, message):
    """Dispatch one JSON-RPC 2.0 request (str, bytes, or dict) against `adapter`."""
    if isinstance(message, (bytes, bytearray)):
        try:
            message = message.decode('utf-8')
        except UnicodeDecodeError as exc:
            return _rpc_error(None, PARSE_ERROR, 'invalid UTF-8: %s' % exc)
    if isinstance(message, str):
        try:
            req = json.loads(message)
        except json.JSONDecodeError as exc:
            return _rpc_error(None, PARSE_ERROR, 'parse error: %s' % exc.msg)
    else:
        req = message

    if not isinstance(req, dict):
        return _rpc_error(None, INVALID_REQUEST, 'request must be a JSON object')

    has_id = 'id' in req
    req_id = req.get('id')
    if req.get('jsonrpc') != JSONRPC_VERSION or not isinstance(req.get('method'), str):
        return _rpc_error(req_id, INVALID_REQUEST, 'invalid JSON-RPC 2.0 request')

    method = req['method']
    if method not in CONTRACT_METHODS:
        return None if not has_id else _rpc_error(req_id, METHOD_NOT_FOUND, 'method not found: %s' % method)

    params = req.get('params')
    if params is not None and not isinstance(params, dict):
        return None if not has_id else _rpc_error(req_id, INVALID_PARAMS, 'params must be a JSON object')

    fn = getattr(adapter, method, None)
    if not callable(fn):
        return None if not has_id else _rpc_error(req_id, METHOD_NOT_FOUND, 'adapter does not implement %s' % method)

    try:
        result = fn(**(params or {}))
    except TypeError as exc:
        return None if not has_id else _rpc_error(req_id, INVALID_PARAMS, str(exc))
    except AdapterContractError as exc:
        return None if not has_id else _rpc_error(req_id, exc.code, exc.message, exc.data)
    except PermissionError as exc:
        return None if not has_id else _rpc_error(req_id, ERR_BLOCKED, str(exc))
    except (ValueError, KeyError) as exc:
        return None if not has_id else _rpc_error(req_id, INVALID_PARAMS, str(exc))
    except Exception as exc:
        return None if not has_id else _rpc_error(req_id, INTERNAL_ERROR, '%s: %s' % (type(exc).__name__, exc))

    if not has_id:
        return None
    return {'jsonrpc': JSONRPC_VERSION, 'id': req_id, 'result': result}


def serve_adapter_stdio(adapter, stdin=None, stdout=None):
    """Serve `adapter` over newline-delimited JSON-RPC 2.0 on stdio. Returns handled count."""
    inp = stdin if stdin is not None else sys.stdin
    out = stdout if stdout is not None else sys.stdout
    handled = 0
    for line in inp:
        if not line or not line.strip():
            continue
        if len(line.encode('utf-8')) > MAX_LINE_BYTES:
            resp = _rpc_error(None, INVALID_REQUEST, 'request exceeds %d bytes' % MAX_LINE_BYTES)
        else:
            resp = dispatch_jsonrpc(adapter, line)
        handled += 1
        if resp is not None:
            out.write(json.dumps(resp, separators=(',', ':')) + '\n')
            out.flush()
    return handled


class OutOfProcessAdapterHost:
    """JSON-RPC 2.0 stdio host for an out-of-process partner adapter.

    Supports launching a subprocess (`command=[...]`), communicating over injected text streams
    (`stdin=writer, stdout=reader`), or a synchronous line transport (`transport=fn`) for tests.
    """

    def __init__(self, command=None, *, stdin=None, stdout=None, env=None, cwd=None, timeout=5.0, transport=None):
        self._command = list(command) if command is not None else None
        self._proc = None
        self._writer = stdin
        self._reader = stdout
        self._env = env
        self._cwd = cwd
        self._timeout = timeout
        self._transport = transport
        self._next_id = 0

    def start(self):
        if self._command is not None and self._proc is None:
            self._proc = subprocess.Popen(
                self._command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding='utf-8',
                bufsize=1,
                env=self._env,
                cwd=self._cwd,
            )
            self._writer = self._proc.stdin
            self._reader = self._proc.stdout
        return self

    def close(self):
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                if proc.stdin:
                    proc.stdin.close()
            except OSError:
                pass
            try:
                proc.wait(timeout=self._timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=1.0)
            for stream in (proc.stdout, proc.stderr):
                try:
                    if stream:
                        stream.close()
                except OSError:
                    pass
            self._writer = None
            self._reader = None

    def __enter__(self):
        return self.start()

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def call(self, method, params=None):
        if method not in CONTRACT_METHODS:
            raise AdapterContractError('unsupported contract method: %s' % method, code=METHOD_NOT_FOUND)
        if self._command is not None and self._proc is None and self._transport is None:
            self.start()
        self._next_id += 1
        req_id = self._next_id
        payload = {'jsonrpc': JSONRPC_VERSION, 'id': req_id, 'method': method}
        if params is not None:
            payload['params'] = params
        wire = json.dumps(payload, separators=(',', ':')) + '\n'

        if self._transport is not None:
            raw = self._transport(wire)
        else:
            if self._writer is None or self._reader is None:
                raise AdapterUnavailableError('adapter host is not connected')
            try:
                self._writer.write(wire)
                self._writer.flush()
                raw = self._reader.readline(MAX_LINE_BYTES + 1)
            except OSError as exc:
                raise AdapterUnavailableError('adapter stdio I/O error: %s' % exc) from exc

        if not raw:
            raise AdapterUnavailableError('adapter closed stdout before replying')
        if len(raw.encode('utf-8')) > MAX_LINE_BYTES:
            raise AdapterContractError('adapter response exceeds %d bytes' % MAX_LINE_BYTES)
        try:
            resp = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise AdapterContractError('invalid JSON from adapter: %s' % exc.msg, code=PARSE_ERROR) from exc
        if not isinstance(resp, dict) or resp.get('jsonrpc') != JSONRPC_VERSION:
            raise AdapterContractError('invalid JSON-RPC 2.0 response envelope')
        if resp.get('id') != req_id:
            raise AdapterContractError('mismatched JSON-RPC response id: %r != %r' % (resp.get('id'), req_id))
        if 'error' in resp:
            raise _error_from_rpc(resp['error'])
        return resp.get('result')

    def describe_capabilities(self):
        return self.call('describe_capabilities')

    def get_state(self):
        return self.call('get_state')

    def execute_action(self, action, params=None, idempotency_key=None):
        rpc_params = {'action': action}
        if params is not None:
            rpc_params['params'] = params
        if idempotency_key is not None:
            rpc_params['idempotency_key'] = idempotency_key
        return self.call('execute_action', rpc_params)

    def undo_action(self, undo_id=None, setting=None):
        rpc_params = {}
        if undo_id is not None:
            rpc_params['undo_id'] = undo_id
        if setting is not None:
            rpc_params['setting'] = setting
        return self.call('undo_action', rpc_params or None)

    def health_check(self):
        return self.call('health_check')


def _candidate_values(spec):
    if isinstance(spec, dict) and 'min' in spec and 'max' in spec:
        lo, hi = spec['min'], spec['max']
        vals = [lo]
        if hi - lo >= 2:
            vals.append(lo + (hi - lo) // 2)
        if hi != lo:
            vals.append(hi)
        return vals
    if isinstance(spec, range):
        if not spec:
            return []
        vals = [spec.start]
        if len(spec) >= 3:
            vals.append(spec[len(spec) // 2])
        if spec[-1] != spec.start:
            vals.append(spec[-1])
        return vals
    if isinstance(spec, (list, tuple)):
        return list(spec)
    return []


def _invalid_value(spec):
    if isinstance(spec, dict) and 'max' in spec:
        return spec['max'] + 999999
    if isinstance(spec, range):
        return spec.stop + 999999
    return '__certify_not_allowed__'


def _pick_writable_target(caps, state):
    writable = caps.get('writable') if isinstance(caps, dict) else None
    if not isinstance(writable, dict):
        return None
    for name, spec in sorted(writable.items()):
        if name not in state:
            continue
        cur = state[name]
        vals = _candidate_values(spec)
        others = [v for v in vals if v != cur]
        if others:
            v1 = others[0]
            v2 = others[1] if len(others) >= 2 else cur
            return name, cur, v1, v2, spec
    return None


def certify_adapter(adapter):
    """Run the Contract v1 compliance suite against an in-process or OutOfProcessAdapterHost adapter.

    Checks: capabilities, health_check, get_state, read_back, idempotence, undo_stack, error_handling.
    """
    checks = {}
    failures = []

    def record(name, ok, detail):
        checks[name] = {'passed': bool(ok), 'detail': detail}
        if not ok:
            failures.append('%s: %s' % (name, detail))

    caps = {}
    try:
        caps = adapter.describe_capabilities()
        ok = (
            isinstance(caps, dict)
            and str(caps.get('contract_version', '')).startswith('1')
            and isinstance(caps.get('read', {}), dict)
            and isinstance(caps.get('writable', {}), dict)
        )
        record('capabilities', ok, 'contract %s' % caps.get('contract_version') if ok else 'invalid capabilities payload')
    except Exception as exc:
        record('capabilities', False, '%s: %s' % (type(exc).__name__, exc))

    try:
        hc = adapter.health_check()
        ok = isinstance(hc, dict) and hc.get('status') in ('ok', 'degraded', 'unavailable')
        record('health_check', ok, 'status=%s' % hc.get('status') if ok else 'invalid health_check payload')
    except Exception as exc:
        record('health_check', False, '%s: %s' % (type(exc).__name__, exc))

    state = {}
    try:
        state = adapter.get_state()
        read_keys = set(caps.get('read', {})) if isinstance(caps, dict) else set()
        missing = sorted(read_keys - set(state)) if isinstance(state, dict) else ['non-dict state']
        ok = isinstance(state, dict) and not missing
        record('get_state', ok, '%d fields' % len(state) if ok else 'missing fields: %s' % ', '.join(missing))
    except Exception as exc:
        record('get_state', False, '%s: %s' % (type(exc).__name__, exc))

    picked = _pick_writable_target(caps, state) if isinstance(state, dict) else None

    if picked is None:
        record('read_back', True, 'skipped (no writable setting)')
        record('idempotence', True, 'skipped (no writable setting)')
        record('undo_stack', True, 'skipped (no writable setting)')
    else:
        setting, initial, v1, v2, spec = picked

        # 1. Read-back verification + single undo restore
        try:
            r = adapter.execute_action(setting, {'value': v1})
            live = adapter.get_state().get(setting)
            rb_ok = (
                isinstance(r, dict)
                and r.get('verified') is True
                and r.get('before') == initial
                and r.get('after') == v1
                and r.get('reversible') is True
                and live == v1
            )
            u = adapter.undo_action(setting=setting)
            restored = adapter.get_state().get(setting)
            ok = rb_ok and isinstance(u, dict) and u.get('exact') is True and restored == initial
            record('read_back', ok, 'verified %s %r -> %r -> %r' % (setting, initial, v1, restored) if ok else 'read-back or restore mismatch')
        except Exception as exc:
            record('read_back', False, '%s: %s' % (type(exc).__name__, exc))

        # 2. Idempotence (duplicate idempotency_key must not double-mutate or duplicate undo entry)
        try:
            idem_key = 'cert-idem-' + uuid.uuid4().hex[:12]
            r1 = adapter.execute_action(setting, {'value': v1}, idempotency_key=idem_key)
            r2 = adapter.execute_action(setting, {'value': v1}, idempotency_key=idem_key)
            same = (
                isinstance(r1, dict)
                and isinstance(r2, dict)
                and r1.get('after') == v1
                and r2.get('after') == v1
                and adapter.get_state().get(setting) == v1
            )
            u = adapter.undo_action(setting=setting)
            restored = adapter.get_state().get(setting)
            extra_rejected = False
            try:
                adapter.undo_action(setting=setting)
            except (AdapterContractError, PermissionError, ValueError):
                extra_rejected = True
            ok = same and isinstance(u, dict) and u.get('exact') is True and restored == initial and extra_rejected
            record('idempotence', ok, 'idempotency_key deduplicated' if ok else 'duplicate key mutated state or undo stack')
        except Exception as exc:
            record('idempotence', False, '%s: %s' % (type(exc).__name__, exc))

        # 3. Stacked Undo (two consecutive writes -> two LIFO undos -> empty stack error)
        try:
            r1 = adapter.execute_action(setting, {'value': v1})
            r2 = adapter.execute_action(setting, {'value': v2})
            s_after = adapter.get_state().get(setting)
            u1 = adapter.undo_action(setting=setting)
            s_mid = adapter.get_state().get(setting)
            u2 = adapter.undo_action(setting=setting)
            s_end = adapter.get_state().get(setting)
            empty_rejected = False
            try:
                adapter.undo_action(setting=setting)
            except (AdapterContractError, PermissionError, ValueError):
                empty_rejected = True
            ok = (
                isinstance(r1, dict) and r1.get('verified') is True
                and isinstance(r2, dict) and r2.get('verified') is True
                and s_after == v2
                and isinstance(u1, dict) and u1.get('exact') is True and u1.get('restored') == v1 and s_mid == v1
                and isinstance(u2, dict) and u2.get('exact') is True and u2.get('restored') == initial and s_end == initial
                and empty_rejected
            )
            record('undo_stack', ok, 'LIFO 2-level undo verified' if ok else 'undo stack order or empty-check failed')
        except Exception as exc:
            record('undo_stack', False, '%s: %s' % (type(exc).__name__, exc))

    # 4. Error handling (unknown action, invalid value, policy refusal; state must stay untouched)
    try:
        before_err = copy.deepcopy(adapter.get_state())
        err_issues = []

        try:
            adapter.execute_action('__certify_unknown_action__', {'value': 1})
            err_issues.append('unknown action was accepted')
        except (AdapterContractError, PermissionError, ValueError):
            pass

        if picked is not None:
            setting, _, _, _, spec = picked
            try:
                adapter.execute_action(setting, {'value': _invalid_value(spec)})
                err_issues.append('invalid value was accepted for %s' % setting)
            except (AdapterContractError, PermissionError, ValueError):
                pass

        policy = caps.get('policy') if isinstance(caps, dict) else None
        if isinstance(policy, dict) and policy:
            pol_key = next(iter(policy))
            try:
                adapter.execute_action(pol_key, {'value': 'x'})
                err_issues.append('policy-refused action %s was accepted' % pol_key)
            except (AdapterContractError, PermissionError, ValueError):
                pass

        after_err = adapter.get_state()
        if after_err != before_err:
            err_issues.append('state mutated on rejected actions')
        record('error_handling', not err_issues, 'all invalid actions rejected cleanly' if not err_issues else '; '.join(err_issues))
    except Exception as exc:
        record('error_handling', False, '%s: %s' % (type(exc).__name__, exc))

    return {
        'passed': not failures,
        'contract_version': CONTRACT_VERSION,
        'checks': checks,
        'failures': failures,
    }
