"""§7 multi-device orchestration: dependency-aware workflow runtime.

A workflow is a DAG of steps dispatched through the REAL Router
(skill_routes -> arm -> invoke), never a parallel command system. Steps in
one level run in parallel; levels run in order. Conditions, approvals,
timeouts, cancellation, partial failure and durable per-step receipts are
all first-class. Retrying a workflow id never dispatches twice: step
invocation ids are deterministic (wf-<workflow>-<step>) and terminal
records are returned as-is.
"""
import concurrent.futures
import copy
import inspect
import math
import re
import threading
import time
from datetime import datetime, timezone

MAX_STEPS = 32
MAX_WORKERS = 4
DEFAULT_TIMEOUT_S = 120
MAX_DELAY_S = 600
MAX_JOURNAL = 32
SCOPES = ('household', 'personal')
TERMINAL = ('done', 'partial', 'failed', 'cancelled')

_ID = re.compile(r'[A-Za-z0-9_-]{1,64}')
_PRINCIPAL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:@-]{0,63}')

# §14: one in-process lock per workflow id. Concurrent run/approve/cancel for
# the same id serialize; the store stays the source of truth (terminal records
# short-circuit inside the lock), so lock churn can never double-dispatch.
_RUN_LOCKS = {}
_CANCEL_EVENTS = {}
_RUN_LOCKS_GUARD = threading.Lock()


def _lock_for(workflow_id):
    with _RUN_LOCKS_GUARD:
        return _RUN_LOCKS.setdefault(workflow_id, threading.Lock())


def _cancel_event_for(workflow_id):
    with _RUN_LOCKS_GUARD:
        return _CANCEL_EVENTS.setdefault(workflow_id, threading.Event())


def _release_lock(workflow_id, store):
    with _RUN_LOCKS_GUARD:
        try:
            terminal = (store.get(workflow_id) or {}).get('status') in TERMINAL
        except Exception:
            terminal = False
        if terminal:
            _RUN_LOCKS.pop(workflow_id, None)
            _CANCEL_EVENTS.pop(workflow_id, None)


class WorkflowError(ValueError):
    def __init__(self, message, code='WORKFLOW_ERROR', status=400):
        super().__init__(message)
        self.code = code
        self.status = status


class WorkflowPermissionError(WorkflowError):
    def __init__(self, message, code='SCOPE_MISMATCH', status=403):
        super().__init__(message, code=code, status=status)


def _valid_principal(value):
    return isinstance(value, str) and bool(_PRINCIPAL.fullmatch(value))


def _resolve_caller(actor, principal):
    if principal is not None:
        if actor != 'owner' and principal != actor:
            raise WorkflowPermissionError('conflicting actor and principal', code='SCOPE_MISMATCH', status=403)
        caller = principal
    else:
        caller = actor
    if not _valid_principal(caller):
        raise WorkflowPermissionError(f'invalid principal {caller!r}', code='FORBIDDEN', status=403)
    return caller


def _check_record_access(record, caller):
    if record.get('scope') == 'personal':
        rec_owner = record.get('owner') or record.get('principal') or 'owner'
        if caller != rec_owner:
            raise WorkflowPermissionError(
                f'personal workflow owned by {rec_owner!r} cannot be accessed by {caller!r}',
                code='SCOPE_MISMATCH', status=403)


def _iso(ts=None):
    return datetime.fromtimestamp(ts if ts is not None else time.time(),
                                  timezone.utc).isoformat()


def _elapsed_ms_since(iso_str):
    if not iso_str:
        return 0
    try:
        started = datetime.fromisoformat(iso_str).timestamp()
        return max(0, int(round((time.time() - started) * 1000)))
    except (ValueError, TypeError):
        return 0


def _resolve_path(doc, path):
    cur = doc
    for part in path.split('.'):
        if not isinstance(cur, dict) or part not in cur:
            raise KeyError(path)
        cur = cur[part]
    return cur


