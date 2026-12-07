"""Campaign Two D2: deterministic context-aware NL follow-up resolution.

Sits ON TOP of the existing router (src/runtime/nl_router.py, untouched):
pronoun/ellipsis follow-ups ("pause it", "that one", "monte-le", "plus fort")
are resolved against the prior turn's intent, and keyword candidates are
re-ranked against the live capability graph (skills with no live target
device are demoted, never guessed).

Deterministic only: no model calls, no network, no randomness. Every
function is pure except parse_with_context's delegated N.parse call.
Refusals stay refusals: incompatible families, ties and missing priors
return None so the caller falls through to the normal router path.
"""
import re
import unicodedata

from src.runtime import intent as I
from src.runtime import skills as S

# Standalone reference tokens (lowercased, word-boundary matched).
_EN_PRONOUNS = ('it', 'its', 'that', 'this', 'them', 'that one', 'this one')
_FR_PRONOUNS = ('le', 'la', 'les', 'lui', 'elle', 'eux', 'ça', 'ca',
                'celui-ci', 'celui-la', 'celle-ci', 'celle-la', 'celui-là',
                'celle-là', 'cet appareil', 'cette appareil')
# Unambiguous French reference pronouns (folded; never definite articles).
_FR_UNAMBIGUOUS_PRONOUNS = ('lui', 'elle', 'eux', 'ca', 'celui ci', 'celui la',
                            'celle ci', 'celle la', 'cet appareil', 'cette appareil')
# Hyphenated/contracted FR clitics: "mets-le", "monte-le", "baisse-la", "l'eteindre".
_FR_CLITIC_RE = re.compile(r"-(le|la|les|lui|leur)\b", re.IGNORECASE)
_FR_ELIDED_RE = re.compile(r"(?<!\w)l['’](?=[a-zàâäéèêëîïôöùûüç])", re.IGNORECASE)
# Capability/part nouns that still require a prior device ("monte le son", "vide le bac").
_FR_CAPABILITY_NOUNS = frozenset((
    'son', 'volume', 'bac', 'luminosite', 'vitesse', 'temperature',
    'niveau', 'intensite', 'poussiere', 'couleur', 'teinte',
    'menage', 'nettoyage', 'programme', 'cycle', 'mode', 'charge',
))
# Folded French action verbs used to disambiguate le/la/les/l' pronoun forms.
_FR_VERBS = frozenset((
    'ferme', 'fermes', 'fermer', 'fermez', 'ouvre', 'ouvres', 'ouvrir', 'ouvrez',
    'eteins', 'eteint', 'eteindre', 'eteignez', 'allume', 'allumes', 'allumer', 'allumez',
    'coupe', 'coupes', 'couper', 'coupez', 'arrete', 'arretes', 'arreter', 'arretez',
    'stop', 'stoppe', 'stopper', 'mets', 'met', 'mettre', 'mettez',
    'remets', 'remet', 'remettre', 'monte', 'montes', 'monter', 'montez',
    'baisse', 'baisses', 'baisser', 'baissez', 'augmente', 'augmenter',
    'diminue', 'diminuer', 'pause', 'pauser', 'lance', 'lancer',
    'demarre', 'demarrer', 'vide', 'vider', 'trouve', 'trouver',
    'cherche', 'chercher', 'recharge', 'recharger', 'rentre', 'rentrer',
    'verrouille', 'verrouiller', 'tamise', 'tamiser', 'reveille', 'reveiller',
    'passe', 'passer', 'change', 'changer', 'regle', 'regler',
    'reprends', 'reprendre', 'joue', 'jouer', 'annule', 'annuler',
))
_FR_POST_PRONOUN_OK = frozenset((
    'en', 'a', 'au', 'aux', 'de', 'du', 'sur', 'pour', 'par', 'plus', 'moins',
    'un', 'une', 'peu', 'beaucoup', 'trop', 'vite', 'maintenant', 'stp', 'svp',
    'stpl', 'merci', 'aussi', 'encore', 'bien', 'fort', 'bas', 'haut', 'max',
    'min', 'pause', 's', 'sil', 'rouge', 'bleu', 'vert', 'jaune', 'violet',
    'rose', 'orange', 'blanc', 'chaud', 'froid', 'chaude', 'froide', 'muet',
    'silence', 'off', 'on', 'comme', 'avant',
))
# Bare-ellipsis follow-ups: no noun at all ("louder", "plus fort", "pause").
_EN_ELLIPSIS = (('louder',), ('quieter',), ('pause',), ('louder', 'please'))
_FR_ELLIPSIS = (('plus', 'fort'), ('moins', 'fort'), ('en', 'pause'))
_FR_VERB_ELLIPSIS = (
    ('eteins',), ('eteindre',), ('allume',), ('allumer',), ('ferme',), ('fermer',),
    ('ouvre',), ('ouvrir',), ('coupe',), ('couper',), ('arrete',), ('arreter',),
    ('stop',), ('stoppe',), ('remets',), ('remettre',), ('pause',),
)
_EN_VERB_ELLIPSIS = (
    ('turn', 'off'), ('turn', 'on'), ('switch', 'off'), ('switch', 'on'),
    ('stop',), ('close',), ('open',),
)
_ELLIPSIS_FILLERS = frozenset((
    'please', 'pls', 'now', 'stp', 'svp', 'stpl', 'merci', 'maintenant',
    'vite', 'aussi', 'encore', 's', 'il', 'te', 'plait', 'vous', 'donc',
    'allez', 'alors', 'just', 'juste',
))

