"""Command Center P0: approve/execute service over resolved intents.

approve() previews without dispatching (B2: read-only skill_routes; direct
primitives: contract + target validation only). execute() requires fresh
consent, re-resolves targets (a revocation between approve and execute blocks),
and dispatches exactly once through the existing Router/Executor. P0 handles
one device per command; groups arrive later.
"""
import inspect
import logging
import re
import threading
import time
import unicodedata

from ..runtime import conversation_context as CC
from ..runtime import intent as I
from ..runtime import skills as S

_log = logging.getLogger(__name__)

_TARGET_FAMILY = {
    'light': 'light', 'plug': 'plug', 'switch': 'plug', 'fan': 'fan',
    'media_player': 'media_player', 'appliance': 'appliance',
    'thermostat': 'thermostat', 'climate': 'thermostat',
    'cover': 'cover', 'lock': 'lock',
    'robot': 'vacuum', 'vacuum': 'vacuum',
    'computer': 'computer', 'pc': 'computer',
    'tv': 'tv', 'relay': 'relay',
    'any': 'any', 'fabric': 'fabric',
}

_ACTION_HINT_FAMILIES = {
    'turn_on': {'light', 'plug', 'fan', 'media_player', 'appliance', 'tv', 'relay', 'computer'},
    'turn_off': {'light', 'plug', 'fan', 'media_player', 'appliance', 'tv', 'relay', 'computer'},
    'power_on': {'light', 'plug', 'fan', 'media_player', 'appliance', 'tv', 'relay', 'computer'},
    'power_off': {'light', 'plug', 'fan', 'media_player', 'appliance', 'tv', 'relay', 'computer'},
    'on': {'light', 'plug', 'fan', 'media_player', 'appliance', 'tv', 'relay', 'computer'},
    'off': {'light', 'plug', 'fan', 'media_player', 'appliance', 'tv', 'relay', 'computer'},
    'toggle': {'light', 'plug', 'fan', 'media_player', 'appliance', 'tv', 'relay'},
    'open': {'cover', 'lock', 'light', 'plug', 'fan', 'media_player', 'appliance', 'tv'},
    'close': {'cover', 'lock', 'light', 'plug', 'fan', 'media_player', 'appliance', 'tv'},
    'stop': {'cover', 'vacuum', 'media_player', 'tv'},
    'pause': {'media_player', 'tv', 'vacuum'},
    'play': {'media_player', 'tv'},
    'resume': {'media_player', 'tv', 'vacuum'},
    'volume': {'media_player', 'tv'},
    'volume_up': {'media_player', 'tv'},
    'volume_down': {'media_player', 'tv'},
    'volume_set': {'media_player', 'tv'},
    'mute': {'media_player', 'tv'},
    'brightness': {'light'},
    'dim': {'light'},
    'color': {'light'},
    'temperature': {'thermostat'},
    'heat': {'thermostat'},
    'cool': {'thermostat'},
    'speed': {'fan'},
    'clean': {'vacuum'},
    'dock': {'vacuum'},
    'empty': {'vacuum'},
    'find': {'vacuum'},
    'charge': {'vacuum'},
    'lock': {'lock'},
    'unlock': {'lock'},
    'wake': {'tv', 'computer'},
    'sleep': {'tv', 'computer'},
}


class CommandError(Exception):
    def __init__(self, status, message, candidates=None):
        super().__init__(message)
        self.status = status
        if candidates is not None:
            self.candidates = list(candidates)


def _fold_text(text):
    nfkd = unicodedata.normalize('NFKD', (text or '').strip().lower())
    return ''.join(c for c in nfkd if not unicodedata.combining(c))


def _device_family(d):
    if not isinstance(d, dict):
        return None
    ha = (d.get('ha_entity') or d.get('entity_id') or '').strip().lower()
    ha_dom = ha.split('.', 1)[0] if '.' in ha else ''
    cat = (d.get('category') or '').strip().lower()
    dom_fam = _TARGET_FAMILY.get(ha_dom)
    cat_fam = _TARGET_FAMILY.get(cat)
    if dom_fam and cat_fam:
        if ha_dom == 'media_player' and cat_fam == 'tv':
            return 'tv'
        if ha_dom == 'switch' and cat_fam in ('plug', 'appliance', 'light', 'fan'):
            return cat_fam
        return dom_fam
    return dom_fam or cat_fam


def _device_matches_targets(d, allowed_targets):
    if not allowed_targets or 'any' in allowed_targets or 'fabric' in allowed_targets:
        return True
    allowed_norm = {str(t).strip().lower() for t in allowed_targets if t}
    allowed_fams = {_TARGET_FAMILY.get(t, t) for t in allowed_norm}
    fam = _device_family(d)
    if fam and fam in allowed_fams:
        return True
    cat = (d.get('category') or '').strip().lower()
    if cat and cat in allowed_norm:
        return True
    ha = (d.get('ha_entity') or d.get('entity_id') or '').strip().lower()
    ha_dom = ha.split('.', 1)[0] if '.' in ha else ''
    if ha_dom and ha_dom in allowed_norm and fam is None:
        return True
    return False


def _room_matches_device(room_ref, d):
    ref_f = _fold_text(room_ref)
    if not ref_f or not isinstance(d, dict):
        return False
    pat = re.compile(r'(?<!\w)%s(?!\w)' % re.escape(ref_f))
    for field in ('room', 'area'):
        val = d.get(field)
        if isinstance(val, str) and val.strip():
            vf = _fold_text(val)
            if vf == ref_f or pat.search(vf):
                return True
    rooms = d.get('rooms')
    if isinstance(rooms, str) and rooms.strip():
        vf = _fold_text(rooms)
        if vf == ref_f or pat.search(vf):
            return True
    elif isinstance(rooms, (list, tuple, set)):
        for val in rooms:
            if isinstance(val, str) and val.strip():
                vf = _fold_text(val)
                if vf == ref_f or pat.search(vf):
                    return True
    for field in ('label', 'name'):
        val = d.get(field)
        if isinstance(val, str) and val.strip() and pat.search(_fold_text(val)):
            return True
    return False