def _refs_in(node, found):
    if isinstance(node, dict):
        if set(node) == {'$ref'} and isinstance(node['$ref'], str):
            found.append(node['$ref'])
        else:
            for v in node.values():
                _refs_in(v, found)
    elif isinstance(node, list):
        for v in node:
            _refs_in(v, found)


def _parse_delay_seconds(s, sid, is_delay_action):
    has_ds = 'delay_seconds' in s and s['delay_seconds'] is not None
    has_d = 'delay' in s and s['delay'] is not None
    params = s.get('params')
    p_val = None
    if is_delay_action and isinstance(params, dict):
        for key in ('delay_seconds', 'seconds', 'delay'):
            if key in params and params[key] is not None:
                p_val = params[key]
                break
    if has_ds and has_d and s['delay_seconds'] != s['delay']:
        raise WorkflowError(f'conflicting delay and delay_seconds for step {sid!r}')
    raw = s['delay_seconds'] if has_ds else (s['delay'] if has_d else p_val)
    if raw is None:
        if is_delay_action:
            raise WorkflowError(f'delay step {sid!r} requires delay_seconds')
        return None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw):
        raise WorkflowError(f'invalid delay_seconds for step {sid!r}: must be a finite number')
    val = float(raw)
    if val < 0 or val > MAX_DELAY_S:
        raise WorkflowError(f'invalid delay_seconds for step {sid!r}: must be 0..{MAX_DELAY_S}')
    return val