# Nouns that name an explicit target (folded): their presence means NOT a follow-up.
# Capability words (volume/son/bac/luminosite/vitesse/temperature) are deliberately
# absent: naming WHAT without WHICH device is still a follow-up.
_EXPLICIT_NOUNS = (
    'tv', 'tele', 'television', 'vacuum', 'aspirateur', 'robot',
    'relay', 'relais', 'phone', 'telephone', 'fabric', 'bluetooth', 'ble',
    'device', 'devices', 'appareil', 'appareils',
    'lumiere', 'lumieres', 'lampe', 'lampes', 'ampoule', 'ampoules',
    'plafonnier', 'eclairage', 'prise', 'prises', 'multiprise',
    'ventilateur', 'ventilo', 'chauffage', 'radiateur', 'thermostat',
    'clim', 'climatisation', 'volet', 'volets', 'store', 'stores',
    'rideau', 'rideaux', 'porte', 'serrure', 'enceinte', 'speaker', 'sonos',
    'ordinateur', 'pc', 'computer', 'light', 'lights', 'lamp', 'lamps',
    'plug', 'plugs', 'fan', 'fans', 'heater', 'heating', 'blinds',
    'shutter', 'shutters', 'curtain', 'curtains', 'door', 'lock',
)

# Dynamic device terms that must not be treated as standalone explicit nouns.
_DYNAMIC_STOP = frozenset((
    'le', 'la', 'les', 'l', 'it', 'its', 'that', 'this', 'them', 'on', 'off',
    'up', 'down', 'stop', 'pause', 'open', 'close', 'turn', 'switch',
    'allume', 'eteins', 'ferme', 'ouvre', 'coupe', 'arrete', 'remets',
)) | _FR_CAPABILITY_NOUNS

# Follow-up synonym expansion (local to this module; the shared skill catalog
# is untouched). Maps colloquial follow-up words onto catalog keywords.
SYNONYMS = {'louder': 'up', 'quieter': 'down', 'lower': 'down', 'raise': 'up',
            'plus fort': 'up', 'moins fort': 'down', 'monte': 'up', 'monter': 'up',
            'baisse': 'down', 'baisser': 'down', 'home': 'dock', 'rentrer': 'dock',
            'menage': 'clean', 'nettoyage': 'clean', 'nettoyer': 'clean',
            'aspire': 'clean', 'aspirer': 'clean', 'demarre': 'start',
            'lance': 'start', 'commence': 'start', 'vide': 'empty',
            'trouve': 'find', 'cherche': 'find', 'biper': 'bip beep',
            'bipe': 'bip beep', 'sonne': 'beep', 'sonner': 'beep',
            'recharge': 'charge'}