def _device_record(key, dev, skill_id=''):
    d = dev if isinstance(dev, dict) else {}
    if key and not (d.get('device_key') or d.get('key')):
        d = dict(d, key=key)
    rec = CC.extract_device_record(d, skill_id=skill_id or '')
    if isinstance(rec, dict) and key and not rec.get('device_key'):
        rec = dict(rec, device_key=key)
    return rec


def _norm_session_id(session_id):
    if isinstance(session_id, str) and session_id.strip():
        return session_id.strip()
    return CC.DEFAULT_SESSION_ID


def get_context(server, session_id=CC.DEFAULT_SESSION_ID):
    return CC.for_server(server).summary(_norm_session_id(session_id))


def reset_context(server, session_id=CC.DEFAULT_SESSION_ID):
    sid = _norm_session_id(session_id)
    store = CC.for_server(server)
    store.clear(sid)
    return store.summary(sid)


def _actionable(d):
    return bool(d.get('handles') or d.get('endpoints'))


def _via(d):
    return sorted((d.get('handles') or {})) + sorted((d.get('endpoints') or {}))


def _weak_ips(d):
    return sorted(v for k, v in (d.get('weak') or set()) if k == 'ip')


def _id_kinds(d):
    kinds = []
    for i in (d.get('identifiers') or set()):
        kinds.append(getattr(i, 'kind', None) or (i.get('kind') if isinstance(i, dict) else None))
    return sorted(k for k in kinds if k)


def resolve_targets_ex(targets, devices, skill_id=None):
    """Resolve like resolve_targets but also explain duplicate views.

    Returns (keys, trace); trace records every candidate row, which rule
    selected the winner, and why (mega §5: duplicate device cards must
    have a traceable identity explanation)."""
    if isinstance(devices, (list, tuple)):
        devices = {
            str(d.get('key') or d.get('device_key') or d.get('id') or i): d
            for i, d in enumerate(devices) if isinstance(d, dict)
        }
    elif not isinstance(devices, dict):
        devices = {}
    skill = S.get(skill_id) if skill_id else None
    allowed_targets = [x for x in (skill.get('targets') or ()) if x] if isinstance(skill, dict) else []
    filter_by_skill = bool(allowed_targets) and ('fabric' not in allowed_targets) and ('any' not in allowed_targets)

    keys, trace = [], []
    for t in targets or []:
        raw_ref = t.get('ref') or ''
        ref = raw_ref.strip().lower()
        kind = (t.get('kind') or '').strip().lower()
        if not ref:
            raise CommandError(400, 'empty target ref')
        hits = set()
        if kind == 'room':
            hits = {k for k, d in devices.items() if _room_matches_device(raw_ref, d)}
        else:
            for k, d in devices.items():
                if not isinstance(d, dict):
                    continue
                if ref == k.lower() or ref == (d.get('label') or '').strip().lower():
                    hits.add(k)
                elif ref == (d.get('category') or '').strip().lower():
                    hits.add(k)
        if not hits:                                  # the owner's names and aliases ("PC1", "port USB lampe")
            from ..runtime import device_names as _DN
            hits = {k for k, d in devices.items() if isinstance(d, dict) and _DN.ref_matches(raw_ref, d)}
        if not hits:
            raise CommandError(404, f'no authorized device matches {t.get("ref")!r}')
        if filter_by_skill:
            compat = {k for k in hits if _device_matches_targets(devices[k], allowed_targets)}
            if compat:
                hits = compat
            elif kind == 'room':
                untyped = {k for k in hits if _device_family(devices[k]) is None}
                if untyped:
                    hits = untyped
                else:
                    raise CommandError(404, f'no authorized device matches {t.get("ref")!r}')
        rule = 'unique'
        seen = set(hits)
        if len(hits) > 1:
            action = {k for k in hits if _actionable(devices[k])}
            if len(action) == 1:
                hits = action  # duplicate protocol views; only one can dispatch
                rule = 'actionable-tiebreak'
            else:
                err = CommandError(409, f'ambiguous target {t.get("ref")!r}: {len(hits)} devices match')
                err.candidates = [_device_record(k, devices[k], skill_id=skill_id or '') for k in sorted(hits)]
                raise err
        keys.append(next(iter(hits)))
        trace.append({'ref': t.get('ref'), 'rule': rule, 'winner': keys[-1],
                      'candidates': [{'key': k, 'label': devices[k].get('label'),
                                      'category': devices[k].get('category'),
                                      'actionable': _actionable(devices[k]),
                                      'via': _via(devices[k]),
                                      'weak_ips': _weak_ips(devices[k]),
                                      'id_kinds': _id_kinds(devices[k])} for k in sorted(seen)]})
    return keys, trace


def resolve_targets(targets, devices, skill_id=None):
    keys, _ = resolve_targets_ex(targets, devices, skill_id=skill_id)
    return keys


def _devices(server):
    reg = getattr(server, 'fabric_registry', None)
    devs = getattr(reg, 'devices', None)
    if not isinstance(devs, dict):
        raise CommandError(503, 'device registry unavailable (run discovery first)')
    return devs


def _low(server):
    """OpenBridge's own command model, with the pinned general Llama 3.2 3B as fallback."""
    t = getattr(server, 'command_low', None)
    if t is None:
        from ..ai import own_model
        from ..ai.local_meta import MODEL_DIGEST
        from ..runtime import edition
        from ..runtime.nl_router import OllamaIntentTransport, PreferredTransport, TIERS, own_command_model, \
            shared_catalog
        model, endpoint = TIERS['low']
        public = OllamaIntentTransport(model, endpoint, digest=MODEL_DIGEST, timeout=LOW_CHAT_TIMEOUT_S)
        if not edition.own_model_allowed():
            t = server.command_low = public   # demo edition: public Llama 3.2 3B only, never the own model
        else:
            catalog = shared_catalog(own_model.ENDPOINT)
            own, older = own_command_model(timeout=LOW_CHAT_TIMEOUT_S, catalog=catalog)
            # The same pinned public model is usually pulled in the main Ollama; the separate port is often closed.
            main = OllamaIntentTransport(model, own_model.ENDPOINT, digest=MODEL_DIGEST, catalog=catalog,
                                         timeout=LOW_CHAT_TIMEOUT_S)
            t = server.command_low = PreferredTransport(own, PreferredTransport(main, public), older=older)
    return t


