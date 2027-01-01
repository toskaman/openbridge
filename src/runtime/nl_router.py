"""Command Center P0: NL quality router (Low local -> Medium local -> High = your connected AI).

The Low tier understands requests with OpenBridge's own command model (src/ai/own_model.py) and falls back to the
pinned Llama 3.2 3B when it is not installed (PreferredTransport); TIERS keeps the general models, which also serve
planning (`propose`, `plan-text`, `compose-text`).

Low/Medium endpoints MUST stay members of config/runtime_models.json (tested). High is the
model or API the owner connected by hand (src/ai/custom_provider.py); no paid model is built in.
The router never invents: malformed model output, unknown skills and low confidence become
unsupported/escalation_required, never a guessed command. A connected provider that is not on
this PC is used only with an explicit cloud_allowed consent; local failures alone never send
text off the PC. (The parser label stays "cloud" in intents for compatibility: it means
"the owner's connected provider".)
"""
import re
import threading
import time
import unicodedata

from ..runtime import intent as I
from ..runtime import skills as S

_WORD_RX_CACHE = {}


def _strip_accents(text):
    """NFKD-strip Unicode combining marks on letters only.

    Preserves punctuation, path separators, shell metacharacters, and control
    characters verbatim so intent validation still rejects injection attempts.
    """
    out = []
    for ch in text:
        if ch.isalpha():
            out.append(''.join(c for c in unicodedata.normalize('NFKD', ch)
                               if not unicodedata.combining(c)))
        elif not unicodedata.combining(ch):
            out.append(ch)
    return ''.join(out)


def _fold(text):
    return _strip_accents(text or '').lower()


def _fold_targets(targets):
    if not isinstance(targets, list):
        return targets
    out = []
    for t in targets:
        if isinstance(t, dict) and isinstance(t.get('ref'), str):
            nt = dict(t)
            nt['ref'] = _strip_accents(t['ref'])
            out.append(nt)
        else:
            out.append(t)
    return out


def _word_hit(keyword, hay):
    """Whole-word keyword hit (both boundaries). Substring matching ('set'
    inside 'reset', 'fabric' inside 'fabricant', 'ou' inside 'vous') fired
    the deterministic fallback on unrelated requests; word boundaries keep
    recall on true mentions (verified: 13/13 legit eval-1000 resolves kept,
    the 14th was itself a fabricant artifact). Patterns cached: the keyword
    catalog is static (<= ~50 entries)."""
    rx = _WORD_RX_CACHE.get(keyword)
    if rx is None:
        rx = re.compile(r'\b' + re.escape(keyword) + r'\b')
        _WORD_RX_CACHE[keyword] = rx
    return rx.search(hay) is not None

TIERS = {'low': ('llama3.2:3b-instruct-q4_K_M', 'http://127.0.0.1:11437'),
         'medium': ('muse-glimmer:30b-q4_K_M', 'http://127.0.0.1:11438')}
DEFAULT_TOP_K_SKILLS = 10
KEEP_ALIVE = '60m'   # the command model stays loaded: a cold start costs seconds, a kept one costs only memory
MAX_COMPOSED_ACTIONS = 8


def high_tier(providers_path=None):
    """(model, endpoint) of the owner's active connected provider, or (None, None)."""
    from ..ai import custom_provider
    entry = custom_provider.active(providers_path)
    if entry is None:
        return None, None
    return entry['model'], custom_provider.endpoint(entry)
MIN_CONFIDENCE = 0.5


class TransportError(Exception):
    pass


class _GateBlocked(Exception):
    pass


_TARGET_ITEM_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['kind', 'ref'],
    'properties': {
        'kind': {'type': 'string',
                 'enum': ['device', 'group', 'category', 'room', 'originator']},
        'ref': {'type': 'string'},
    },
}

_ACTION_ITEM_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['skill_id', 'targets', 'params'],
    'properties': {
        'skill_id': {'type': 'string'},
        'targets': {'type': 'array', 'maxItems': 8, 'items': _TARGET_ITEM_SCHEMA},
        'params': {'type': 'object'},
        'outcome': {'type': 'string'},
    },
}

INTENT_SCHEMA = {'type': 'object', 'additionalProperties': False,
    'required': ['outcome', 'skill_id', 'targets', 'params', 'confidence',
                 'ambiguities', 'clarifying_question'],
    'properties': {
        'outcome': {'type': 'string'},
        'skill_id': {'type': ['string', 'null']},
        'targets': {'type': 'array', 'maxItems': 8, 'items': _TARGET_ITEM_SCHEMA},
        'params': {'type': 'object'},
        'actions': {'type': 'array', 'maxItems': MAX_COMPOSED_ACTIONS, 'items': _ACTION_ITEM_SCHEMA},
        'confidence': {'type': 'number'},
        'ambiguities': {'type': 'array', 'maxItems': 8, 'items': {'type': 'string'}},
        'clarifying_question': {'type': ['string', 'null']}}}


def build_ollama_tools(skills=None):
    """Build Ollama native tool definitions for registered (or Top-K) skills."""
    catalog = S.all_skills() if skills is None else skills
    tools = []
    for c in catalog:
        sid = c['skill_id']
        props = {
            'target': {'type': 'string', 'description': 'Device name, room, or category'},
        }
        for pname in (c.get('param_names') or ()):
            props[pname] = {'type': 'string'}
        tools.append({
            'type': 'function',
            'function': {
                'name': sid,
                'description': c.get('description') or sid,
                'parameters': {
                    'type': 'object',
                    'properties': props,
                },
            },
        })
    return tools


def _normalize_tool_targets(raw_targets, raw_target, skill_id):
    if raw_targets is not None:
        if not isinstance(raw_targets, list):
            raise TransportError('tool_call targets must be a list')
        out = []
        for item in raw_targets[:8]:
            if isinstance(item, dict) and isinstance(item.get('kind'), str) and isinstance(item.get('ref'), str):
                out.append({'kind': item['kind'], 'ref': item['ref']})
            elif isinstance(item, str) and item.strip():
                out.append({'kind': 'device', 'ref': item.strip()})
            else:
                raise TransportError('invalid tool_call target entry')
        return out
    if raw_target is not None:
        if isinstance(raw_target, dict) and isinstance(raw_target.get('kind'), str) and isinstance(raw_target.get('ref'), str):
            return [{'kind': raw_target['kind'], 'ref': raw_target['ref']}]
        if isinstance(raw_target, str) and raw_target.strip():
            ref = raw_target.strip()
            kind = 'category' if ref.lower() == 'fabric' else 'device'
            return [{'kind': kind, 'ref': ref}]
        raise TransportError('invalid tool_call target')
    contract = S.get(skill_id)
    if isinstance(contract, dict) and contract.get('targets') == ['fabric']:
        return [{'kind': 'category', 'ref': 'fabric'}]
    return []


def _intent_from_tool_calls(tool_calls):
    """Convert native Ollama message.tool_calls into a single or composed intent reply dict."""
    if not isinstance(tool_calls, list) or not tool_calls or len(tool_calls) > MAX_COMPOSED_ACTIONS:
        raise TransportError('unexpected tool_calls shape')
    json_mod = __import__('json')
    actions = []
    outcomes = []
    confidences = []
    for call in tool_calls:
        if not isinstance(call, dict):
            raise TransportError('invalid tool_call entry')
        fn = call.get('function')
        if not isinstance(fn, dict):
            raise TransportError('tool_call missing function')
        name = fn.get('name')
        if not isinstance(name, str) or not name.strip():
            raise TransportError('tool_call missing function name')
        sid = name.strip()
        raw_args = fn.get('arguments')
        if raw_args is None:
            args = {}
        elif isinstance(raw_args, str):
            try:
                args = json_mod.loads(raw_args)
            except ValueError:
                raise TransportError('tool_call arguments invalid JSON') from None
        elif isinstance(raw_args, dict):
            args = dict(raw_args)
        else:
            raise TransportError('tool_call arguments must be an object')
        if not isinstance(args, dict):
            raise TransportError('tool_call arguments must be an object')
        raw_targets = args.pop('targets', None)
        raw_target = args.pop('target', None)
        outcome = args.pop('outcome', None)
        conf = args.pop('confidence', None)
        if isinstance(outcome, str) and outcome.strip():
            outcomes.append(outcome.strip())
        if isinstance(conf, (int, float)) and not isinstance(conf, bool):
            confidences.append(float(conf))
        if 'params' in args and isinstance(args['params'], dict) and len(args) == 1:
            params = dict(args['params'])
        else:
            params = dict(args)
        targets = _normalize_tool_targets(raw_targets, raw_target, sid)
        action = {'skill_id': sid, 'targets': targets, 'params': params}
        if isinstance(outcome, str) and outcome.strip():
            action['outcome'] = outcome.strip()
        actions.append(action)

    first = actions[0]
    reply = {
        'outcome': '; '.join(outcomes) if outcomes else ' + '.join(a['skill_id'] for a in actions),
        'skill_id': first['skill_id'],
        'targets': first['targets'],
        'params': first['params'],
        'confidence': min(confidences) if confidences else 0.9,
        'ambiguities': [],
        'clarifying_question': None,
    }
    if len(actions) > 1:
        reply['actions'] = actions
    return reply