_POWER_FAMILIES = ('light', 'plug', 'fan', 'media_player', 'appliance')
_FAMILY_SYNONYMS = {
    'power': {
        'ferme': 'turn off eteins', 'fermer': 'turn off eteins',
        'fermes': 'turn off eteins', 'close': 'turn off eteins',
        'ouvre': 'turn on allume', 'ouvrir': 'turn on allume',
        'ouvres': 'turn on allume', 'open': 'turn on allume',
        'off': 'turn off', 'allume': 'turn on', 'allumer': 'turn on',
        'eteins': 'turn off', 'eteindre': 'turn off',
        'coupe': 'turn off', 'couper': 'turn off',
    },
    'tv': {
        'ferme': 'sleep tv', 'fermer': 'sleep tv', 'close': 'sleep tv',
        'eteins': 'sleep tv', 'eteindre': 'sleep tv', 'coupe': 'sleep tv',
        'couper': 'sleep tv', 'turn off': 'sleep tv', 'switch off': 'sleep tv',
        'ouvre': 'wake tv reveille', 'ouvrir': 'wake tv reveille',
        'open': 'wake tv reveille', 'allume': 'wake tv reveille',
        'allumer': 'wake tv reveille', 'turn on': 'wake tv reveille',
        'switch on': 'wake tv reveille',
    },
    'cover': {
        'ferme': 'close', 'fermer': 'close',
        'ouvre': 'open', 'ouvrir': 'open',
        'stop': 'stop', 'arrete': 'stop', 'arreter': 'stop',
    },
}

_FAMILY_OF_TARGET = {
    'light': 'light', 'plug': 'plug', 'fan': 'fan',
    'media_player': 'media_player', 'appliance': 'appliance',
    'thermostat': 'thermostat', 'cover': 'cover', 'lock': 'lock',
    'robot': 'vacuum', 'computer': 'computer',
    'tv': 'tv', 'vacuum': 'vacuum', 'relay': 'relay',
    'any': 'any', 'fabric': 'fabric',
}

_HA_DOMAIN_FAMILY = {
    'light': 'light', 'switch': 'plug', 'fan': 'fan',
    'media_player': 'media_player', 'climate': 'thermostat',
    'cover': 'cover', 'lock': 'lock', 'vacuum': 'vacuum', 'tv': 'tv',
}

STATUS_OK = ('resolved', 'approved', 'executed')


def _norm(text):
    return (text or '').strip().lower()


def _fold(text):
    """Lowercased, accent-stripped text for keyword matching (démarre->demarre)."""
    nfkd = unicodedata.normalize('NFKD', _norm(text))
    return ''.join(c for c in nfkd if not unicodedata.combining(c))


def _has_phrase(hay, phrase):
    if not phrase:
        return False
    return re.search(r'(?<!\w)%s(?!\w)' % re.escape(phrase), hay) is not None


def _iter_devices(devices):
    """Yield (key, device_dict) pairs from either a dict or list of dicts."""
    if isinstance(devices, dict):
        for k, d in devices.items():
            if isinstance(d, dict):
                yield str(k), d
    elif isinstance(devices, (list, tuple)):
        for d in devices:
            if isinstance(d, dict):
                yield str(d.get('key') or d.get('id') or d.get('ref') or ''), d


def _device_family(device):
    """Resolve canonical target family from a device dict's ha_entity or category."""
    if not isinstance(device, dict):
        return None
    ha = (device.get('ha_entity') or device.get('entity_id') or '').strip().lower()
    domain = ha.split('.', 1)[0] if '.' in ha else ''
    dom_fam = _HA_DOMAIN_FAMILY.get(domain) or _FAMILY_OF_TARGET.get(domain)
    cat = (device.get('category') or '').strip().lower()
    cat_fam = _FAMILY_OF_TARGET.get(cat) or _HA_DOMAIN_FAMILY.get(cat)
    if dom_fam and cat_fam:
        if domain == 'media_player' and cat_fam == 'tv':
            return 'tv'
        if domain == 'switch' and cat_fam in ('plug', 'appliance', 'light', 'fan'):
            return cat_fam
        return dom_fam
    return dom_fam or cat_fam