def validate_workflow(body):
    """Validate a workflow body into {levels, steps, scope, owner}. Raises WorkflowError."""
    skills = None
    if not isinstance(body, dict):
        raise WorkflowError('workflow body must be an object')
    if body.get('consent') is not True:
        raise WorkflowError('consent: true is required to run a workflow')
    scope = body.get('scope', 'household')
    if scope not in SCOPES:
        raise WorkflowError(f'invalid scope {scope!r}; must be household or personal')
    owner = body.get('owner')
    if owner is not None and not _valid_principal(owner):
        raise WorkflowError(f'invalid owner {owner!r}')
    raw = body.get('steps')
    if not isinstance(raw, list) or not raw or len(raw) > MAX_STEPS:
        raise WorkflowError(f'steps must be 1..{MAX_STEPS} items')
    steps = {}
    for s in raw:
        if not isinstance(s, dict):
            raise WorkflowError('each step must be an object')
        sid = s.get('id')
        if not isinstance(sid, str) or not _ID.fullmatch(sid) or sid in steps:
            raise WorkflowError(f'invalid or duplicate step id {sid!r}')
        action = s.get('action')
        if action is not None and action != 'delay':
            raise WorkflowError(f'unknown action {action!r} for step {sid!r}')
        skill = s.get('skill_id')
        if action == 'delay' and skill not in (None, 'delay'):
            raise WorkflowError(f'step {sid!r} cannot combine action delay with skill_id {skill!r}')
        is_pure_delay = (action == 'delay' or skill == 'delay' or
                         (skill is None and ('delay_seconds' in s or 'delay' in s)))
        params = s.get('params') or {}
        if not isinstance(params, dict):
            raise WorkflowError(f'invalid params for step {sid!r}')
        delay_seconds = _parse_delay_seconds(s, sid, is_pure_delay)
        if is_pure_delay:
            target = s.get('target', 'fabric')
            if not isinstance(target, str) or not target or len(target) > 64:
                raise WorkflowError(f'invalid target for step {sid!r}')
        else:
            if skills is None:
                from ..runtime.routing import SKILLS as skills
            if skill not in skills:
                raise WorkflowError(f'unknown skill {skill!r}')
            target = s.get('target')
            if not isinstance(target, str) or not target or len(target) > 64:
                raise WorkflowError(f'invalid target for step {sid!r}')
            if skills[skill]['targeted'] == (target == 'fabric'):
                raise WorkflowError(
                    f"step {sid!r}: untargeted skills take target 'fabric', targeted skills take a device key")
        needs = s.get('needs') or []
        if not isinstance(needs, list) or any(n == sid or not isinstance(n, str) for n in needs):
            raise WorkflowError(f'invalid needs for step {sid!r}')
        when = s.get('when')
        if when is not None and (not isinstance(when, dict) or
                                 not isinstance(when.get('step'), str) or
                                 not isinstance(when.get('path'), str) or
                                 'equals' not in when):
            raise WorkflowError(f'invalid when for step {sid!r}')
        timeout = s.get('timeout_s', DEFAULT_TIMEOUT_S)
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) \
                or not math.isfinite(timeout) or not 0 < timeout <= 600:
            raise WorkflowError(f'invalid timeout_s for step {sid!r}')
        on_fail = s.get('on_fail', 'fail')
        if on_fail not in ('fail', 'continue'):
            raise WorkflowError(f'invalid on_fail for step {sid!r}')
        step = {'id': sid, 'skill_id': 'delay' if is_pure_delay else skill, 'target': target,
                'params': copy.deepcopy(params), 'needs': list(needs),
                'when': copy.deepcopy(when) if when else None,
                'approval': s.get('approval') is True,
                'timeout_s': timeout, 'on_fail': on_fail}
        if is_pure_delay:
            step['kind'] = 'delay'
        if delay_seconds is not None:
            step['delay_seconds'] = delay_seconds
        # Composer evidence (section 4.3): carried through so _dispatch can
        # re-resolve and refuse on drift or expiry. Absent on hand-built bodies.
        for key in ('route_id', 'route_evidence', 'selection_rule', 'idempotency_key'):
            if s.get(key) is not None:
                if not isinstance(s[key], str):
                    raise WorkflowError(f'invalid {key} for step {sid!r}')
                step[key] = s[key]
        for key in ('composed_at', 'expires_at'):
            if s.get(key) is not None:
                if not isinstance(s[key], (int, float)) or isinstance(s[key], bool):
                    raise WorkflowError(f'invalid {key} for step {sid!r}')
                step[key] = s[key]
        steps[sid] = step
    for sid, s in steps.items():
        for n in s['needs']:
            if n not in steps:
                raise WorkflowError(f'step {sid!r} needs unknown step {n!r}')
    # Kahn topological levels (input order kept inside a level).
    done, levels, order = set(), [], {}
    remaining = {sid: set(s['needs']) for sid, s in steps.items()}
    while remaining:
        ready = [sid for sid in steps if sid in remaining and remaining[sid] <= done]
        if not ready:
            raise WorkflowError('dependency cycle detected')
        for sid in ready:
            order[sid] = len(levels)
            del remaining[sid]
        done.update(ready)
        levels.append([steps[sid] for sid in ready])
    # Refs and conditions may only point backwards in topological order.
    for sid, s in steps.items():
        refs = []
        _refs_in(s['params'], refs)
        for r in refs:
            head = r.split('.')[0]
            if head not in steps or order[head] >= order[sid]:
                raise WorkflowError(f'step {sid!r} has invalid $ref {r!r}')
        if s['when'] is not None:
            w = s['when']['step']
            if w not in steps or order[w] >= order[sid]:
                raise WorkflowError(f'step {sid!r} has invalid when.step {w!r}')
    return {'levels': levels, 'steps': steps, 'scope': scope, 'owner': owner}


class MemoryStore:
    def __init__(self):
        self._d = {}
        self._lock = threading.Lock()

    def get(self, workflow_id):
        with self._lock:
            return copy.deepcopy(self._d.get(workflow_id))

    def save(self, record):
        with self._lock:
            cur = self._d.get(record['workflow_id'])
            if cur is not None and cur.get('status') in TERMINAL and record.get('status') != cur.get('status'):
                return
            self._d[record['workflow_id']] = copy.deepcopy(record)

    def claim_running(self, record):
        """Atomically store a running record iff absent; return the existing record or None if created."""
        with self._lock:
            cur = self._d.get(record['workflow_id'])
            if cur is not None:
                return copy.deepcopy(cur)
            self._d[record['workflow_id']] = copy.deepcopy(record)
            return None

    def claim_approval(self, workflow_id, step_id):
        """Atomically transition a WAITING step to approved/running; False if already transitioned (R-1/F-14)."""
        with self._lock:
            cur = self._d.get(workflow_id)
            if cur is None or cur.get('status') != 'waiting_approval' or cur.get('cancel_requested'):
                return False
            states = {s['id']: s for s in cur.get('steps', [])}
            st = states.get(step_id)
            if st is None or st.get('state') != 'WAITING':
                return False
            st['approved'] = True
            st['state'] = 'QUEUED'
            cur['status'] = 'running'
            return True


