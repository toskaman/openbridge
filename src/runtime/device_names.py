"""Your names for your devices: "PC1", "Port USB lampe", "TV du salon".

The owner renames any discovered device and adds aliases. OpenBridge then:
  * shows the name everywhere (the registry label becomes the name; the original label is kept);
  * resolves the name in every command, typed or spoken, French or English: "démarre le PC 1", "allume le port USB
    lampe", "turn off living room TV". Matching ignores case, accents, articles and spaces between letters and
    digits ("PC 1" = "PC1"), reads number words ("PC un", "port USB deux"), and tolerates one wrong letter in
    names of 5+ characters (speech-to-text slips);
  * runs on/off/start/stop orders on a paired Companion through the normal approve/execute pipeline
    (receipts, read-back, Undo): spoken orders only for devices marked "voice orders allowed"; orders
    **typed** on an AEAD-paired Companion run without that flag (deliberate text, same single-target
    rules gate). Anything risky (high risk, a PC shutdown, an unlock) is never run this way.

Names live in the runtime state file under "device_names": {device_key: {name, aliases, voice, wol_mac}}.
"""
from collections import Counter
import inspect
import logging
import re
import unicodedata

MAX_NAME, MAX_ALIASES = 40, 8
MAC = re.compile(r'^[0-9a-fA-F]{2}([:-][0-9a-fA-F]{2}){5}$')

_log = logging.getLogger(__name__)

NUMBERS = {'zero': '0', 'un': '1', 'une': '1', 'one': '1', 'premier': '1', 'premiere': '1', 'first': '1',
           'deux': '2', 'two': '2', 'deuxieme': '2', 'second': '2', 'trois': '3', 'three': '3', 'troisieme': '3',
           'third': '3', 'quatre': '4', 'four': '4', 'cinq': '5', 'five': '5', 'six': '6', 'sept': '7', 'seven': '7',
           'huit': '8', 'eight': '8', 'neuf': '9', 'nine': '9', 'dix': '10', 'ten': '10'}
STOP = {'le', 'la', 'les', 'l', 'du', 'de', 'des', 'd', 'the', 'a', 'an', 'mon', 'ma', 'mes', 'my', 'au', 'aux',
        's', 'stp', 'please', 'svp', 'peux', 'tu', 'can', 'you', 'could', 'veux', 'je', 'voudrais', 'merci'}

# (verb words) -> order. Longest phrases first so "turn on" wins over "turn".
VERBS = [
    ('on', ('allume', 'allumer', 'allumes', 'allumez', 'active', 'activer', 'demarre', 'demarrer', 'demarres', 'lance',
            'lancer', 'mets en marche', 'met en marche', 'reveille', 'reveiller', 'turn on', 'switch on', 'power on',
            'start', 'wake up', 'wake', 'enable', 'boot')),
    ('off', ('eteins', 'eteindre', 'eteint', 'eteignez', 'coupe', 'couper', 'coupes', 'coupez', 'desactive',
             'desactiver', 'arrete', 'arreter', 'stoppe', 'stopper', 'turn off', 'switch off', 'power off',
             'shut down', 'shutdown', 'stop', 'disable',
             # 'etein': observed STT truncation of eteins/eteint (whisper-tiny-fr3, 02.wav); not a French word.
             'etein')),
    ('raise', ('monte', 'monter', 'montez', 'remonte', 'remonter', 'remontez',
               'releve', 'relever', 'relevez', 'leve', 'lever', 'levez', 'raise')),
    ('lower', ('baisse', 'baisser', 'baissez', 'abaisse', 'abaisser', 'abaissez',
               'descends', 'descendre', 'descendez', 'lower')),
    ('lock', ('verrouille', 'verrouiller', 'verrouillez', 'lock')),
    ('open', ('ouvre', 'ouvrir', 'ouvres', 'ouvrez', 'open')),
    ('close', ('ferme', 'fermer', 'fermes', 'fermez', 'close')),
]

CATEGORY_NOUNS = {
    'lumiere': 'light', 'lumieres': 'light', 'lampe': 'light', 'lampes': 'light',
    'ampoule': 'light', 'ampoules': 'light', 'eclairage': 'light', 'plafonnier': 'light',
    'light': 'light', 'lights': 'light', 'lamp': 'light', 'lamps': 'light',
    'volet': 'cover', 'volets': 'cover', 'store': 'cover', 'stores': 'cover',
    'rideau': 'cover', 'rideaux': 'cover', 'blind': 'cover', 'blinds': 'cover',
    'shutter': 'cover', 'shutters': 'cover', 'curtain': 'cover', 'curtains': 'cover',
    'prise': 'plug', 'prises': 'plug', 'multiprise': 'plug', 'plug': 'plug', 'plugs': 'plug',
    'tele': 'tv', 'television': 'tv', 'tv': 'tv',
    'ventilateur': 'fan', 'ventilateurs': 'fan', 'ventilo': 'fan', 'fan': 'fan', 'fans': 'fan',
    'aspirateur': 'vacuum', 'robot': 'vacuum', 'vacuum': 'vacuum',
    'chauffage': 'thermostat', 'radiateur': 'thermostat', 'radiateurs': 'thermostat',
    'thermostat': 'thermostat', 'clim': 'thermostat', 'climatisation': 'thermostat',
    'heating': 'thermostat', 'heater': 'thermostat',
    'serrure': 'lock', 'porte': 'lock', 'lock': 'lock',
    'enceinte': 'media_player', 'speaker': 'media_player',
}
ALL_QUANTIFIERS = {'tous', 'toutes', 'tout', 'all', 'every'}
_CANDIDATE_FILLERS = {'dans', 'in', 'en', 'sur', 'at', 'of', 'for', 'pour', 'il', 'te', 'plait', 'vous',
                      'my', 'your', 'mon', 'ma', 'mes', 'ton', 'ta', 'tes', 'son', 'sa', 'ses',
                      'le', 'la', 'les', 'l', 'du', 'de', 'des', 'the', 'a', 'an', 'un', 'une'}
