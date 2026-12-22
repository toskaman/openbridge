"""Thread-safe, TTL-scoped conversational context for OpenBridge NL turns.

Tracks per-session active devices, last resolved intent, and pending
clarifications across French/English follow-ups, with best-effort StateStore
persistence and deterministic clarification reply resolution.
"""
from __future__ import annotations

import copy
import logging
import re
import threading
import time
import unicodedata

from ..runtime import device_names as DN
from ..runtime import intent as I
from ..runtime import skills as S

log = logging.getLogger(__name__)

DEFAULT_SESSION_ID = 'default'
DEFAULT_TTL_S = 900.0
MAX_SESSIONS = 16
MAX_TURN_HISTORY = 5
STATE_KEY = 'conversation_context'

_ATTACH_LOCK = threading.Lock()

# Ordered longest-phrase-first inside each hint; earliest occurrence in text wins.
_ACTION_HINT_VERBS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ('pause', (
        'mettre en pause', 'mets en pause', 'met en pause', 'en pause',
        'pause', 'pauser', 'suspend', 'suspends', 'hold',
    )),
    ('stop', (
        'stoppe', 'stopper', 'stop', 'arrete', 'arreter', 'arretes', 'halt',
    )),
    ('open', (
        'ouvre', 'ouvrir', 'ouvres', 'open',
    )),
    ('close', (
        'ferme a cle', 'verrouille', 'verrouiller', 'verrouilles', 'lock',
        'ferme', 'fermer', 'fermes', 'close',
    )),
    ('off', (
        'mets en veille', 'met en veille', 'turn off', 'switch off',
        'power off', 'shut down', 'shutdown', 'eteins', 'eteindre',
        'eteint', 'etein', 'coupe', 'couper', 'coupes', 'desactive',
        'desactiver', 'disable', 'sleep',
    )),
    ('on', (
        'mets en marche', 'met en marche', 'turn on', 'switch on',
        'power on', 'wake up', 'wake', 'allume', 'allumer', 'allumes',
        'active', 'activer', 'actives', 'reveille', 'reveiller',
        'enable', 'boot',
    )),
    ('start', (
        'demarre', 'demarrer', 'demarres', 'lance', 'lancer', 'lances',
        'start', 'play', 'resume', 'reprends',
    )),
)

_VERB_TOKENS: frozenset[str] = frozenset(
    word
    for _, phrases in _ACTION_HINT_VERBS
    for phrase in phrases
    for word in phrase.split()
)

_SKILL_TO_HINT: dict[str, str] = {
    'home.turn_on': 'on',
    'tv_wake': 'on',
    'pc.wake': 'on',
    'home.turn_off': 'off',
    'tv_sleep': 'off',
    'home.cover_open': 'open',
    'home.cover_close': 'close',
    'home.lock': 'close',
    'home.cover_stop': 'stop',
    'home.media_pause': 'pause',
    'home.vacuum_pause': 'pause',
    'vacuum.pause': 'pause',
    'home.media_play': 'start',
    'home.vacuum_start': 'start',
    'vacuum.start': 'start',
}

_ORDINALS: dict[str, int] = {
    '1': 0, '1er': 0, '1re': 0, '1ere': 0, '1st': 0,
    'un': 0, 'une': 0, 'one': 0,
    'premier': 0, 'premiere': 0, 'first': 0,
    '2': 1, '2e': 1, '2eme': 1, '2nd': 1,
    'deux': 1, 'two': 1,
    'deuxieme': 1, 'second': 1, 'seconde': 1,
    '3': 2, '3e': 2, '3eme': 2, '3rd': 2,
    'trois': 2, 'three': 2,
    'troisieme': 2, 'third': 2,
    '4': 3, '4e': 3, '4eme': 3, '4th': 3,
    'quatre': 3, 'four': 3,
    'quatrieme': 3, 'fourth': 3,
    '5': 4, '5e': 4, '5eme': 4, '5th': 4,
    'cinq': 4, 'five': 4,
    'cinquieme': 4, 'fifth': 4,
    '6': 5, '6e': 5, '6eme': 5, '6th': 5,
    'six': 5, 'sixieme': 5, 'sixth': 5,
    '7': 6, '7e': 6, '7eme': 6, '7th': 6,
    'sept': 6, 'seven': 6, 'septieme': 6, 'seventh': 6,
    '8': 7, '8e': 7, '8eme': 7, '8th': 7,
    'huit': 7, 'eight': 7, 'huitieme': 7, 'eighth': 7,
}

_LAST_ORDINALS: frozenset[str] = frozenset({'dernier', 'derniere', 'last'})

_ORDINAL_FILLER: frozenset[str] = frozenset({
    'le', 'la', 'les', 'l', 'the', 'a', 'an', 'ce', 'cet', 'cette',
    'celui', 'celle', 'option', 'choix', 'choice', 'numero', 'number',
    'no', 'n', 'one', 'oui', 'yes', 'plutot', 'rather', 'stp', 'svp',
    'please', 'merci', 'c', 'est', 'it', 'is',
})

_REPLY_STOP: frozenset[str] = frozenset(DN.STOP) | frozenset({
    'celle', 'celui', 'celles', 'ceux', 'ce', 'cet', 'cette', 'that', 'this',
    'one', 'dans', 'in', 'at', 'of', 'on', 'sur', 'pour', 'for', 'qui',
    'est', 'c', 'it', 'is', 'oui', 'yes', 'plutot', 'rather', 'juste',
    'just', 'seulement', 'only', 'en', 'fait', 'actually',
})

_CANCEL_PHRASES: frozenset[str] = frozenset({
    'annule', 'annuler', 'cancel', 'nevermind', 'never mind',
    'laisse tomber', 'oublie', 'forget it', 'rien', 'nothing', 'non', 'no',
})