def _evict(wfs):
    while len(wfs) > MAX_JOURNAL:
        victim = next((k for k in wfs if wfs[k].get('status') in TERMINAL), None)
        if victim is None:
            break
        del wfs[victim]


class StateStoreJournal:
    """Durable journal: records live under the state file's 'workflows' key."""

    def __init__(self, state_store):
        self._s = state_store

    def get(self, workflow_id):
        try:
            d = self._s.load()
        except Exception:
            return None
        rec = (d.get('workflows') or {}).get(workflow_id)
        return copy.deepcopy(rec) if rec else None

    def save(self, record):
        def change(d):
            wfs = d.setdefault('workflows', {})
            cur = wfs.get(record['workflow_id'])
            if cur is not None and cur.get('status') in TERMINAL and record.get('status') != cur.get('status'):
                return  # terminal records are immutable: a racing driver must not clobber them
            wfs[record['workflow_id']] = copy.deepcopy(record)
            _evict(wfs)
        self._s._mutate(change)

    def claim_running(self, record):
        """Atomically store a running record iff absent (cross-process); return the existing record or None if created."""
        seen = []

        def change(d):
            wfs = d.setdefault('workflows', {})
            cur = wfs.get(record['workflow_id'])
            if cur is not None:
                seen.append(copy.deepcopy(cur))
                return
            wfs[record['workflow_id']] = copy.deepcopy(record)
            _evict(wfs)
        self._s._mutate(change)
        return seen[0] if seen else None

    def claim_approval(self, workflow_id, step_id):
        """Atomically transition a WAITING step to approved/running (cross-process); False if already transitioned (R-1/F-14)."""
        won = []

        def change(d):
            wfs = d.setdefault('workflows', {})
            cur = wfs.get(workflow_id)
            if cur is None or cur.get('status') != 'waiting_approval' or cur.get('cancel_requested'):
                return
            states = {s['id']: s for s in cur.get('steps', [])}
            st = states.get(step_id)
            if st is None or st.get('state') != 'WAITING':
                return
            st['approved'] = True
            st['state'] = 'QUEUED'
            cur['status'] = 'running'
            won.append(True)
        self._s._mutate(change)
        return bool(won)


def _substitute(params, receipts):
    def one(node):
        if isinstance(node, dict):
            if set(node) == {'$ref'}:
                head, _, path = node['$ref'].partition('.')
                return _resolve_path(receipts[head], path)
            return {k: one(v) for k, v in node.items()}
        if isinstance(node, list):
            return [one(v) for v in node]
        return node
    return one(copy.deepcopy(params))


def _blocked(errors, step):
    receipt = {'state': 'BLOCKED', 'errors': [errors]}
    if step.get('idempotency_key'):
        receipt['idempotency_key'] = step['idempotency_key']
    return receipt


def _extra_kwargs(fn, candidates):
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return {}
    return {k: v for k, v in candidates.items() if k in params}


def _sleep_interruptible(delay_s, cancel_ev, step_cancel_ev):
    """Wait up to delay_s without holding any locks; returns (elapsed_s, interrupted_by)."""
    t0 = time.monotonic()
    if delay_s <= 0:
        if cancel_ev.is_set():
            return 0.0, 'cancelled'
        if step_cancel_ev.is_set():
            return 0.0, 'timeout'
        return 0.0, None
    deadline = t0 + delay_s
    while True:
        if cancel_ev.is_set():
            return max(0.0, time.monotonic() - t0), 'cancelled'
        if step_cancel_ev.is_set():
            return max(0.0, time.monotonic() - t0), 'timeout'
        rem = deadline - time.monotonic()
        if rem <= 0:
            return max(0.0, time.monotonic() - t0), None
        if cancel_ev.wait(timeout=min(rem, 0.05)):
            return max(0.0, time.monotonic() - t0), 'cancelled'