class OllamaIntentTransport:
    """Strict NL-parse transport over a pinned local Ollama endpoint.

    Mirrors LocalMetaBroker's identity/digest/shape checks; the endpoint must be
    declared in the runtime manifest. Supports both structured JSON replies and
    native Ollama message.tool_calls. Any deviation becomes TransportError, which
    the router turns into escalation_required — never a guessed command.
    """

    def __init__(self, model_id, endpoint, digest=None, catalog=None, chat=None, timeout=120, tools=None):
        from ..ai.local_meta import local_request
        self.model_id, self.endpoint, self.digest = model_id, endpoint, digest
        self.timeout = float(timeout)
        self.tools = list(tools) if tools else None
        self.last_ok = None   # last inference outcome: tags-present does not imply inference works
        self._ready_cache = None
        self._catalog = catalog or (lambda: local_request('/api/tags', endpoint=endpoint))
        self._chat = chat or (lambda payload: local_request('/api/chat', payload,
                                                             endpoint=endpoint, timeout=self.timeout))

    def ready(self):
        now = time.monotonic()
        cached = getattr(self, '_ready_cache', None)
        if cached is not None and now - cached[1] < 10.0:
            return cached[0]
        try:
            rows = self._catalog().get('models', [])
            m = next((r for r in rows if r.get('name') == self.model_id), None)
            if m is None:
                result = False
                self.last_ready_error = 'model_missing'
            elif self.digest is not None:
                result = m.get('digest', '').removeprefix('sha256:') == self.digest
                self.last_ready_error = None if result else 'digest_mismatch'
            else:
                result = True
                self.last_ready_error = None
        except Exception as exc:  # noqa: BLE001 - any catalog failure means not ready (cached)
            result = False
            self.last_ready_error = ('%s: %s' % (type(exc).__name__, exc))[:160]
        self._ready_cache = (result, now)
        return result

    def warmup(self, timeout=180):
        if not self.ready():
            return False
        from ..ai.local_meta import local_request
        try:
            local_request(
                '/api/chat',
                {
                    'model': self.model_id,
                    'stream': False,
                    'keep_alive': '10m',
                    'options': {'temperature': 0, 'num_ctx': 4096},   # as real requests: another size reloads the model
                    'messages': [{'role': 'user', 'content': 'ping'}],
                },
                endpoint=self.endpoint,
                timeout=timeout,
            )
            return True
        except Exception as exc:  # noqa: BLE001 - warmup is best-effort
            self.last_ready_error = ('%s: %s' % (type(exc).__name__, exc))[:160]
            self._ready_cache = None
            return False

    def __call__(self, prompt):
        from ..ai import registry
        try:
            registry.require(self.model_id, self.endpoint)
        except registry.RegistryInvalid as e:
            self.last_ok = False
            raise TransportError(str(e)) from None
        payload = {'model': self.model_id, 'stream': False,
                   'keep_alive': '10m', 'options': {'temperature': 0, 'num_ctx': 4096},
                   'messages': [{'role': 'system', 'content':
                                  'Reply in English only as compact JSON matching the schema.'},
                                 {'role': 'user', 'content': prompt}]}
        if self.tools:
            payload['tools'] = self.tools
        else:
            payload['format'] = INTENT_SCHEMA
        try:
            r = self._chat(payload)
            msg = r.get('message') if isinstance(r, dict) else None
            tool_calls = msg.get('tool_calls') if isinstance(msg, dict) else None
            done_reason = r.get('done_reason') if isinstance(r, dict) else None
            valid_done = (done_reason == 'stop') or (bool(tool_calls) and done_reason == 'tool_calls')
            if not isinstance(r, dict) or r.get('model') != self.model_id \
                    or r.get('done') is not True or not valid_done or not isinstance(msg, dict):
                raise TransportError('model identity or completion state invalid')
            for k in ('prompt_eval_count', 'eval_count'):
                if type(r.get(k)) is not int or not 0 <= r[k] <= 8192:
                    raise TransportError('usage metadata invalid')
            if tool_calls:
                out = _intent_from_tool_calls(tool_calls)
            else:
                if not isinstance(msg.get('content'), str) or len(msg['content']) > 16384:
                    raise TransportError('unexpected output shape')
                out = __import__('json').loads(msg['content'])
                if not isinstance(out, dict):
                    raise TransportError('reply is not an object')
            self.last_ok = True
            return out
        except TransportError:
            self.last_ok = False
            raise
        except Exception as e:
            self.last_ok = False
            raise TransportError(f'local parse failed: {type(e).__name__}') from None


class CompactIntentTransport(OllamaIntentTransport):
    """The v6 command model: short prompt (devices, last turns, request) and a one-line answer (ai/command_codec.py).

    Skills registered after its training are described in the prompt. Same identity, digest and completion checks as
    the JSON transport; an answer outside the format is a TransportError, so the general model takes over once."""

    NUM_CTX = 2048

    def __init__(self, *args, trained_skills=(), **kw):
        super().__init__(*args, **kw)
        self.trained_skills = frozenset(trained_skills)
        self._reloading = threading.Lock()

    def extra_skills(self):
        return [s for s in S.all_skills() if s['skill_id'] not in self.trained_skills] if self.trained_skills else []

    def _payload(self, prompt):
        from ..ai import command_codec
        return {'model': self.model_id, 'stream': False, 'keep_alive': KEEP_ALIVE,
                'options': {'temperature': 0, 'num_ctx': self.NUM_CTX, 'num_predict': 160},
                'messages': [{'role': 'system', 'content': command_codec.SYSTEM}, {'role': 'user', 'content': prompt}]}

    def understand(self, text, lang, devices=None, context_hint=None):
        from ..ai import command_codec, registry
        self.last_ok = False
        try:
            prompt = command_codec.build_prompt(text, lang, devices=devices, context=context_hint,
                                                extra_skills=self.extra_skills())
            registry.require(self.model_id, self.endpoint)
            r = self._chat(self._payload(prompt))
            msg = r.get('message') if isinstance(r, dict) else None
            if not isinstance(msg, dict) or r.get('model') != self.model_id or r.get('done') is not True \
                    or r.get('done_reason') != 'stop':
                raise TransportError('model identity or completion state invalid')
            out = command_codec.decode(msg.get('content'), lang, devices)
        except TransportError:
            raise
        except registry.RegistryInvalid as e:
            raise TransportError(str(e)) from None
        except Exception as e:  # noqa: BLE001 - any failure hands the request to the general model
            if isinstance(e, TimeoutError) or isinstance(getattr(e, 'reason', None), TimeoutError):
                self._reload()
            raise TransportError(f'local parse failed: {type(e).__name__}') from None
        self.last_ok = True
        return out

    def _reload(self):
        """Unloaded after an idle hour, the model can take longer to read from a slow disk than one request may wait,
        and Ollama drops the load when the client leaves. Finish it in the background: the next request is fast."""
        def run():
            try:
                self.warmup()
            finally:
                self._reloading.release()
        if self._reloading.acquire(blocking=False):
            threading.Thread(target=run, name='command-model-reload', daemon=True).start()

    def __call__(self, prompt):
        raise TransportError('the compact model takes a request, not the catalogue prompt')

    def warmup(self, timeout=180):
        """Load the model with the context size real requests use: another size would make Ollama load it again."""
        if not self.ready():
            return False
        from ..ai import command_codec
        from ..ai.local_meta import local_request
        try:
            local_request('/api/chat', self._payload(command_codec.build_prompt('ping', 'en')), endpoint=self.endpoint,
                          timeout=timeout)
            return True
        except Exception as exc:  # noqa: BLE001 - warmup is best-effort
            self.last_ready_error = ('%s: %s' % (type(exc).__name__, exc))[:160]
            self._ready_cache = None
            return False


def shared_catalog(endpoint, ttl_s=5.0):
    """One /api/tags request for every model on that endpoint: on Windows a closed port costs 2 seconds per try."""
    from ..ai.local_meta import local_request
    lock, last = threading.Lock(), {}

    def catalog():
        with lock:
            if not last or time.monotonic() - last['at'] > ttl_s:
                try:
                    found, error = local_request('/api/tags', endpoint=endpoint), None
                except Exception as exc:  # noqa: BLE001 - kept and raised again for each model that asks
                    found, error = None, exc
                last.update(at=time.monotonic(), found=found, error=error)
            if last['error'] is not None:
                raise last['error']
            return last['found']
    return catalog


def own_command_model(timeout=120, chat=None, catalog=None):
    """(current command model, previous one), both pinned: the only place that knows which prompt format each needs."""
    from ..ai import own_model
    shared = {'chat': chat, 'timeout': timeout, 'catalog': catalog or shared_catalog(own_model.ENDPOINT)}
    return (CompactIntentTransport(own_model.MODEL_ID, own_model.ENDPOINT, digest=own_model.MODEL_DIGEST,
                                   trained_skills=own_model.TRAINED_SKILLS, **shared),
            OllamaIntentTransport(own_model.V4_INSTALLED_ID, own_model.ENDPOINT, digest=own_model.V4_DIGEST, **shared))


class PreferredTransport:
    """OpenBridge's own command model first, the general model when it is absent or fails.

    `answered_by` names the model that produced the last reply, for the intent's provenance and the receipt.
    The fallback is tried only after the preferred model failed or is not installed, never in addition to a
    usable reply, so one request costs at most one call per model. `older` is the previous command model: it answers
    only while the current one is not installed, so an update of the code alone changes nothing for the owner."""

    def __init__(self, preferred, fallback, older=None):
        self.preferred, self.fallback, self.older = preferred, fallback, older
        self.model_id = preferred.model_id
        self.endpoint = preferred.endpoint
        self.answered_by = None

    @property
    def last_ok(self):
        for t in (self.preferred, self.older, self.fallback):
            if getattr(t, 'last_ok', None) is not None:
                return t.last_ok
        return None

    def ready(self):
        return bool(self._own() is not None or self.fallback.ready())

    def _own(self):
        if self.preferred.ready():
            return self.preferred
        return self.older if self.older is not None and self.older.ready() else None

    @property
    def last_ready_error(self):
        err = getattr(self.preferred, 'last_ready_error', None)
        if err:
            return err
        return getattr(self.fallback, 'last_ready_error', None)

    def warmup(self, timeout=180):
        try:
            own = self._own()
        except Exception:  # noqa: BLE001 - warmup is best-effort
            own = None
        if own is not None:
            try:
                fn = getattr(own, 'warmup', None)
                return bool(fn(timeout)) if callable(fn) else False
            except Exception:  # noqa: BLE001 - warmup is best-effort
                return False
        try:
            fn = getattr(self.fallback, 'warmup', None)
            return bool(fn(timeout)) if callable(fn) else False
        except Exception:  # noqa: BLE001 - warmup is best-effort
            return False

    def __call__(self, prompt):
        return self._first(lambda t: t(prompt))

    def understand(self, text, lang, devices=None, context_hint=None):
        return self._first(lambda t: _ask_transport(t, text, lang, devices, context_hint))

    def _first(self, ask):
        self.answered_by = None
        own = self._own()
        if own is not None:
            try:
                out = ask(own)
                self.answered_by = own.model_id
                return out
            except TransportError:
                pass
        out = ask(self.fallback)
        self.answered_by = self.fallback.model_id
        return out


