"""Voice/text -> typed intent (V4-10 + Campaign Two §4.6). Deterministic, French + English, no model required.

The transcript is untrusted text. It can only select one of a few typed intents that map to existing primitives;
it never carries a command string, a package name or an address. The result is a *proposal*: the owner reviews the
transcript and the proposal on screen, and execution still goes through the Executor (schema, consent, identity).
Voice is never an authorization factor (no voice biometrics).

Campaign Two §4.6 layers deterministic normalization and fail-closed screens
(src/ai/voice_normalize.py) in front of the legacy patterns:

- single-reading STT repairs (tellee->tele, blue tooth->bluetooth) feed
  matching only; a proposal may never rest on a repaired token (two-pass
  rule: clean match -> proposal path, repaired-only match -> clarification);
- uncertain verbs (mas/mais/mes in verb position, per Watch7 evidence),
  conflicting intents, bare fragments ('scan', 'check'), control presses,
  control-surface moves, volume changes and locate-my-device requests all
  yield clarification, never a proposal;
- the refusal list is extended (reboot, wipe/format, flash, unlock,
  purchases, physical access) with localized texts.

Legacy outcomes keep their byte-identical strings; every result gains the
machine-readable keys 'outcome' (proposal|needs_clarification|refusal|
unsupported), 'lang', 'clarifying_question' and 'normalization'.
"""
import re

from src.ai import voice_normalize as VN

INTENTS = {
    'discover': {'primitive_id': 'bounded_discovery', 'consent': False, 'says': 'Run one bounded discovery of this network'},
    'ble_scan_via_tv': {'primitive_id': 'relay_ble_scan', 'consent': True, 'says': 'Ask the TV Companion relay for one short Bluetooth scan'},
    'ble_scan_via_phone': {'primitive_id': 'relay_ble_scan', 'consent': True, 'says': 'Ask the phone Companion relay for one short Bluetooth scan'},
    'diagnose': {'primitive_id': 'diagnostic_report', 'consent': False, 'says': 'Read every readable device once and build a report'},
    'why_disconnect': {'primitive_id': 'diagnostic_probe', 'consent': False, 'says': 'Re-measure the device and show competing hypotheses'},
    'finish_session': {'primitive_id': 'session_cleanup', 'consent': True, 'says': 'Open the end-of-session restore list (you pick what to restore)'},
}
_P = [
    ('ble_scan_via_tv', r'\b(bluetooth|ble)\b.*\b(tv|tele|television|televiseur)\b|\b(tv|tele|television)\b.*\b(bluetooth|ble)\b'),
    ('ble_scan_via_phone', r'\b(bluetooth|ble)\b.*\b(phone|telephone|portable|mobile)\b|\b(phone|telephone)\b.*\b(bluetooth|ble)\b'),
    ('why_disconnect', r'\b(why|pourquoi)\b.*\b(disconnect\w*|deconnect\w*|drop\w*|coupe\w*|perd\w*|lost)\b'),
    ('finish_session', r'\b(finish|end|terminer|termine|fin)\b.*\bsession\b|\brestore\b|\brestaure\w*\b'),
    ('diagnose', r'\b(diagnos\w*|report|rapport|check|verifie\w*|health|sante)\b'),
    ('discover', r'\b(discover\w*|find|scan|decouvr\w*|trouve\w*|cherche\w*|devices|appareils)\b'),
]
REFUSE = r'\b(shut ?down|eteins|eteindre|power off|install\w*|uninstall\w*|desinstall\w*|factory|reset|reinitialis\w*|root|delete|supprime\w*|password|mot de passe)\b'
_REFUSE_HARD = r'\b(shut ?down|power off|install\w*|uninstall\w*|desinstall\w*|factory|reset|reinitialis\w*|root|delete|supprime\w*|password|mot de passe)\b'