def _dispatch(router, step, invocation_id, receipts, actor, scope='household', owner=None):
    params = _substitute(step['params'], receipts)
    target = step['target']
    resolve = getattr(router, 'resolve_target', None)
    if callable(resolve):
        target = resolve(target)
    if step.get('expires_at') is not None and time.time() > step['expires_at']:
        return _blocked('composition expired: re-compose before dispatch', step)
    doc = router.skill_routes(step['skill_id'], target)
    composed_route = step.get('route_id')
    if composed_route:
        live = next((r for r in (doc or {}).get('routes', [])
                     if r.get('route_id') == composed_route), None)
        if live is None or live.get('state') != 'READY':
            return _blocked('route drift: composed route %s is no longer READY' % composed_route, step)
    route_id = doc['selected_route_id']
    prop = {'scope': scope, 'principal': actor, 'owner': owner}
    arm_extra = _extra_kwargs(router.arm, prop)
    arm = router.arm({'skill_id': step['skill_id'], 'target': target,
                      'params': params, 'route_id': route_id, 'consent': True},
                     actor=actor, invocation_id=invocation_id, **arm_extra)
    invoke_extra = _extra_kwargs(router.invoke, prop)
    receipt = router.invoke({'invocation_id': invocation_id,
                             'skill_id': step['skill_id'], 'target': target,
                             'route_id': route_id, 'lease_id': arm['lease_id'],
                             'graph_revision': arm['graph_revision'],
                             'params': params, 'consent': True}, actor=actor, **invoke_extra)
    if isinstance(receipt, dict) and step.get('idempotency_key'):
        receipt = dict(receipt, idempotency_key=step['idempotency_key'])
    return receipt


def _execute_step(router, step, record, receipts, actor, cancel_ev, step_cancel_ev):
    scope = record.get('scope', 'household')
    owner = record.get('owner')
    started_wall = time.time()
    started_mono = time.monotonic()
    meta = {'started_at': _iso(started_wall), 'principal': actor, 'scope': scope}
    delay_s = step.get('delay_seconds')
    if delay_s is not None:
        meta['delay_seconds'] = delay_s
        delayed_s, interrupted = _sleep_interruptible(delay_s, cancel_ev, step_cancel_ev)
        meta['delayed_ms'] = max(0, int(round(delayed_s * 1000)))
        if interrupted == 'cancelled':
            meta['finished_at'] = _iso()
            meta['duration_ms'] = max(0, int(round((time.monotonic() - started_mono) * 1000)))
            receipt = {'state': 'CANCELLED', 'kind': 'delay', 'delay_seconds': delay_s,
                       'delayed_s': round(delayed_s, 6), 'scope': scope, 'principal': actor}
            return receipt, meta
        if interrupted == 'timeout':
            meta['finished_at'] = _iso()
            meta['duration_ms'] = max(0, int(round((time.monotonic() - started_mono) * 1000)))
            receipt = {'state': 'TIMEOUT', 'errors': ['timed out during delay'],
                       'kind': 'delay', 'delay_seconds': delay_s,
                       'delayed_s': round(delayed_s, 6), 'scope': scope, 'principal': actor}
            return receipt, meta
        if step.get('kind') == 'delay':
            meta['finished_at'] = _iso()
            meta['duration_ms'] = max(0, int(round((time.monotonic() - started_mono) * 1000)))
            receipt = {'state': 'EXECUTED', 'kind': 'delay', 'delay_seconds': delay_s,
                       'delayed_s': round(delayed_s, 6), 'scope': scope, 'principal': actor}
            return receipt, meta
    try:
        receipt = _dispatch(router, step, invocation_id(record['workflow_id'], step['id']),
                            receipts, actor, scope=scope, owner=owner)
    finally:
        meta['finished_at'] = _iso()
        meta['duration_ms'] = max(0, int(round((time.monotonic() - started_mono) * 1000)))
    return receipt, meta