def _ask_transport(transport, text, lang, devices=None, context_hint=None):
    """One request to one model, in the prompt format that model was made for."""
    understand = getattr(transport, 'understand', None)
    if callable(understand):
        return understand(text, lang, devices=devices, context_hint=context_hint)
    if context_hint is not None or devices:
        return transport(build_prompt(text, lang, context_hint=context_hint, devices_hint=devices))
    return transport(build_prompt(text, lang))


def _format_devices_hint(devices_hint):
    if isinstance(devices_hint, str):
        return devices_hint.strip()
    if isinstance(devices_hint, dict):
        items = list(devices_hint.values()) if all(isinstance(v, dict) for v in devices_hint.values()) else [devices_hint]
    elif isinstance(devices_hint, (list, tuple)):
        items = list(devices_hint)
    else:
        return ''
    parts = []
    for d in items[:32]:
        if isinstance(d, str) and d.strip():
            parts.append(d.strip())
        elif isinstance(d, dict):
            label = (d.get('label') or d.get('name') or d.get('display_name')
                     or d.get('friendly_name') or d.get('id') or d.get('device_id'))
            cat = d.get('category') or d.get('device_category') or d.get('type') or d.get('kind')
            aliases = d.get('aliases') or []
            if isinstance(aliases, str):
                aliases = [aliases]
            if label:
                desc = str(label)
                if cat:
                    desc += f' ({cat})'
                if aliases:
                    desc += f' [aliases: {", ".join(str(a) for a in aliases[:4])}]'
                parts.append(desc)
    return '; '.join(parts)


_SKILL_SYNONYMS = {
    'tele': ('tv', 'media'), 'television': ('tv', 'media'), 'telly': ('tv', 'media'),
    'ecran': ('tv', 'display'), 'son': ('volume', 'audio'), 'bruit': ('volume', 'audio'),
    'muet': ('mute', 'volume'), 'sourdine': ('mute', 'volume'),
    'baisse': ('down', 'step', 'volume', 'dim', 'brightness'),
    'diminue': ('down', 'step', 'volume', 'dim', 'brightness'),
    'moins': ('down', 'step', 'volume', 'dim'),
    'monte': ('up', 'step', 'volume', 'brightness'),
    'augmente': ('up', 'step', 'volume', 'brightness'),
    'plus': ('up', 'step', 'volume'), 'fort': ('volume', 'up'), 'faible': ('volume', 'down'),
    'aspirateur': ('vacuum', 'clean'), 'aspi': ('vacuum', 'clean'), 'robot': ('vacuum',),
    'menage': ('vacuum', 'clean', 'start'), 'nettoie': ('vacuum', 'clean', 'start'),
    'nettoyer': ('vacuum', 'clean', 'start'), 'sol': ('vacuum', 'clean'),
    'poussiere': ('vacuum', 'dust', 'empty'), 'bac': ('vacuum', 'dust', 'empty'),
    'vide': ('empty', 'dust', 'vacuum'), 'vider': ('empty', 'dust', 'vacuum'),
    'base': ('dock', 'vacuum'), 'lumiere': ('light', 'lamp'), 'lumieres': ('light', 'lamp'),
    'lampe': ('light', 'lamp'), 'lampes': ('light', 'lamp'), 'ampoule': ('light', 'lamp'),
    'ampoules': ('light', 'lamp'), 'eclairage': ('light', 'lamp'),
    'douille': ('switch', 'plug', 'socket', 'light', 'lamp'),
    'douilles': ('switch', 'plug', 'socket', 'light', 'lamp'),
    'allume': ('on', 'turn_on', 'wake', 'start'), 'allumer': ('on', 'turn_on', 'wake', 'start'),
    'eteins': ('off', 'turn_off', 'sleep', 'stop'), 'eteindre': ('off', 'turn_off', 'sleep', 'stop'),
    'coupe': ('off', 'mute', 'stop'), 'tamise': ('dim', 'brightness', 'light'),
    'luminosite': ('brightness', 'dim', 'light'), 'chauffage': ('thermostat', 'climate', 'temperature'),
    'clim': ('thermostat', 'climate', 'temperature'), 'temperature': ('thermostat', 'climate', 'temperature'),
    'degres': ('thermostat', 'climate', 'temperature'), 'volet': ('cover', 'blind', 'shutter'),
    'volets': ('cover', 'blind', 'shutter'), 'rideau': ('cover', 'curtain'),
    'store': ('cover', 'blind'), 'ouvre': ('open', 'cover', 'launch', 'app'),
    'ferme': ('close', 'cover', 'off', 'lock'), 'porte': ('lock', 'door'),
    'serrure': ('lock', 'door'), 'verrouille': ('lock',), 'ordi': ('pc', 'computer'),
    'ordinateur': ('pc', 'computer'), 'lance': ('start', 'launch', 'play'),
    'demarre': ('start', 'launch', 'play'), 'arrete': ('stop', 'pause', 'off'),
    'musique': ('media', 'media_player', 'play', 'speaker'), 'enceinte': ('media', 'media_player', 'speaker'),
    'combien': ('status', 'fabric', 'count'), 'online': ('status', 'fabric'),
    'ligne': ('status', 'fabric'), 'statut': ('status', 'fabric'), 'etat': ('status', 'fabric'),
    'bluetooth': ('ble', 'scan'), 'aide': ('help', 'tutorial'), 'comment': ('help', 'tutorial'),
    'tutoriel': ('help', 'tutorial'), 'pareil': ('same', 'repeat'), 'encore': ('step', 'more'),
}


def _format_live_states_hint(devices_hint, max_devices=24):
    """Build a compact real-time home state summary from live device snapshots."""
    if not devices_hint or isinstance(devices_hint, str):
        return ''
    if isinstance(devices_hint, dict):
        items = (list(devices_hint.values())
                 if all(isinstance(v, dict) for v in devices_hint.values()) else [devices_hint])
    elif isinstance(devices_hint, (list, tuple)):
        items = list(devices_hint)
    else:
        return ''
    parts = []
    for d in items[:max_devices]:
        if not isinstance(d, dict):
            continue
        label = (d.get('label') or d.get('name') or d.get('display_name')
                 or d.get('friendly_name') or d.get('key') or d.get('id'))
        if not label:
            continue
        attrs = d.get('attributes') if isinstance(d.get('attributes'), dict) else {}
        room = d.get('room') or d.get('area') or d.get('area_name') or attrs.get('area')
        metrics = []
        state = d.get('state')
        if isinstance(state, str) and state.strip():
            metrics.append(f'state={state.strip()}')
        elif isinstance(d.get('power'), str) and d['power'].strip():
            metrics.append(f'state={d["power"].strip()}')
        elif isinstance(d.get('online'), bool):
            metrics.append('online' if d['online'] else 'offline')

        bri = d.get('brightness_pct') if d.get('brightness_pct') is not None else (
            d.get('brightness') if d.get('brightness') is not None else (
                attrs.get('brightness_pct') if attrs.get('brightness_pct') is not None else attrs.get('brightness')))
        if isinstance(bri, (int, float)) and not isinstance(bri, bool):
            pct = int(round(bri * 100 / 255)) if bri > 100 else int(round(bri))
            metrics.append(f'brightness={pct}%')

        vol = d.get('volume') if d.get('volume') is not None else (
            attrs.get('volume') if attrs.get('volume') is not None else attrs.get('volume_level'))
        if isinstance(vol, (int, float)) and not isinstance(vol, bool):
            vpct = int(round(vol * 100)) if 0 <= vol <= 1 and isinstance(vol, float) else int(round(vol))
            metrics.append(f'volume={vpct}%')

        temp = d.get('temperature') if d.get('temperature') is not None else (
            attrs.get('current_temperature') if attrs.get('current_temperature') is not None
            else attrs.get('temperature'))
        if isinstance(temp, (int, float)) and not isinstance(temp, bool):
            metrics.append(f'temp={temp}C')

        pos = d.get('position') if d.get('position') is not None else attrs.get('current_position')
        if isinstance(pos, (int, float)) and not isinstance(pos, bool):
            metrics.append(f'pos={int(round(pos))}%')

        bat = d.get('battery') if d.get('battery') is not None else attrs.get('battery_level')
        if isinstance(bat, (int, float)) and not isinstance(bat, bool):
            metrics.append(f'battery={int(round(bat))}%')

        if not metrics:
            continue
        head = f'{label} [{room}]' if isinstance(room, str) and room.strip() else str(label)
        parts.append(f'{head}: {", ".join(metrics)}')
    return '; '.join(parts)