_CANDIDATE_DIRECT_CATEGORIES = frozenset({'light', 'cover', 'plug', 'lock', 'fan', 'appliance', 'tv'})
_SWITCHABLE_DOMAINS = ('light', 'switch', 'plug', 'fan', 'media_player', 'appliance',
                       'input_boolean', 'humidifier', 'climate')

# FR <-> EN canonical vocabulary bridge for device-name and room/category matching.
# Multi-word phrases are replaced on folded text before tokenization (longest first).
_SYNONYM_PHRASES = (
    ('salles de bain', 'bathroom'),
    ('salle de bains', 'bathroom'),
    ('salle de bain', 'bathroom'),
    ('living rooms', 'salon'),
    ('living room', 'salon'),
)
_SYNONYM_PHRASE_RE = re.compile(
    r'\b(?:' + '|'.join(re.escape(p) for p, _ in _SYNONYM_PHRASES) + r')\b'
)
_SYNONYM_PHRASE_MAP = dict(_SYNONYM_PHRASES)
_SYNONYM_WORDS = {
    # Rooms
    'salon': 'salon', 'salons': 'salon',
    'chambre': 'chambre', 'chambres': 'chambre', 'bedroom': 'chambre', 'bedrooms': 'chambre',
    'cuisine': 'cuisine', 'cuisines': 'cuisine', 'kitchen': 'cuisine', 'kitchens': 'cuisine',
    'couloir': 'couloir', 'couloirs': 'couloir', 'hallway': 'couloir', 'hallways': 'couloir',
    'corridor': 'couloir', 'corridors': 'couloir',
    'bathroom': 'bathroom', 'bathrooms': 'bathroom', 'sdb': 'bathroom',
    'bureau': 'bureau', 'bureaux': 'bureau', 'office': 'bureau', 'offices': 'bureau',
    'toilettes': 'toilettes', 'toilette': 'toilettes', 'toilet': 'toilettes', 'toilets': 'toilettes',
    'wc': 'toilettes',
    # Objects
    'lumiere': 'lumiere', 'lumieres': 'lumiere', 'lampe': 'lumiere', 'lampes': 'lumiere',
    'light': 'lumiere', 'lights': 'lumiere', 'lamp': 'lumiere', 'lamps': 'lumiere',
    'tele': 'tv', 'teles': 'tv', 'television': 'tv', 'televisions': 'tv', 'tv': 'tv', 'tvs': 'tv',
}
_CANONICAL_PREPOSITIONS = frozenset({'in', 'dans', 'of'})