_CATEGORY_SYNONYMS: dict[str, frozenset[str]] = {
    'light': frozenset({'light', 'lights', 'lamp', 'lamps', 'lumiere', 'lumieres', 'lampe', 'lampes', 'ampoule', 'ampoules', 'plafonnier', 'spot'}),
    'plug': frozenset({'plug', 'plugs', 'socket', 'outlet', 'prise', 'prises'}),
    'fan': frozenset({'fan', 'fans', 'ventilateur', 'ventilateurs', 'ventilo'}),
    'cover': frozenset({'cover', 'blind', 'blinds', 'shutter', 'shutters', 'curtain', 'curtains', 'volet', 'volets', 'store', 'stores', 'rideau', 'rideaux'}),
    'tv': frozenset({'tv', 'tele', 'television', 'ecran', 'screen'}),
    'lock': frozenset({'lock', 'locks', 'serrure', 'serrures', 'porte', 'door'}),
    'media_player': frozenset({'speaker', 'speakers', 'enceinte', 'enceintes', 'sonos', 'soundbar', 'barre'}),
    'thermostat': frozenset({'thermostat', 'chauffage', 'radiateur', 'clim', 'climatisation', 'heating', 'heater', 'ac'}),
    'computer': frozenset({'pc', 'computer', 'ordinateur', 'ordi', 'laptop'}),
    'robot': frozenset({'robot', 'robovac', 'aspirateur', 'vacuum'}),
    'vacuum': frozenset({'robot', 'robovac', 'aspirateur', 'vacuum'}),
}

_TOKEN_TO_CATEGORIES: dict[str, set[str]] = {}
for _cat, _syns in _CATEGORY_SYNONYMS.items():
    for _syn in _syns:
        _TOKEN_TO_CATEGORIES.setdefault(_syn, set()).add(_cat)

_DOMAIN_TO_CATEGORY: dict[str, str] = {
    'light': 'light',
    'switch': 'plug',
    'fan': 'fan',
    'cover': 'cover',
    'lock': 'lock',
    'media_player': 'media_player',
    'climate': 'thermostat',
    'vacuum': 'robot',
    'input_boolean': 'appliance',
    'humidifier': 'appliance',
}

_OUTCOME_VERBS: dict[str, tuple[str, str]] = {
    'home.turn_on': ('Allumer', 'Turn on'),
    'home.turn_off': ('Ã‰teindre', 'Turn off'),
    'home.cover_open': ('Ouvrir', 'Open'),
    'home.cover_close': ('Fermer', 'Close'),
    'home.cover_stop': ('ArrÃªter', 'Stop'),
    'home.lock': ('Verrouiller', 'Lock'),
    'tv_wake': ('Allumer', 'Turn on'),
    'tv_sleep': ('Ã‰teindre', 'Turn off'),
    'pc.wake': ('DÃ©marrer', 'Start'),
    'home.media_play': ('Lancer la lecture sur', 'Play on'),
    'home.media_pause': ('Mettre en pause', 'Pause'),
    'home.vacuum_start': ('DÃ©marrer', 'Start'),
    'home.vacuum_pause': ('Mettre en pause', 'Pause'),
    'home.vacuum_dock': ('Renvoyer Ã  sa base', 'Dock'),
    'vacuum.start': ('DÃ©marrer', 'Start'),
    'vacuum.pause': ('Mettre en pause', 'Pause'),
    'vacuum.dock': ('Renvoyer Ã  sa base', 'Dock'),
}