def _format_context_hint(context_hint):
    if isinstance(context_hint, str):
        return context_hint.strip()
    if isinstance(context_hint, dict):
        sections = []
        active = context_hint.get('active') or context_hint.get('active_device')
        if isinstance(active, dict):
            a_bits = [f'{k}={v}' for k, v in active.items()
                      if v is not None and v != '' and k in ('label', 'device_key', 'category', 'room', 'skill_id')]
            if a_bits:
                sections.append('active(' + ', '.join(a_bits) + ')')
        turns = context_hint.get('recent_turns') or context_hint.get('turns')
        if isinstance(turns, list) and turns:
            t_strs = []
            for idx, turn in enumerate(turns[-5:], 1):
                if not isinstance(turn, dict):
                    continue
                t_text = str(turn.get('text') or '').strip()[:80]
                t_sid = turn.get('skill_id') or 'none'
                t_devs = [
                    str(d.get('label') or d.get('device_key'))
                    for d in (turn.get('devices') or ())
                    if isinstance(d, dict) and (d.get('label') or d.get('device_key'))
                ]
                dev_str = f' [{", ".join(t_devs[:3])}]' if t_devs else ''
                t_params = turn.get('params')
                p_str = f' params={t_params}' if isinstance(t_params, dict) and t_params else ''
                t_strs.append(f'T{idx}: "{t_text}" -> {t_sid}{dev_str}{p_str}')
            if t_strs:
                sections.append('recent_turns(' + ' | '.join(t_strs) + ')')
        prefs = context_hint.get('preferences')
        if isinstance(prefs, dict) and prefs:
            p_bits = [f'{k}={v}' for k, v in prefs.items() if v is not None and v != '' and v != {}]
            if p_bits:
                sections.append('preferences(' + ', '.join(p_bits) + ')')
        aliases = context_hint.get('aliases')
        if isinstance(aliases, dict) and aliases:
            al_bits = [f'{k}->{v}' for k, v in aliases.items() if v]
            if al_bits:
                sections.append('aliases(' + ', '.join(al_bits) + ')')
        skip = {'active', 'active_device', 'recent_turns', 'turns', 'preferences', 'aliases', 'live_states',
                'local_turns'}   # the owner's last sentences: for the command model on this PC only
        other = [f'{k}={v}' for k, v in context_hint.items()
                 if k not in skip and v is not None and v != '' and v != [] and v != {}]
        if other:
            sections.append(', '.join(other))
        return '; '.join(sections)
    return str(context_hint).strip() if context_hint else ''


def _context_skill_and_categories(context_hint, devices_hint):
    ctx_skills = set()
    ctx_cats = set()
    live_cats = set()
    if isinstance(context_hint, dict):
        active = context_hint.get('active') or context_hint.get('active_device')
        if isinstance(active, dict):
            if active.get('skill_id'):
                ctx_skills.add(str(active['skill_id']))
            if active.get('category'):
                ctx_cats.add(_fold(active['category']))
        if context_hint.get('skill_id'):
            ctx_skills.add(str(context_hint['skill_id']))
        if context_hint.get('category'):
            ctx_cats.add(_fold(context_hint['category']))
        for turn in (context_hint.get('recent_turns') or context_hint.get('turns') or ())[-5:]:
            if isinstance(turn, dict):
                if turn.get('skill_id'):
                    ctx_skills.add(str(turn['skill_id']))
                for d in (turn.get('devices') or ()):
                    if isinstance(d, dict) and d.get('category'):
                        ctx_cats.add(_fold(d['category']))
    for d in _iter_devices(devices_hint):
        live_cats.update(_device_categories(d))
    return ctx_skills, ctx_cats, live_cats


def select_top_k_skills(text, skills=None, k=DEFAULT_TOP_K_SKILLS, devices_hint=None, context_hint=None):
    """Deterministically rank and return the Top-K relevant skills for an utterance.

    When k is None or <= 0, returns the full skill catalog for backward compatibility.
    """
    catalog = list(S.all_skills() if skills is None else skills)
    if k is None or k <= 0 or len(catalog) <= k:
        return catalog
    folded = _fold(text)
    raw_toks = [t for t in re.findall(r'[a-z0-9]+', folded) if len(t) > 1 and t not in _LIVE_STOPWORDS]
    query_toks = set(raw_toks)
    expanded = set()
    for tok in raw_toks:
        expanded.update(_SKILL_SYNONYMS.get(tok, ()))
    expanded -= query_toks
    ctx_skills, ctx_cats, live_cats = _context_skill_and_categories(context_hint, devices_hint)

    scored = []
    for c in catalog:
        sid = c['skill_id']
        sid_toks = set(re.findall(r'[a-z0-9]+', _fold(sid)))
        kws = [_fold(w) for w in (c.get('keywords') or ()) if isinstance(w, str)]
        kw_toks = set(re.findall(r'[a-z0-9]+', ' '.join(kws)))
        desc_toks = set(re.findall(r'[a-z0-9]+', _fold(c.get('description') or '')))
        targ_toks = set(re.findall(r'[a-z0-9]+', ' '.join(str(t) for t in (c.get('targets') or ()))))

        score = 0.0
        for kw in kws:
            if kw and _word_hit(kw, folded):
                score += 5.0
        for q in query_toks:
            if q in sid_toks:
                score += 4.0
            elif len(q) >= 4 and any(t.startswith(q) or q.startswith(t) for t in sid_toks if len(t) >= 4):
                score += 1.5
            if q in kw_toks:
                score += 3.0
            elif len(q) >= 4 and any(t.startswith(q) or q.startswith(t) for t in kw_toks if len(t) >= 4):
                score += 1.25
            if q in targ_toks:
                score += 2.0
            if q in desc_toks:
                score += 1.25
        for eq in expanded:
            if eq in sid_toks or eq in kw_toks or eq in targ_toks:
                score += 2.5
            elif eq in desc_toks:
                score += 1.0
        if sid in ctx_skills:
            score += 3.0
        if ctx_cats and (targ_toks & ctx_cats):
            score += 1.5
        if live_cats and (targ_toks & live_cats):
            score += 0.3
        scored.append((-score, sid, c))

    scored.sort(key=lambda item: (item[0], item[1]))
    return [c for _, _, c in scored[:k]]


def build_prompt(text, lang, context_hint=None, devices_hint=None, top_k=None):
    lines = ['You map a user request to ONE registered OpenBridge skill (or a composed list in actions[] when the user asks for multiple actions).',
             'Reply with ONLY a JSON object with these keys: outcome (string),',
             'skill_id (string or null), targets (array of {kind, ref}), params (object),',
             'confidence (0..1), ambiguities (string array), clarifying_question (string or null),',
             'and optional actions (array of {skill_id, targets, params}) for multi-action requests.',
             'Use skill_id null + clarifying_question when ambiguous; unknown requests get',
             'skill_id null and confidence 0. Never invent a skill_id. Registered skills:']
    selected = select_top_k_skills(text, k=top_k, devices_hint=devices_hint, context_hint=context_hint)
    for c in selected:
        lines.append(f"- {c['skill_id']}: {c['description']} (targets: {','.join(c['targets'])}; "
                     f"words: {', '.join(c['keywords'])})")
    lines.append('Prefer resolving with the closest registered skill. Ask a clarifying '
                 'question ONLY when two or more registered skills match equally well.')
    lines.append('Example: "Start my vacuum" -> {"outcome": "start cleaning", '
                 '"skill_id": "vacuum.start", "targets": [{"kind": "device", "ref": "vacuum"}], '
                 '"params": {}, "confidence": 0.9, "ambiguities": [], "clarifying_question": null}')
    lines.append('Example: "How many devices are online" -> {"outcome": "count online devices", '
                 '"skill_id": "fabric.status", "targets": [{"kind": "category", "ref": "fabric"}], '
                 '"params": {}, "confidence": 0.9, "ambiguities": [], "clarifying_question": null}')
    lines.append('Example: "Scan for bluetooth devices" -> {"outcome": "scan nearby bluetooth", '
                 '"skill_id": "ble_scan_room", "targets": [{"kind": "device", "ref": "relay"}], '
                 '"params": {}, "confidence": 0.9, "ambiguities": [], "clarifying_question": null}')
    lines.append('Example: "Open YouTube on the TV" -> {"outcome": "open youtube on tv", '
                 '"skill_id": "app_launch", "targets": [{"kind": "device", "ref": "tv"}], '
                 '"params": {"package": "com.google.android.youtube.tv"}, "confidence": 0.9, '
                 '"ambiguities": [], "clarifying_question": null})')
    lines.append('Example: "Turn it up" -> {"outcome": "ambiguous tv volume set vs step", '
                 '"skill_id": null, "targets": [], "params": {}, "confidence": 0.0, '
                 '"ambiguities": ["set vs step"], '
                 '"clarifying_question": "Set an exact volume, or step up once?"}')
    lines.append('Example: "Turn the vacuum on and off" -> {"outcome": "conflicting start vs pause", '
                 '"skill_id": null, "targets": [], "params": {}, "confidence": 0.0, '
                 '"ambiguities": ["start vs pause"], '
                 '"clarifying_question": "Should the vacuum start, or pause?"}')
    lines.append('Example: "Book me a flight to Paris" -> {"outcome": "no registered skill books flights", '
                 '"skill_id": null, "targets": [], "params": {}, "confidence": 0.0, '
                 '"ambiguities": [], "clarifying_question": null})')
    if devices_hint:
        dev_text = _format_devices_hint(devices_hint)
        if dev_text:
            lines.append(f'Available devices: {dev_text}')
        state_text = _format_live_states_hint(devices_hint)
        if state_text:
            lines.append(f'Live home state: {state_text}')
    if context_hint:
        if isinstance(context_hint, dict) and context_hint.get('live_states'):
            lines.append(f'Live home state: {context_hint["live_states"]}')
        ctx_text = _format_context_hint(context_hint)
        if ctx_text:
            lines.append(
                f'Conversation context (active device, recent turns & preferences): {ctx_text}. '
                'Use recent turns, live state, and user preferences to resolve follow-ups and anaphoras '
                '(e.g. "baisse encore un peu", "fais pareil dans la chambre"). '
                'Do NOT switch to another device unless the user explicitly names it or a room; '
                'if the target device is unclear, return skill_id null and ask a clarifying_question.'
            )
    lines.append(f'User language: {lang}. User request: {text}')
    return '\n'.join(lines)


