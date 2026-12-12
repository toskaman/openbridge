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
import unicodedata

from src.runtime import intent as I
from src.runtime import skills as S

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


def high_tier(providers_path=None):
    """(model, endpoint) of the owner's active connected provider, or (None, None)."""
    from src.ai import custom_provider
    entry = custom_provider.active(providers_path)
    if entry is None:
        return None, None
    return entry['model'], custom_provider.endpoint(entry)
MIN_CONFIDENCE = 0.5


class TransportError(Exception):
    pass


class _GateBlocked(Exception):
    pass


INTENT_SCHEMA = {'type': 'object', 'additionalProperties': False,
    'required': ['outcome', 'skill_id', 'targets', 'params', 'confidence',
                 'ambiguities', 'clarifying_question'],
    'properties': {
        'outcome': {'type': 'string'},
        'skill_id': {'type': ['string', 'null']},
        'targets': {'type': 'array', 'maxItems': 8, 'items': {
            'type': 'object', 'additionalProperties': False,
            'required': ['kind', 'ref'],
            'properties': {'kind': {'type': 'string',
                                    'enum': ['device', 'group', 'category', 'room', 'originator']},
                           'ref': {'type': 'string'}}}},
        'params': {'type': 'object'},
        'confidence': {'type': 'number'},
        'ambiguities': {'type': 'array', 'maxItems': 8, 'items': {'type': 'string'}},
        'clarifying_question': {'type': ['string', 'null']}}}


class OllamaIntentTransport:
    """Strict NL-parse transport over a pinned local Ollama endpoint.

    Mirrors LocalMetaBroker's identity/digest/shape checks; the endpoint must be
    declared in the runtime manifest. Any deviation becomes TransportError, which
    the router turns into escalation_required — never a guessed command.
    """

    def __init__(self, model_id, endpoint, digest=None, catalog=None, chat=None, timeout=120):
        from src.ai.local_meta import local_request
        self.model_id, self.endpoint, self.digest = model_id, endpoint, digest
        self.last_ok = None   # last inference outcome: tags-present does not imply inference works
        self._catalog = catalog or (lambda: local_request('/api/tags', endpoint=endpoint))
        self._chat = chat or (lambda payload: local_request('/api/chat', payload,
                                                             endpoint=endpoint, timeout=timeout))

    def ready(self):
        try:
            rows = self._catalog().get('models', [])
            m = next((r for r in rows if r.get('name') == self.model_id), None)
            if m is None:
                return False
            if self.digest is not None:
                return m.get('digest', '').removeprefix('sha256:') == self.digest
            return True
        except Exception:
            return False

    def __call__(self, prompt):
        from src.ai import registry
        try:
            registry.require(self.model_id, self.endpoint)
        except registry.RegistryInvalid as e:
            self.last_ok = False
            raise TransportError(str(e)) from None
        payload = {'model': self.model_id, 'stream': False, 'format': INTENT_SCHEMA,
                   'keep_alive': '10m', 'options': {'temperature': 0, 'num_ctx': 4096},
                   'messages': [{'role': 'system', 'content':
                                  'Reply in English only as compact JSON matching the schema.'},
                                 {'role': 'user', 'content': prompt}]}
        try:
            r = self._chat(payload)
            if r.get('model') != self.model_id or r.get('done') is not True \
                    or r.get('done_reason') != 'stop':
                raise TransportError('model identity or completion state invalid')
            msg = r['message']
            if msg.get('tool_calls') or not isinstance(msg.get('content'), str) \
                    or len(msg['content']) > 16384:
                raise TransportError('unexpected output shape')
            for k in ('prompt_eval_count', 'eval_count'):
                if type(r.get(k)) is not int or not 0 <= r[k] <= 8192:
                    raise TransportError('usage metadata invalid')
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


class PreferredTransport:
    """OpenBridge's own command model first, the general model when it is absent or fails.

    `answered_by` names the model that produced the last reply, for the intent's provenance and the receipt.
    The fallback is tried only after the preferred model failed or is not installed, never in addition to a
    usable reply, so one request costs at most one call per model."""

    def __init__(self, preferred, fallback):
        self.preferred, self.fallback = preferred, fallback
        self.model_id = preferred.model_id
        self.endpoint = preferred.endpoint
        self.answered_by = None

    @property
    def last_ok(self):
        for t in (self.preferred, self.fallback):
            if getattr(t, 'last_ok', None) is not None:
                return t.last_ok
        return None

    def ready(self):
        return bool(self.preferred.ready() or self.fallback.ready())

    def __call__(self, prompt):
        self.answered_by = None
        if self.preferred.ready():
            try:
                out = self.preferred(prompt)
                self.answered_by = self.preferred.model_id
                return out
            except TransportError:
                pass
        out = self.fallback(prompt)
        self.answered_by = self.fallback.model_id
        return out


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