_TOKEN_RX = re.compile(r'[a-z0-9]+')
_POWER_CATS = ('light', 'plug', 'fan', 'tv', 'media_player')
_SAFE_ETEINS_CATS = frozenset({'light', 'plug', 'fan', 'media_player'})
_VERB_ACTIONS = {
    'close_or_off': {
        'light': 'turn_off', 'plug': 'turn_off', 'fan': 'turn_off',
        'tv': 'turn_off', 'media_player': 'turn_off',
        'cover': 'close', 'lock': 'lock',
    },
    'open_or_on': {
        'light': 'turn_on', 'plug': 'turn_on', 'fan': 'turn_on',
        'tv': 'turn_on', 'media_player': 'turn_on',
        'cover': 'open',
    },
    'power_off': {c: 'turn_off' for c in _POWER_CATS},
    'power_on': {c: 'turn_on' for c in _POWER_CATS},
    'close_only': {'cover': 'close', 'lock': 'lock'},
    'open_only': {'cover': 'open'},
    'lock_only': {'lock': 'lock'},
}
_VERB_POLARITY = {
    'close_or_off': 'off', 'power_off': 'off', 'close_only': 'off', 'lock_only': 'off',
    'open_or_on': 'on', 'power_on': 'on', 'open_only': 'on',
}
_ANAPHORIC = frozenset({
    'le', 'la', 'les', 'l', 'ca', 'cela', 'celui', 'celle', 'ceux', 'celles',
    'ci', 'it', 'them', 'that', 'this',
})
_FILLER_TOKENS = frozenset({
    'le', 'la', 'les', 'l', 'un', 'une', 'des', 'du', 'de', 'd', 'au', 'aux',
    'mon', 'ma', 'mes', 'ton', 'ta', 'tes', 'the', 'a', 'an', 'my', 'of', 'in', 'on',
})
_POLITE_PREFIXES = (
    ('est', 'ce', 'que', 'tu', 'peux'), ('tu', 'peux'), ('peux', 'tu'),
    ('tu', 'pourrais'), ('pourrais', 'tu'), ('can', 'you'), ('could', 'you'),
    ('merci', 'de'), ('please',), ('stp',), ('svp',),
)
_POLITE_SUFFIXES = (
    ('s', 'il', 'te', 'plait'), ('s', 'il', 'vous', 'plait'),
    ('sil', 'te', 'plait'), ('sil', 'vous', 'plait'),
    ('tout', 'de', 'suite'), ('de', 'suite'),
    ('stp',), ('svp',), ('please',), ('merci',), ('maintenant',), ('now',),
)
_NOUN_CATS = {
    'lumiere': ('light',), 'lumieres': ('light',), 'lampe': ('light',), 'lampes': ('light',),
    'ampoule': ('light',), 'ampoules': ('light',), 'plafonnier': ('light',), 'plafonniers': ('light',),
    'spot': ('light',), 'spots': ('light',), 'veilleuse': ('light',), 'veilleuses': ('light',),
    'lustre': ('light',), 'eclairage': ('light',), 'led': ('light',), 'leds': ('light',),
    'ruban': ('light',), 'light': ('light',), 'lights': ('light',), 'lamp': ('light',),
    'lamps': ('light',), 'bulb': ('light',), 'bulbs': ('light',),
    'prise': ('plug',), 'prises': ('plug',), 'multiprise': ('plug',), 'plug': ('plug',),
    'plugs': ('plug',), 'outlet': ('plug',), 'socket': ('plug',),
    'ventilateur': ('fan',), 'ventilateurs': ('fan',), 'ventilo': ('fan',), 'fan': ('fan',), 'fans': ('fan',),
    'tv': ('tv',), 'tele': ('tv',), 'television': ('tv',), 'televiseur': ('tv',),
    'enceinte': ('media_player',), 'enceintes': ('media_player',), 'speaker': ('media_player',),
    'speakers': ('media_player',), 'radio': ('media_player',), 'sonos': ('media_player',),
    'lecteur': ('media_player',), 'media': ('media_player',), 'homepod': ('media_player',),
    'volet': ('cover',), 'volets': ('cover',), 'store': ('cover',), 'stores': ('cover',),
    'rideau': ('cover',), 'rideaux': ('cover',), 'persienne': ('cover',), 'persiennes': ('cover',),
    'portail': ('cover',), 'garage': ('cover',), 'fenetre': ('cover',), 'fenetres': ('cover',),
    'blind': ('cover',), 'blinds': ('cover',), 'shutter': ('cover',), 'shutters': ('cover',),
    'curtain': ('cover',), 'curtains': ('cover',), 'cover': ('cover',), 'covers': ('cover',),
    'shade': ('cover',), 'shades': ('cover',),
    'serrure': ('lock',), 'serrures': ('lock',), 'verrou': ('lock',), 'verrous': ('lock',),
    'lock': ('lock',), 'locks': ('lock',),
    'porte': ('lock', 'cover'), 'portes': ('lock', 'cover'), 'door': ('lock', 'cover'), 'doors': ('lock', 'cover'),
}