def _keyword_fallback(text, outcome):
    """Deterministic catalog match used ONLY after a model abstention (skill null).

    Scores each registered skill by keyword hits in the request + stated outcome;
    resolves only on a unique best score, else None (no guessing). Callers must
    label the resolution as deterministic in the ambiguities.
    """
    hay = _fold(f'{text} {outcome or ""}')
    scored = sorted(((sum(1 for k in c['keywords'] if _word_hit(_fold(k), hay)), c['skill_id'])
                     for c in S.all_skills()), reverse=True)
    if len(scored) > 1 and scored[0][0] > scored[1][0] and scored[0][0] > 0:
        return scored[0][1]
    return None


def _fallback_candidate(text, reply, out, devices=None):
    """Build the deterministic resolution after a model abstention, or None.

    Fabric-scoped skills get the virtual target injected when the model supplied
    none; every other skill still needs model-provided targets (no guessing)."""
    if not isinstance(reply, dict):
        return None
    from ..runtime import tutorial_help as H
    params = reply['params'] if isinstance(reply.get('params'), dict) else {}
    # A help question that names a guide topic is answered from the guides first: the skill keywords of a
    # debugging question ("the server won't start") would otherwise tie with the skill it is about.
    topic = H.match_topic(text) if H.is_help_question(text) else None
    if topic is not None:
        fb, params = 'help.tutorial', {'topic': topic}
    else:
        fb = _keyword_fallback(text, reply.get('outcome'))
        if fb is None:
            return None
        if fb == 'help.tutorial':
            params = _help_params(text, params)
            if params is None:
                return None
    targets = reply.get('targets')
    if not targets:
        targets = _infer_read_only_target(fb, text, devices)
        if targets is None:
            if S.get(fb)['targets'] != ['fabric']:
                return None
            targets = [{'kind': 'category', 'ref': 'fabric'}]
    try:
        cand = dict(out, status='resolved', skill_id=fb,
                    outcome=str(reply.get('outcome') or text)[:300],
                    targets=_fold_targets(targets),
                    params=params,
                    confidence=0.6,
                    ambiguities=['deterministic catalog match after model abstention'])
        S.resolve(fb, cand['params'])
        if I.validate_intent(cand):
            return None
        return _hesitation_guard(cand, devices=devices)
    except (S.SkillError, ValueError, TypeError, AttributeError):
        return None


# ---- read-only skills the rules may resolve on their own -------------------------------------------------
# help.tutorial only reads the guides; capability_probe only measures (consent 'none'). For these two, and only
# these, a deterministic rule may complete what the model left out: the help topic, or the one device the
# request names by kind when exactly one such device is known. Every other skill keeps "no guessing".
_PROBE_KINDS = {
    'tv': ('tv', 'tele', 'teles', 'television', 'televiseur', 'telly'),
    'phone': ('phone', 'telephone', 'smartphone', 'portable', 'mobile', 'tablet', 'tablette'),
    'watch': ('watch', 'montre', 'smartwatch'),
}
_PROBE_RX = re.compile(r'\b(capabilit\w*|capacit\w*|sait faire|peut faire|savent faire|peuvent faire|can do|'
                       r'what can|que peut|que sait|probe|sonde\w*|teste ce que|test what|mesure ce que|measure what)\b')


def _repair_help_reply(reply, text):
    """Complete a help reply the model shaped wrongly, or return it unchanged.

    Three shapes were measured on the trained model: a topic id written as words ('adb enable'), a guide
    topic id where a skill id belongs ('adb_enable'), and a help reply with no target, which ended in a
    "which device" question because a resolved intent needs one. help.tutorial is read-only and its target
    is the fixed virtual 'fabric' category, so each repair only fixes a name or fills that fixed read: the
    topic still comes from the guides' own match, no other skill is touched, and an order (no help marker)
    never becomes a tutorial. Every repair is written in the ambiguities."""
    from ..runtime import tutorial_help as H
    sid = reply.get('skill_id')
    params = reply.get('params') if isinstance(reply.get('params'), dict) else {}
    notes = []
    converted = False
    if sid != 'help.tutorial':
        real = H.normalise_topic(sid) if isinstance(sid, str) else None
        if real is None or not H.is_help_question(text):
            return reply
        notes.append('unknown skill %r names a help topic; read as help.tutorial with topic %s'
                     % (sid[:40], real))
        sid, params, converted = 'help.tutorial', {'topic': real}, True
    elif set(params) - {'topic'}:
        return reply        # a field help.tutorial does not take: keep the refusal
    topic = params.get('topic')
    if topic is not None:
        fixed = H.normalise_topic(topic)
        if fixed is None:
            fixed = H.match_topic(text) or 'index'
            notes.append('help topic %r unknown; deterministic match: %s' % (str(topic)[:40], fixed))
        elif fixed != topic:
            notes.append('help topic %r written as words; id: %s' % (str(topic)[:40], fixed))
        params = {'topic': fixed}
    targets = reply.get('targets')
    if converted or not targets:
        targets = [{'kind': 'category', 'ref': 'fabric'}]
        notes.append('help.tutorial reads the guides: the fixed fabric target is used')
    if not notes:
        return reply
    return dict(reply, skill_id=sid, targets=targets, params=params,
                ambiguities=list(reply.get('ambiguities') or []) + notes)


def _help_params(text, params):
    """help.tutorial params after a deterministic check, or None when the request is not a help question."""
    from ..runtime import tutorial_help as H
    if not H.is_help_question(text):
        return None
    topic = H.normalise_topic(params.get('topic')) if isinstance(params, dict) else None
    if topic is None:
        topic = H.match_topic(text) or 'index'
    return {'topic': topic}


def _infer_read_only_target(skill_id, text, devices):
    """The single device a read-only probe request names by kind ("la TV"), or None. Never for other skills."""
    if skill_id != 'capability_probe' or not devices:
        return None
    toks = set(re.findall(r'[a-z0-9]+', _fold(text)))
    kinds = [k for k, words in _PROBE_KINDS.items() if toks & set(words)]
    if len(kinds) != 1:
        return None
    want = {'tv': ('tv',), 'phone': ('phone', 'tablet', 'android'), 'watch': ('watch',)}[kinds[0]]
    hits = [d for d in _iter_devices(devices) if _fold(str(d.get('category') or '')) in want]
    if len(hits) != 1:
        return None
    key = hits[0].get('key') or hits[0].get('device_key') or hits[0].get('label')
    if not isinstance(key, str) or not I._INTENT_RE.match(key):
        return None
    return [{'kind': 'device', 'ref': key}]


def read_only_rules(text, lang, devices=None, doc=None):
    """A resolved intent for help.tutorial or capability_probe from rules alone (no model), else None.

    Used when no local model answers: help questions are most needed exactly then."""
    from ..runtime import tutorial_help as H
    try:
        base = doc if isinstance(doc, dict) else I.new_intent(text, lang)
    except I.IntentError:
        return None
    base = dict(base, provenance={'parser': 'rules', 'model_id': None})
    folded = _fold(text)
    cand = None
    if _PROBE_RX.search(folded):
        targets = _infer_read_only_target('capability_probe', text, devices)
        if targets:
            cand = dict(base, status='resolved', skill_id='capability_probe', targets=targets, params={},
                        outcome='measure what the device can do', confidence=0.6,
                        ambiguities=['deterministic rule: read-only probe of the one device named'])
    if cand is None and H.is_help_question(text):
        topic = H.match_topic(text)
        if topic:
            cand = dict(base, status='resolved', skill_id='help.tutorial', params={'topic': topic},
                        targets=[{'kind': 'category', 'ref': 'fabric'}],
                        outcome='help: %s' % topic, confidence=0.6,
                        ambiguities=['deterministic rule: help topic matched in the guides'])
    if cand is None:
        return None
    try:
        S.resolve(cand['skill_id'], cand['params'])
    except S.SkillError:
        return None
    return None if I.validate_intent(cand) else cand