def _find_device(ref, devices):
    """Find a matching device dict by key/id/ref/ha_entity/label/name."""
    target = (ref or '').strip().lower()
    if not target or not devices:
        return None
    for k, d in _iter_devices(devices):
        candidates = (
            k, d.get('key'), d.get('id'), d.get('ref'), d.get('device_id'),
            d.get('ha_entity'), d.get('entity_id'), d.get('name'), d.get('label'),
        )
        if any(str(c).strip().lower() == target for c in candidates if c):
            return d
    return None


def _dynamic_target_phrases(devices):
    """Folded device labels/aliases/rooms extracted from a live device collection."""
    phrases = set()
    for _, d in _iter_devices(devices):
        vals = []
        for field in ('label', 'name', 'room', 'area'):
            v = d.get(field)
            if isinstance(v, str) and v.strip():
                vals.append(v)
        for field in ('aliases', 'rooms'):
            v = d.get(field)
            if isinstance(v, str) and v.strip():
                vals.append(v)
            elif isinstance(v, (list, tuple, set)):
                vals.extend(x for x in v if isinstance(x, str) and x.strip())
        for raw in vals:
            phrase = ' '.join(re.findall(r'[a-z0-9]+', _fold(raw)))
            if len(phrase) >= 2 and phrase not in _DYNAMIC_STOP:
                phrases.add(phrase)
    return phrases


def scoring_text(text):
    """Follow-up words minus the reference itself: candidates must match what
    the user SAID, never the injected prior noun (which would tie a family)."""
    t = _FR_CLITIC_RE.sub(' ', _norm(text))
    t = _FR_ELIDED_RE.sub(' ', t)
    for p in sorted(set(_EN_PRONOUNS) | set(_FR_PRONOUNS), key=len, reverse=True):
        t = re.sub(r'\b%s\b' % re.escape(p), ' ', t)
    return ' '.join(t.split())


def has_explicit_target(text, devices=None):
    """True when the text names a device/room noun or a known live device."""
    hay = ' '.join(re.findall(r'[a-z0-9]+', _fold(text)))
    if not hay:
        return False
    for noun in _EXPLICIT_NOUNS:
        if _has_phrase(hay, noun):
            return True
    if devices:
        for phrase in _dynamic_target_phrases(devices):
            if _has_phrase(hay, phrase):
                return True
    return False


def _has_fr_article_pronoun(text):
    """True when French le/la/les/l' is used as a pronoun or before a capability noun."""
    ft = _fold(text)
    for m in re.finditer(r"(?<!\w)l['’]([a-z0-9]+)", ft):
        nxt = m.group(1)
        if nxt in _FR_VERBS or nxt in _FR_CAPABILITY_NOUNS:
            return True
    words = re.findall(r'[a-z0-9]+', ft)
    for i, w in enumerate(words):
        if w not in ('le', 'la', 'les'):
            continue
        prev_w = words[i - 1] if i > 0 else ''
        next_w = words[i + 1] if i + 1 < len(words) else ''
        if next_w in _FR_CAPABILITY_NOUNS or next_w in _FR_VERBS:
            return True
        if prev_w in _FR_VERBS and (not next_w or next_w in _FR_POST_PRONOUN_OK or next_w[0].isdigit()):
            return True
    return False


def detect_reference(text, lang='en', devices=None):
    """True when the text refers to a prior turn (pronoun or bare ellipsis)."""
    t = _norm(text)
    if not t or has_explicit_target(text, devices):
        return False
    ft = _fold(text)
    words = re.findall(r'[a-z0-9]+', ft)
    bag = set(words)
    joined = ' '.join(words)
    if lang == 'fr':
        if _FR_CLITIC_RE.search(t):
            return True
        if any(_has_phrase(joined, p) for p in _FR_UNAMBIGUOUS_PRONOUNS):
            return True
        if _has_fr_article_pronoun(text):
            return True
        if any(set(e) <= bag for e in _FR_ELLIPSIS):
            return True
        return any(set(e) <= bag and (bag - set(e)) <= _ELLIPSIS_FILLERS
                   for e in _FR_VERB_ELLIPSIS)
    if any(_has_phrase(joined, p) for p in _EN_PRONOUNS):
        return True
    if any(set(e) <= bag and len(bag - set(e)) <= 1 for e in _EN_ELLIPSIS):
        return True
    return any(set(e) <= bag and (bag - set(e)) <= _ELLIPSIS_FILLERS
               for e in _EN_VERB_ELLIPSIS)