def prewarm_low_tier(server):
    """Spawn a background daemon thread to warm up the low-tier local intent model."""
    def _run():
        try:
            t = _low(server)
            if hasattr(t, 'ready') and not t.ready():
                server.command_local_down_until = time.monotonic() + LOCAL_DOWN_S
            elif hasattr(t, 'warmup'):
                t.warmup()
        except Exception:  # noqa: BLE001, S110 - warmup is best-effort
            pass

    thread = threading.Thread(target=_run, name='intent-prewarm', daemon=True)
    thread.start()
    return thread


def _medium(server):
    t = getattr(server, 'command_medium', None)
    if t is None:
        from ..ai.glimmer import GLIMMER_DIGEST
        from ..runtime.nl_router import OllamaIntentTransport, TIERS
        model, endpoint = TIERS['medium']
        t = server.command_medium = OllamaIntentTransport(model, endpoint, digest=GLIMMER_DIGEST)
    return t


def _provider():
    """The owner's active connected AI (src/ai/custom_provider.py), or None."""
    from ..ai import custom_provider
    return custom_provider.active()


def _cloud(server):
    """Transport for the High tier = the owner's connected provider. Rebuilt when it changes.

    A transport injected on the server without an ``entry`` (tests, embedding) is used as-is
    and treated as remote (explicit consent required)."""
    t = getattr(server, 'command_cloud', None)
    if t is not None and getattr(t, 'entry', None) is None:
        return t
    entry = _provider()
    if entry is None:
        server.command_cloud = None
        return None
    t = getattr(server, 'command_cloud', None)
    if t is None or getattr(t, 'entry', None) != entry:
        from ..runtime.nl_router import CustomIntentTransport
        t = server.command_cloud = CustomIntentTransport(entry)
    return t


def _require_consent(consent, enabled, transport):
    """A connected provider that is not on this PC needs explicit consent per request."""
    if not enabled:
        raise CommandError(409, 'the connected AI is disabled by the kill switch')
    if transport is None:
        raise CommandError(409, 'no AI is connected: add one with `openbridge ai add` or in Settings')
    if getattr(transport, 'execution', 'remote') != 'local' and consent is not True:
        raise CommandError(409, 'the connected AI runs outside this PC: explicit consent is required')


def tiers(server):
    from ..ai import custom_provider
    from ..runtime.nl_router import TIERS
    out = {}
    for quality, get in (('low', _low), ('medium', _medium)):
        model, endpoint = TIERS[quality]
        try:
            t = get(server)
            ready = bool(t.ready())
            last = getattr(t, 'last_ok', None)
        except Exception:
            t, ready, last = None, False, None
        out[quality] = {'model': model, 'endpoint': endpoint, 'ready': ready,
                        'ready_error': getattr(t, 'last_ready_error', None) if t is not None else None,
                        'last_inference': 'ok' if last is True else ('failed' if last is False else 'unknown'),
                        'estimate_usd': 0.0}
        pref = getattr(t, 'preferred', None)
        if pref is not None:      # the Low tier: OpenBridge's own model first, the general model as fallback
            try:
                own_ready = bool(pref.ready())
            except Exception:
                own_ready = False
            out[quality].update(model=pref.model_id, endpoint=pref.endpoint, official=True, official_ready=own_ready,
                                fallback={'model': model, 'endpoint': endpoint})
            if not out[quality].get('ready_error'):
                out[quality]['ready_error'] = getattr(pref, 'last_ready_error', None)
    entry = _provider()
    out['high'] = {'model': entry['model'] if entry else None,
                   'endpoint': custom_provider.endpoint(entry) if entry else None,
                   'provider': entry['name'] if entry else None,
                   'kind': entry['kind'] if entry else None,
                   'execution': custom_provider.execution(entry) if entry else None,
                   'configured': entry is not None,
                   'enabled': getattr(server, 'command_cloud_enabled', True) is True,
                   # OpenBridge bills nothing; a hosted provider is paid by its owner directly.
                   'estimate_usd': None}
    return out


def _live_devices(server):
    reg = getattr(server, 'fabric_registry', None)
    devs = getattr(reg, 'devices', None)
    if isinstance(devs, dict) and devs:
        return devs
    snap = getattr(server, 'fabric_snapshot', None)
    if isinstance(snap, dict):
        sdevs = snap.get('devices')
        if isinstance(sdevs, dict) and sdevs:
            return sdevs
        if isinstance(sdevs, (list, tuple)) and sdevs:
            out = {}
            for i, d in enumerate(sdevs):
                if isinstance(d, dict):
                    k = d.get('key') or d.get('device_key') or d.get('id') or str(i)
                    out[str(k)] = d
            return out
    return devs if isinstance(devs, dict) else {}


def _active_records_for_intent(doc, devs):
    if not isinstance(doc, dict) or not devs:
        return []
    skill_id = doc.get('skill_id') or ''
    skill = S.get(skill_id) if skill_id else None
    if isinstance(skill, dict) and skill.get('targets') == ['fabric']:
        return []
    targets = doc.get('targets') or []
    if not targets:
        return []
    try:
        keys, _ = resolve_targets_ex(targets, devs, skill_id=skill_id or None)
        return [_device_record(k, devs[k], skill_id=skill_id) for k in keys if k in devs]
    except CommandError:
        records = []
        seen = set()
        for t in targets:
            ref = (t.get('ref') or '').strip().lower()
            if not ref:
                continue
            for k, d in devs.items():
                if k in seen or not isinstance(d, dict):
                    continue
                if ref == k.lower() or ref == (d.get('label') or '').strip().lower():
                    seen.add(k)
                    records.append(_device_record(k, d, skill_id=skill_id))
        return records