# Skills that act on one fixed kind of device must be asked about that device. A request that never names it
# ("sors les poubelles" -> empty the vacuum's dust bin) is the model hesitating: OpenBridge asks before going on.
# Typos are tolerated (similarity >= 0.8 on words of 4+ letters); measured on the training generator, 99.8 % of the
# vacuum requests and 99.3 % of the TV requests still go straight through.
_DEVICE_WORDS = {
    'vacuum': ('aspirateur', 'aspi', 'robot', 'robots', 'vacuum', 'hoover', 'roomba', 'menage', 'nettoyage', 'nettoie',
               'nettoyer', 'clean', 'cleaning', 'poussiere', 'dust', 'dustbin', 'bac', 'base', 'dock', 'charge', 'recharge',
               'recharger', 'charger', 'balai', 'sol', 'floor', 'floors', 'autovidage', 'selfempty'),
    'tv': ('tv', 'tele', 'teles', 'television', 'televiseur', 'telly', 'ecran', 'screen', 'volume', 'son', 'sound',
           'youtube', 'netflix', 'prime', 'disney', 'spotify', 'twitch', 'plex', 'vlc', 'kodi', 'canal', 'mycanal', 'app',
           'appli', 'application', 'louder', 'plus', 'moins', 'fort'),
    'light': ('light', 'lights', 'lamp', 'lamps', 'bulb', 'lumiere', 'lumieres', 'lampe', 'lampes', 'ampoule',
              'ampoules', 'plafonnier', 'eclairage'),
    'plug': ('plug', 'plugs', 'socket', 'prise', 'prises', 'multiprise'),
    'fan': ('fan', 'fans', 'ventilateur', 'ventilo'),
    'media_player': ('speaker', 'speakers', 'sonos', 'enceinte', 'enceintes', 'player', 'lecteur',
                     'music', 'musique', 'song', 'songs', 'chanson', 'chansons', 'track', 'tracks',
                     'piste', 'audio', 'podcast', 'radio', 'media'),
    'thermostat': ('thermostat', 'heating', 'heater', 'climate', 'ac', 'chauffage', 'radiateur', 'clim', 'climatisation'),
    'cover': ('cover', 'blind', 'blinds', 'shutter', 'shutters', 'curtain', 'curtains', 'volet', 'volets', 'store',
              'stores', 'rideau', 'rideaux'),
    'lock': ('lock', 'door', 'serrure', 'porte', 'verrou'),
    'computer': ('pc', 'computer', 'laptop', 'desktop', 'ordinateur', 'ordi'),
    'appliance': ('appliance', 'device', 'appareil'),
}
_DEVICE_NAMES = {
    'vacuum': ('le robot aspirateur', 'the robot vacuum'),
    'tv': ('la télé', 'the TV'),
    'light': ('la lumière', 'the light'),
    'plug': ('la prise', 'the smart plug'),
    'fan': ('le ventilateur', 'the fan'),
    'media_player': ("l'enceinte", 'the speaker'),
    'thermostat': ('le thermostat', 'the thermostat'),
    'cover': ('les volets', 'the blinds'),
    'lock': ('la serrure', 'the lock'),
    'computer': ("l'ordinateur", 'the computer'),
    'appliance': ("l'appareil", 'the appliance'),
}
_FAMILY_ALIASES = {
    'vacuum': 'vacuum',
    'tv': 'tv',
    'app': 'tv',
    'light': 'light',
    'lights': 'light',
    'lamp': 'light',
    'plug': 'plug',
    'plugs': 'plug',
    'switch': 'plug',
    'fan': 'fan',
    'media_player': 'media_player',
    'speaker': 'media_player',
    'media': 'media_player',
    'thermostat': 'thermostat',
    'climate': 'thermostat',
    'heater': 'thermostat',
    'cover': 'cover',
    'blind': 'cover',
    'shutter': 'cover',
    'curtain': 'cover',
    'lock': 'lock',
    'computer': 'computer',
    'pc': 'computer',
    'appliance': 'appliance',
}
_LIVE_STOPWORDS = frozenset({
    'a', 'an', 'the', 'it', 'its', 'this', 'that', 'these', 'those', 'them', 'they',
    'me', 'my', 'mine', 'you', 'your', 'he', 'she', 'we', 'our', 'all', 'one', 'some',
    'to', 'of', 'in', 'on', 'off', 'up', 'down', 'at', 'by', 'for', 'from', 'with',
    'is', 'are', 'be', 'do', 'does', 'can', 'please', 'now', 'here', 'there',
    'turn', 'switch', 'set', 'start', 'stop', 'open', 'close', 'pause', 'resume',
    'le', 'la', 'les', 'un', 'une', 'des', 'du', 'de', 'd', 'l', 'au', 'aux',
    'ce', 'cet', 'cette', 'ces', 'ca', 'cela', 'mon', 'ma', 'mes', 'ton', 'ta', 'tes',
    'son', 'sa', 'ses', 'notre', 'nos', 'votre', 'vos', 'leur', 'leurs',
    'il', 'elle', 'ils', 'elles', 'on', 'je', 'tu', 'nous', 'vous', 'moi', 'toi', 'lui',
    'en', 'y', 'et', 'ou', 'dans', 'sur', 'sous', 'pour', 'par', 'avec', 'sans',
    'tout', 'tous', 'toute', 'toutes', 'est', 'sont', 'svp', 'stp', 'merci',
    'allume', 'eteins', 'ouvre', 'ferme', 'lance', 'arrete', 'mets', 'coupe',
})


def _skill_families(sid):
    if not isinstance(sid, str) or not sid:
        return ()
    fams = []
    s_low = sid.lower()
    if s_low.startswith(('media_player.', 'media_player_')):
        fams.append('media_player')
    else:
        head = re.split(r'[._]', s_low, maxsplit=1)[0]
        if head in _FAMILY_ALIASES:
            fams.append(_FAMILY_ALIASES[head])
    skill = S.get(sid)
    if isinstance(skill, dict):
        for t in skill.get('targets') or ():
            if isinstance(t, str):
                fam = _FAMILY_ALIASES.get(t.lower())
                if fam and fam not in fams:
                    fams.append(fam)
    return tuple(fams)


def _skill_family(sid):
    fams = _skill_families(sid)
    if not fams:
        return None
    if len(fams) == 1:
        return fams[0]
    s_low = sid.lower()
    if s_low.startswith(('media_player.', 'media_player_')):
        return 'media_player'
    head = re.split(r'[._]', s_low, maxsplit=1)[0]
    if head in _FAMILY_ALIASES:
        return _FAMILY_ALIASES[head]
    return 'appliance'


_TUYA_SWITCH_EXTRA_WORDS = (
    'douille', 'douilles', 'lumiere', 'lumieres', 'lampe', 'lampes',
    'ampoule', 'ampoules', 'light', 'lights', 'lamp', 'lamps', 'socket', 'sockets',
)
_SKILL_EXTRA_DEVICE_WORDS = {
    'tuya.turn_on': _TUYA_SWITCH_EXTRA_WORDS,
    'tuya.turn_off': _TUYA_SWITCH_EXTRA_WORDS,
}


def _mentions_words(words, text):
    import difflib
    from ..ai.voice_normalize import fold
    toks = fold(text).split()
    for t in toks + [a + b for a, b in zip(toks, toks[1:])]:
        for w in words:
            if t == w or (len(w) >= 4 and len(t) >= 4 and difflib.SequenceMatcher(None, t, w).ratio() >= 0.8):
                return True
    return False


def mentions_device(family, text):
    return _mentions_words(_DEVICE_WORDS.get(family, ()), text)


def _iter_devices(devices):
    if not devices:
        return ()
    if isinstance(devices, dict):
        if any(k in devices for k in ('label', 'name', 'display_name', 'friendly_name', 'aliases', 'alias')):
            return (devices,)
        return tuple(v for v in devices.values() if isinstance(v, dict))
    if isinstance(devices, (list, tuple, set)):
        return tuple(d for d in devices if isinstance(d, dict))
    return ()


def _device_categories(dev):
    cats = set()
    for k in ('category', 'device_category', 'type', 'device_type', 'kind', 'domain', 'family', 'role'):
        v = dev.get(k)
        if isinstance(v, str) and v.strip():
            c = _fold(v).strip()
            cats.add(c)
            if c in _FAMILY_ALIASES:
                cats.add(_FAMILY_ALIASES[c])
    for k in ('categories', 'targets', 'tags'):
        vs = dev.get(k)
        if isinstance(vs, (list, tuple, set)):
            for v in vs:
                if isinstance(v, str) and v.strip():
                    c = _fold(v).strip()
                    cats.add(c)
                    if c in _FAMILY_ALIASES:
                        cats.add(_FAMILY_ALIASES[c])
    return cats


def _device_labels(dev):
    names = []
    for k in ('label', 'name', 'display_name', 'friendly_name'):
        v = dev.get(k)
        if isinstance(v, str) and v.strip():
            names.append(v)
    for k in ('aliases', 'alias'):
        v = dev.get(k)
        if isinstance(v, str) and v.strip():
            names.append(v)
        elif isinstance(v, (list, tuple, set)):
            for item in v:
                if isinstance(item, str) and item.strip():
                    names.append(item)
    return names


def _skill_target_categories(sid, fams):
    cats = set(fams)
    skill = S.get(sid)
    if isinstance(skill, dict):
        for t in skill.get('targets') or ():
            if isinstance(t, str) and t.strip():
                c = _fold(t).strip()
                cats.add(c)
                if c in _FAMILY_ALIASES:
                    cats.add(_FAMILY_ALIASES[c])
    return cats


def _mentions_live_device(sid, fams, text, devices):
    utt_toks = re.findall(r'[a-z0-9]+', _fold(text))
    if not utt_toks:
        return False
    utt_norm = ' ' + ' '.join(utt_toks) + ' '
    skill_cats = _skill_target_categories(sid, fams)
    if not skill_cats:
        return False
    for dev in _iter_devices(devices):
        if not (_device_categories(dev) & skill_cats):
            continue
        for raw_name in _device_labels(dev):
            toks = re.findall(r'[a-z0-9]+', _fold(raw_name))
            while toks and toks[0] in _LIVE_STOPWORDS:
                toks = toks[1:]
            while toks and toks[-1] in _LIVE_STOPWORDS:
                toks = toks[:-1]
            if not toks:
                continue
            if len(toks) == 1 and (len(toks[0]) < 2 or toks[0] in _LIVE_STOPWORDS):
                continue
            if all(t in _LIVE_STOPWORDS or len(t) < 2 for t in toks):
                continue
            if (' ' + ' '.join(toks) + ' ') in utt_norm:
                return True
    return False


_ON_OFF = {'home.turn_on': 'on', 'tuya.turn_on': 'on', 'tv_wake': 'on', 'home.turn_off': 'off', 'tuya.turn_off': 'off',
           'tv_sleep': 'off'}
_ROBOT_TWINS = {'vacuum.start': 'home.vacuum_start', 'vacuum.pause': 'home.vacuum_pause', 'vacuum.dock': 'home.vacuum_dock'}