def _strip_polite(tokens):
    toks = list(tokens)
    changed = True
    while changed and toks:
        changed = False
        for pref in _POLITE_PREFIXES:
            n = len(pref)
            if len(toks) > n and tuple(toks[:n]) == pref:
                toks = toks[n:]
                changed = True
                break
        for suf in _POLITE_SUFFIXES:
            n = len(suf)
            if len(toks) > n and tuple(toks[-n:]) == suf:
                toks = toks[:-n]
                changed = True
                break
    return toks


def _parse_device_control(folded):
    toks = _strip_polite(_TOKEN_RX.findall(folded or ''))
    if not toks:
        return None
    verb_kind = None
    verb_idxs = set()
    fr_map = {
        'ferme': 'close_or_off', 'fermer': 'close_or_off', 'fermez': 'close_or_off',
        'ouvre': 'open_or_on', 'ouvrir': 'open_or_on', 'ouvrez': 'open_or_on',
        'eteins': 'power_off', 'eteindre': 'power_off', 'eteignez': 'power_off',
        'coupe': 'power_off', 'couper': 'power_off', 'coupez': 'power_off',
        'allume': 'power_on', 'allumer': 'power_on', 'allumez': 'power_on',
        'verrouille': 'lock_only', 'verrouiller': 'lock_only', 'verrouillez': 'lock_only',
        'close': 'close_only', 'shut': 'close_only', 'open': 'open_only', 'lock': 'lock_only',
    }
    found = []
    for i, w in enumerate(toks):
        if w in fr_map:
            found.append((fr_map[w], (i,)))
    if not found:
        for i, w in enumerate(toks):
            if w in ('turn', 'switch'):
                for j, w2 in enumerate(toks):
                    if j != i and w2 in ('on', 'off'):
                        found.append(('power_on' if w2 == 'on' else 'power_off', (i, j)))
                        break
    if not found:
        return None
    polarities = {_VERB_POLARITY[k] for k, _ in found}
    if len(polarities) > 1:
        return None
    verb_kind, idxs = found[0]
    verb_idxs.update(idxs)
    rest = [w for i, w in enumerate(toks) if i not in verb_idxs]
    is_anaphoric = bool(rest) and all(w in _ANAPHORIC for w in rest)
    explicit_cats = set()
    qualifiers = []
    if not is_anaphoric:
        for w in rest:
            if w in _FILLER_TOKENS:
                continue
            if w in _NOUN_CATS:
                explicit_cats.update(_NOUN_CATS[w])
            else:
                qualifiers.append(w)
    return {
        'verb_kind': verb_kind,
        'polarity': _VERB_POLARITY[verb_kind],
        'is_anaphoric': is_anaphoric,
        'explicit_cats': explicit_cats,
        'qualifiers': qualifiers,
        'rest': rest,
    }


def is_safe_device_control(transcript, lang_hint=None):
    """True for unambiguous domestic/anaphoric toggle/close/open utterances that
    must not be mis-blocked by the legacy PC/system shutdown refusal screen."""
    if not isinstance(transcript, str) or not transcript.strip():
        return False
    norm = VN.normalize(transcript, lang_hint)
    t, fx = norm['folded'], norm['fixed']
    if re.search(_REFUSE_HARD, fx) or VN.screen_refusal_extra(fx):
        return False
    if (VN.screen_control_press(fx) or VN.screen_migration_shape(fx)
            or VN.screen_locate_shape(fx) or VN.screen_volume_shape(fx)
            or VN.screen_conflict(fx)):
        return False
    parsed = _parse_device_control(t)
    if parsed is None:
        return False
    if re.search(r'\b(eteins|eteindre)\b', t):
        if parsed['is_anaphoric']:
            return True
        return bool(parsed['explicit_cats'] and parsed['explicit_cats'] <= _SAFE_ETEINS_CATS)
    return bool(parsed['is_anaphoric'] or parsed['explicit_cats'])


def _needs_target_reply(transcript, norm, parsed, reason):
    vk = parsed['verb_kind']
    default_action = 'turn_off' if vk == 'power_off' else ('turn_on' if vk == 'power_on' else None)
    return {
        'intent': default_action or parsed['polarity'],
        'action': default_action,
        'polarity': parsed['polarity'],
        'outcome': 'needs_clarification',
        'reason': reason,
        'clarifying_question': reason,
        'transcript': transcript,
        'needs_target': True,
        'lang': norm['lang'],
        'normalization': _meta(norm),
    }