def _compatible_candidates_for_hint(devs, action_hint):
    if not isinstance(devs, dict) or not devs:
        return []
    hint = (action_hint or '').strip().lower() if isinstance(action_hint, str) else ''
    skill = S.get(action_hint) if isinstance(action_hint, str) and action_hint else None
    allowed_targets = None
    allowed_fams = None
    skill_id = ''
    if isinstance(skill, dict) and skill.get('targets'):
        skill_id = skill.get('skill_id') or action_hint
        allowed_targets = [x for x in skill['targets'] if x]
    elif hint in _ACTION_HINT_FAMILIES:
        allowed_fams = _ACTION_HINT_FAMILIES[hint]

    matched, untyped = [], []
    for k, d in devs.items():
        if not isinstance(d, dict):
            continue
        if allowed_targets is not None:
            if _device_matches_targets(d, allowed_targets):
                matched.append(k)
            elif _device_family(d) is None:
                untyped.append(k)
        elif allowed_fams is not None:
            fam = _device_family(d)
            if fam in allowed_fams:
                matched.append(k)
            elif fam is None:
                untyped.append(k)
        else:
            matched.append(k)

    chosen = matched if matched else (untyped if (allowed_targets is None and allowed_fams is None) else untyped)
    chosen.sort(key=lambda k: (0 if _actionable(devs[k]) else 1, (devs[k].get('label') or k).lower(), k))
    return [_device_record(k, devs[k], skill_id=skill_id) for k in chosen[:12]]


def _clarification_intent(text, lang, candidates, skill_id=None, params=None, provenance=None):
    doc = I.new_intent(text, lang)
    labels = []
    for c in candidates or ():
        if isinstance(c, dict):
            lbl = (c.get('label') or c.get('device_key') or '').strip()
            if lbl and lbl not in labels:
                labels.append(lbl)
    if lang == 'fr':
        msg = (f"Quel appareil souhaitez-vous contrôler ? ({', '.join(labels[:6])})"
               if labels else "Quel appareil souhaitez-vous contrôler ? Précisez le nom ou la pièce.")
    else:
        msg = (f"Which device do you mean? ({', '.join(labels[:6])})"
               if labels else "Which device do you mean? Please specify the device name or room.")
    doc['status'] = 'needs_clarification'
    doc['clarifying_question'] = msg[:300]
    doc['outcome'] = msg[:300]
    doc['ambiguities'] = [msg[:300]]
    doc['targets'] = []
    if isinstance(provenance, dict):
        doc['provenance'] = dict(provenance)
    if skill_id and S.get(skill_id) is not None:
        doc['skill_id'] = skill_id
        if isinstance(params, dict):
            doc['params'] = dict(params)
        if I.validate_intent(doc):
            doc['skill_id'] = None
            doc['params'] = {}
    return doc


def _is_short_elliptical(text):
    words = re.findall(r'[a-z0-9]+', _fold_text(text))
    return 1 <= len(words) <= 4


# A local command model that just refused to answer is not retried on every phrase: the next minute uses the
# deterministic rules. The first request still waits for the model timeout once, as before.
LOCAL_DOWN_S = 60
LOW_CHAT_TIMEOUT_S = 30


def _local_down(server) -> bool:
    """True while no local model answers. The check is repeated in the background: on a PC without Ollama a closed
    port costs 2 seconds per try, and no order should wait for that."""
    until = getattr(server, 'command_local_down_until', 0.0)
    if time.monotonic() < until:
        return True
    low = getattr(server, 'command_low', None)
    if not until or not hasattr(low, 'ready'):
        return False
    server.command_local_down_until = time.monotonic() + LOCAL_DOWN_S

    def check():
        try:
            if low.ready():
                server.command_local_down_until = 0.0
        except Exception:  # noqa: BLE001 - still down, checked again in a minute
            _log.debug('local model check failed', exc_info=True)
    threading.Thread(target=check, name='intent-recheck', daemon=True).start()
    return True


def _local_down_doc(text, lang, devs):
    """Best effort without a model: a useful device question from the rules, never a guessed action.

    Two read-only skills resolve by rule (nl_router.read_only_rules): a help question with a matched topic, and a
    capability probe of the one device the request names by kind. Neither changes a device."""
    from ..ai import voice_intent
    from ..runtime import nl_router as N
    try:
        from ..runtime import device_names as _DN
        quick = _DN.quick_intent(devs, text, lang)
    except Exception:  # noqa: BLE001 - deterministic fallback must never raise into parse
        _log.debug('local-down quick_intent failed', exc_info=True)
        quick = None
    if quick is not None:
        return quick
    devices = [{'key': key, 'category': (dev or {}).get('category'), 'label': (dev or {}).get('label')}
               for key, dev in (devs or {}).items() if isinstance(dev, dict)]
    ruled = N.read_only_rules(text, lang, devices)   # help and the read-only probe still work without a model
    if ruled is not None:
        return ruled
    legacy = voice_intent.compile_intent(text, devices, lang)
    question = legacy.get('clarifying_question')
    doc = I.new_intent(text, lang)
    if legacy.get('outcome') == 'needs_clarification' and question:
        return dict(doc, status='needs_clarification', clarifying_question=question, ambiguities=[question])
    if legacy.get('outcome') == 'refusal':
        reason = ('Cette action demande une confirmation manuelle. Je ne la lance pas.' if lang == 'fr'
                  else 'This action needs a manual confirmation. I do not start it.')
        return dict(doc, status='unsupported', ambiguities=[reason])
    return dict(doc, status='escalation_required', ambiguities=[
        "Je n'ai pas compris cet ordre. Dis l'action puis l'appareil, par exemple « éteins la lumière du salon »."
        if lang == 'fr' else
        'I did not understand that order. Say the action, then the device: "turn off the living room light". '
        '(no local command model is running on this PC)'])


def _call_nl_parse(N, text, lang, quality, low, cloud, medium, allowed, before_cloud, devs, context_hint,
                   server=None):
    asked_local = True
    if server is not None and _local_down(server):
        if not allowed:
            return _local_down_doc(text, lang, devs)
        low = medium = None                                 # only the connected AI is left to ask
        asked_local = False
    kwargs = {'cloud_allowed': allowed, 'before_cloud': before_cloud}
    try:
        params = inspect.signature(N.parse).parameters
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        if has_var_kw or 'devices' in params:
            kwargs['devices'] = devs
        if has_var_kw or 'context_hint' in params:
            kwargs['context_hint'] = context_hint
    except (TypeError, ValueError):
        kwargs['devices'] = devs
        kwargs['context_hint'] = context_hint
    from .nl_router import one_action
    doc = N.parse(text, lang, quality, low, cloud, medium, **kwargs)
    if server is not None and 'all local tiers failed' in ' '.join(doc.get('ambiguities') or ()):
        if asked_local:
            server.command_local_down_until = time.monotonic() + LOCAL_DOWN_S
        if allowed:
            return _local_down_doc(text, lang, devs)        # the connected AI failed too: say so in plain words
    elif server is not None and asked_local and cloud is None and doc.get('status') == 'escalation_required' \
            and hasattr(low, 'ready') and not low.ready():
        server.command_local_down_until = time.monotonic() + LOCAL_DOWN_S
        return _local_down_doc(text, lang, devs)            # nothing local, nothing connected
    return one_action(doc)