def _drive(record, spec, router, store, actor, lock=None, lock_held=None):
    states = {s['id']: s for s in record['steps']}
    receipts = {s['id']: s['receipt'] for s in record['steps'] if s.get('receipt')}
    cancel_ev = _cancel_event_for(record['workflow_id'])
    scope = record.get('scope', 'household')
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        for level in spec['levels']:
            if record.get('cancel_requested') or cancel_ev.is_set():
                record['status'] = 'cancelled'
                break
            # Steps whose needs are all EXECUTED are runnable; anything
            # under a failed/denied/skipped need is SKIPPED, never dropped silently.
            runnable, waiting = [], []
            for step in level:
                st = states[step['id']]
                if st['state'] == 'WAITING':
                    # Re-drive after a sibling approval: still parked, not done.
                    waiting.append(step)
                    continue
                if st['state'] != 'QUEUED':
                    continue
                needs = [states[n]['state'] for n in step['needs']]
                if any(n in ('FAILED', 'TIMEOUT', 'DENIED', 'SKIPPED', 'CANCELLED') for n in needs):
                    st['state'] = 'SKIPPED'
                    st['note'] = 'a prerequisite did not execute'
                elif step['approval'] and not st.get('approved'):
                    st['state'] = 'WAITING'
                    waiting.append(step)
                else:
                    runnable.append(step)
            to_run = []
            for step in runnable:
                if _when_holds(step, states, receipts):
                    to_run.append(step)
                else:
                    states[step['id']]['state'] = 'SKIPPED'
                    states[step['id']]['note'] = 'when condition was false'
            has_delay = any(s.get('delay_seconds') is not None for s in to_run)
            released = False
            if has_delay and lock is not None and lock_held and lock_held[0]:
                store.save(record)
                lock.release()
                lock_held[0] = False
                released = True
            futs = {}
            level_receipts = dict(receipts)
            try:
                for step in to_run:
                    step_cancel_ev = threading.Event()
                    submit_wall = time.time()
                    submit_mono = time.monotonic()
                    fut = pool.submit(_execute_step, router, step, record, level_receipts,
                                      actor, cancel_ev, step_cancel_ev)
                    futs[fut] = (step, step_cancel_ev, submit_wall, submit_mono)
                for fut, (step, step_cancel_ev, submit_wall, submit_mono) in futs.items():
                    st = states[step['id']]
                    rem_timeout = max(0.0, step['timeout_s'] - (time.monotonic() - submit_mono))
                    try:
                        receipt, meta = fut.result(timeout=rem_timeout)
                    except concurrent.futures.TimeoutError:
                        step_cancel_ev.set()
                        fut.cancel()
                        st['state'] = 'TIMEOUT'
                        st['note'] = f'no result after {step["timeout_s"]}s'
                        st['started_at'] = _iso(submit_wall)
                        st['finished_at'] = _iso()
                        st['duration_ms'] = max(0, int(round((time.monotonic() - submit_mono) * 1000)))
                        st['principal'] = actor
                        st['scope'] = scope
                    except Exception as e:  # noqa: BLE001 - step failure is data
                        st['state'] = 'FAILED'
                        st['note'] = f'{type(e).__name__}: {e}'[:300]
                        st['started_at'] = _iso(submit_wall)
                        st['finished_at'] = _iso()
                        st['duration_ms'] = max(0, int(round((time.monotonic() - submit_mono) * 1000)))
                        st['principal'] = actor
                        st['scope'] = scope
                    else:
                        st.update(meta)
                        rstate = receipt.get('state')
                        if rstate in ('EXECUTED', 'VERIFIED', 'REVERTED'):
                            st['state'] = 'EXECUTED'
                        elif rstate == 'EXECUTED_UNVERIFIED':
                            # Ran but verification is pending: ordering follows the
                            # completed action (dependents run), the workflow verdict
                            # caps at 'partial' until the owner reviews.
                            st['state'] = 'UNVERIFIED'
                        elif rstate == 'CANCELLED':
                            st['state'] = 'CANCELLED'
                            st['note'] = 'cancelled during delay'
                        elif rstate in ('TIMEOUT', 'UNKNOWN_TIMEOUT'):
                            st['state'] = 'TIMEOUT'
                        else:
                            st['state'] = 'FAILED'
                        st['receipt'] = receipt
                        receipts[step['id']] = receipt
                        if st['state'] in ('FAILED', 'TIMEOUT'):
                            st['note'] = '; '.join(receipt.get('errors', ()))[:300] or rstate
            finally:
                if released:
                    lock.acquire()
                    lock_held[0] = True
            if released:
                latest = store.get(record['workflow_id'])
                if (latest and latest.get('cancel_requested')) or cancel_ev.is_set():
                    record['cancel_requested'] = True
                    record['status'] = 'cancelled'
                    if latest and latest.get('finished_at'):
                        record['finished_at'] = latest['finished_at']
            store.save(record)
            if record.get('cancel_requested') or cancel_ev.is_set():
                record['status'] = 'cancelled'
                break
            if waiting:
                record['status'] = 'waiting_approval'
                store.save(record)
                return record
    if record['status'] not in TERMINAL:
        record['status'] = _finalize(states, spec)
        record['finished_at'] = _iso()
        record['duration_ms'] = _elapsed_ms_since(record.get('created_at'))
    else:
        if not record.get('finished_at'):
            record['finished_at'] = _iso()
        if 'duration_ms' not in record:
            record['duration_ms'] = _elapsed_ms_since(record.get('created_at'))
    store.save(record)
    return record


