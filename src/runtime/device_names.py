"""Your names for your devices: "PC1", "Port USB lampe", "TV du salon".

The owner renames any discovered device and adds aliases. OpenBridge then:
  * shows the name everywhere (the registry label becomes the name; the original label is kept);
  * resolves the name in every command, typed or spoken, French or English: "démarre le PC 1", "allume le port USB
    lampe", "turn off living room TV". Matching ignores case, accents, articles and spaces between letters and
    digits ("PC 1" = "PC1"), reads number words ("PC un", "port USB deux"), and tolerates one wrong letter in
    names of 5+ characters (speech-to-text slips);
  * runs on/off/start/stop orders spoken or typed on a paired Companion **only for devices the owner marked
    "voice orders allowed"**, through the normal approve/execute pipeline (receipts, read-back, Undo). Anything
    risky (high risk, a PC shutdown, an unlock) is never run this way.

Names live in the runtime state file under "device_names": {device_key: {name, aliases, voice, wol_mac}}.
"""
import re
import unicodedata

MAX_NAME, MAX_ALIASES = 40, 8
MAC = re.compile(r'^[0-9a-fA-F]{2}([:-][0-9a-fA-F]{2}){5}$')

NUMBERS = {'zero': '0', 'un': '1', 'une': '1', 'one': '1', 'premier': '1', 'premiere': '1', 'first': '1',
           'deux': '2', 'two': '2', 'deuxieme': '2', 'second': '2', 'trois': '3', 'three': '3', 'troisieme': '3',
           'third': '3', 'quatre': '4', 'four': '4', 'cinq': '5', 'five': '5', 'six': '6', 'sept': '7', 'seven': '7',
           'huit': '8', 'eight': '8', 'neuf': '9', 'nine': '9', 'dix': '10', 'ten': '10'}
STOP = {'le', 'la', 'les', 'l', 'du', 'de', 'des', 'd', 'the', 'a', 'an', 'mon', 'ma', 'mes', 'my', 'au', 'aux',
        's', 'stp', 'please', 'svp', 'peux', 'tu', 'can', 'you', 'could', 'veux', 'je', 'voudrais', 'merci'}

# (verb words) -> order. Longest phrases first so "turn on" wins over "turn".
VERBS = [
    ('on', ('allume', 'allumer', 'allumes', 'active', 'activer', 'demarre', 'demarrer', 'demarres', 'lance', 'lancer',
            'mets en marche', 'met en marche', 'reveille', 'reveiller', 'turn on', 'switch on', 'power on', 'start',
            'wake up', 'wake', 'enable', 'boot')),
    ('off', ('eteins', 'eteindre', 'eteint', 'coupe', 'couper', 'desactive', 'desactiver', 'arrete', 'arreter',
             'stoppe', 'turn off', 'switch off', 'power off', 'shut down', 'shutdown', 'stop', 'disable',
             # 'etein': observed STT truncation of eteins/eteint (whisper-tiny-fr3, 02.wav); not a French word.
             'etein')),
    ('open', ('ouvre', 'ouvrir', 'open')),
    ('close', ('ferme', 'fermer', 'close')),
]