def _fold(text: object) -> str:
    t = unicodedata.normalize('NFKD', str(text or '').lower())
    t = ''.join(c for c in t if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()


def _norm_session_id(session_id: object) -> str:
    if not isinstance(session_id, str):
        return DEFAULT_SESSION_ID
    sid = session_id.strip()
    return sid[:64] if sid else DEFAULT_SESSION_ID


def _ha_domain(dev: dict) -> str | None:
    dom = dev.get('domain')
    if isinstance(dom, str) and dom.strip():
        return dom.strip().lower()
    eid = dev.get('ha_entity') or ''
    if isinstance(eid, str) and '.' in eid:
        return eid.split('.', 1)[0].strip().lower() or None
    return None


def extract_device_record(dev: dict, skill_id: str = '') -> dict:
    """Build a standardized JSON-serializable active-device record from a fabric device dict."""
    if not isinstance(dev, dict):
        return {
            'device_key': '',
            'category': 'unknown',
            'domain': None,
            'room': None,
            'label': '',
            'skill_id': str(skill_id or ''),
        }
    key = str(dev.get('device_key') or dev.get('key') or dev.get('id') or '').strip()
    dom = _ha_domain(dev)
    cat_raw = dev.get('category')
    category = str(cat_raw).strip() if isinstance(cat_raw, str) and cat_raw.strip() else (
        _DOMAIN_TO_CATEGORY.get(dom or '', 'unknown')
    )
    room_raw = dev.get('room') or dev.get('area') or dev.get('area_name')
    room = room_raw.strip() if isinstance(room_raw, str) and room_raw.strip() else None
    label_raw = dev.get('label') or dev.get('name') or dev.get('original_label') or key
    label = str(label_raw).strip() if label_raw is not None else key
    sid = str(skill_id or dev.get('skill_id') or '').strip()
    return {
        'device_key': key,
        'category': category,
        'domain': dom,
        'room': room,
        'label': label,
        'skill_id': sid,
    }


def _extract_candidate_record(dev: dict, skill_id: str = '') -> dict:
    rec = extract_device_record(dev, skill_id=skill_id)
    if isinstance(dev, dict):
        aliases = [str(a).strip() for a in (dev.get('aliases') or []) if isinstance(a, str) and a.strip()]
        if aliases:
            rec['aliases'] = aliases
        orig = dev.get('original_label')
        if isinstance(orig, str) and orig.strip() and orig.strip() != rec['label']:
            rec['original_label'] = orig.strip()
    return rec


def infer_action_hint(text: str) -> str | None:
    """Deterministically infer a coarse action hint from French/English command text."""
    folded = _fold(text)
    if not folded:
        return None
    padded = f' {folded} '
    found: list[tuple[int, int, str]] = []
    for hint, phrases in _ACTION_HINT_VERBS:
        for phrase in phrases:
            idx = padded.find(f' {phrase} ')
            if idx >= 0:
                found.append((idx, -len(phrase), hint))
    return min(found)[2] if found else None


def _devices_map(devices: object) -> dict[str, dict]:
    if isinstance(devices, dict):
        return {str(k): v for k, v in devices.items() if isinstance(v, dict)}
    if isinstance(devices, (list, tuple)):
        out: dict[str, dict] = {}
        for d in devices:
            if not isinstance(d, dict):
                continue
            key = str(d.get('device_key') or d.get('key') or d.get('id') or '').strip()
            if key:
                out[key] = d
        return out
    return {}


def _effective_category(dev: dict) -> str:
    cat = str(dev.get('category') or '').strip().lower()
    if cat and cat != 'unknown':
        return cat
    dom = _ha_domain(dev) or ''
    return _DOMAIN_TO_CATEGORY.get(dom, cat or 'unknown')


def _skill_compatible_with_device(skill_id: str | None, dev: dict) -> bool:
    if not skill_id:
        return False
    contract = S.get(skill_id)
    if contract is None or contract.get('verification') == 'unavailable':
        return False
    targets = set(contract.get('targets') or ())
    if 'any' in targets:
        return True
    cat = _effective_category(dev)
    if cat in targets:
        return True
    dom = _ha_domain(dev) or ''
    if dom in targets:
        return True
    mapped = _DOMAIN_TO_CATEGORY.get(dom)
    return bool(mapped and mapped in targets)


def _skill_for_action_hint(dev: dict, action_hint: str | None) -> str | None:
    if not action_hint:
        return None
    cat = _effective_category(dev)
    dom = _ha_domain(dev) or ''

    # Prefer category-aware handling for stop/pause/start before generic device_names.action_for.
    if cat == 'media_player' or dom == 'media_player':
        return {
            'on': 'home.turn_on',
            'open': 'home.turn_on',
            'off': 'home.turn_off',
            'close': 'home.turn_off',
            'pause': 'home.media_pause',
            'stop': 'home.media_pause',
            'start': 'home.media_play',
        }.get(action_hint)

    if cat == 'cover' or dom == 'cover':
        return {
            'open': 'home.cover_open',
            'on': 'home.cover_open',
            'close': 'home.cover_close',
            'off': 'home.cover_close',
            'stop': 'home.cover_stop',
            'pause': 'home.cover_stop',
        }.get(action_hint)

    if cat == 'tv':
        return {
            'on': 'tv_wake',
            'open': 'tv_wake',
            'start': 'tv_wake',
            'off': 'tv_sleep',
            'close': 'tv_sleep',
            'stop': 'tv_sleep',
        }.get(action_hint)

    if cat == 'lock' or dom == 'lock':
        return 'home.lock' if action_hint == 'close' else None

    if cat == 'computer':
        return 'pc.wake' if action_hint in ('on', 'start') else None

    if cat == 'robot':
        return {
            'start': 'home.vacuum_start',
            'on': 'home.vacuum_start',
            'pause': 'home.vacuum_pause',
            'stop': 'home.vacuum_pause',
        }.get(action_hint)

    if cat == 'vacuum':
        return {
            'start': 'vacuum.start',
            'on': 'vacuum.start',
            'pause': 'vacuum.pause',
            'stop': 'vacuum.pause',
        }.get(action_hint)

    if action_hint in ('on', 'off', 'open', 'close'):
        skill_id, _ = DN.action_for(dev, action_hint)
        if skill_id and S.get(skill_id):
            return skill_id

    if cat in ('light', 'plug', 'fan', 'appliance') or dom in (
        'light', 'switch', 'fan', 'input_boolean', 'humidifier',
    ):
        return {
            'on': 'home.turn_on',
            'open': 'home.turn_on',
            'start': 'home.turn_on',
            'off': 'home.turn_off',
            'close': 'home.turn_off',
            'stop': 'home.turn_off',
            'pause': 'home.turn_off',
        }.get(action_hint)

    return None


def _ordinal_index(text: str, count: int) -> int | None:
    if count <= 0:
        return None
    raw_words = _fold(text).split()
    if not raw_words:
        return None
    kept = [w for w in raw_words if w not in _ORDINAL_FILLER and w not in _VERB_TOKENS]
    if len(kept) != 1:
        return None
    tok = kept[0]
    if tok in _LAST_ORDINALS:
        return count - 1
    idx = _ORDINALS.get(tok)
    if idx is not None and 0 <= idx < count:
        return idx
    return None


def _reply_content_tokens(text: str, *, strip_verbs: bool) -> list[str]:
    base = DN.spelled(DN.tokens(text))
    drop = _REPLY_STOP | (_VERB_TOKENS if strip_verbs else frozenset())
    return [t for t in base if t not in drop]


def _token_matches_bag(tok: str, bag: set[str]) -> bool:
    if tok in bag:
        return True
    if len(tok) < 5 or tok.isdigit():
        return False
    tok_digits = re.findall(r'\d+', tok)
    cap = 1 if len(tok) < 10 else 2
    for cand in bag:
        if len(cand) < 5 or cand.isdigit():
            continue
        if re.findall(r'\d+', cand) == tok_digits and DN._lev(tok, cand, cap=cap) <= cap:
            return True
    return False


def _enrich_candidate(cand: dict, dev_map: dict[str, dict]) -> dict:
    key = str(cand.get('device_key') or cand.get('key') or '').strip()
    live = dev_map.get(key)
    merged = dict(live) if isinstance(live, dict) else {}
    merged.update({k: v for k, v in cand.items() if v is not None})
    if key:
        merged['device_key'] = key
        merged.setdefault('key', key)
    return merged


def _candidate_names(dev: dict) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for n in [dev.get('label'), dev.get('name'), dev.get('original_label'), *(dev.get('aliases') or [])]:
        if isinstance(n, str) and n.strip():
            key = n.strip().casefold()
            if key not in seen:
                seen.add(key)
                out.append(n.strip())
    return out


def _match_unique_candidate(
    text: str,
    candidates: list[dict],
    dev_map: dict[str, dict],
    *,
    reply_hint: str | None,
) -> dict | None:
    if not candidates:
        return None
    enriched = [_enrich_candidate(c, dev_map) for c in candidates]
    reply_tokens = _reply_content_tokens(text, strip_verbs=bool(reply_hint))
    if not reply_tokens:
        return None

    # Precompute token bags and token document frequency across candidates.
    name_bags: list[set[str]] = []
    room_bags: list[set[str]] = []
    cat_bags: list[set[str]] = []
    combined_bags: list[set[str]] = []
    doc_freq: dict[str, int] = {}

    for dev in enriched:
        n_bag: set[str] = set()
        for n in _candidate_names(dev):
            n_bag.update(DN.spelled(DN.tokens(n)))
        room = dev.get('room') or dev.get('area') or ''
        r_bag = set(DN.spelled(DN.tokens(room))) if isinstance(room, str) and room.strip() else set()
        cat = _effective_category(dev)
        c_bag = set(_CATEGORY_SYNONYMS.get(cat, ()))
        full = n_bag | r_bag | c_bag
        name_bags.append(n_bag)
        room_bags.append(r_bag)
        cat_bags.append(c_bag)
        combined_bags.append(full)
        for tok in full:
            doc_freq[tok] = doc_freq.get(tok, 0) + 1

    # Detect explicit category words in the reply to reject unrelated new commands.
    explicit_cats: set[str] = set()
    for tok in reply_tokens:
        if tok in _TOKEN_TO_CATEGORIES:
            explicit_cats.update(_TOKEN_TO_CATEGORIES[tok])

    folded_reply = _fold(text)
    reply_compact = ''.join(reply_tokens)
    scored: list[tuple[tuple[int, int, int, int, int, int], dict]] = []

    for idx, dev in enumerate(enriched):
        key = str(dev.get('device_key') or '')
        n_bag = name_bags[idx]
        r_bag = room_bags[idx]
        c_bag = cat_bags[idx]
        full = combined_bags[idx]
        cand_cat = _effective_category(dev)

        # Reject if reply explicitly names a different category not in this candidate's identity.
        if explicit_cats and cand_cat not in explicit_cats:
            if not any(tok in n_bag or tok in r_bag for tok in reply_tokens if tok in _TOKEN_TO_CATEGORIES):
                continue

        exact_key = 1 if (key and folded_reply == _fold(key)) else 0
        exact_name = 0
        for n in _candidate_names(dev):
            nt = DN.spelled(DN.tokens(n))
            if nt and (nt == reply_tokens or ''.join(nt) == reply_compact):
                exact_name = 1
                break

        exact_room = 1 if (r_bag and (r_bag == set(reply_tokens) or r_bag.issubset(set(reply_tokens)))) else 0
        name_room_bag = n_bag | r_bag

        direct_hits = 0
        dist_hits = 0
        cat_only_hits = 0
        unmatched = 0
        for tok in reply_tokens:
            if _token_matches_bag(tok, name_room_bag):
                direct_hits += 1
                if doc_freq.get(tok, 0) < len(enriched):
                    dist_hits += 1
            elif tok in c_bag:
                cat_only_hits += 1
                if doc_freq.get(tok, 0) < len(enriched):
                    dist_hits += 1
            else:
                unmatched += 1

        total_hits = direct_hits + cat_only_hits
        if not exact_key and total_hits == 0:
            continue

        # When the reply carries an explicit verb, require all content tokens to belong to the candidate
        # so an unrelated full command (e.g. "allume la tÃ©lÃ© du salon") falls through to fresh parsing.
        if reply_hint and unmatched > 0 and not exact_key:
            continue

        all_matched = 1 if unmatched == 0 else 0
        score = (exact_key, exact_name, dist_hits, all_matched, direct_hits, exact_room + total_hits)
        scored.append((score, dev))

    if not scored:
        return None
    scored.sort(key=lambda item: item[0], reverse=True)
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        return None
    return scored[0][1]


def _build_outcome(skill_id: str, label: str, lang: str, params: dict) -> str:
    idx = 0 if lang == 'fr' else 1
    if skill_id == 'home.set_brightness':
        val = params.get('value')
        if lang == 'fr':
            return f'RÃ©gler la luminositÃ© de {label}' + (f' Ã  {val}%' if val is not None else '')
        return f'Set brightness on {label}' + (f' to {val}%' if val is not None else '')
    if skill_id == 'home.set_temperature':
        val = params.get('value')
        if lang == 'fr':
            return f'RÃ©gler la tempÃ©rature de {label}' + (f' Ã  {val}Â°C' if val is not None else '')
        return f'Set temperature on {label}' + (f' to {val}Â°C' if val is not None else '')
    verb = _OUTCOME_VERBS.get(skill_id)
    if verb:
        return f'{verb[idx]} {label}'
    contract = S.get(skill_id) or {}
    disp = contract.get('display_name') or skill_id
    return f'{disp} : {label}' if lang == 'fr' else f'{disp}: {label}'


def _build_resolved_intent(
    raw_text: str,
    lang: str,
    skill_id: str,
    device_key: str,
    label: str,
    params: dict | None,
    confidence: float,
) -> dict | None:
    contract = S.get(skill_id)
    if contract is None:
        return None
    allowed = set(contract.get('param_names') or ())
    filtered_params = {
        k: copy.deepcopy(v)
        for k, v in (params or {}).items()
        if k in allowed
    }
    try:
        resolved_contract = S.resolve(skill_id, filtered_params)
    except S.SkillError as err:
        log.debug('clarification skill contract validation failed: %s', err)
        return None

    use_lang = lang if lang in I.LANGS else 'fr'
    use_text = (raw_text or '').strip() or label or device_key
    try:
        doc = I.new_intent(use_text[:2000], use_lang)
    except I.IntentError as err:
        log.debug('clarification new_intent failed: %s', err)
        return None

    doc.update(
        status='resolved',
        skill_id=skill_id,
        targets=[{'kind': 'device', 'ref': device_key}],
        params=filtered_params,
        confidence=confidence,
        risk_level=resolved_contract['risk_level'],
        outcome=_build_outcome(skill_id, label or device_key, use_lang, filtered_params),
        ambiguities=[],
        clarifying_question=None,
        provenance={'parser': 'rules', 'model_id': None},
    )
    errs = I.validate_intent(doc)
    if errs:
        log.debug('clarification resolved intent invalid: %s', errs)
        return None
    return doc


def _make_turn_entry(intent_doc: dict | None, active_devices: list[dict], now: float) -> dict:
    raw_text = ''
    skill_id = None
    params: dict = {}
    outcome = ''
    if isinstance(intent_doc, dict):
        raw_text = str(intent_doc.get('raw_text') or '')[:200]
        sid = intent_doc.get('skill_id')
        skill_id = sid if isinstance(sid, str) and sid.strip() else None
        if isinstance(intent_doc.get('params'), dict):
            params = copy.deepcopy(intent_doc['params'])
        outcome = str(intent_doc.get('outcome') or '')[:160]
    devs = [
        {
            'device_key': d.get('device_key'),
            'label': d.get('label'),
            'category': d.get('category'),
            'room': d.get('room'),
        }
        for d in (active_devices or ())
        if isinstance(d, dict) and d.get('device_key')
    ]
    return {
        'ts': float(now),
        'text': raw_text,
        'skill_id': skill_id,
        'params': params,
        'outcome': outcome,
        'devices': devs,
    }


def _sanitize_turns(raw_turns: object) -> list[dict]:
    if not isinstance(raw_turns, list):
        return []
    out: list[dict] = []
    for item in raw_turns[-MAX_TURN_HISTORY:]:
        if not isinstance(item, dict):
            continue
        ts = item.get('ts', 0.0)
        if not isinstance(ts, (int, float)) or isinstance(ts, bool):
            ts = 0.0
        devs = [
            {
                'device_key': str(d.get('device_key') or ''),
                'label': str(d.get('label') or ''),
                'category': str(d.get('category') or 'unknown'),
                'room': d.get('room') if isinstance(d.get('room'), str) else None,
            }
            for d in (item.get('devices') if isinstance(item.get('devices'), list) else [])
            if isinstance(d, dict) and d.get('device_key')
        ]
        out.append({
            'ts': float(ts),
            'text': str(item.get('text') or '')[:200],
            'skill_id': item['skill_id'] if isinstance(item.get('skill_id'), str) else None,
            'params': copy.deepcopy(item['params']) if isinstance(item.get('params'), dict) else {},
            'outcome': str(item.get('outcome') or '')[:160],
            'devices': devs,
        })
    return out[-MAX_TURN_HISTORY:]


def _sanitize_preferences(raw_prefs: object) -> dict:
    if not isinstance(raw_prefs, dict):
        return {}
    out: dict = {}
    for k, v in raw_prefs.items():
        if not isinstance(k, str) or not k.strip():
            continue
        key = k.strip()[:64]
        if isinstance(v, (str, int, float, bool)) or v is None:
            out[key] = v
        elif isinstance(v, dict):
            out[key] = {str(sk)[:64]: str(sv)[:128] for sk, sv in v.items() if isinstance(sk, str) and sv is not None}
    return out


def _empty_session() -> dict:
    return {
        'updated_at': 0.0,
        'last_intent': None,
        'active_devices': [],
        'pending_clarification': None,
        'turns': [],
        'preferences': {},
    }


def _sanitize_session(raw: object) -> dict | None:
    if not isinstance(raw, dict):
        return None
    updated_at = raw.get('updated_at')
    if not isinstance(updated_at, (int, float)) or isinstance(updated_at, bool):
        return None
    last_intent = raw.get('last_intent')
    if last_intent is not None and not isinstance(last_intent, dict):
        last_intent = None
    active_raw = raw.get('active_devices')
    active_devices = [
        extract_device_record(d)
        for d in (active_raw if isinstance(active_raw, list) else [])
        if isinstance(d, dict) and (d.get('device_key') or d.get('key') or d.get('id'))
    ]
    pc_raw = raw.get('pending_clarification')
    pending = None
    if isinstance(pc_raw, dict):
        pc_updated = pc_raw.get('updated_at', updated_at)
        if not isinstance(pc_updated, (int, float)) or isinstance(pc_updated, bool):
            pc_updated = float(updated_at)
        pending = {
            'intent': copy.deepcopy(pc_raw['intent']) if isinstance(pc_raw.get('intent'), dict) else None,
            'skill_id': pc_raw['skill_id'] if isinstance(pc_raw.get('skill_id'), str) else None,
            'params': copy.deepcopy(pc_raw['params']) if isinstance(pc_raw.get('params'), dict) else {},
            'raw_text': str(pc_raw.get('raw_text') or ''),
            'lang': pc_raw['lang'] if pc_raw.get('lang') in I.LANGS else 'fr',
            'action_hint': pc_raw['action_hint'] if isinstance(pc_raw.get('action_hint'), str) else None,
            'candidates': [
                _extract_candidate_record(c)
                for c in (pc_raw.get('candidates') if isinstance(pc_raw.get('candidates'), list) else [])
                if isinstance(c, dict)
            ],
            'reason': str(pc_raw.get('reason') or 'ambiguous_target'),
            'updated_at': float(pc_updated),
        }
    return {
        'updated_at': float(updated_at),
        'last_intent': copy.deepcopy(last_intent),
        'active_devices': active_devices,
        'pending_clarification': pending,
        'turns': _sanitize_turns(raw.get('turns')),
        'preferences': _sanitize_preferences(raw.get('preferences')),
    }


class ConversationStore:
    """Thread-safe per-session conversational memory with TTL and StateStore persistence."""

    def __init__(
        self,
        server=None,
        *,
        ttl_s: float = DEFAULT_TTL_S,
        max_sessions: int = MAX_SESSIONS,
        max_turns: int = MAX_TURN_HISTORY,
        clock=time.time,
    ) -> None:
        self._server = server
        self.ttl_s = float(ttl_s)
        self.max_sessions = max(1, int(max_sessions))
        self.max_turns = max(1, int(max_turns))
        self._clock = clock
        self._lock = threading.RLock()
        self._sessions: dict[str, dict] = {}
        self.load()

    @classmethod
    def for_server(
        cls,
        server,
        *,
        ttl_s: float = DEFAULT_TTL_S,
        max_sessions: int = MAX_SESSIONS,
        clock=time.time,
    ) -> ConversationStore:
        """Lazily attach and return `server.conversation_ctx`."""
        if server is None:
            return cls(None, ttl_s=ttl_s, max_sessions=max_sessions, clock=clock)
        with _ATTACH_LOCK:
            existing = getattr(server, 'conversation_ctx', None)
            if isinstance(existing, cls):
                return existing
            store = cls(server, ttl_s=ttl_s, max_sessions=max_sessions, clock=clock)
            server.conversation_ctx = store
            return store

    # ---------- persistence ----------

    def _state_store(self):
        if self._server is None:
            return None
        try:
            from ..runtime.state_store import StateStore
            st = StateStore.for_server(self._server)
            if st is not None:
                return st
        except Exception as err:  # noqa: BLE001 - best-effort for mock/stateless servers
            log.debug('ConversationStore StateStore lookup failed: %s', err)
        return getattr(self._server, 'state_store', None)

    def load(self) -> int:
        """Best-effort load of saved sessions from StateStore."""
        st = self._state_store()
        if st is None or not hasattr(st, 'load'):
            return 0
        try:
            data = st.load()
        except Exception as err:  # noqa: BLE001 - never crash on missing/unreadable state
            log.debug('ConversationStore load skipped: %s', err)
            return 0
        if not isinstance(data, dict):
            return 0
        raw = data.get(STATE_KEY)
        if not isinstance(raw, dict):
            return 0
        entries = raw.get('sessions') if isinstance(raw.get('sessions'), dict) and 'updated_at' not in raw else raw
        now = float(self._clock())
        loaded: dict[str, dict] = {}
        for sid, raw_session in entries.items():
            if not isinstance(sid, str):
                continue
            sanitized = _sanitize_session(raw_session)
            if sanitized is None or self._is_expired(sanitized, now):
                continue
            loaded[_norm_session_id(sid)] = sanitized
        with self._lock:
            self._sessions = loaded
            self._enforce_limit_locked(now)
            return len(self._sessions)

    def save(self) -> bool:
        """Best-effort persistence of non-expired sessions to StateStore."""
        st = self._state_store()
        if st is None or not hasattr(st, 'update'):
            return False
        with self._lock:
            now = float(self._clock())
            self._prune_expired_locked(now)
            payload = copy.deepcopy(self._sessions)
        try:
            st.update(**{STATE_KEY: payload})
            return True
        except Exception as err:  # noqa: BLE001 - stateless unit tests must keep running
            log.debug('ConversationStore save skipped: %s', err)
            return False

    # ---------- internal lifecycle ----------

    def _is_expired(self, session: dict, now: float) -> bool:
        updated_at = session.get('updated_at', 0.0)
        if self.ttl_s <= 0:
            return True
        return max(0.0, now - float(updated_at)) >= self.ttl_s

    def _prune_expired_locked(self, now: float) -> bool:
        expired = [sid for sid, s in self._sessions.items() if self._is_expired(s, now)]
        for sid in expired:
            self._sessions.pop(sid, None)
        return bool(expired)

    def _enforce_limit_locked(self, now: float) -> None:
        self._prune_expired_locked(now)
        while len(self._sessions) > self.max_sessions:
            oldest_sid = min(
                self._sessions,
                key=lambda k: (self._sessions[k].get('updated_at', 0.0), k),
            )
            self._sessions.pop(oldest_sid, None)

    def _summary_locked(self, sid: str, now: float) -> dict:
        session = self._sessions.get(sid)
        if session is None or self._is_expired(session, now):
            return {
                'session_id': sid,
                'active': None,
                'pending_clarification': None,
                'expires_in_s': None,
            }
        active_list = session.get('active_devices') or []
        active = None
        if active_list:
            d0 = active_list[0]
            active = {
                'device_key': d0.get('device_key'),
                'label': d0.get('label'),
                'category': d0.get('category'),
                'room': d0.get('room'),
                'skill_id': d0.get('skill_id'),
            }
        pc = session.get('pending_clarification')
        pending_summary = None
        if isinstance(pc, dict):
            pending_summary = {
                'skill_id': pc.get('skill_id'),
                'action_hint': pc.get('action_hint'),
                'reason': pc.get('reason'),
                'raw_text': pc.get('raw_text'),
                'lang': pc.get('lang'),
                'candidates': [
                    {
                        'device_key': c.get('device_key'),
                        'label': c.get('label'),
                        'category': c.get('category'),
                        'room': c.get('room'),
                    }
                    for c in (pc.get('candidates') or [])
                    if isinstance(c, dict)
                ],
            }
        remaining = max(0, int(round(self.ttl_s - max(0.0, now - float(session.get('updated_at', 0.0))))))
        return {
            'session_id': sid,
            'active': active,
            'pending_clarification': pending_summary,
            'expires_in_s': remaining,
        }

    # ---------- public API ----------

    def get(self, session_id: str = DEFAULT_SESSION_ID) -> dict:
        """Return a deep copy of the active session, auto-clearing if TTL expired."""
        sid = _norm_session_id(session_id)
        expired = False
        with self._lock:
            now = float(self._clock())
            session = self._sessions.get(sid)
            if session is None:
                return _empty_session()
            if self._is_expired(session, now):
                self._sessions.pop(sid, None)
                expired = True
                result = _empty_session()
            else:
                result = copy.deepcopy(session)
        if expired:
            self.save()
        return result

    def summary(self, session_id: str = DEFAULT_SESSION_ID) -> dict:
        """Return a compact API/UI summary for `session_id`."""
        sid = _norm_session_id(session_id)
        expired = False
        with self._lock:
            now = float(self._clock())
            session = self._sessions.get(sid)
            if session is not None and self._is_expired(session, now):
                self._sessions.pop(sid, None)
                expired = True
            out = self._summary_locked(sid, now)
        if expired:
            self.save()
        return out

    def effective_prior(self, session_id: str = DEFAULT_SESSION_ID) -> dict | None:
        """Build a prior intent dict for follow-up resolution preserving canonical device keys."""
        session = self.get(session_id)
        last_intent = session.get('last_intent')
        active_devices = session.get('active_devices') or []
        canonical_targets = [
            {'kind': 'device', 'ref': d['device_key']}
            for d in active_devices
            if isinstance(d, dict) and isinstance(d.get('device_key'), str) and d['device_key']
        ]
        if isinstance(last_intent, dict):
            prior = copy.deepcopy(last_intent)
            if canonical_targets:
                prior['targets'] = canonical_targets
            if not prior.get('skill_id') and active_devices and active_devices[0].get('skill_id'):
                prior['skill_id'] = active_devices[0]['skill_id']
            return prior
        if canonical_targets:
            return {
                'skill_id': active_devices[0].get('skill_id') or None,
                'targets': canonical_targets,
                'params': {},
                'status': 'resolved',
            }
        return None

    def record_resolved(
        self,
        session_id: str = DEFAULT_SESSION_ID,
        intent_doc: dict | None = None,
        active_devices=(),
    ) -> dict:
        """Record a resolved/approved/executed intent, active devices, and 5-turn rolling history."""
        sid = _norm_session_id(session_id)
        intent_skill = intent_doc.get('skill_id') if isinstance(intent_doc, dict) else ''
        devices_norm = [
            extract_device_record(d, skill_id=str(d.get('skill_id') or intent_skill or ''))
            for d in (active_devices or ())
            if isinstance(d, dict) and (d.get('device_key') or d.get('key') or d.get('id'))
        ]
        with self._lock:
            now = float(self._clock())
            existing = self._sessions.get(sid)
            if existing is not None and not self._is_expired(existing, now):
                prev_turns = list(existing.get('turns') or [])
                prev_prefs = copy.deepcopy(existing.get('preferences') or {})
            else:
                prev_turns = []
                prev_prefs = {}
            prev_turns.append(_make_turn_entry(intent_doc, devices_norm, now))
            session = {
                'updated_at': now,
                'last_intent': copy.deepcopy(intent_doc) if isinstance(intent_doc, dict) else None,
                'active_devices': devices_norm,
                'pending_clarification': None,
                'turns': prev_turns[-self.max_turns:],
                'preferences': prev_prefs,
            }
            self._sessions[sid] = session
            self._enforce_limit_locked(now)
            result = copy.deepcopy(session)
        self.save()
        return result

    def history(
        self,
        session_id: str = DEFAULT_SESSION_ID,
        limit: int = MAX_TURN_HISTORY,
    ) -> list[dict]:
        """Return up to `limit` recent episodic turns for `session_id`."""
        session = self.get(session_id)
        turns = session.get('turns') or []
        return copy.deepcopy(turns[-max(1, int(limit)):])

    def set_preference(
        self,
        key: str,
        value,
        session_id: str = DEFAULT_SESSION_ID,
    ) -> dict:
        """Store a user preference (e.g. default step or room preference) on the session."""
        sid = _norm_session_id(session_id)
        with self._lock:
            now = float(self._clock())
            existing = self._sessions.get(sid)
            if existing is None or self._is_expired(existing, now):
                session = _empty_session()
            else:
                session = copy.deepcopy(existing)
            session['updated_at'] = now
            prefs = dict(session.get('preferences') or {})
            prefs[str(key).strip()[:64]] = value
            session['preferences'] = _sanitize_preferences(prefs)
            self._sessions[sid] = session
            self._enforce_limit_locked(now)
            out = copy.deepcopy(session['preferences'])
        self.save()
        return out

    def set_alias(
        self,
        alias: str,
        target: str,
        session_id: str = DEFAULT_SESSION_ID,
    ) -> dict:
        """Bind a user-defined device/room alias on the session for anaphora & naming resolution."""
        sid = _norm_session_id(session_id)
        with self._lock:
            now = float(self._clock())
            existing = self._sessions.get(sid)
            if existing is None or self._is_expired(existing, now):
                session = _empty_session()
            else:
                session = copy.deepcopy(existing)
            session['updated_at'] = now
            prefs = dict(session.get('preferences') or {})
            aliases = dict(prefs.get('aliases') or {}) if isinstance(prefs.get('aliases'), dict) else {}
            aliases[str(alias).strip()[:64]] = str(target).strip()[:128]
            prefs['aliases'] = aliases
            session['preferences'] = _sanitize_preferences(prefs)
            self._sessions[sid] = session
            self._enforce_limit_locked(now)
            out = copy.deepcopy(session['preferences'])
        self.save()
        return out

    def prompt_context(
        self,
        session_id: str = DEFAULT_SESSION_ID,
        devices=None,
    ) -> dict:
        """Build a compact context_hint dict (active device + 5 turns + preferences + live states)."""
        session = self.get(session_id)
        ctx: dict = {}
        active_list = session.get('active_devices') or []
        if active_list:
            d0 = active_list[0]
            ctx['active'] = {
                'device_key': d0.get('device_key'),
                'label': d0.get('label'),
                'category': d0.get('category'),
                'room': d0.get('room'),
                'skill_id': d0.get('skill_id'),
            }
        turns = session.get('turns') or []
        if turns:
            ctx['recent_turns'] = copy.deepcopy(turns[-self.max_turns:])
        prefs = session.get('preferences') or {}
        if prefs:
            ctx['preferences'] = copy.deepcopy(prefs)
        if devices:
            from src.runtime.nl_router import _format_live_states_hint
            live = _format_live_states_hint(devices)
            if live:
                ctx['live_states'] = live
        return ctx

    def record_clarification(
        self,
        session_id: str,
        intent_doc: dict | None,
        *,
        skill_id: str | None = None,
        params: dict | None = None,
        raw_text: str = '',
        lang: str = 'fr',
        action_hint: str | None = None,
        candidates=(),
        reason: str = 'ambiguous_target',
    ) -> dict:
        """Store a pending clarification while retaining non-expired active devices."""
        sid = _norm_session_id(session_id)
        doc_dict = intent_doc if isinstance(intent_doc, dict) else None
        eff_skill = skill_id if skill_id is not None else (doc_dict.get('skill_id') if doc_dict else None)
        eff_params = (
            copy.deepcopy(params) if isinstance(params, dict)
            else (copy.deepcopy(doc_dict.get('params')) if doc_dict and isinstance(doc_dict.get('params'), dict) else {})
        )
        eff_text = raw_text or (str(doc_dict.get('raw_text') or '') if doc_dict else '')
        eff_lang = lang if lang in I.LANGS else (
            doc_dict['lang'] if doc_dict and doc_dict.get('lang') in I.LANGS else 'fr'
        )
        eff_hint = action_hint or infer_action_hint(eff_text) or _SKILL_TO_HINT.get(eff_skill or '')
        norm_candidates = [
            _extract_candidate_record(c, skill_id=eff_skill or '')
            for c in (candidates or ())
            if isinstance(c, dict) and (c.get('device_key') or c.get('key') or c.get('id'))
        ]

        with self._lock:
            now = float(self._clock())
            existing = self._sessions.get(sid)
            if existing is None or self._is_expired(existing, now):
                session = _empty_session()
            else:
                session = copy.deepcopy(existing)
            session['updated_at'] = now
            session['pending_clarification'] = {
                'intent': copy.deepcopy(doc_dict) if doc_dict is not None else None,
                'skill_id': eff_skill,
                'params': eff_params,
                'raw_text': eff_text,
                'lang': eff_lang,
                'action_hint': eff_hint,
                'candidates': norm_candidates,
                'reason': str(reason or 'ambiguous_target'),
                'updated_at': now,
            }
            self._sessions[sid] = session
            self._enforce_limit_locked(now)
            result = copy.deepcopy(session)
        self.save()
        return result

    def clear(self, session_id: str = DEFAULT_SESSION_ID) -> None:
        """Reset a single session and persist."""
        sid = _norm_session_id(session_id)
        with self._lock:
            self._sessions.pop(sid, None)
        self.save()

    def list_sessions(self) -> list[dict]:
        """Return compact summaries for all active non-expired sessions."""
        expired = False
        with self._lock:
            now = float(self._clock())
            expired = self._prune_expired_locked(now)
            out = [self._summary_locked(sid, now) for sid in sorted(self._sessions)]
        if expired:
            self.save()
        return out

    def clear_all(self) -> None:
        """Clear all sessions and persist."""
        with self._lock:
            self._sessions.clear()
        self.save()

    # ---------- clarification resolution ----------

    def resolve_clarification_reply(
        self,
        session_id: str,
        text: str,
        lang: str,
        devices,
        selected_device_key: str | None = None,
    ) -> dict | None:
        """Resolve a user reply to a pending clarification into a validated intent, or None."""
        session = self.get(session_id)
        pending = session.get('pending_clarification')
        if not isinstance(pending, dict):
            return None

        candidates = [c for c in (pending.get('candidates') or []) if isinstance(c, dict)]
        dev_map = _devices_map(devices)
        reply_text = (text or '').strip()
        use_lang = lang if lang in I.LANGS else (pending.get('lang') if pending.get('lang') in I.LANGS else 'fr')
        reply_hint = infer_action_hint(reply_text) if reply_text else None
        pending_hint = pending.get('action_hint') or _SKILL_TO_HINT.get(pending.get('skill_id') or '')

        chosen: dict | None = None
        confidence = 0.92

        # Case 1: explicit selected_device_key (e.g. UI chip click)
        if isinstance(selected_device_key, str) and selected_device_key.strip():
            sel_key = selected_device_key.strip()
            for cand in candidates:
                if cand.get('device_key') == sel_key:
                    chosen = _enrich_candidate(cand, dev_map)
                    break
            if chosen is None and sel_key in dev_map:
                chosen = _enrich_candidate({'device_key': sel_key}, dev_map)
            if chosen is None:
                return None
            confidence = 0.98
        else:
            if not reply_text:
                return None
            if _fold(reply_text) in _CANCEL_PHRASES:
                return None

            # Case 2: ordinal reply ("1", "la premiÃ¨re", "the second", ...)
            ord_idx = _ordinal_index(reply_text, len(candidates))
            if ord_idx is not None:
                chosen = _enrich_candidate(candidates[ord_idx], dev_map)
                confidence = 0.95
            else:
                # If reply has a new verb and clearly names a non-candidate known device, let parser handle it fresh.
                if reply_hint and dev_map:
                    cand_keys = {c.get('device_key') for c in candidates}
                    hits = DN.find(dev_map, reply_text)
                    if hits and all(k not in cand_keys for _, k, _ in hits):
                        return None
                # Case 3: unique match by label, room, alias, token overlap, or distinguishing word
                chosen = _match_unique_candidate(reply_text, candidates, dev_map, reply_hint=reply_hint)
                if chosen is None:
                    return None
                confidence = 0.92

        chosen_key = str(chosen.get('device_key') or chosen.get('key') or '').strip()
        if not chosen_key:
            return None

        # Determine compatible skill.
        pending_skill = pending.get('skill_id')
        skill_id: str | None = None
        if reply_hint and pending_hint and reply_hint != pending_hint:
            skill_id = _skill_for_action_hint(chosen, reply_hint)
        elif _skill_compatible_with_device(pending_skill, chosen):
            skill_id = pending_skill
        else:
            skill_id = _skill_for_action_hint(chosen, reply_hint or pending_hint)

        if not skill_id or not _skill_compatible_with_device(skill_id, chosen):
            return None

        label = str(chosen.get('label') or chosen.get('name') or chosen_key)
        doc = _build_resolved_intent(
            raw_text=reply_text or str(pending.get('raw_text') or label),
            lang=use_lang,
            skill_id=skill_id,
            device_key=chosen_key,
            label=label,
            params=pending.get('params') if skill_id == pending_skill else {},
            confidence=confidence,
        )
        if doc is None:
            return None

        self.record_resolved(
            session_id,
            doc,
            [extract_device_record(chosen, skill_id=skill_id)],
        )
        return doc


for_server = ConversationStore.for_server