def _when_holds(step, states, receipts):
    if step['when'] is None:
        return True
    try:
        return _resolve_path(receipts[step['when']['step']], step['when']['path']) == step['when']['equals']
    except (KeyError, TypeError):
        return False


def invocation_id(workflow_id, step_id):
    """Deterministic Router invocation id (B2 contract: inv- + 32 hex)."""
    import hashlib
    return 'inv-' + hashlib.sha256(f'{workflow_id}\0{step_id}'.encode()).hexdigest()[:32]


def _run_step(router, step, record, receipts, actor):
    return _dispatch(router, step, invocation_id(record['workflow_id'], step['id']),
                     receipts, actor, scope=record.get('scope', 'household'),
                     owner=record.get('owner'))


def _finalize(states, spec):
    if any(s['state'] == 'CANCELLED' for s in states.values()):
        return 'cancelled'
    bad = [s for s in states.values() if s['state'] in ('FAILED', 'TIMEOUT', 'DENIED')]
    if any(s['state'] == 'DENIED' for s in states.values()):
        return 'failed'
    if not bad:
        if any(s['state'] == 'UNVERIFIED' for s in states.values()):
            return 'partial'
        return 'done'
    by_id = spec['steps']
    if all(by_id[s['id']]['on_fail'] == 'continue' for s in bad):
        return 'partial'
    return 'failed'