def _resolved_device_reply(transcript, norm, parsed, target, action, from_prior):
    return {
        'intent': action,
        'action': action,
        'polarity': parsed['polarity'],
        'outcome': 'resolved',
        'device_key': target['key'],
        'device_category': target.get('category'),
        'device_label': target.get('label') or target['key'],
        'resolved_from_prior': from_prior,
        'needs_target': False,
        'transcript': transcript,
        'clarifying_question': None,
        'lang': norm['lang'],
        'normalization': _meta(norm),
    }


def _matches_qualifiers(device, qualifiers):
    if not qualifiers:
        return True
    hay = set(_TOKEN_RX.findall(VN.fold(f"{device.get('label', '')} {device.get('key', '')} {device.get('room', '')}")))
    for q in qualifiers:
        if q in hay:
            continue
        if len(q) >= 4 and any(len(h) >= 4 and (h.startswith(q) or q.startswith(h)) for h in hay):
            continue
        return False
    return True


def _compile_device_control(transcript, norm, devices, prior_device):
    parsed = _parse_device_control(norm['folded'])
    if parsed is None:
        return None
    if norm['uncertain_verb']:
        return _clarify(transcript, norm, VN.question('uncertain', norm['lang']))
    lang = norm['lang']
    actions = _VERB_ACTIONS[parsed['verb_kind']]
    if parsed['is_anaphoric']:
        if isinstance(prior_device, dict) and prior_device.get('key'):
            cat = prior_device.get('category')
            action = actions.get(cat)
            if action is not None:
                return _resolved_device_reply(transcript, norm, parsed, prior_device, action, True)
            label = prior_device.get('label') or prior_device['key']
            msg = (f"Cette action ne s'applique pas à {label}. Quel appareil voulez-vous commander ?"
                   if lang == 'fr' else f"That action does not apply to {label}. Which device do you mean?")
            return _needs_target_reply(transcript, norm, parsed, msg)
        msg = ('Quel appareil voulez-vous commander ?'
               if lang == 'fr' else 'Which device do you want to control?')
        return _needs_target_reply(transcript, norm, parsed, msg)
    if not parsed['rest']:
        msg = ('Quel appareil voulez-vous commander ?'
               if lang == 'fr' else 'Which device do you want to control?')
        return _needs_target_reply(transcript, norm, parsed, msg)
    explicit_cats = parsed['explicit_cats']
    compatible_cats = (explicit_cats & set(actions)) if explicit_cats else set(actions)
    cands = [
        d for d in (devices or ())
        if isinstance(d, dict) and d.get('key') and d.get('category') in compatible_cats
        and _matches_qualifiers(d, parsed['qualifiers'])
    ]
    if not explicit_cats and not cands:
        return None
    if len(cands) == 1:
        target = cands[0]
        return _resolved_device_reply(transcript, norm, parsed, target, actions[target['category']], False)
    if len(cands) > 1:
        labels = ', '.join(d.get('label') or d['key'] for d in cands[:4])
        msg = (f'Plusieurs appareils correspondent ({labels}) : lequel voulez-vous commander ?'
               if lang == 'fr' else f'Multiple devices match ({labels}): which one do you mean?')
        return _needs_target_reply(transcript, norm, parsed, msg)
    msg = ('Aucun appareil compatible trouvé : lequel voulez-vous commander ?'
           if lang == 'fr' else 'No compatible device matched: which device do you want to control?')
    return _needs_target_reply(transcript, norm, parsed, msg)


_MEDIA_CATS = ('media', 'media_player', 'tv', 'speaker')
_MEDIA_VERBS = (
    ('previous', re.compile(r'\b(previous|precedent|precedente|piste precedente|chanson precedente)\b')),
    ('next', re.compile(r'\b(next|suivant|suivante|piste suivante|chanson suivante|skip)\b')),
    ('stop', re.compile(r'\b(stop|stoppe|stopper|arrete|arretes|arreter)\b')),
    ('pause', re.compile(r'\b(pause|mets(?: .{0,40})? en pause|put(?: .{0,40})? on pause)\b')),
    ('play', re.compile(r'\b(play|joue|jouer|reprends|reprend|reprendre|resume)\b')),
)
_MEDIA_WORDS = frozenset({
    'musique', 'music', 'son', 'audio', 'chanson', 'chansons', 'song', 'songs', 'lecture',
    'playback', 'media', 'player', 'lecteur', 'enceinte', 'enceintes', 'speaker', 'speakers',
    'tv', 'tele', 'television', 'televiseur', 'film', 'video', 'track', 'tracks', 'piste',
    'pistes', 'morceau', 'morceaux',
})
_MEDIA_EXTRA_FILLER = frozenset({'dans', 'sur', 'en', 'mets', 'met', 'mettre', 'put', 'the', 'a'})
_MEDIA_SAYS = {
    'play': ('Lancer la lecture sur {label}', 'Play on {label}'),
    'pause': ('Mettre {label} en pause', 'Pause {label}'),
    'stop': ('Arreter la lecture sur {label}', 'Stop playback on {label}'),
    'next': ('Passer a la piste suivante sur {label}', 'Play the next track on {label}'),
    'previous': ('Revenir a la piste precedente sur {label}', 'Play the previous track on {label}'),
}