def _build_parse_response(doc, cloud, session_id, store, candidates=None):
    used = (doc.get('provenance') or {}).get('parser') == 'cloud'
    out = {'intent': doc, 'cloud_used': used,
           'provider': (getattr(cloud, 'entry', None) or {}).get('name') if used else None,
           'estimate_usd': None if used else 0.0,
           'session_id': session_id,
           'context': store.summary(session_id),
           'candidates': list(candidates or [])}
    if used and getattr(cloud, 'last_usage', None):
        out['usage'] = cloud.last_usage
    return out


def parse_request(server, body):
    from ..runtime import nl_followup as F
    from ..runtime import nl_router as N
    if not isinstance(body, dict):
        raise CommandError(400, 'request body must be an object')
    raw_sid = body.get('session_id')
    if raw_sid is not None and not isinstance(raw_sid, str):
        raise CommandError(400, 'session_id must be a string')
    session_id = _norm_session_id(raw_sid)
    reset_ctx = bool(body.get('reset_context'))
    raw_sel = body.get('selected_device_key')
    if raw_sel is not None and not isinstance(raw_sel, str):
        raise CommandError(400, 'selected_device_key must be a string')
    selected_device_key = raw_sel.strip() if isinstance(raw_sel, str) and raw_sel.strip() else None

    text = body.get('text')
    if selected_device_key is not None and (text is None or (isinstance(text, str) and not text.strip())):
        text_clean = ''
    else:
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            raise CommandError(400, 'text must be 1..2000 characters')
        text_clean = text.strip()

    lang = body.get('lang', 'en')
    quality = body.get('quality', 'auto')
    consent = body.get('cloud_consent', False)
    if lang not in I.LANGS:
        raise CommandError(400, f'lang must be one of {I.LANGS}')
    if quality not in ('low', 'medium', 'high', 'auto'):
        raise CommandError(400, 'quality must be low|medium|high|auto')
    enabled = getattr(server, 'command_cloud_enabled', True) is True
    cloud = _cloud(server)
    if quality == 'high':
        _require_consent(consent, enabled, cloud)
    local_provider = cloud is not None and getattr(cloud, 'execution', 'remote') == 'local'
    allowed = enabled and cloud is not None and (consent is True or local_provider)

    def gate():
        try:
            _require_consent(consent, enabled, cloud)
        except CommandError as e:
            raise ValueError(str(e)) from None

    store = CC.for_server(server)
    if reset_ctx:
        store.clear(session_id)

    prior = body.get('prior')
    if prior is not None:
        if not isinstance(prior, dict) or I.validate_intent(prior) \
                or prior.get('status') not in ('resolved', 'approved', 'executed'):
            raise CommandError(400, 'prior must be a valid resolved intent')
        eff_prior = prior
    else:
        eff_prior = store.effective_prior(session_id)

    devs = _live_devices(server)

    # 1. Clarification reply (explicit chip selection or pending clarification turn)
    pending = (store.get(session_id) or {}).get('pending_clarification')
    if selected_device_key is not None or (prior is None and pending):
        clar_doc = store.resolve_clarification_reply(
            session_id, text_clean, lang, devs,
            selected_device_key=selected_device_key,
        )
        if clar_doc is not None:
            if clar_doc.get('status') == 'resolved':
                recs = _active_records_for_intent(clar_doc, devs)
                if recs or (store.get(session_id) or {}).get('pending_clarification'):
                    store.record_resolved(session_id, clar_doc, recs)
            return _build_parse_response(clar_doc, cloud, session_id, store, candidates=[])
        if selected_device_key is not None:
            raise CommandError(404, 'unknown device')

    # Levels, volume, tracks, apps: rules that explain the whole sentence, before any model. They run before the
    # pronoun check, which reads the "son" of "monte le son" (the sound) as "his/her".
    setting = None
    try:
        from ..ai import setting_orders
        setting = setting_orders.parse(devs, text_clean, lang, has_prior=eff_prior is not None)
    except Exception:  # noqa: BLE001 - rules never block the other parsers
        _log.debug('setting_orders failed', exc_info=True)
    is_ref = setting is None and F.detect_reference(text_clean, lang, devs)

    # 2. Fast paths (watch controls + owner device names), active even when eff_prior exists
    if not is_ref:
        from ..runtime import device_names as _DN
        quick = None
        try:
            quick = _DN.quick_intent(server, text_clean, lang, include_candidates=True)
        except TypeError:
            try:
                quick = _DN.quick_intent(server, text_clean, lang)
            except Exception:  # noqa: BLE001 - names never block the other parsers
                _log.debug('quick_intent failed (typed signature)', exc_info=True)
                quick = None
        except Exception:  # noqa: BLE001 - names never block the other parsers
            _log.debug('quick_intent failed', exc_info=True)
            quick = None
        if quick is None or quick.get('status') != 'resolved':
            quick = setting or quick
        if quick is not None:
            quick = dict(quick)
            raw_cands = quick.pop('candidates', None)
            cands = list(raw_cands) if isinstance(raw_cands, (list, tuple)) else []
            if quick.get('status') == 'needs_clarification':
                store.record_clarification(
                    session_id, quick,
                    skill_id=quick.get('skill_id'),
                    params=quick.get('params') or {},
                    raw_text=text_clean,
                    lang=lang,
                    action_hint=CC.infer_action_hint(text_clean),
                    candidates=cands,
                    reason='ambiguous_target',
                )
                return _build_parse_response(quick, cloud, session_id, store, candidates=cands)
            if quick.get('status') == 'resolved':
                store.record_resolved(session_id, quick, _active_records_for_intent(quick, devs))
            return _build_parse_response(quick, cloud, session_id, store, candidates=cands)

        from ..runtime import motion_schedule as _MS
        _sched_op = _MS.parse_schedule_command(text_clean, lang=lang)
        if _sched_op is not None:
            doc = I.new_intent(text_clean, lang)
            doc['provenance'] = {'parser': 'rules', 'model_id': None}
            doc['targets'] = [{'kind': 'category', 'ref': 'fabric'}]
            doc['skill_id'] = 'motion_schedule'
            doc['params'] = {k: v for k, v in _sched_op.items() if v is not None}
            doc['confidence'] = 0.96
            doc['risk_level'] = 'low'
            doc['status'] = 'resolved'
            preview_sched = _MS.load_schedule()
            if _sched_op.get('op') == 'show':
                doc['outcome'] = _MS.format_schedule(preview_sched, lang)
            elif _sched_op.get('op') == 'clear':
                doc['outcome'] = 'Supprimer le planning du détecteur' if lang == 'fr' else 'Clear motion sensor schedule'
            elif _sched_op.get('op') == 'set_enabled':
                doc['outcome'] = ('Activer le détecteur' if _sched_op.get('enabled') else 'Désactiver le détecteur') if lang == 'fr' else ('Enable motion sensor' if _sched_op.get('enabled') else 'Disable motion sensor')
            elif _sched_op.get('op') == 'set_off_delay':
                doc['outcome'] = (f"Extinction après {int(_sched_op['off_delay_s'])} s" if lang == 'fr' else f"Turn off after {int(_sched_op['off_delay_s'])} s")
            elif _sched_op.get('op') == 'add_quiet_window':
                doc['outcome'] = f"Désactiver le détecteur de {_sched_op['start']} à {_sched_op['end']}" if lang == 'fr' else f"Disable motion sensor from {_sched_op['start']} to {_sched_op['end']}"
            elif _sched_op.get('op') == 'set_active_window':
                doc['outcome'] = f"Détecteur actif uniquement de {_sched_op['start']} à {_sched_op['end']}" if lang == 'fr' else f"Motion sensor active only from {_sched_op['start']} to {_sched_op['end']}"
            elif _sched_op.get('op') in ('add_quiet_days', 'set_quiet_days'):
                doc['outcome'] = 'Mettre à jour les jours du planning détecteur' if lang == 'fr' else 'Update motion sensor scheduled days'
            store.record_resolved(session_id, doc, [])
            return _build_parse_response(doc, cloud, session_id, store, candidates=[])

        from ..glasses import watch_controls as _WC
        _engo = _WC.match_engo_watch_command(text_clean, lang_hint=lang)
        if _engo is not None:
            doc = I.new_intent(text_clean, lang)
            doc['targets'] = [{'kind': 'category', 'ref': 'fabric'}]
            doc['skill_id'] = 'engo_control'
            doc['confidence'] = 0.98
            doc['risk_level'] = 'low'
            if _engo['kind'] == 'watch_panel':
                if _engo['action'] == 'show' and not _WC.detect_watches(server)['watch_detected']:
                    doc['status'] = 'escalation_required'
                    doc['ambiguities'] = ['No Wear OS watch detected — pair Companion on your watch first.']
                    doc['outcome'] = doc['ambiguities'][0]
                else:
                    op_p = 'hide_controls' if _engo['action'] == 'hide' else 'switch_page'
                    doc['status'] = 'resolved'
                    doc['params'] = {'op': op_p, 'value': str(_engo.get('page', 'main'))}
                    doc['outcome'] = f"ENGO 3 watch controls ({doc['params']['value']})" if op_p == 'switch_page' else 'Hide ENGO 3 watch controls'
            else:
                p_dir = {'op': _engo['op']}
                if 'value' in _engo and _engo['value'] is not None:
                    p_dir['value'] = str(_engo['value'])
                doc['status'] = 'resolved'
                doc['params'] = p_dir
                doc['outcome'] = f"ENGO 3: {_engo['op']}" + (f" ({p_dir['value']})" if 'value' in p_dir else '')
            if doc.get('status') == 'resolved':
                store.record_resolved(session_id, doc, [])
            return _build_parse_response(doc, cloud, session_id, store, candidates=[])

    # 3. Follow-up path with active prior
    if eff_prior is not None and (is_ref or (not F.has_explicit_target(text_clean, devs) and _is_short_elliptical(text_clean))):
        hit = F.resolve_followup(text_clean, lang, eff_prior, devs if devs else None)
        if hit is not None:
            store.record_resolved(session_id, hit, _active_records_for_intent(hit, devs))
            return _build_parse_response(hit, cloud, session_id, store, candidates=[])
        if is_ref:
            hint = CC.infer_action_hint(text_clean)
            cands = _compatible_candidates_for_hint(devs, hint)
            doc = _clarification_intent(text_clean, lang, cands)
            store.record_clarification(
                session_id, doc,
                skill_id=doc.get('skill_id'),
                params=doc.get('params') or {},
                raw_text=text_clean,
                lang=lang,
                action_hint=hint,
                candidates=cands,
                reason='ambiguous_followup',
            )
            return _build_parse_response(doc, cloud, session_id, store, candidates=cands)

    # 4. Anaphoric/underspecified command with NO prior: fail closed to needs_clarification (never resolve/guess)
    if eff_prior is None and is_ref:
        hint = CC.infer_action_hint(text_clean)
        cands = _compatible_candidates_for_hint(devs, hint)
        doc = None
        if _low(server) is not None or _medium(server) is not None or (cloud is not None and bool(body.get('cloud_consent'))):
            try:
                cand_doc = _call_nl_parse(
                    N, text_clean, lang, quality, _low(server), cloud, _medium(server),
                    allowed, gate if quality in ('high', 'auto') else None,
                    devs, None, server=server,
                )
                if (
                    cand_doc.get('status') == 'needs_clarification'
                    and cand_doc.get('skill_id') is None
                    and cand_doc.get('clarifying_question')
                ):
                    doc = cand_doc
            except Exception:
                doc = None
        if doc is None:
            doc = _clarification_intent(text_clean, lang, cands)
        store.record_clarification(
            session_id, doc,
            skill_id=doc.get('skill_id'),
            params=doc.get('params') or {},
            raw_text=text_clean,
            lang=lang,
            action_hint=hint,
            candidates=cands,
            reason='missing_prior',
        )
        return _build_parse_response(doc, cloud, session_id, store, candidates=cands)

    # 5. Router fallback with live devices + active context hint
    context_hint = (store.summary(session_id) or {}).get('active')
    turns = store.history(session_id, limit=3)
    if turns:
        context_hint = dict(context_hint or {}, local_turns=turns)
    doc = _call_nl_parse(
        N, text_clean, lang, quality, _low(server), cloud, _medium(server),
        allowed, gate if quality in ('high', 'auto') else None,
        devs, context_hint, server=server,
    )
    cands = []
    if doc.get('status') == 'resolved':
        skill_id = doc.get('skill_id')
        skill = S.get(skill_id) if skill_id else None
        skill_targets = [x for x in (skill.get('targets') or ()) if x] if isinstance(skill, dict) else []
        non_fabric_non_any = bool(skill_targets) and ('fabric' not in skill_targets) and ('any' not in skill_targets)
        if devs and non_fabric_non_any and doc.get('targets'):
            try:
                keys, _ = resolve_targets_ex(doc['targets'], devs, skill_id=skill_id)
            except CommandError as e:
                if e.status == 409 and getattr(e, 'candidates', None):
                    cands = list(e.candidates)
                    orig_params = doc.get('params') or {}
                    doc = _clarification_intent(
                        text_clean, lang, cands,
                        skill_id=skill_id,
                        params=orig_params,
                        provenance=doc.get('provenance'),
                    )
                    store.record_clarification(
                        session_id, doc,
                        skill_id=skill_id,
                        params=orig_params,
                        raw_text=text_clean,
                        lang=lang,
                        action_hint=CC.infer_action_hint(text_clean),
                        candidates=cands,
                        reason='ambiguous_target',
                    )
                else:
                    store.record_resolved(session_id, doc, [])
            else:
                active_recs = [_device_record(k, devs[k], skill_id=skill_id or '') for k in keys if k in devs]
                store.record_resolved(session_id, doc, active_recs)
        else:
            active_recs = _active_records_for_intent(doc, devs) if (devs and 'fabric' not in skill_targets) else []
            store.record_resolved(session_id, doc, active_recs)
    return _build_parse_response(doc, cloud, session_id, store, candidates=cands)