def prior_family(prior_doc, devices=None):
    """Target family of a prior intent, resolved via live device when supplied."""
    if not isinstance(prior_doc, dict):
        return None
    if prior_doc.get('status') not in STATUS_OK:
        return None
    c = S.get(prior_doc.get('skill_id'))
    if c is None or not prior_doc.get('targets'):
        return None
    if devices is not None:
        ref = (prior_doc['targets'][0].get('ref') or '').strip()
        dev = _find_device(ref, devices)
        if dev is not None:
            fam = _device_family(dev)
            if fam:
                return fam
    fams = [_FAMILY_OF_TARGET.get(t) for t in c['targets']]
    fams = [f for f in fams if f]
    if not fams:
        return None
    return fams[0]


def compatible(skill_id, family):
    """A candidate skill may inherit prior targets only within its family."""
    if family is None:
        return False
    c = S.get(skill_id)
    if c is None:
        return False
    fams = {_FAMILY_OF_TARGET.get(t) for t in c['targets']}
    if 'fabric' in fams:
        return False  # fabric reads never inherit device targets
    return family in fams or 'any' in fams or family == 'any'


def rewrite(text, prior_doc):
    """Substitute the prior target noun into a follow-up; '' when unusable."""
    if not isinstance(prior_doc, dict) or not prior_doc.get('targets'):
        return ''
    ref = (prior_doc['targets'][0].get('ref') or '').strip().lower()
    if not ref:
        return ''
    noun = 'tv' if 'tv' in ref or 'télé' in ref else (
        'vacuum' if 'vac' in ref else ('relay' if 'relay' in ref else ref.split('-')[0]))
    t = (text or '').strip()
    # FR clitic first ("mets-le en pause" -> "mets vacuum en pause").
    t = _FR_CLITIC_RE.sub(' %s' % noun, t)
    t = _FR_ELIDED_RE.sub('%s ' % noun, t)
    # Then standalone pronouns, longest first.
    for p in sorted(set(_EN_PRONOUNS) | set(_FR_PRONOUNS), key=len, reverse=True):
        t = re.sub(r'\b%s\b' % re.escape(p), noun, t, flags=re.IGNORECASE)
    if t.strip().lower() == (text or '').strip().lower():
        t = '%s %s' % (t, noun)  # bare ellipsis: append the noun
    return ' '.join(t.split())


def rank_candidates(scored, devices=None):
    """Re-rank (base_score, skill_id) pairs against the live device graph.

    +1 when the skill's family has a live device (or is untargeted/fabric,
    and only when the base score is already positive -- the graph re-ranks
    keyword matches, it never invents a candidate from zero);
    -1 when targeted but no live device matches. Pure, deterministic;
    ties keep catalog order (sorted() is stable on the input order).
    devices=None means "no graph info" and leaves scores untouched; an
    explicit (possibly empty) graph applies boosts and demotions.
    """
    if devices is None:
        return sorted(scored, reverse=True)
    live = set()
    for _, d in _iter_devices(devices):
        cat = (d.get('category') or '').strip().lower()
        if cat:
            live.add(_FAMILY_OF_TARGET.get(cat, cat))
        fam = _device_family(d)
        if fam:
            live.add(fam)
    live.add('fabric')
    out = []
    for base, sid in scored:
        c = S.get(sid)
        if c is None:
            out.append((base - 1, sid))
            continue
        fams = {_FAMILY_OF_TARGET.get(t, t) for t in c['targets']}
        if 'any' in fams or 'fabric' in fams:
            out.append((base + 1 if base > 0 else base, sid))
        elif fams & live or 'relay' in fams:
            out.append((base + 1 if base > 0 else base, sid))
        else:
            out.append((base - 1, sid))
    return sorted(out, reverse=True)