def _compile_media(transcript, norm, devices):
    """Deterministic media transport proposals, French and English, resolved by device name.

    Two-pass rule: a transcript that needs a repaired token never becomes a media proposal here.
    Volume stays out: the existing volume screen keeps asking for an explicit on-screen choice.
    """
    if norm['repairs']:
        return None
    text = norm['folded']
    action = next((name for name, rx in _MEDIA_VERBS if rx.search(text)), None)
    if action is None:
        return None
    lang = norm['lang']
    drop = set()
    for name, rx in _MEDIA_VERBS:
        if name != action:
            continue
        for match in rx.finditer(text):
            drop.update(_TOKEN_RX.findall(match.group(0)))
    tokens = _TOKEN_RX.findall(text)
    qualifiers = [w for w in tokens
                  if w not in drop and w not in _FILLER_TOKENS and w not in _MEDIA_WORDS
                  and w not in _MEDIA_EXTRA_FILLER]
    if any(w in _ANAPHORIC for w in qualifiers):
        qualifiers = [w for w in qualifiers if w not in _ANAPHORIC]
    cands = [d for d in (devices or ())
             if isinstance(d, dict) and d.get('key') and d.get('category') in _MEDIA_CATS
             and _matches_qualifiers(d, qualifiers)]
    media_word = any(w in _MEDIA_WORDS for w in tokens)
    if not cands and qualifiers and not media_word:
        # "stop the vacuum", "pause le robot": a generic verb about another device is not ours.
        return None
    if len(cands) == 1:
        target = cands[0]
        label = target.get('label') or target['key']
        says = _MEDIA_SAYS[action][0 if lang == 'fr' else 1].format(label=label)
        return {'intent': action, 'outcome': 'proposal', 'primitive_id': 'media_command',
                'params': {'action': action}, 'device_key': target['key'],
                'device_category': target.get('category'), 'device_label': label,
                'requires_consent': True, 'says': says, 'transcript': transcript,
                'also_matched': [], 'clarifying_question': None, 'lang': lang,
                'normalization': _meta(norm),
                'note': 'Proposal only: review the transcript; nothing runs until you press Run and consent.'}
    if len(cands) > 1:
        labels = ', '.join(d.get('label') or d['key'] for d in cands[:4])
        question = (f'Plusieurs appareils media correspondent ({labels}) : lequel voulez-vous commander ?'
                    if lang == 'fr' else f'Multiple media devices match ({labels}): which one do you mean?')
    else:
        question = ('Aucun appareil media compatible trouve : lequel voulez-vous commander ?'
                    if lang == 'fr' else 'No compatible media device matched: which device do you mean?')
    return {'intent': action, 'outcome': 'needs_clarification', 'reason': question,
            'clarifying_question': question, 'transcript': transcript, 'needs_target': True,
            'lang': lang, 'normalization': _meta(norm)}


def _norm(t):
    return VN.fold(t)


def _meta(norm):
    return {'repairs': list(norm['repairs']),
            'uncertain_verb': norm['uncertain_verb'], 'lang_raw': norm['lang_raw']}


def _clarify(transcript, norm, text):
    return {'intent': None, 'outcome': 'needs_clarification', 'reason': text,
            'clarifying_question': text, 'transcript': transcript,
            'lang': norm['lang'], 'normalization': _meta(norm)}