def _fingerprint(skill_id, primitive_id, params, approved_targets, route_id):
    import hashlib, json
    canon = json.dumps({'skill': skill_id, 'primitive': primitive_id, 'params': params,
                        'targets': approved_targets, 'route': route_id},
                       sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(canon.encode()).hexdigest()


def _b2_invocation_id(intent_id, fingerprint):
    """Deterministic journal identity for one approved b2 command, or None for a random id.

    Two processes executing the same (intent, approved binding) must arm the
    same invocation id, or the per-process random id lets both journal claims
    land and both dispatch (N-03). Falls back to None (random id at arm) when
    the intent carries no usable id; the in-process execution cache still
    dedups those. Lease ids stay random per arm: same-process leases never
    collide, and cross-process losers are refused by the journal claim."""
    if not isinstance(intent_id, str) or not intent_id or len(intent_id) > 96:
        return None
    import hashlib
    return 'inv-' + hashlib.sha256(('command-b2-v1\x1f%s\x1f%s' % (intent_id, fingerprint)).encode()).hexdigest()[:32]


def approve(server, doc, session_id=CC.DEFAULT_SESSION_ID):
    from ..runtime.api_v2 import router
    if I.validate_intent(doc) or doc.get('status') != 'resolved':
        raise CommandError(400, 'only a valid resolved intent can be approved')
    try:
        solved = S.resolve(doc['skill_id'], doc.get('params') or {})
    except S.SkillError as e:
        raise CommandError(400, str(e)) from None
    devs = _devices(server)
    target_trace = []
    if S.get(doc['skill_id'])['targets'] == ['fabric']:
        keys = []   # fabric-scoped reads address the registry itself, not a device
    else:
        keys, target_trace = resolve_targets_ex(doc.get('targets'), devs, skill_id=doc['skill_id'])
        if len(keys) != 1:
            raise CommandError(409, 'P0 executes one device per command')
    approved_targets = [{'key': k, 'label': devs[k].get('label'),
                         'category': devs[k].get('category')} for k in keys]
    prev = {'skill_id': doc['skill_id'], 'primitive_id': solved['primitive_id'],
            'params': solved['params'], 'device_keys': keys,
            'approved_targets': approved_targets,
            'target_trace': target_trace,
            'risk_level': solved['risk_level'],
            'verification': solved['verification'],
            'consent_required': True}
    if solved['primitive_id'].startswith('b2:'):
        from ..runtime.routing import RouteError, SKILLS
        skill = doc['skill_id']
        target = keys[0] if SKILLS[skill]['targeted'] else None
        try:
            routes = router(server).skill_routes(skill, target)
        except RouteError as e:
            raise CommandError(e.status, str(e)) from None
        prev['route'] = {'selected_route_id': routes.get('selected_route_id'),
                         'rule': (routes.get('selection') or {}).get('rule'),
                         'states': [(r['route_id'], r['state'], r['reason'])
                                    for r in routes.get('routes', [])]}
        if not routes.get('selected_route_id'):
            raise CommandError(409, 'no READY route for this skill')
    prev['fingerprint'] = _fingerprint(
        prev['skill_id'], prev['primitive_id'], prev['params'],
        prev['approved_targets'],
        (prev.get('route') or {}).get('selected_route_id'))
    active_recs = [_device_record(k, devs[k], skill_id=doc['skill_id']) for k in keys if k in devs]
    CC.for_server(server).record_resolved(_norm_session_id(session_id), dict(doc, status='approved'), active_recs)
    return prev


MAX_EXECUTIONS = 512


def _exec_cache(server):
    if getattr(server, 'command_executions', None) is None:
        server.command_executions = {}
        server.command_exec_order = []
    if getattr(server, 'command_inflight', None) is None:
        server.command_inflight = {}
        server.command_exec_lock = threading.Lock()
    return server.command_executions, server.command_exec_order


def _store(server, key, rc):
    cache, order = server.command_executions, server.command_exec_order
    cache[key] = rc
    order.append(key)
    while len(order) > MAX_EXECUTIONS:
        cache.pop(order.pop(0), None)


def _record_executed(server, doc, prev, session_id):
    if not isinstance(doc, dict) or I.validate_intent(doc):
        return
    devs = _live_devices(server)
    keys = (prev or {}).get('device_keys') or []
    skill_id = doc.get('skill_id') or ''
    active_recs = [_device_record(k, devs[k], skill_id=skill_id) for k in keys if k in devs]
    CC.for_server(server).record_resolved(_norm_session_id(session_id), dict(doc, status='executed'), active_recs)


def execute(server, doc, consent=False, preview=None, session_id=CC.DEFAULT_SESSION_ID):
    if consent is not True:
        raise CommandError(400, 'fresh consent is required to execute')
    if not isinstance(doc, (dict, type(None))) or not isinstance(preview, dict) or preview.get('skill_id') != (doc or {}).get('skill_id') \
            or not isinstance(preview.get('fingerprint'), str):
        raise CommandError(400, 'execute needs the preview returned by approve for this intent')
    key = ((doc or {}).get('intent_id'), preview['fingerprint'])
    cache, _ = _exec_cache(server)
    lock, inflight = server.command_exec_lock, server.command_inflight
    # Atomic per-intent claim (V4-S1): one owner dispatches; concurrent retries of the
    # same (intent, approved binding) wait and get the same outcome. No global lock
    # is held across the dispatch, so unrelated intents run independently.
    while True:
        with lock:
            if key in cache:
                _record_executed(server, doc, preview, session_id)
                return cache[key]   # idempotent retry: same receipt, no second dispatch
            ev = inflight.get(key)
            if ev is None:
                ev = inflight[key] = threading.Event()
                break
        ev.wait(timeout=660)
        with lock:
            if key in cache:
                _record_executed(server, doc, preview, session_id)
                return cache[key]
            if inflight.get(key) is ev:
                raise CommandError(409, 'the same intent is still executing; retry later')
        # the owner failed before dispatching: loop and try to claim it ourselves
    dispatched = [False]
    try:
        rc = _execute_claimed(server, doc, preview, dispatched, session_id=session_id)
        with lock:
            _store(server, key, rc)
        return rc
    except CommandError:
        if dispatched[0]:
            with lock:
                _store(server, key, {'state': 'INCONCLUSIVE', 'transaction_id': None,
                                     'error': 'dispatch outcome unknown; not retried'})
        raise
    except Exception:
        if dispatched[0]:   # outcome unknown: never re-dispatch on retry
            with lock:
                _store(server, key, {'state': 'INCONCLUSIVE', 'transaction_id': None,
                                     'error': 'dispatch outcome unknown; not retried'})
        raise
    finally:
        with lock:
            inflight.pop(key, None)
        ev.set()


def _execute_claimed(server, doc, preview, dispatched, session_id=CC.DEFAULT_SESSION_ID):
    from ..runtime.api_v2 import router, executor
    prev = approve(server, doc, session_id=session_id)   # re-resolves everything; revocations block here
    if prev['fingerprint'] != preview['fingerprint']:
        raise CommandError(409, 'target, params or route changed since approval; review again')
    if prev['primitive_id'] == 'fabric_status':
        from ..runtime.fabric_status import summarize
        relays = getattr(getattr(server, 'relays', None), 'relays', None) or {}
        rc = {'state': 'READ', 'transaction_id': None,
              'summary': summarize(_devices(server), relays)}
        _record_executed(server, doc, prev, session_id)
        return rc
    if prev['primitive_id'] == 'help_tutorial':
        # Read-only: the answer is read from the guides and validated; nothing is dispatched.
        from ..runtime import tutorial_help
        try:
            ans = tutorial_help.answer(prev['params'].get('topic'), (doc or {}).get('lang'))
        except tutorial_help.HelpError as e:
            raise CommandError(409, 'HELP_UNAVAILABLE: %s' % e) from None
        rc = {'state': 'READ', 'transaction_id': None, 'answer': ans}
        _record_executed(server, doc, prev, session_id)
        return rc
    if prev['primitive_id'].startswith('b2:'):
        from ..runtime.routing import RouteError, SKILLS
        r = router(server)
        skill = doc['skill_id']
        target = prev['device_keys'][0] if SKILLS[skill]['targeted'] else None
        arm_id = _b2_invocation_id((doc or {}).get('intent_id'), preview['fingerprint'])
        try:
            lease = r.arm({'skill_id': skill, 'target': target,
                           'route_id': prev['route']['selected_route_id'],
                           'params': prev['params'], 'consent': True},
                          invocation_id=arm_id)
            body = {k: lease[k] for k in ('invocation_id', 'route_id', 'lease_id', 'graph_revision')}
            body.update(skill_id=skill, params=prev['params'], consent=True)
            if target is not None:
                body['target'] = target
            dispatched[0] = True
            rc = r.invoke(body)
            _record_executed(server, doc, prev, session_id)
            return rc
        except RouteError as e:
            dispatched[0] = False   # RouteError is a refusal before dispatch
            raise CommandError(e.status, str(e)) from None
    iid = doc.get('intent_id')
    store = None
    if isinstance(iid, str) and iid and len(iid) <= 96:
        from ..runtime.state_store import StateStore, StateError
        import time as _t
        store = StateStore.for_server(server)
        if store is not None:
            try:
                claimed, row = store.claim_invocation('intent', iid, _t.time())
            except StateError as e:
                raise CommandError(503, '%s: %s' % (e.code, e)) from None
            if not claimed:
                if row['state'] == 'DONE':
                    raise CommandError(409, 'DUPLICATE_REQUEST: this intent was already handled')
                raise CommandError(409, 'UNCERTAIN_OUTCOME: this intent is already running elsewhere or was interrupted; start a fresh intent')
    dispatched[0] = True
    key = prev['device_keys'][0] if prev['device_keys'] else 'fabric'   # a fabric-scoped skill addresses the registry
    try:
        rc = executor(server).execute(prev['primitive_id'], key, prev['params'], True)
    except Exception:
        if store is not None:
            try:
                store.finish_invocation('intent', iid, preview['fingerprint'], _t.time())
            except StateError:
                pass   # leftover EXECUTING fails closed: never re-dispatch an uncertain intent
        raise
    if store is not None:
        try:
            store.finish_invocation('intent', iid, preview['fingerprint'], _t.time())
        except StateError:
            pass
    _record_executed(server, doc, prev, session_id)
    return rc