def _target_device(target, devices):
    """The one listed device a ref names exactly (label or alias, accents and punctuation ignored), or None."""
    from ..ai.command_codec import safe_label
    ref = safe_label(target.get('ref') or '').casefold()
    hits = [d for d in _iter_devices(devices) if ref and ref in {safe_label(n).casefold() for n in _device_labels(d)}]
    return hits[0] if len(hits) == 1 else None


def _fit_skill(resolved, devices):
    """The same order through the adapter this device really has: a Tuya socket, a Home Assistant robot, a TV.

    The model hears "turn on" and "start"; which adapter carries it is a fact of the registry, not of the words."""
    if resolved.get('status') != 'resolved' or not devices or resolved.get('actions') or len(resolved['targets']) != 1:
        return resolved
    sid = resolved['skill_id']
    dev = _target_device(resolved['targets'][0], devices)
    if dev is None:
        return resolved
    fitted = sid
    if sid in _ON_OFF:
        from . import device_names
        fitted = device_names.action_for(dev, _ON_OFF[sid])[0] or sid
    elif sid in _ROBOT_TWINS or sid in _ROBOT_TWINS.values():
        ha = (dev.get('ha_entity') or '').startswith('vacuum.') if isinstance(dev.get('ha_entity'), str) else False
        tuya = 'TUYA_LOCAL' in (dev.get('handles') or {})
        if ha and not tuya:
            fitted = _ROBOT_TWINS.get(sid, sid)
        elif tuya and not ha:
            fitted = {v: k for k, v in _ROBOT_TWINS.items()}.get(sid, sid)
    return resolved if fitted == sid or S.get(fitted) is None else dict(resolved, skill_id=fitted)


_ROOM_WORDS = frozenset('salon cuisine chambre bureau entree couloir garage terrasse jardin cave grenier buanderie sejour '
                        'living room kitchen bedroom office hallway bathroom garden basement attic laundry lounge'.split())
_POINTS_BACK = re.compile(r"\b(?:it|that one|this one|them|same|again|celle|celui|ceux|ca|cela|encore|pareil|meme)\b|"
                          r"[a-z]-(?:le|la|les)\b|^(?:et|and)\b")


def _points_back(text):
    """A request that leans on the previous one: a pronoun, or a single word of its own ("pause")."""
    folded = _fold(text)
    own = [w for w in re.findall(r'[a-z]+', folded) if len(w) >= 3 and w not in _LIVE_STOPWORDS]
    return len(own) <= 1 or bool(_POINTS_BACK.search(folded))


def _heard_target(resolved, devices, context_hint):
    """True when the words really point at the chosen device: its name is said, its room for a light or a thermostat,
    or the request leans on the device of the previous turn. A target the words do not support stays a question."""
    recent = set()
    raw_text = resolved.get('raw_text') or ''
    # Rubbish in the kitchen is not the kitchen's robot, and a cold living room is not its TV.
    room_counts = not {'vacuum', 'tv', 'media_player'} & set(_skill_families(resolved.get('skill_id') or ''))
    if isinstance(context_hint, dict):
        from ..ai.command_codec import safe_label
        turns = context_hint.get('local_turns') or context_hint.get('recent_turns') or context_hint.get('turns') or ()
        for turn in list(turns)[-1:] if _points_back(raw_text) else ():
            for d in (turn.get('devices') or ()) if isinstance(turn, dict) else ():
                recent.add(safe_label((d or {}).get('label') or '').casefold())
    targets = resolved.get('targets') or []
    for t in targets:
        dev = _target_device(t, devices)
        if dev is None:
            return False
        if recent & {n for n in (_fold(x).strip() for x in _device_labels(dev)) if n}:
            continue
        def parts(names):
            return {w for name in names for w in re.findall(r'[a-z0-9]+', _fold(name))
                    if len(w) >= 3 and w not in _LIVE_STOPWORDS}
        room = parts([str(dev.get('room') or dev.get('area') or '')])
        words = parts(_device_labels(dev)) | room if room_counts else parts(_device_labels(dev)) - room - _ROOM_WORDS
        if not words or not _mentions_words(words, raw_text):
            return False
    return bool(targets)


def one_action(doc):
    """Several understood actions become a question: approval, receipts and Undo handle one action per order."""
    actions = doc.get('actions')
    if not actions:
        return doc
    names = [' '.join([a['skill_id']] + [str(t.get('ref')) for t in a.get('targets') or ()]) for a in actions][:4]
    q = ("J'ai compris %d actions. Donnez-moi un seul ordre à la fois : lequel d'abord ?" if doc.get('lang') == 'fr'
         else 'I understood %d actions. Give me one order at a time: which one first?') % len(actions)
    return dict({k: v for k, v in doc.items() if k != 'actions'}, status='needs_clarification', skill_id=None,
                targets=[], params={}, clarifying_question=q, ambiguities=['several actions: ' + '; '.join(names)[:180]])


# One line per room, French and English. A room said aloud must be the room of the chosen device.
_SAME_ROOM = tuple(tuple(names.split(',')) for names in (
    'salon,sejour,living room,lounge,sitting room', 'cuisine,kitchen', 'chambre,bedroom', 'bureau,office',
    'couloir,entree,hallway,hall,corridor,entrance', 'garage', 'terrasse,terrace,balcon,balcony,patio',
    'jardin,garden,yard', 'cave,sous sol,basement,cellar', 'grenier,attic,loft', 'buanderie,laundry',
    'salle de bain,salle de bains,bathroom', 'salle a manger,dining room', 'toilettes,wc,toilet'))


def _rooms_in(text):
    words = ' ' + ' '.join(re.findall(r'[a-z0-9]+', _fold(text))) + ' '
    words = words.replace(' ordinateur de bureau ', ' ordinateur ')
    return {names[0] for names in _SAME_ROOM if any(' %s ' % n in words for n in names)}


def _wrong_room(resolved, devices):
    """The room that was said when no chosen device is there ("the laundry light" -> the kitchen light), else None.

    Lights, sockets, covers and heating only: a robot or a TV is often named with a room it does not stand in."""
    if not (resolved.get('skill_id') or '').startswith(('home.', 'tuya.')):
        return None
    said = _rooms_in(resolved.get('raw_text') or '')
    for target in resolved.get('targets') or () if said else ():
        dev = _target_device(target, devices) if target.get('kind') == 'device' else None
        if dev is not None and not {'vacuum', 'tv', 'media_player'} & _device_categories(dev) and not said & _rooms_in(' , '.join(
                [str(dev.get('room') or dev.get('area') or '')] + [str(n) for n in _device_labels(dev)])):
            return sorted(said)[0]
    return None


def _hesitation_guard(resolved, devices=None, context_hint=None):
    """A resolved fixed-device skill whose request never names the device becomes a question, never an action.

    Fresh requests only: a follow-up ("pause it") takes its device from the conversation (nl_followup)."""
    if resolved.get('status') != 'resolved':
        return resolved
    sid = resolved.get('skill_id') or ''
    if devices and _wrong_room(resolved, devices):
        q = ("Je ne trouve pas cet appareil dans la pièce demandée. Lequel voulez-vous ?" if resolved.get('lang') == 'fr'
             else 'I cannot find that device in the room you named. Which one do you mean?')
        return dict(resolved, status='needs_clarification', clarifying_question=q,
                    ambiguities=['no such device in that room (model proposed %s)' % sid])
    fams = _skill_families(sid)
    if not fams:
        return resolved
    raw_text = resolved.get('raw_text') or ''
    if any(mentions_device(f, raw_text) for f in fams):
        return resolved
    extra_words = _SKILL_EXTRA_DEVICE_WORDS.get(sid)
    if extra_words and _mentions_words(extra_words, raw_text):
        return resolved
    if devices and (_mentions_live_device(sid, fams, raw_text, devices)
                    or _heard_target(resolved, devices, context_hint)):
        return resolved
    fam = _skill_family(sid) or fams[0]
    fr = resolved.get('lang') == 'fr'
    name = _DEVICE_NAMES[fam][0 if fr else 1]
    q = ('Vous parlez de %s ? Votre demande ne le mentionne pas : dites-le pour que je continue.' % name) if fr \
        else ('Do you mean %s? Your request does not mention it: say so and I will go on.' % name)
    return dict(resolved, status='needs_clarification', clarifying_question=q,
                ambiguities=['device not mentioned: %s (model proposed %s)' % (fam, resolved['skill_id'])])


def _invalid_model_doc(doc, devices=None):
    """A model document that fails the contract becomes a plain question or refusal, never a schema dump."""
    fr = doc.get('lang') == 'fr'
    if not devices:
        return dict(doc, status='escalation_required',
                    ambiguities=[("Aucun appareil n'est connecté : je ne peux pas lancer cette action." if fr
                                  else 'No device is connected: I cannot run this action.')])
    question = 'Quel appareil et quelle action exactement ?' if fr else 'Which device and action exactly?'
    return dict(doc, status='needs_clarification', clarifying_question=question,
                ambiguities=['the model target was incomplete'])


_REQUIRED_REPLY_KEYS = frozenset({
    'outcome', 'skill_id', 'targets', 'params', 'confidence',
    'ambiguities', 'clarifying_question',
})
_OPTIONAL_REPLY_KEYS = frozenset({'actions', 'schema_version'})