def _format_context_hint(context_hint):
    if isinstance(context_hint, str):
        return context_hint.strip()
    if isinstance(context_hint, dict):
        parts = [f'{k}={v}' for k, v in context_hint.items()
                 if v is not None and v != '' and v != [] and v != {}]
        return ', '.join(parts)
    return str(context_hint).strip() if context_hint else ''


def build_prompt(text, lang, context_hint=None, devices_hint=None):
    lines = ['You map a user request to ONE registered OpenBridge skill.',
             'Reply with ONLY a JSON object with exactly these keys: outcome (string),',
             'skill_id (string or null), targets (array of {kind, ref}), params (object),',
             'confidence (0..1), ambiguities (string array), clarifying_question (string or null).',
             'Use skill_id null + clarifying_question when ambiguous; unknown requests get',
             'skill_id null and confidence 0. Never invent a skill_id. Registered skills:']
    for c in S.all_skills():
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
    if context_hint:
        ctx_text = _format_context_hint(context_hint)
        if ctx_text:
            lines.append(
                f'Conversation context (active device): {ctx_text}. '
                'Do NOT switch to another device unless the user explicitly names it; '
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
    from src.runtime import tutorial_help as H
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
    from src.runtime import tutorial_help as H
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
    from src.runtime import tutorial_help as H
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
    from src.runtime import tutorial_help as H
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


def mentions_device(family, text):
    import difflib
    from src.ai.voice_normalize import fold
    toks = fold(text).split()
    words = _DEVICE_WORDS.get(family, ())
    for t in toks + [a + b for a, b in zip(toks, toks[1:])]:
        for w in words:
            if t == w or (len(w) >= 4 and len(t) >= 4 and difflib.SequenceMatcher(None, t, w).ratio() >= 0.8):
                return True
    return False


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


def _hesitation_guard(resolved, devices=None):
    """A resolved fixed-device skill whose request never names the device becomes a question, never an action.

    Fresh requests only: a follow-up ("pause it") takes its device from the conversation (nl_followup)."""
    if resolved.get('status') != 'resolved':
        return resolved
    sid = resolved.get('skill_id') or ''
    fams = _skill_families(sid)
    if not fams:
        return resolved
    raw_text = resolved.get('raw_text') or ''
    if any(mentions_device(f, raw_text) for f in fams):
        return resolved
    if devices and _mentions_live_device(sid, fams, raw_text, devices):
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


def _interpret(doc, reply, parser, model_id, devices=None):
    doc = dict(doc, provenance={'parser': parser, 'model_id': model_id})
    if (not isinstance(reply, dict) or set(reply) !=
            {'outcome', 'skill_id', 'targets', 'params', 'confidence',
             'ambiguities', 'clarifying_question'}):
        return dict(doc, status='escalation_required',
                    ambiguities=['model reply malformed'])
    reply = _repair_help_reply(reply, doc.get('raw_text') or '')
    sid = reply['skill_id']
    if sid is None:
        if reply['clarifying_question']:
            amb = reply['ambiguities'] if isinstance(reply['ambiguities'], list) else []
            return dict(doc, status='needs_clarification',
                        clarifying_question=str(reply['clarifying_question'])[:300],
                        ambiguities=[str(a)[:200] for a in amb][:8])
        return dict(doc, status='unsupported',
                    ambiguities=['no registered skill matches'])
    if S.get(sid) is None:
        return dict(doc, status='unsupported',
                    ambiguities=[f'model proposed unknown skill {sid}'])
    conf = reply['confidence']
    if not isinstance(conf, (int, float)) or isinstance(conf, bool) or conf < MIN_CONFIDENCE:
        return dict(doc, status='escalation_required',
                    ambiguities=['model confidence below 0.5'])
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
    return resolved


class CustomIntentTransport:
    """Strict NL-parse transport over the owner's connected provider.

    The provider must have been connected by hand (registry check on every call). Replies must
    be a single JSON object; anything else becomes TransportError (-> escalation_required).
    Provider-reported token usage, when present, is kept on self.last_usage for receipts.
    """

    def __init__(self, entry, send=None, vault=None, providers_path=None):
        from src.ai import custom_provider
        self.entry = entry
        self.execution = custom_provider.execution(entry)
        self._t = custom_provider.ProviderTransport(entry, send=send, vault=vault)
        self.model_id, self.endpoint = self._t.model_id, self._t.endpoint
        self._providers_path = providers_path
        self.last_usage = None

    def ready(self):
        return True

    def __call__(self, prompt):
        from src.ai import custom_provider, registry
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
    if context_hint is not None or devices:
        prompt = build_prompt(text, lang, context_hint=context_hint, devices_hint=devices)
    else:
        prompt = build_prompt(text, lang)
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
            return transport(prompt)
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
            devices=devices)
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
                reply = cloud_transport(prompt)
            except TransportError:
                pass
            else:
                out = _hesitation_guard(
                    _interpret(doc, reply, 'cloud', getattr(cloud_transport, 'model_id', None),
                               devices=devices),
                    devices=devices)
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