class NameError_(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# ---------- text ----------

def _fold(text):
    t = unicodedata.normalize('NFKD', str(text or '').lower())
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


def match_score(alias_tokens, text_tokens):
    """Best score of alias inside the text: 3 exact words, 2 same letters ignoring spaces, 1 one-letter slip; 0 none."""
    n, compact = len(alias_tokens), ''.join(alias_tokens)
    if not n:
        return 0, None
    best = (0, None)
    for size in range(max(1, n - 1), n + 2):
        for i in range(0, len(text_tokens) - size + 1):
            window = text_tokens[i:i + size]
            joined = ''.join(window)
            if window == alias_tokens:
                return 3, (i, i + size)
            if joined == compact and best[0] < 2:
                best = (2, (i, i + size))
            elif best[0] < 1 and len(compact) >= 5 and not compact.isdigit() and \
                    re.findall(r'\d+', joined) == re.findall(r'\d+', compact) and \
                    _lev(joined, compact) <= (1 if len(compact) < 10 else 2):        # a letter slip, never another number
                best = (1, (i, i + size))
    return best


# ---------- store ----------

def _state(server):
    from src.runtime.state_store import StateStore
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
    reg = getattr(server, 'fabric_registry', None)
    return getattr(reg, 'devices', None) or {}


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


def find(server_or_devices, text, devices=None):
    """Devices named in text: [(score, key, (start, end))], best first; ties are returned together."""
    devs = devices if devices is not None else (server_or_devices if isinstance(server_or_devices, dict) else _registry(server_or_devices))
    tt = tokens(text)
    alt = spelled(tt)                                    # speech-to-text spelling: "pé cé un" -> pc 1
    hits = []
    for key, d in devs.items():
        best = (0, None, 0)
        for n in names_of(d):
            at = tokens(n)
            score, span = max(match_score(at, tt), match_score(at, alt) if alt != tt else (0, None), key=lambda x: x[0])
            if score and (score, len(at)) > (best[0], best[2]):
                best = (score, span, len(at))
        if best[0]:
            hits.append((best[0], best[2], key, best[1]))
    if not hits:
        return []
    hits.sort(key=lambda h: (-h[0], -h[1]))
    top = hits[0][:2]
    return [(h[0], h[2], h[3]) for h in hits if h[:2] == top]


def ref_matches(ref, d):
    """A command target ref (from any parser) names this device: label, original label or an alias."""
    rt = tokens(ref)
    return bool(rt) and any(tokens(n) == rt or ''.join(tokens(n)) == ''.join(rt) for n in names_of(d))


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


def action_for(d, order):
    """(skill_id, params) for an order on this device, or (None, why)."""
    dom, cat = _ha_domain(d), d.get('category')
    if dom in ('light', 'switch', 'fan', 'media_player', 'input_boolean', 'humidifier', 'climate') and order in ('on', 'off'):
        return ('home.turn_on' if order == 'on' else 'home.turn_off'), {}
    if dom == 'cover' and order in ('open', 'close', 'off'):
        return {'open': 'home.cover_open', 'close': 'home.cover_close', 'off': 'home.cover_stop'}[order], {}
    if cat == 'tv' and order in ('on', 'off'):
        return ('tv_wake' if order == 'on' else 'tv_sleep'), {}
    if cat == 'computer' and order == 'on':
        return 'pc.wake', {}
    if cat == 'computer' and order == 'off':
        return None, 'turning a PC off needs your approval on the PC'
    return None, 'no on/off action for this device'


def quick_intent(server, text, lang):
    """Deterministic intent for '<verb> <device name>' orders, or None (other parsers take over)."""
    from src.runtime import intent as I
    order = verb_of(text)
    if order is None:
        return None
    hits = find(server, text)
    if not hits:
        return None
    devs = _registry(server)
    doc = I.new_intent(text, lang)
    doc['provenance'] = {'parser': 'rules', 'model_id': None}
    if len(hits) > 1:
        labels = sorted(devs[k].get('label') or k for _, k, _ in hits)[:4]
        doc['status'] = 'needs_clarification'
        doc['confidence'] = 0.5
        doc['clarifying_question'] = ('Lequel : ' if lang == 'fr' else 'Which one: ') + ', '.join(labels) + ' ?'
        doc['ambiguities'] = ['several devices match that name']
        return doc
    score, key, span = hits[0]
    tt = tokens(text)
    alt = spelled(tt)
    words = alt if span and span[1] <= len(alt) and len(alt) != len(tt) else tt
    verbs = {w for _, ws in VERBS for p in ws for w in p.split()}
    rest = [w for i, w in enumerate(words) if not (span and span[0] <= i < span[1]) and w not in verbs]
    if len(rest) > 2:
        return None                    # more than "<verb> <name>": a sentence for the full parser, not a quick order
    d = devs[key]
    skill, params = action_for(d, order)
    label = d.get('label') or key
    if skill is None:
        doc['status'] = 'unsupported'
        doc['ambiguities'] = [f'{label}: {params}']
        return doc
    doc.update(status='resolved', skill_id=skill, params=params, confidence=0.97 if score >= 2 else 0.85,
               targets=[{'kind': 'device', 'ref': key}])
    from src.runtime import skills as S
    doc['risk_level'] = (S.get(skill) or {}).get('risk_level', 'medium')
    verb = {'on': ('allumer', 'turn on'), 'off': ('éteindre', 'turn off'), 'open': ('ouvrir', 'open'), 'close': ('fermer', 'close')}[order]
    if skill == 'pc.wake':
        verb = ('démarrer', 'start')
    phrase = f"{verb[0] if lang == 'fr' else verb[1]} {label}"
    doc['outcome'] = phrase[:1].upper() + phrase[1:]                 # "Démarrer PC1": the name keeps its case
    return doc


def run_if_allowed(server, doc, lang='en'):
    """Run a resolved name order from a Companion when the owner allowed voice orders for that device.
    Returns (report_status, text) or None when the order must go through the PC."""
    from src.runtime import command as CMD
    from src.runtime import plain_text as PT
    if doc.get('status') != 'resolved' or doc.get('provenance', {}).get('parser') != 'rules':
        return None
    targets = doc.get('targets') or []
    if len(targets) != 1:
        return None
    d = _registry(server).get(targets[0]['ref'])
    if d is None or not d.get('voice_orders') or doc.get('risk_level') == 'high':
        return None
    label = d.get('label') or targets[0]['ref']
    try:
        prev = CMD.approve(server, doc)
        rc = CMD.execute(server, doc, consent=True, preview=prev)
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