def top_candidate(text, outcome='', devices=None, eligible=None, family=None):
    """Unique-best skill for a follow-up, capability-aware; None on tie/zero.

    Scores the follow-up's own words (reference stripped, accents folded,
    synonyms expanded with whole-word matching) so the injected prior noun
    can never force a tie. `eligible`, when given, gates the candidate set
    BEFORE election (skills that cannot take the prior targets are excluded).
    """
    base_hay = '%s %s' % (_fold(scoring_text(text)), _fold(outcome))
    extra = []
    for word, token in SYNONYMS.items():
        if _has_phrase(base_hay, word):
            extra.append(token)
    fam_key = 'power' if family in _POWER_FAMILIES else family
    for word, token in _FAMILY_SYNONYMS.get(fam_key, {}).items():
        if _has_phrase(base_hay, word):
            extra.append(token)
    if '%' in (text or '') or _has_phrase(base_hay, 'pourcent') or _has_phrase(base_hay, 'pour cent'):
        extra.append('percent')
        if family == 'fan':
            extra.append('speed')
        elif family == 'media_player':
            extra.append('volume')
    if '°' in (text or '') or _has_phrase(base_hay, 'degre'):
        extra.append('temperature')
    if re.search(r'\d', base_hay):
        extra.append('set')  # an exact value selects set-over-step deterministically
    hay = ' '.join([base_hay] + extra)
    scored = [(sum(1 for k in c['keywords'] if _has_phrase(hay, _fold(k))), c['skill_id'])
              for c in S.all_skills()
              if eligible is None or eligible(c['skill_id'])]
    if not scored or max(s for s, _ in scored) <= 0:
        return None  # graph boosts alone must never elect a keywordless candidate
    ranked = rank_candidates(sorted(scored, reverse=True), devices)
    if ranked[0][0] <= 0:
        return None
    if len(ranked) == 1 or ranked[0][0] > ranked[1][0]:
        return ranked[0][1]
    return None


def _extract_numeric_value(text):
    m = re.search(r'(?<!\w)(\d+(?:[.,]\d+)?)', text or '')
    if not m:
        return None
    raw = m.group(1).replace(',', '.')
    return float(raw) if '.' in raw else int(raw)


def resolve_followup(text, lang, prior_doc, devices=None):
    """Resolve a follow-up against the prior turn; None to fall through.

    Returns a validated resolved intent (provenance parser 'rules') or None
    when: no usable prior, no reference detected, no unique candidate, or
    the candidate is outside the prior target family.
    """
    if lang not in I.LANGS:
        return None
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        return None
    fam = prior_family(prior_doc, devices)
    if fam is None or not detect_reference(text, lang, devices):
        return None
    rewritten = rewrite(text, prior_doc)
    if not rewritten:
        return None
    # Score the user's own words (top_candidate strips the reference);
    # `rewritten` is only the human-readable outcome.
    sid = top_candidate(text, '', devices,
                        eligible=lambda c: compatible(c, fam), family=fam)
    if sid is None:
        return None
    params = {}
    skill = S.get(sid)
    if skill and 'value' in (skill.get('param_names') or ()):
        val = _extract_numeric_value(text)
        if val is not None:
            params['value'] = val
    try:
        S.resolve(sid, params)
    except S.SkillError:
        return None
    doc = I.new_intent(text.strip(), lang)
    doc = dict(doc, status='resolved', skill_id=sid,
               outcome=rewritten[:300],
               targets=[dict(t) for t in prior_doc['targets']],
               params=params, confidence=0.6,
               ambiguities=['context-resolved follow-up of %s' % prior_doc.get('skill_id')])
    if I.validate_intent(doc):
        return None
    return doc


def parse_with_context(text, lang, quality, local_transport, prior_doc,
                       cloud_transport=None, medium_transport=None,
                       cloud_allowed=False, before_cloud=None, devices=None):
    """Router extension: context first, existing router untouched on miss."""
    hit = resolve_followup(text, lang, prior_doc, devices)
    if hit is not None:
        return hit
    from src.runtime import nl_router as N
    return N.parse(text, lang, quality, local_transport, cloud_transport,
                   medium_transport, cloud_allowed, before_cloud)