def run(body, router, store, workflow_id, actor='owner', scope='household', owner=None, principal=None):
    if not isinstance(workflow_id, str) or not _ID.fullmatch(workflow_id):
        raise WorkflowError('invalid workflow id')
    if scope not in SCOPES:
        raise WorkflowError(f'invalid scope {scope!r}; must be household or personal')
    if owner is not None and not _valid_principal(owner):
        raise WorkflowError(f'invalid owner {owner!r}')
    caller = _resolve_caller(actor, principal)
    spec = validate_workflow(body)
    effective_scope = 'personal' if (scope == 'personal' or spec['scope'] == 'personal') else 'household'
    if owner is not None and spec['owner'] is not None and owner != spec['owner']:
        raise WorkflowPermissionError(
            f'owner mismatch: workflow specifies {spec["owner"]!r}, got {owner!r}',
            code='SCOPE_MISMATCH', status=403)
    wf_owner = owner if owner is not None else spec['owner']
    if effective_scope == 'personal':
        if wf_owner is not None:
            if caller != wf_owner:
                raise WorkflowPermissionError(
                    f'personal workflow owned by {wf_owner!r} cannot be executed by {caller!r}',
                    code='SCOPE_MISMATCH', status=403)
        else:
            wf_owner = caller
    lock = _lock_for(workflow_id)
    record = {'workflow_id': workflow_id, 'status': 'running',
              'name': body.get('name', '')[:120],
              'scope': effective_scope, 'owner': wf_owner, 'principal': caller,
              'steps': [{'id': s['id'], 'state': 'QUEUED'} for lvl in spec['levels'] for s in lvl],
              'spec': spec, 'created_at': _iso()}
    lock.acquire()
    held = [True]
    try:
        existing = store.claim_running(record)
        if existing is not None:
            _check_record_access(existing, caller)
            return existing  # terminal, waiting or driving elsewhere: never dispatch twice
        return _drive(record, spec, router, store, caller, lock=lock, lock_held=held)
    finally:
        if held[0]:
            lock.release()
            held[0] = False
        _release_lock(workflow_id, store)


def approve(workflow_id, step_id, allow, router, store, actor='owner', principal=None):
    caller = _resolve_caller(actor, principal)
    lock = _lock_for(workflow_id)
    lock.acquire()
    held = [True]
    try:
        record = store.get(workflow_id)
        if record is None or record['status'] != 'waiting_approval':
            raise WorkflowError('workflow is not waiting for approval')
        _check_record_access(record, caller)
        if record.get('cancel_requested'):
            raise WorkflowError('workflow was cancelled')
        states = {s['id']: s for s in record['steps']}
        if step_id not in states or states[step_id]['state'] != 'WAITING':
            raise WorkflowError('step is not waiting for approval')
        if allow is not True:
            states[step_id]['state'] = 'DENIED'
            record['status'] = 'failed'
            record['finished_at'] = _iso()
            record['duration_ms'] = _elapsed_ms_since(record.get('created_at'))
            # Dependents of a denied step are SKIPPED, never silently dropped.
            spec = record['spec']
            for lvl in spec['levels']:
                for s in lvl:
                    if states[s['id']]['state'] == 'QUEUED' and \
                            any(states[n]['state'] in ('FAILED', 'TIMEOUT', 'DENIED', 'SKIPPED') for n in s['needs']):
                        states[s['id']]['state'] = 'SKIPPED'
                        states[s['id']]['note'] = 'a prerequisite did not execute'
            store.save(record)
            return record
        # Atomic cross-process transition (R-1/F-14, mirrors claim_running):
        # without it, two approvers both drive; the loser's DUPLICATE-failed
        # save can land first and pin stored 'failed' over an executed step.
        if not store.claim_approval(workflow_id, step_id):
            current = store.get(workflow_id)
            if current is not None and current['status'] in TERMINAL:
                _check_record_access(current, caller)
                return current
            raise WorkflowError('workflow is not waiting for approval')
        record = store.get(workflow_id)
        if record is None:
            raise WorkflowError('workflow is not waiting for approval')
        record['principal'] = caller
        return _drive(record, record['spec'], router, store, caller, lock=lock, lock_held=held)
    finally:
        if held[0]:
            lock.release()
            held[0] = False
        _release_lock(workflow_id, store)


def cancel(workflow_id, store, actor='owner', principal=None):
    caller = _resolve_caller(actor, principal)
    ev = _cancel_event_for(workflow_id)
    prev_status = None
    with _lock_for(workflow_id):
        record = store.get(workflow_id)
        if record is None or record['status'] in TERMINAL:
            raise WorkflowError('workflow is not active')
        _check_record_access(record, caller)
        prev_status = record['status']
        record['cancel_requested'] = True
        record['status'] = 'cancelled'
        record['finished_at'] = _iso()
        record['duration_ms'] = _elapsed_ms_since(record.get('created_at'))
        store.save(record)
        ev.set()
    if prev_status == 'waiting_approval':
        _release_lock(workflow_id, store)
    return record