def _validate_composed_actions(raw_actions, doc, conf, devices):
    if not isinstance(raw_actions, list) or not raw_actions or len(raw_actions) > MAX_COMPOSED_ACTIONS:
        return None, dict(doc, status='escalation_required', ambiguities=['model actions shape invalid'])
    validated = []
    for item in raw_actions:
        if not isinstance(item, dict) or set(item) - {'skill_id', 'targets', 'params', 'outcome'}:
            return None, dict(doc, status='escalation_required', ambiguities=['model action malformed'])
        a_sid = item.get('skill_id')
        if not isinstance(a_sid, str) or S.get(a_sid) is None:
            return None, dict(doc, status='unsupported',
                              ambiguities=[f'model proposed unknown skill {a_sid}'])
        a_tg = item.get('targets')
        a_params = item.get('params', {})
        if not isinstance(a_tg, list) or len(a_tg) > 8 or not isinstance(a_params, dict):
            return None, dict(doc, status='escalation_required', ambiguities=['model action shape invalid'])
        folded_tg = _fold_targets(a_tg)
        try:
            S.resolve(a_sid, a_params)
        except (S.SkillError, ValueError, TypeError, AttributeError):
            return None, _invalid_model_doc(doc, devices)
        sub_doc = dict(doc, status='resolved',
                       outcome=str(item.get('outcome') or a_sid)[:300],
                       skill_id=a_sid, targets=folded_tg, params=dict(a_params),
                       confidence=float(conf), ambiguities=[])
        if I.validate_intent(sub_doc):
            return None, _invalid_model_doc(doc, devices)
        entry = {'skill_id': a_sid, 'targets': folded_tg, 'params': dict(a_params)}
        if isinstance(item.get('outcome'), str) and item['outcome'].strip():
            entry['outcome'] = item['outcome'].strip()[:300]
        validated.append(entry)
    return validated, None


def _interpret(doc, reply, parser, model_id, devices=None):
    doc = dict(doc, provenance={'parser': parser, 'model_id': model_id})
    if not isinstance(reply, dict):
        return dict(doc, status='escalation_required',
                    ambiguities=['model reply malformed'])
    extra_keys = set(reply) - (_REQUIRED_REPLY_KEYS | _OPTIONAL_REPLY_KEYS)
    has_actions = 'actions' in reply and reply['actions'] is not None
    if extra_keys:
        return dict(doc, status='escalation_required',
                    ambiguities=['model reply malformed'])
    if not _REQUIRED_REPLY_KEYS.issubset(set(reply)):
        if has_actions and isinstance(reply.get('actions'), list) and reply['actions'] and isinstance(reply['actions'][0], dict):
            first = reply['actions'][0]
            reply = dict(reply)
            reply.setdefault('outcome', str(first.get('outcome') or first.get('skill_id') or ''))
            reply.setdefault('skill_id', first.get('skill_id'))
            reply.setdefault('targets', first.get('targets', []))
            reply.setdefault('params', first.get('params', {}))
            reply.setdefault('confidence', 0.9)
            reply.setdefault('ambiguities', [])
            reply.setdefault('clarifying_question', None)
        else:
            return dict(doc, status='escalation_required',
                        ambiguities=['model reply malformed'])
    reply = _repair_help_reply(reply, doc.get('raw_text') or '')
    sid = reply['skill_id']
    if sid is None and not has_actions:
        if reply['clarifying_question']:
            amb = reply['ambiguities'] if isinstance(reply['ambiguities'], list) else []
            return dict(doc, status='needs_clarification',
                        clarifying_question=str(reply['clarifying_question'])[:300],
                        ambiguities=[str(a)[:200] for a in amb][:8])
        return dict(doc, status='unsupported',
                    ambiguities=['no registered skill matches'])
    conf = reply['confidence']
    if not isinstance(conf, (int, float)) or isinstance(conf, bool) or conf < MIN_CONFIDENCE:
        return dict(doc, status='escalation_required',
                    ambiguities=['model confidence below 0.5'])
    validated_actions = None
    if has_actions:
        validated_actions, err_doc = _validate_composed_actions(reply['actions'], doc, conf, devices)
        if err_doc is not None:
            return err_doc
        if sid is None:
            sid = validated_actions[0]['skill_id']
            reply = dict(reply, skill_id=sid, targets=validated_actions[0]['targets'],
                         params=validated_actions[0]['params'])
    if S.get(sid) is None:
        return dict(doc, status='unsupported',
                    ambiguities=[f'model proposed unknown skill {sid}'])
    tg, amb = reply['targets'], reply['ambiguities']
    if not isinstance(tg, list) or len(tg) > 8 or not isinstance(amb, list):
        return dict(doc, status='escalation_required',
                    ambiguities=['model reply shape invalid'])
    folded_tg = _fold_targets(tg)
    try:
        resolved = dict(doc, status='resolved', outcome=str(reply['outcome'])[:300],
                        skill_id=sid, targets=folded_tg, params=reply['params'],
                        confidence=float(conf),
                        ambiguities=[str(a)[:200] for a in reply['ambiguities']][:8])
        S.resolve(sid, reply['params'] if isinstance(reply['params'], dict) else {'!': 1})
    except (S.SkillError, ValueError, TypeError, AttributeError):
        return _invalid_model_doc(doc, devices)
    if I.validate_intent(resolved):
        return _invalid_model_doc(doc, devices)
    if validated_actions and len(validated_actions) > 1:
        resolved = dict(resolved, actions=validated_actions)
    return resolved


class CustomIntentTransport:
    """Strict NL-parse transport over the owner's connected provider.

    The provider must have been connected by hand (registry check on every call). Replies must
    be a single JSON object; anything else becomes TransportError (-> escalation_required).
    Provider-reported token usage, when present, is kept on self.last_usage for receipts.
    """

    def __init__(self, entry, send=None, vault=None, providers_path=None):
        from ..ai import custom_provider
        self.entry = entry
        self.execution = custom_provider.execution(entry)
        self._t = custom_provider.ProviderTransport(entry, send=send, vault=vault)
        self.model_id, self.endpoint = self._t.model_id, self._t.endpoint
        self._providers_path = providers_path
        self.last_usage = None

    def ready(self):
        return True

    def __call__(self, prompt):
        from ..ai import custom_provider, registry
        try:
            registry.require(self.model_id, self.endpoint, providers_path=self._providers_path)
        except registry.RegistryInvalid as e:
            raise TransportError(str(e)) from None
        try:
            out, raw = self._t.chat_json(prompt)
        except custom_provider.ProviderError as e:
            raise TransportError('connected provider: %s' % e) from None
        usage = raw.get('usage') if isinstance(raw, dict) else None
        self.last_usage = {'usage': dict(usage), 'provider': self.entry['name']} \
            if isinstance(usage, dict) else {'provider': self.entry['name']}
        return out


def parse(text, lang, quality, local_transport, cloud_transport=None,
          medium_transport=None, cloud_allowed=False, before_cloud=None,
          devices=None, context_hint=None):
    doc = I.new_intent(text, lang)
    if quality not in ('low', 'medium', 'high', 'auto'):
        raise ValueError('quality must be low|medium|high|auto')
    plan = {'low': [('low', local_transport, 'local')],
            'medium': [('medium', medium_transport, 'local')],
            'high': [('high', cloud_transport, 'cloud')],
            'auto': [('low', local_transport, 'local'),
                     ('medium', medium_transport, 'local')] if medium_transport
            else [('low', local_transport, 'local')]}[quality]
    skip = object()
    cloud_sent = [False]   # at most ONE send to the connected provider per parse

    def gated(tier, transport, parser):
        if transport is None:
            return skip
        if parser == 'cloud':
            cloud_sent[0] = True
        if parser == 'cloud' and before_cloud is not None:
            try:
                before_cloud()
            except Exception as e:
                raise _GateBlocked(str(e)[:200])
        try:
            return _ask_transport(transport, text, lang, devices, context_hint)
        except TransportError:
            return skip

    for tier, transport, parser in plan:
        try:
            reply = gated(tier, transport, parser)
        except _GateBlocked as e:
            return dict(doc, status='escalation_required', ambiguities=[str(e)])
        if reply is skip:
            continue
        out = _hesitation_guard(
            _interpret(doc, reply, parser,
                       getattr(transport, 'answered_by', None)
                       or (TIERS[tier][0] if tier in TIERS else getattr(transport, 'model_id', None)),
                       devices=devices),
            devices=devices, context_hint=context_hint)
        out = _fit_skill(out, devices)
        if out['status'] == 'unsupported' and 'no registered skill matches' in out['ambiguities']:
            cand = _fallback_candidate(text, reply, out, devices=devices)
            if cand is not None:
                return cand
        if out['status'] in ('resolved', 'unsupported', 'needs_clarification'):
            return out
        doc = out
    if quality in ('high', 'auto') and cloud_sent[0]:
        # The plan already spent its single connected-provider attempt; never send again.
        return dict(doc, status='escalation_required',
                    ambiguities=list(doc.get('ambiguities') or []) + ['cloud reply was not usable; not retried'])
    if quality in ('high', 'auto'):
        if cloud_transport is not None and cloud_allowed:
            if before_cloud is not None:
                try:
                    before_cloud()
                except Exception as e:
                    return dict(doc, status='escalation_required', ambiguities=[str(e)[:200]])
            try:
                reply = _ask_transport(cloud_transport, text, lang, devices, context_hint)
            except TransportError:
                pass
            else:
                out = _hesitation_guard(
                    _interpret(doc, reply, 'cloud', getattr(cloud_transport, 'model_id', None),
                               devices=devices),
                    devices=devices, context_hint=context_hint)
                out = _fit_skill(out, devices)
                if out['status'] == 'unsupported' and 'no registered skill matches' in out['ambiguities']:
                    cand = _fallback_candidate(text, reply, out, devices=devices)
                    if cand is not None:
                        return cand
                if out['status'] in ('resolved', 'unsupported', 'needs_clarification'):
                    return out
                doc = out
        else:
            return dict(doc, status='escalation_required',
                        ambiguities=list(doc.get('ambiguities') or [])
                        + ['the connected AI needs explicit authorization (or none is connected)'])
    if doc['status'] == 'draft':
        ruled = read_only_rules(text, lang, devices, doc)
        if ruled is not None:
            return ruled
        doc = dict(doc, status='escalation_required',
                   ambiguities=['all local tiers failed'])
    return doc