class NameError_(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# ---------- text ----------

def _fold(text):
    t = unicodedata.normalize('NFKD', str(text or '').lower().replace('œ', 'oe').replace('æ', 'ae'))
    t = ''.join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", ' ', t).strip()


def tokens(text):
    """Comparable words: folded, numbers as digits, articles and politeness dropped, 'pc1' split as 'pc 1'."""
    out = []
    for w in _fold(text).split():
        for part in re.findall(r'[a-z]+|\d+', w):          # pc1 -> pc 1, usb2 -> usb 2
            part = NUMBERS.get(part, part)
            if part not in STOP:
                out.append(part)
    return out


def _canonical_tokens(text):
    """Folded tokens normalized through the FR<->EN room/object synonym bridge."""
    folded = _fold(text)
    if not folded:
        return []
    folded = _SYNONYM_PHRASE_RE.sub(lambda m: _SYNONYM_PHRASE_MAP[m.group(0)], folded)
    out = []
    for w in folded.split():
        for part in re.findall(r'[a-z]+|\d+', w):
            part = NUMBERS.get(part, part)
            if part in STOP or part in _CANONICAL_PREPOSITIONS:
                continue
            out.append(_SYNONYM_WORDS.get(part, part))
    return out


# Letters as speech-to-text writes them when someone spells: "pé cé un" = "PC 1", "u esse bé" = "USB".
LETTERS = {'a': 'a', 'be': 'b', 'ce': 'c', 'se': 'c', 'de': 'd', 'e': 'e', 'effe': 'f', 'ef': 'f', 'ge': 'g', 'je': 'g',
           'ache': 'h', 'i': 'i', 'ji': 'j', 'ka': 'k', 'elle': 'l', 'el': 'l', 'emme': 'm', 'em': 'm', 'enne': 'n',
           'en': 'n', 'o': 'o', 'pe': 'p', 'pi': 'p', 'ku': 'q', 'q': 'q', 'erre': 'r', 'er': 'r', 'esse': 's', 'es': 's',
           'te': 't', 'ti': 't', 'u': 'u', 'you': 'u', 've': 'v', 'vi': 'v', 'ix': 'x', 'iks': 'x', 'igrec': 'y',
           'zede': 'z', 'zed': 'z', 'bi': 'b', 'si': 'c', 'di': 'd'}
SPELLED = {'pece': 'pc', 'pese': 'pc', 'pesse': 'pc', 'peace': 'pc', 'pisi': 'pc', 'tele': 'tv', 'tevee': 'tv', 'tivi': 'tv',
           'uesbe': 'usb', 'usbe': 'usb', 'yuesbi': 'usb'}


def spelled(tok):
    """Token list with spelled letters joined: ['pe', 'ce', '1'] -> ['pc', '1']; single words are left alone."""
    out, run = [], []

    def flush():
        out.extend([''.join(LETTERS[t] for t in run)] if len(run) >= 2 else run)
        run.clear()
    for t in tok:
        if t in LETTERS:
            run.append(t)
            continue
        flush()
        out.append(SPELLED.get(t, t))
    flush()
    return out


def _lev(a, b, cap=2):
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def match_score(alias_tokens, text_tokens, *, allow_reorder=False):
    """Best score of alias inside the text: 3 exact words, 2 same letters ignoring spaces, 1 one-letter slip; 0 none."""
    n, compact = len(alias_tokens), ''.join(alias_tokens)
    if not n:
        return 0, None
    alias_sorted = sorted(alias_tokens) if allow_reorder and n >= 2 else None
    best = (0, None)
    for size in range(max(1, n - 1), n + 2):
        for i in range(0, len(text_tokens) - size + 1):
            window = text_tokens[i:i + size]
            joined = ''.join(window)
            if window == alias_tokens:
                return 3, (i, i + size)
            if alias_sorted is not None and size == n and sorted(window) == alias_sorted:
                return 3, (i, i + size)
            if joined == compact and best[0] < 2:
                best = (2, (i, i + size))
            elif best[0] < 1 and len(compact) >= 5 and not compact.isdigit() and \
                    abs(len(joined) - len(compact)) <= 1 and \
                    re.findall(r'\d+', joined) == re.findall(r'\d+', compact) and \
                    _lev(joined, compact) <= 1 and not (
                        len(window) == n and any(
                            a != w and len(a) == len(w) and len(a) <= 4 and _lev(a, w) <= 1
                            for a, w in zip(alias_tokens, window))):
                # One letter slip in a name, never another number and never a different
                # short word ("van" is not "fan", "lamb" is not "lamp"); a plural or an
                # inserted letter ("fans"/"fan", "lampe"/"lamp") remains a slip.
                best = (1, (i, i + size))
    return best


# ---------- store ----------

def _state(server):
    from ..runtime.state_store import StateStore
    st = StateStore.for_server(server)
    if st is None:
        raise NameError_('No state store on this server', 409)
    return st


def load(server):
    try:
        d = _state(server).load()
    except Exception:  # noqa: BLE001 - unreadable reads as empty; writes still fail loudly
        return {}
    data = d.get('device_names')
    return {k: v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


def clean_entry(body):
    name = body.get('name')
    if name is not None and (not isinstance(name, str) or len(name.strip()) > MAX_NAME):
        raise NameError_(f'name is text of at most {MAX_NAME} characters')
    aliases = body.get('aliases', [])
    if isinstance(aliases, str):
        aliases = [a for a in re.split(r'[,;\n]', aliases)]
    if not isinstance(aliases, list) or not all(isinstance(a, str) for a in aliases):
        raise NameError_('aliases is a list of names')
    aliases = [a.strip()[:MAX_NAME] for a in aliases if a.strip()]
    seen, uniq = set(), []
    for a in aliases:
        if a.casefold() not in seen and (not name or a.casefold() != name.strip().casefold()):
            seen.add(a.casefold())
            uniq.append(a)
    if len(uniq) > MAX_ALIASES:
        raise NameError_(f'at most {MAX_ALIASES} aliases')
    voice = body.get('voice', False)
    if not isinstance(voice, bool):
        raise NameError_('voice is true or false')
    mac = body.get('wol_mac') or None
    if mac is not None and (not isinstance(mac, str) or not MAC.match(mac.strip())):
        raise NameError_('wol_mac is a MAC address like 3C:52:82:12:34:56')
    for n in [name or ''] + uniq:
        if n and not tokens(n):
            raise NameError_(f'"{n}" has no letters or digits to recognize')
    return {'name': (name or '').strip() or None, 'aliases': uniq, 'voice': voice,
            'wol_mac': mac.strip().upper().replace('-', ':') if mac else None}


def api_state(server):
    names = load(server)
    devs = _registry(server)
    out = []
    for key, e in sorted(names.items()):
        d = devs.get(key) or {}
        out.append(dict(e, device_key=key, original_label=d.get('original_label') or d.get('label'),
                        category=d.get('category'), present=key in devs))
    return {'names': out}


def api_set(server, body):
    if not isinstance(body, dict) or set(body) - {'device_key', 'name', 'aliases', 'voice', 'wol_mac'}:
        raise NameError_('Expected {device_key, name?, aliases?, voice?, wol_mac?}')
    key = body.get('device_key')
    devs = _registry(server)
    if not isinstance(key, str) or key not in devs:
        raise NameError_('Unknown device; run Discover first', 404)
    entry = clean_entry(body)
    others = {k: v for k, v in load(server).items() if k != key}
    mine = [tokens(n) for n in [entry['name'] or ''] + entry['aliases'] if n]
    for k, e in others.items():
        for n in [e.get('name') or ''] + list(e.get('aliases') or []):
            if n and tokens(n) in mine:
                label = (devs.get(k) or {}).get('label') or k
                raise NameError_(f'"{n}" already names {label}; pick another name', 409)
    if entry['wol_mac'] and devs[key].get('category') != 'computer':
        raise NameError_('Wake-on-LAN is for computers', 400)

    def change(d):
        data = d.setdefault('device_names', {})
        if not isinstance(data, dict):
            data = d['device_names'] = {}
        if not entry['name'] and not entry['aliases'] and not entry['voice'] and not entry['wol_mac']:
            data.pop(key, None)                                   # back to the discovered label
        else:
            data[key] = entry
    _state(server)._mutate(change)
    apply(server)
    return dict(entry, device_key=key, label=_registry(server)[key].get('label'))


# ---------- registry ----------

def _registry(server):
    if isinstance(server, dict):
        return server
    reg = getattr(server, 'fabric_registry', None)
    devs = getattr(reg, 'devices', None) or {}
    if devs:
        return devs
    snap = getattr(server, 'fabric_snapshot', None)   # post-restart fallback: snapshot before registry
    if isinstance(snap, dict):
        sdevs = snap.get('devices')
        if isinstance(sdevs, dict) and sdevs:
            return sdevs
        if isinstance(sdevs, (list, tuple)) and sdevs:
            out = {}
            for i, d in enumerate(sdevs):
                if isinstance(d, dict):
                    out[d.get('key') or d.get('device_key') or d.get('id') or str(i)] = d
            return out
    return devs


def apply(server):
    """Put the owner's names on the discovered devices (registry and the snapshot the UI reads)."""
    names = load(server)
    reg = getattr(server, 'fabric_registry', None)
    devs = getattr(reg, 'devices', None) or {}
    for key, d in devs.items():
        e = names.get(key)
        if 'original_label' not in d:
            d['original_label'] = d.get('label')
        d['label'] = (e or {}).get('name') or d['original_label']
        d['aliases'] = list((e or {}).get('aliases') or [])
        d['voice_orders'] = bool((e or {}).get('voice'))
    snap = getattr(server, 'fabric_snapshot', None)
    for d in (snap or {}).get('devices', []):
        src = devs.get(d.get('key'))
        if src is not None:
            d['label'], d['aliases'], d['original_label'] = src['label'], src['aliases'], src['original_label']
            d['voice_orders'] = src['voice_orders']
    return len(names)


def names_of(d):
    return [n for n in [d.get('label'), d.get('original_label'), *(d.get('aliases') or [])] if n]


def _find_detailed(server_or_devices, text, devices=None, *, overlap=None):
    """Like find(), returning [(score, key, (start, end), matched_tokens)], best first."""
    devs = devices if devices is not None else (server_or_devices if isinstance(server_or_devices, dict) else _registry(server_or_devices))
    tt = tokens(text)
    alt = spelled(tt)                                    # speech-to-text spelling: "pé cé un" -> pc 1
    ct = _canonical_tokens(text)
    alt_c = spelled(ct)
    raw_streams = [tt] + ([alt] if alt != tt else [])
    canon_streams = [ct] + ([alt_c] if alt_c != ct else [])
    hits = []
    for key, d in devs.items():
        # Rank tuple: (score, token_len, exact_order, is_raw)
        best_rank = (0, 0, 0, 0)
        best_match = (None, None)
        for n in names_of(d):
            at = tokens(n)
            cat = _canonical_tokens(n)
            attempts = []
            if at:
                for stream in raw_streams:
                    attempts.append((at, stream, False, 1, 1))
                    if len(at) >= 2:
                        attempts.append((at, stream, True, 0, 1))
            if cat:
                for stream in canon_streams:
                    attempts.append((cat, stream, False, 1, 0))
                    if len(cat) >= 2:
                        attempts.append((cat, stream, True, 0, 0))
            for needle, stream, reorder, exact_order, is_raw in attempts:
                score, span = match_score(needle, stream, allow_reorder=reorder)
                # For a repair check, restrict matches *before* ranking. A
                # longer unaffected label must not hide a short literal alias.
                if score and overlap is not None and not overlap.intersection(stream[span[0]:span[1]]):
                    continue
                if score:
                    rank = (score, len(needle), exact_order, is_raw)
                    if rank > best_rank:
                        best_rank = rank
                        best_match = (span, stream)
        if best_rank[0]:
            hits.append((best_rank, key, best_match[0], best_match[1]))
    if not hits:
        return []
    hits.sort(key=lambda h: (-h[0][0], -h[0][1], -h[0][2], -h[0][3]))
    top = hits[0][0]
    return [(h[0][0], h[1], h[2], h[3]) for h in hits if h[0] == top]


def find(server_or_devices, text, devices=None):
    """Devices named in text: [(score, key, (start, end))], best first; ties are returned together."""
    return [(score, key, span) for score, key, span, _ in _find_detailed(server_or_devices, text, devices=devices)]


def ref_matches(ref, d):
    """A command target ref (from any parser) names this device: label, original label or an alias."""
    rt = tokens(ref)
    crt = _canonical_tokens(ref)
    if not rt and not crt:
        return False
    for n in names_of(d):
        nt = tokens(n)
        if rt and (nt == rt or ''.join(nt) == ''.join(rt)):
            return True
        cnt = _canonical_tokens(n)
        if crt and cnt and (
            cnt == crt or ''.join(cnt) == ''.join(crt)
            or (len(cnt) >= 2 and sorted(cnt) == sorted(crt))
        ):
            return True
    return False


# ---------- orders ----------

def verb_of(text):
    t = ' ' + ' '.join(_fold(text).split()) + ' '
    found = []
    for order, words in VERBS:
        for w in words:
            i = t.find(' ' + w + ' ')
            if i >= 0:
                found.append((i, -len(w), order))
    return min(found)[2] if found else None


def _ha_domain(d):
    eid = d.get('ha_entity') or ''
    return eid.split('.', 1)[0] if '.' in eid else None


def _devices_map(server_or_devices, devices=None):
    src = devices if devices is not None else server_or_devices
    if isinstance(src, dict):
        return src
    if isinstance(src, (list, tuple)):
        return {d.get('key') or str(i): d for i, d in enumerate(src) if isinstance(d, dict)}
    return _registry(src)


def _is_tv_device(d):
    return any('tv' in _canonical_tokens(n) for n in names_of(d))


def _device_category(d):
    dom = _ha_domain(d)
    cat = (d.get('category') or '').lower() or None
    if dom == 'switch' and cat in ('plug', 'light', 'fan', 'appliance'):
        return cat
    if dom == 'media_player' and (cat == 'tv' or _is_tv_device(d)):
        return 'tv'
    if dom == 'climate':
        return 'thermostat'
    if dom == 'switch':
        return 'plug'
    if dom in ('light', 'cover', 'fan', 'media_player', 'lock', 'vacuum'):
        return dom
    if cat == 'media_player' and _is_tv_device(d):
        return 'tv'
    if cat == 'robot':
        return 'vacuum'
    return cat


def _strip_verb(tok):
    verb_phrases = sorted((p.split() for _, ws in VERBS for p in ws), key=len, reverse=True)
    out = list(tok)
    for vp in verb_phrases:
        n = len(vp)
        for i in range(len(out) - n + 1):
            if out[i:i + n] == vp:
                del out[i:i + n]
                return out
    return out


def _room_token_in(qt, ct):
    if qt == ct:
        return True
    if len(qt) >= 5 and len(ct) >= 5 and not qt.isdigit():
        return re.findall(r'\d+', qt) == re.findall(r'\d+', ct) and _lev(qt, ct, 1) <= 1
    return False


def _room_phrase_in(phrase, cand_tokens):
    """The requested room appears as a whole contiguous phrase, not as one of its words.

    "le salon" must not match the "salon tv" room, and "la cuisine" must not match
    "cuisine arriere": those are different rooms. A one-letter slip is still tolerated
    per word ("salom" for "salon")."""
    n = len(phrase)
    if not n:
        return False
    for i in range(len(cand_tokens) - n + 1):
        if all(_room_token_in(q, c) for q, c in zip(phrase, cand_tokens[i:i + n])):
            return True
    return False


def _hit_covers_room(span, toks, room):
    """True when the matched name itself contains the room phrase (so it is not a shorter alias)."""
    if not span or not room:
        return False
    start, end = span
    segment = toks[start:end]
    for rt in (tokens(room), _canonical_tokens(room)):
        if rt and any(segment[i:i + len(rt)] == rt for i in range(max(0, len(segment) - len(rt) + 1))):
            return True
    return False


def _has_all_quantifier(text):
    return bool(set(tokens(text)) & ALL_QUANTIFIERS)


def find_candidates(server_or_devices, text, devices=None):
    """Room + category device candidates for text: [{'device_key', 'label', 'category', 'room', 'score'}], best first."""
    devs = _devices_map(server_or_devices, devices)
    if not devs:
        return []
    words = [w for w in _strip_verb(_canonical_tokens(text)) if w not in _CANDIDATE_FILLERS and w not in ALL_QUANTIFIERS]
    if not words:
        return []
    target_cats = {CATEGORY_NOUNS[w] for w in words if w in CATEGORY_NOUNS}
    if len(target_cats) > 1:
        return []
    target_cat = next(iter(target_cats), None)
    room_tokens = [w for w in words if w not in CATEGORY_NOUNS]
    if target_cat is None and not room_tokens:
        return []
    hits = []
    for key, d in devs.items():
        if not isinstance(d, dict):
            continue
        dev_cat = _device_category(d)
        if target_cat is not None and dev_cat != target_cat:
            continue
        room_toks = [t for f in (d.get('room'), d.get('area')) if f for t in _canonical_tokens(f)]
        label_toks = [t for n in names_of(d) for t in _canonical_tokens(n)]
        if room_tokens:
            if room_toks and _room_phrase_in(room_tokens, room_toks):
                score = 2
            elif target_cat is not None and label_toks and _room_phrase_in(room_tokens, label_toks):
                score = 1
            else:
                continue
        else:
            score = 1
        # A near match is useful for suggestions, never for automatic dispatch.
        if score == 2:
            # A room fragment is useful for suggestions only. Compare each
            # field separately so "salon" cannot select "salon nord".
            fuzzy_room = not any(room_tokens == _canonical_tokens(place)
                                 for place in (d.get('room'), d.get('area')) if place)
        else:
            fuzzy_room = bool(room_tokens) and not any(
                label_toks[i:i + len(room_tokens)] == room_tokens for i in range(len(label_toks)))
        hits.append({
            'fuzzy_room': fuzzy_room,
            'device_key': key,
            'label': d.get('label') or key,
            'category': dev_cat,
            'room': d.get('room') or d.get('area'),
            'score': score,
        })
    hits.sort(key=lambda h: (-h['score'], (h['label'] or '').casefold(), h['device_key']))
    return hits


def _tuya_profile(d):
    facts = d.get('facts')
    if isinstance(facts, dict):
        raw = facts.get('tuya_profile')
        if isinstance(raw, str):
            return raw
        if isinstance(raw, dict):
            return raw.get('value')
        if hasattr(raw, 'value'):
            return getattr(raw, 'value')
        if isinstance(raw, (list, tuple)) and raw:
            first = raw[0]
            if isinstance(first, str):
                return first
            if isinstance(first, dict):
                return first.get('value')
            if hasattr(first, 'value'):
                return getattr(first, 'value')
    elif isinstance(facts, (list, tuple)):
        for item in facts:
            if isinstance(item, dict) and item.get('key') == 'tuya_profile':
                return item.get('value')
    return None


def _has_capability(d, name):
    caps = d.get('capabilities')
    if isinstance(caps, dict):
        for k, v in caps.items():
            if k == name or (isinstance(k, tuple) and k and k[0] == name):
                return True
            if isinstance(v, dict) and (v.get('name') == name or v.get('capability') == name):
                return True
            if getattr(v, 'name', None) == name:
                return True
    elif isinstance(caps, (list, tuple, set, frozenset)):
        for item in caps:
            if item == name:
                return True
            if isinstance(item, dict) and (item.get('name') == name or item.get('capability') == name):
                return True
            if getattr(item, 'name', None) == name:
                return True
    return False


def _is_local_tuya_switch(d):
    if (d.get('category') or '').lower() != 'switch':
        return False
    profile = _tuya_profile(d)
    if profile == 'tuya-vacuum-v1':
        return False
    handles = d.get('handles') or {}
    return (
        (isinstance(handles, dict) and 'TUYA_LOCAL' in handles)
        or _has_capability(d, 'tuya_switch_control')
        or profile == 'tuya-switch-v1'
    )


def _sensitive_cover(device):
    """Check both live observations and snapshot facts, independent of aliases."""
    from ..adapters.home_assistant import SENSITIVE_COVERS
    facts = device.get('facts')
    fact = facts.get('device_class') if isinstance(facts, dict) else None
    observations = (device.get('observations') or {}).get('device_class') or {}
    for entry in (device.get('device_class'), fact, *observations.values()):
        value = entry.get('value') if isinstance(entry, dict) else getattr(entry, 'value', entry)
        if value in SENSITIVE_COVERS:
            return True
    return False


def action_for(d, order):
    """(skill_id, params) for an order on this device, or (None, why)."""
    dom, cat = _ha_domain(d), d.get('category')
    kind = dom or cat
    if order in ('raise', 'lower'):
        if kind != 'cover':
            return None, 'only blinds support this movement'
        order = 'open' if order == 'raise' else 'close'
    if order == 'lock':
        if kind != 'lock':
            return None, 'only a lock can be locked'
        return 'home.lock', {}
    if kind == 'cover':
        if order in ('open', 'close', 'off', 'stop'):
            return {'open': 'home.cover_open', 'close': 'home.cover_close',
                    'off': 'home.cover_stop', 'stop': 'home.cover_stop'}[order], {}
        return None, 'no on/off action for this device'
    if kind == 'lock':
        if order == 'close':
            return 'home.lock', {}
        return None, 'unlocking is not allowed'
    if dom is None and _is_local_tuya_switch(d):
        if order in ('on', 'open'):
            return 'tuya.turn_on', {}
        if order in ('off', 'close'):
            return 'tuya.turn_off', {}
    if dom in _SWITCHABLE_DOMAINS or (dom is None and cat in ('light', 'plug', 'fan', 'media_player', 'appliance')):
        if order in ('on', 'open'):
            return 'home.turn_on', {}
        if order in ('off', 'close'):
            return 'home.turn_off', {}
    if cat == 'tv' and order in ('on', 'open', 'off', 'close'):
        return ('tv_wake' if order in ('on', 'open') else 'tv_sleep'), {}
    if cat == 'computer' and order == 'on':
        return 'pc.wake', {}
    if cat == 'computer' and order == 'off':
        return None, 'turning a PC off needs your approval on the PC'
    return None, 'no on/off action for this device'


def _outcome_phrase(order, skill, label, lang):
    verb = {'on': ('allumer', 'turn on'), 'off': ('éteindre', 'turn off'),
            'open': ('ouvrir', 'open'), 'close': ('fermer', 'close'),
            'stop': ('arrêter', 'stop')}.get(order, ('exécuter', 'run'))
    if skill == 'pc.wake':
        verb = ('démarrer', 'start')
    elif skill in ('home.turn_on', 'tuya.turn_on'):
        verb = ('allumer', 'turn on')
    elif skill in ('home.turn_off', 'tuya.turn_off'):
        verb = ('éteindre', 'turn off')
    elif skill in ('home.cover_open', 'home.cover_close'):
        verb = ('ouvrir', 'open') if skill == 'home.cover_open' else ('fermer', 'close')
    elif skill == 'home.cover_stop':
        verb = ('arrêter', 'stop')
    elif skill == 'home.lock':
        verb = ('verrouiller', 'lock')
    phrase = f"{verb[0] if lang == 'fr' else verb[1]} {label}"
    return phrase[:1].upper() + phrase[1:]                 # "Démarrer PC1": the name keeps its case


def _candidate_rows(devs, keys, order):
    rows = []
    for k in keys:
        d = devs[k]
        skill, params = action_for(d, order)
        rows.append({'device_key': k, 'label': d.get('label') or k, 'category': _device_category(d),
                     'room': d.get('room') or d.get('area'), 'skill_id': skill, 'params': params if skill else {}})
    return rows


# "coupe le son de la télé" is about the sound, not the power of the TV.
_SOUND_OBJECT_RE = re.compile(r'\b(?:(?:le|du|the) (?:son|sound|volume)|(?:tv|television) (?:sound|volume))\b')
# Words that set a value on the named device. They belong to the same order, so the model reads them.
_SETTING_WORDS = frozenset(
    'moitie demi half halfway en au rouge vert verte bleu bleue jaune orange rose violet violette blanc blanche '
    'chaud chaude froid froide red green blue yellow pink purple white warm cool cold'.split())


def quick_intent(server, text, lang, *, include_candidates=False):
    """Deterministic intent for '<verb> <device name>' or '<verb> <category> <room>' orders, or None."""
    from ..runtime import intent as I
    from ..runtime import skills as S
    from ..ai import voice_orders
    words = voice_orders.direct_words(text)
    order = verb_of(words)
    if order is None:
        return None
    # Only the explicit door form is supported. Preserve the refusal for generic lock aliases.
    if order == 'lock' and not re.search(r'\b(?:porte|door)\b', words):
        return None
    if order in ('raise', 'lower') and not re.search(r'\b(?:volets?|stores?|blinds?|shutters?)\b', words):
        return None
    if voice_orders.non_order(text):
        return dict(I.new_intent(text, lang), status='unsupported',
                    ambiguities=[voice_orders.declined(lang)])
    if voice_orders.needs_single_order(text):
        return None  # Never resolve one part of a longer request.
    if _SOUND_OBJECT_RE.search(words):
        return None
    devs = _devices_map(server)
    verb = next((v for name, verbs in VERBS if name == order for v in verbs if words.startswith(v + ' ')), None)
    if not verb:
        return None
    # Speech repairs and removable particles may be part of a literal alias.
    # Check the original match before discarding any of its words.
    original, normalized = tokens(text), tokens(words)
    changed = set(Counter(original) - Counter(normalized))
    # Moving a particle ahead of the noun can hide a literal "light on"
    # alias even though no words disappeared.
    if len(normalized) >= 2 and normalized[1] in ('on', 'off') and normalized[1] in original[2:]:
        changed.add(normalized[1])
    if changed and any(hit[0] >= 2 for hit in _find_detailed(devs, text, overlap=changed)):
        return dict(I.new_intent(text, lang), status='needs_clarification',
                    clarifying_question=voice_orders.one_order(lang),
                    ambiguities=['normalization overlaps a device name'])
    hits = _find_detailed(devs, words)
    cands = find_candidates(devs, words)
    # A translated category and room can fit several devices even when a
    # synonym gives one label a better score. Keep a literal name or alias.
    if len(hits) == 1 and sum(c['score'] >= 2 and not c['fuzzy_room'] for c in cands) > 1:
        target = tokens(words[len(verb):])
        if not any(target == tokens(name) for name in names_of(devs[hits[0][1]])):
            hits = []
    # Singular/plural canonicalization can make one label outrank a second
    # device in the same room. Keep all candidates for a plural request.
    if len(cands) > 1 and re.search(
            r'\b(?:lampes|lumieres|ampoules|lamps|lights|volets|stores|blinds|shutters|'
            r'rideaux|curtains|prises|plugs|ventilateurs|fans|televisions|tvs)\b', words):
        hits = []
    if hits and len(cands) == 1 and cands[0].get('score', 0) >= 2:
        cand = cands[0]
        _score, hit_key, span, hit_toks = hits[0]
        if hit_key != cand['device_key']:
            if not _hit_covers_room(span, hit_toks, cand.get('room')):
                # "la prise de la chambre d'amis" must not stop at the shorter
                # "prise de la chambre" alias: the explicit room wins.
                hits = []
    if hits:
        doc = I.new_intent(text, lang)
        doc['provenance'] = {'parser': 'rules', 'model_id': None}
        if len(hits) > 1:
            keys = [k for _, k, _, _ in hits]
            labels = sorted(devs[k].get('label') or k for k in keys)[:4]
            doc['status'] = 'needs_clarification'
            doc['confidence'] = 0.5
            doc['clarifying_question'] = ('Lequel : ' if lang == 'fr' else 'Which one: ') + ', '.join(labels) + ' ?'
            doc['ambiguities'] = ['several devices match that name']
            if include_candidates:
                doc['candidates'] = _candidate_rows(devs, keys, order)
            return doc
        score, key, span, matched = hits[0]
        rest = [w for i, w in enumerate(matched) if i >= len(verb.split()) and not (span[0] <= i < span[1])]
        extra = [w for w in rest if w not in _CANONICAL_PREPOSITIONS]
        if extra and all(w in _SETTING_WORDS for w in extra):
            return None
        if extra:
            return dict(doc, status='needs_clarification', clarifying_question=voice_orders.one_order(lang),
                        ambiguities=['unmatched device qualifiers'])
        d = devs[key]
        skill, params = action_for(d, order)
        label = d.get('label') or key
        if skill is None and (_ha_domain(d) or _device_category(d)) == 'vacuum':
            return None  # Starting or pausing a vacuum is not an on/off order.
        if skill is None:
            doc['status'] = 'unsupported'
            doc['ambiguities'] = [f'{label}: {params}']
            return doc
        doc.update(status='resolved', skill_id=skill, params=params, confidence=0.97 if score >= 2 else 0.85,
                   targets=[{'kind': 'device', 'ref': key}],
                   risk_level=(S.get(skill) or {}).get('risk_level', 'medium'),
                   outcome=_outcome_phrase(order, skill, label, lang))
        return doc
    if not cands:
        return None
    # Restrict generic category/room fallback to home switch/cover/lock families with supported actions,
    # so utterances like "Start my vacuum" keep routing through nl_router/cloud consent cleanly.
    cands = [
        c for c in cands
        if c.get('category') in _CANDIDATE_DIRECT_CATEGORIES
        and action_for(devs[c['device_key']], order)[0] is not None
    ]
    if not cands:
        return None
    doc = I.new_intent(text, lang)
    doc['provenance'] = {'parser': 'rules', 'model_id': None}
    keys = [c['device_key'] for c in cands]
    if len(keys) > 1:
        if _has_all_quantifier(text):
            actions = [action_for(devs[k], order) for k in keys]
            skills_set = {(s, tuple(sorted(p.items()))) for s, p in actions if s}
            if all(s for s, _ in actions) and len(skills_set) == 1:
                skill, params = actions[0]
                labels = sorted(devs[k].get('label') or k for k in keys)
                doc.update(status='resolved', skill_id=skill, params=params, confidence=0.9,
                           targets=[{'kind': 'device', 'ref': k} for k in keys],
                           risk_level=(S.get(skill) or {}).get('risk_level', 'medium'),
                           outcome=_outcome_phrase(order, skill, ', '.join(labels[:4]), lang))
                return doc
        labels = sorted(devs[k].get('label') or k for k in keys)[:4]
        doc['status'] = 'needs_clarification'
        doc['confidence'] = 0.5
        doc['clarifying_question'] = ('Lequel : ' if lang == 'fr' else 'Which one: ') + ', '.join(labels) + ' ?'
        doc['ambiguities'] = ['several devices match that description']
        if include_candidates:
            doc['candidates'] = _candidate_rows(devs, keys, order)
        return doc
    key = keys[0]
    d = devs[key]
    skill, params = action_for(d, order)
    label = d.get('label') or key
    if skill is None:
        return None
    doc.update(status='resolved', skill_id=skill, params=params,
               confidence=0.85 if cands[0]['fuzzy_room'] else 0.9,
               targets=[{'kind': 'device', 'ref': key}],
               risk_level=(S.get(skill) or {}).get('risk_level', 'medium'),
               outcome=_outcome_phrase(order, skill, label, lang))
    return doc


def _explicit_selection(text, device):
    """A clarification may name a room or device, never just mention it in passing."""
    reply = re.sub(r'^(?:(?:celui|celle) (?:du|de la|des)|le|la|au|the|in the) ', '', _fold(text))
    labels = [*names_of(device), device.get('room'), device.get('area')]
    return bool(reply) and any(reply == _fold(label) for label in labels if label)


def ambiguous_selection(server, text, candidates):
    """Do not resolve shared rooms or aliases by a partial label match."""
    devices = _registry(server)
    matches = set()
    room = _canonical_tokens(text)
    for candidate in candidates:
        key = candidate.get('device_key')
        device = devices.get(key) or {}
        # Use translations only to reject a tie, never to authorize a selection.
        same_room = room and any(room == _canonical_tokens(place)
                                 for place in (device.get('room'), device.get('area')) if place)
        if same_room or _explicit_selection(text, candidate) or _explicit_selection(text, device):
            matches.add(key)
    return len(matches) > 1


def _session_args(handler, session_id):
    """Keep legacy approval/execution callbacks with no session keyword usable.

    Check before calling. Retrying after a TypeError could execute an order twice.
    """
    params = inspect.signature(handler).parameters
    if 'session_id' in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return {'session_id': session_id}
    return {}


_SOUND_SKILLS = frozenset({'tv_volume_set', 'tv_volume_step', 'home.media_volume', 'home.media_mute', 'home.media_next',
                           'home.media_previous', 'home.media_pause', 'home.media_play', 'app_launch'})


def _setting(server, raw, lang, doc):
    """True when the rules read the same single low-risk order again from the words alone."""
    from ..ai import setting_orders
    again = setting_orders.parse(_registry(server), raw, lang)
    return bool(again) and again['status'] == 'resolved' and again['risk_level'] == 'low' and (
        again['skill_id'], again['targets'], again['params']) == (
        doc.get('skill_id'), doc.get('targets'), doc.get('params'))


def run_if_allowed(server, doc, lang='en', *, allow_without_voice_flag=False, origin='companion-voice',
                   session_id='default'):
    """Run a resolved name order from a Companion.

    Spoken orders require the per-device voice_orders flag (owner opt-in). Typed orders on an
    AEAD-paired Companion pass allow_without_voice_flag=True (deliberate text input); the drain
    sets it only for kind='text' over a sealed relay. Single-target rules orders below high risk
    only. Returns (report_status, text) or None when the order must go through the PC."""
    from ..runtime import command as CMD
    from ..runtime import plain_text as PT
    if doc.get('status') != 'resolved' or doc.get('provenance', {}).get('parser') != 'rules':
        return None
    targets = doc.get('targets') or []
    if not targets:
        return None
    # The UI can offer a fuzzy proposal for review. A companion must not auto-run it.
    from ..ai import voice_orders
    raw = doc.get('raw_text') or ''
    sound = doc.get('skill_id') in _SOUND_SKILLS and _setting(server, raw, lang, doc)
    decision = voice_orders.screen(raw, lang)
    # A whole sentence explained by the sound rules names one device and one low-risk change. Only the "one order"
    # and "no level" questions are lifted for it: refusals, doubts and "wait" still win.
    if decision and not (sound and decision[0] == 'needs_clarification' and voice_orders.only_a_level(raw)):
        return decision
    if len(targets) != 1 or (doc.get('confidence') or 0) < 0.9:
        return 'needs_clarification', voice_orders.one_order(lang)
    d = _registry(server).get(targets[0]['ref'])
    if d is None or doc.get('risk_level') == 'high':
        return None
    # Preserve PC intent resolution. Recheck the live device at the companion
    # boundary even if an alias or pending choice concealed its access class.
    if _device_category(d) == 'cover' and _sensitive_cover(d):
        return 'unsupported', ("Je ne peux pas manœuvrer cet accès." if lang == 'fr'
                               else "I can't operate this door or gate.")
    if not d.get('voice_orders'):
        if not allow_without_voice_flag:
            return None
        # The shared conversation can start with speech. Only a complete typed
        # order which resolves independently may use the sealed-text exception.
        direct = doc if sound else quick_intent(server, raw, lang)
        if not direct or direct.get('status') != 'resolved' or direct.get('confidence', 0) < 0.9 or (
                direct.get('skill_id'), direct.get('targets'), direct.get('params')) != (
                doc.get('skill_id'), targets, doc.get('params')):
            return 'needs_clarification', voice_orders.one_order(lang)
    if not sound and not verb_of(voice_orders.direct_words(raw)) and not _explicit_selection(raw, d):
        return 'needs_clarification', voice_orders.one_order(lang)
    _log.debug('companion order run origin=%s device=%s voice_orders=%s bypass=%s',
               origin, targets[0]['ref'], bool(d.get('voice_orders')), allow_without_voice_flag)
    label = d.get('label') or targets[0]['ref']
    try:
        prev = CMD.approve(server, doc, **_session_args(CMD.approve, session_id))
        rc = CMD.execute(server, doc, consent=True, preview=prev, **_session_args(CMD.execute, session_id))
    except CMD.CommandError as e:
        return 'escalation_required', PT.labelled(label, str(e))
    state = (rc or {}).get('state') or (rc or {}).get('receipt', {}).get('state')
    word = {'VERIFIED': 'done_verified', 'EXECUTED': 'done', 'EXECUTED_UNVERIFIED': 'done'}.get(state)
    if word:
        return 'resolved', PT.labelled(label, PT.say(lang, word))
    errs = [str(e) for e in ((rc or {}).get('errors') or [])]
    if any(e.startswith('NOT_CONFIGURED') for e in errs):
        return 'escalation_required', PT.labelled(label, PT.say(lang, 'wol_missing'))
    why = re.sub(r'^[A-Z_]+:\s*', '', errs[0]) if errs else str(state or 'failed').lower()
    return 'escalation_required', PT.labelled(label, PT.say(lang, 'blocked', why=why[:50]))