def compile_intent(transcript, devices=(), lang_hint=None, prior_device=None):
    """devices: [{'key','category'}] from the graph. -> proposal dict (never executed here).

    lang_hint ('fr'|'en'|None) is the short-command language guard: transcripts
    with zero signal words (e.g. 'scan bluetooth') detect as unknown, and
    without a hint that defaults to English — mislanguaging short commands
    from French speakers. Callers with locale info must pass it through.
    """
    if not isinstance(transcript, str) or not transcript.strip() or len(transcript) > 400:
        return {'intent': None, 'outcome': 'unsupported',
                'reason': 'empty or too long transcript'}
    norm = VN.normalize(transcript, lang_hint)
    t, fx, lang = norm['folded'], norm['fixed'], norm['lang']
    if re.search(REFUSE, fx) and not (not re.search(_REFUSE_HARD, fx) and is_safe_device_control(transcript, lang_hint)):
        return {'intent': None, 'outcome': 'refusal',
                'reason': 'This request needs a manual, explicitly confirmed action; voice cannot start it.',
                'clarifying_question': None, 'transcript': transcript,
                'lang': lang, 'normalization': _meta(norm)}
    if VN.screen_refusal_extra(fx):
        text = VN.question('refusal_extra', lang)
        return {'intent': None, 'outcome': 'refusal', 'reason': text,
                'clarifying_question': None, 'transcript': transcript,
                'lang': lang, 'normalization': _meta(norm)}
    if VN.screen_control_press(fx):
        return _clarify(transcript, norm, VN.question('press', lang))
    if VN.screen_migration_shape(fx):
        return _clarify(transcript, norm, VN.question('migration', lang))
    if VN.screen_locate_shape(fx):
        return _clarify(transcript, norm, VN.question('locate', lang))
    if VN.screen_volume_shape(fx):
        return _clarify(transcript, norm, VN.question('volume', lang))
    conflict = VN.screen_conflict(fx)
    if conflict:
        if conflict['kind'] == 'finish':
            text = VN.conflict_finish_question(conflict['other'], lang)
        elif conflict['kind'] == 'targets':
            text = VN.question('conflict_targets', lang)
        else:
            text = VN.question('conflict_startstop', lang)
        return _clarify(transcript, norm, text)
    hits = [name for name, rx in _P if re.search(rx, t)]
    if hits and norm['uncertain_verb']:
        return _clarify(transcript, norm, VN.question('uncertain', lang))
    if hits and VN.is_fragment_match(hits[0], t):
        kind = 'fragment_discover' if hits[0] == 'discover' else 'fragment_diagnose'
        return _clarify(transcript, norm, VN.question(kind, lang))
    if hits:
        name = hits[0]
        spec = INTENTS[name]
        target = None
        if name in ('ble_scan_via_tv', 'why_disconnect') or name == 'ble_scan_via_phone':
            want = 'phone' if name == 'ble_scan_via_phone' or re.search(r'\b(phone|telephone)\b', t) else 'tv'
            cands = [d['key'] for d in devices if d.get('category') == want]
            if len(cands) != 1:
                reason = f'{len(cands)} {want} device(s) in the graph: choose one on screen'
                return {'intent': name, 'outcome': 'needs_clarification', 'reason': reason,
                        'clarifying_question': reason, 'transcript': transcript,
                        'primitive_id': spec['primitive_id'], 'needs_target': True,
                        'lang': lang, 'normalization': _meta(norm)}
            target = cands[0]
        return {'intent': name, 'outcome': 'proposal', 'primitive_id': spec['primitive_id'],
                'device_key': target or 'fabric', 'requires_consent': spec['consent'],
                'says': spec['says'], 'transcript': transcript, 'also_matched': hits[1:],
                'clarifying_question': None, 'lang': lang, 'normalization': _meta(norm),
                'note': 'Proposal only: review the transcript; nothing runs until you press Run' + (' and consent' if spec['consent'] else '') + '.'}
    media = _compile_media(transcript, norm, devices)
    if media is not None:
        return media
    dev_ctrl = _compile_device_control(transcript, norm, devices, prior_device)
    if dev_ctrl is not None:
        return dev_ctrl
    if norm['repairs']:
        fixed_hits = [name for name, rx in _P if re.search(rx, fx)]
        if fixed_hits:
            # Two-pass rule: the match needs a repaired token, so this stays
            # a clarification ("did you mean ...?"), never a proposal.
            return _clarify(transcript, norm,
                            VN.repaired_question(fixed_hits[0], lang))
    if VN.is_short(t):
        return _clarify(transcript, norm, VN.question('guidance', lang))
    return {'intent': None, 'outcome': 'unsupported',
            'reason': 'No supported intent recognized; use the buttons or rephrase.',
            'clarifying_question': None, 'transcript': transcript,
            'lang': lang, 'normalization': _meta(norm)}
