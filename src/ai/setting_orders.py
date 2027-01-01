"""Everyday settings by rule, without a model: level, colour, temperature, volume, mute, tracks, TV apps.

The PC that runs OpenBridge can be too small for a command model (a Celeron needs minutes for one answer). These
orders are common and regular enough for rules. The contract is strict, so a rule is never a guess:

- the whole sentence must be explained. One word left over and the answer is None (the model, or an honest
  "not understood", takes it from there);
- the device must be named by its label, alias, room or kind. Two possible devices become a question;
- negations, reports, questions, delays and second orders are never a setting.
"""
import re

from . import voice_orders
from .voice_normalize import fold

# ---------- numbers ----------

_UNITS = {w: i for i, w in enumerate(
    'zero un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize'.split())}
_UNITS.update({w: i for i, w in enumerate(
    'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen '
    'eighteen nineteen'.split())})
_UNITS['une'] = 1
_TENS = {'vingt': 20, 'trente': 30, 'quarante': 40, 'cinquante': 50, 'soixante': 60, 'twenty': 20, 'thirty': 30,
         'forty': 40, 'fourty': 40, 'fifty': 50, 'sixty': 60, 'seventy': 70, 'eighty': 80, 'ninety': 90}
_ARTICLES = ('un', 'une', 'one')           # "un peu", "the big one": a number only next to another number word


def digits(words):
    """'soixante et onze' -> '71', 'twenty one' -> '21', 'quatre vingt dix' -> '90'. Other words are untouched."""
    src, out, i = words.split(), [], 0
    while i < len(src):
        w, value, n = src[i], None, 1
        nxt = src[i + 1] if i + 1 < len(src) else ''
        if w == 'quatre' and nxt in ('vingt', 'vingts'):
            value, n = 80, 2
        elif w in _TENS:
            value = _TENS[w]
        elif w in ('cent', 'hundred'):
            value = 100
        elif w in ('a', 'one') and nxt == 'hundred':
            value, n = 100, 2
        elif w in _UNITS and w not in _ARTICLES:
            value = _UNITS[w]
            if value == 10 and nxt in ('sept', 'huit', 'neuf'):
                value, n = 10 + _UNITS[nxt], 2
        if value is not None and 20 <= value <= 90:
            j = i + n
            if j + 1 < len(src) and src[j] == 'et' and src[j + 1] in ('un', 'une', 'onze'):
                value, n = value + _UNITS[src[j + 1]], n + 2
            elif j < len(src) and src[j] in _UNITS:
                extra = _UNITS[src[j]]
                more = _UNITS.get(src[j + 1], 0) if extra == 10 and j + 1 < len(src) else 0
                if value in (60, 80) and w in ('soixante', 'quatre') and 10 <= extra <= 16:
                    value, n = value + extra + (more if 7 <= more <= 9 else 0), n + 1 + (7 <= more <= 9)
                elif 1 <= extra <= 9:
                    value, n = value + extra, n + 1
        out.append(w if value is None else str(value))
        i += 1 if value is None else n
    return ' '.join(out)


# "pour cent" is a unit, not the number 100.
_PERCENT = re.compile(r'\b(?:pour ?cents?|per ?cent)\b')
_VALUE = re.compile(
    r'(?:\b(?P<link>a|at|to|sur|on|de|by|of) )?\b(?P<n>\d{1,4})(?P<half> demi)?'
    r'(?: (?P<unit>pct|degres?|degrees?|celsius|kelvins?|k)\b)?(?= |$)')
_WORD_LEVELS = ((re.compile(r'\b(?:a|au|to|at) (?:la )?(?:moitie|half)\b'), 50),
                (re.compile(r'\b(?:a fond|au max(?:imum)?|a (?:pleine|toute) puissance|to (?:the )?max(?:imum)?|'
                            r'(?:at|to) full(?: brightness| blast)?)\b'), 100))

# ---------- vocabulary ----------

_SET = ('mets', 'met', 'mettez', 'mettre', 'regle', 'regles', 'reglez', 'regler', 'passe', 'passes', 'passer', 'fixe',
        'baisse', 'baisses', 'baissez', 'baisser', 'monte', 'montes', 'montez', 'monter', 'augmente', 'augmenter',
        'diminue', 'diminuer', 'descends', 'tamise', 'tamiser', 'set', 'put', 'dim', 'change', 'make', 'lower', 'raise',
        'turn down', 'turn up', 'turn', 'bring', 'drop', 'brighten')
_ON = ('allume', 'allumer', 'turn on', 'switch on')      # with a level only: "allume la lampe à 30 %"
_UP = r'(?:monte[rsz]?|augmente[rz]?|turn up|raise|plus fort|louder)'
_DOWN = r'(?:baisse[rsz]?|diminue[rz]?|turn down|lower|moins fort|quieter)'
_BRIGHT = re.compile(r'\b(?:(?:la |de )?(?:luminosite|intensite)|(?:the )?brightness|de lumiere)\b')
_SOUND = re.compile(r'\b(?:(?:le |au |du |the )?volume|(?:le|du) son|(?:the )?sound)\b')
_HEAT = re.compile(r'\b(?:temperature|degres?)\b')
_FILLER = frozenset('le la les l du de des d au aux un une ce cette the a an in on of to at for en dans sur pour mon ma '
                    'mes my our notre nos peu bit little niveau level temperature donc alors vite juste just back '
                    'bien ok hey ouais oui yes'.split())
_KIND_WORDS = {
    'light': 'lumiere lumieres lampe lampes ampoule ampoules eclairage light lights lamp lamps bulb bulbs lighting',
    'thermostat': 'chauffage radiateur radiateurs thermostat clim climatisation climatiseur heating heater heat ac '
                  'aircon',
    'tv': 'tele tv television televiseur teloche telly',
    'media_player': 'enceinte enceintes speaker speakers haut parleur musique music soundbar stereo chaine hifi radio',
    'fan': 'ventilateur ventilo ventilateurs fan fans',
    'vacuum': 'aspirateur aspi robot vacuum hoover',
}
_SAME = {w: kind for kind in ('light', 'tv') for w in _KIND_WORDS[kind].split()}    # one word per kind, both languages
_KIND_WORDS = {k: frozenset(_SAME.get(w, w) for w in v.split()) for k, v in _KIND_WORDS.items()}
_GENERIC = frozenset().union(*_KIND_WORDS.values())
_ALL = re.compile(r'\b(?:toutes?|tous|all|every|both)\b')
_COLOURS = {'rouge': 0, 'red': 0, 'orange': 30, 'jaune': 60, 'yellow': 60, 'vert': 120, 'verte': 120, 'green': 120,
            'cyan': 180, 'turquoise': 180, 'bleu': 240, 'bleue': 240, 'blue': 240, 'violet': 270, 'violette': 270,
            'purple': 270, 'rose': 330, 'pink': 330}
_APPS = {'youtube': 'com.google.android.youtube.tv', 'netflix': 'com.netflix.ninja',
         'prime video': 'com.amazon.amazonvideo.livingroom', 'amazon prime': 'com.amazon.amazonvideo.livingroom',
         'disney plus': 'com.disney.disneyplus', 'disney': 'com.disney.disneyplus', 'spotify': 'com.spotify.tv.android',
         'plex': 'com.plexapp.android', 'twitch': 'tv.twitch.android.app', 'mycanal': 'com.canal.android.canal',
         'vlc': 'org.videolan.vlc', 'kodi': 'org.xbmc.kodi'}
_APP_RE = re.compile(
    r'(?:lance|lancer|ouvre|ouvrir|mets|mettre|demarre|open|launch|start|put on|put) (?:l appli(?:cation)? )?(?P<app>'
    + '|'.join(sorted(_APPS, key=len, reverse=True)) + r')(?: (?:sur|on) (?P<where>.+))?')
_TRACK = r'(?:chanson|musique|morceau|piste|titre|song|track|tune|one)'
_TRACK_ORDERS = (
    ('home.media_next', re.compile(
        rf'(?:(?:mets|passe|play|skip to) )?(?:(?:a )?(?:la |le |au |the )?{_TRACK} suivante?|(?:the )?next {_TRACK}|'
        rf'skip (?:this |the )?{_TRACK})(?: (?:sur|on) (?P<where>.+))?')),
    ('home.media_previous', re.compile(
        rf'(?:(?:mets|passe|remets|play|go back to) )?(?:(?:a )?(?:la |le |au |the )?{_TRACK} precedente?|'
        rf'(?:the )?previous {_TRACK})(?: (?:sur|on) (?P<where>.+))?')),
    ('home.media_pause', re.compile(
        r'(?:(?:mets|met|mettre) (?P<where>.+) (?:en |sur )?pause|(?:mets|met) (?:en )?pause (?P<where2>.+)|'
        r'put (?P<where3>.+) on pause|pause (?P<where4>.+)|'
        r'(?:coupe[rsz]?|stoppe[rsz]?|stop|arrete[rsz]?|cut) (?P<where5>(?:la |the )?(?:musique|lecture|music|song|playback).*))')),
    ('home.media_play', re.compile(
        r'(?:reprends|reprendre|relance|remets|resume|unpause) (?P<where>(?:la |the )?(?:musique|lecture|music|playback).*)')),
)
_DOCK = re.compile(
    r'(?:(?:renvoie|envoie|ramene|remets|mets|range|gare|send|put|return) )?(?P<where>.+?) (?:back )?'
    r'(?:(?:a|sur|to|on|in) )?(?:(?:la|sa|son|its|it s|the) )?(?:base|station(?: de charge)?|dock|socle|charger|home)')
_MUTE = (
    (1, re.compile(r'(?:coupe[rsz]?|enleve|vire) le son(?: (?P<where>.+))?|mute (?P<where2>.+)|'
                   r'(?:mets|met|passe) (?P<where3>.+) en (?:muet|sourdine|silencieux|mute)|put (?P<where4>.+) on mute')),
    (0, re.compile(r'(?:remets|retablis|reactive) le son(?: (?P<where>.+))?|unmute (?P<where2>.+)|'
                   r'take (?P<where3>.+) off mute')),
)
_LOUDER = re.compile(
    rf'(?:(?P<up>{_UP})|(?P<down>{_DOWN}))(?: un peu| a bit)? (?P<what>.+?)(?: un peu| a bit)?|'
    r'(?:mets|met|make) (?P<where>.+?)(?: un peu| a bit)? (?:(?P<up2>plus fort|louder)|(?P<down2>moins fort|quieter))|'
    r'turn (?P<where2>.+?) (?:(?P<up3>up)|(?P<down3>down))(?: a bit)?|'
    r'(?:the )?(?:volume|sound) (?:(?P<up4>up)|(?P<down4>down))(?: (?:on|of) (?P<where3>.+))?')
_ONLINE = re.compile(
    r'(?:dis moi |tell me |show me )?(?:combien d appareils?|how many (?:devices?|things)) '
    r'(?:sont |est |are |is |j ai |do i have )?(?:(?:en ligne|connectes?|online|connected|branches?)'
    r'(?: (?:maintenant|en ce moment|right now|now))?)')


def _where(match):
    return next((v for k, v in match.groupdict().items() if k.startswith('where') and v), '')


# ---------- devices ----------

# Longer names first: a child's bedroom is not "the bedroom", and a desk lamp is not in the office.
_OWN_PLACES = (
    ('roomchild', ('chambre des enfants', 'chambre d enfants', 'chambre enfants', 'chambre d enfant', 'kids bedroom',
                   'kids room', 'kid s room', 'kids s room', 'children s room', 'nursery')),
    ('roomguest', ('chambre d amis', 'chambre amis', 'guest bedroom', 'guest room', 'spare room')),
    ('desklamp', ('lampes de bureau', 'lampe de bureau', 'desk lamps', 'desk lamp')), ('bedsidelamp', ('lampes de chevet', 'lampe de chevet', 'bedside lamps', 'bedside lamp',
                                                         'nightstand lamp')),
    ('roomsalon', ('family room', 'front room')), ('roomentree', ('entree', 'entryway', 'entrance')),
)


def _room_names():
    from ..runtime.nl_router import _SAME_ROOM
    return [(name, token) for token, names in _OWN_PLACES for name in names] + \
        [(name, 'room' + names[0].replace(' ', '')) for names in _SAME_ROOM for name in names]


def _words(text, rooms):
    """Comparable words of a name or of the spoken target: digits, one word per room in both languages."""
    t = ' %s ' % digits(fold(re.sub(r'(?<=[a-zA-Z])(?=\d)', ' ', str(text or ''))))
    for name, token in rooms:
        t = t.replace(' %s ' % name, ' %s ' % token)
    return [_SAME.get(w, w) for w in t.split() if w not in _FILLER]


def _labels(device):
    names = device.get('aliases') or ()
    return [str(n) for n in (device.get('label'), *(names if isinstance(names, (list, tuple, set)) else ())) if n]


class _Home:
    """The devices of one request, with the words that may name each of them."""

    def __init__(self, devices, text):
        from ..runtime import device_names as DN
        self.DN, self.devices, self.rooms = DN, devices, _room_names()
        self.plural = bool(_ALL.search(text))
        self.rows = []
        for key, d in devices.items():
            if not isinstance(d, dict):
                continue
            kind = DN._device_category(d)
            kind = {'climate': 'thermostat', 'heater': 'thermostat', 'speaker': 'media_player',
                    'media': 'media_player'}.get(kind, kind)
            names = [_words(n, self.rooms) for n in _labels(d)]
            vocabulary = {w for n in names for w in n} | set(_words(d.get('room') or d.get('area'), self.rooms)) \
                | _KIND_WORDS.get(kind, frozenset())
            self.rows.append((key, d, kind, names, vocabulary))

    def pick(self, said, kinds):
        """Keys of the devices of these kinds that every spoken word fits. None when a word fits no device."""
        said = [w for w in _words(said, self.rooms) if not _ALL.fullmatch(w)]
        hits = [(key, d, names) for key, d, kind, names, vocabulary in self.rows
                if kind in kinds and set(said) <= vocabulary]
        if len(hits) > 1 and set(said) - _GENERIC:          # "the lamp" among several lamps stays a question
            exact = [h for h in hits if any(sorted(n) == sorted(said) for n in h[2])]
            if len(exact) == 1 and not self.plural:
                hits = exact
        if len(hits) > 1:                                   # the same TV seen twice: keep the one that can be driven
            live = [h for h in hits if h[1].get('handles') or h[1].get('endpoints') or h[1].get('ha_entity')]
            hits = live or hits
        return [h[0] for h in hits], bool(said)

    def switch_only(self, said):
        """The one socket or on/off switch the words name, when they name one: it has no level to set."""
        words = set(_words(said, self.rooms))
        hits = [d for _key, d, kind, names, _v in self.rows
                if kind in ('switch', 'plug') and words and any(words <= set(n) | _KIND_WORDS['light'] and words & set(n)
                                                                for n in names)]
        return hits[0] if len(hits) == 1 else None


# ---------- documents ----------

_PHRASE = {
    'home.set_brightness': ('{d} à {v} %', '{d} to {v} %'), 'home.set_temperature': ('{d} à {v} °C', '{d} to {v} °C'),
    'home.set_color_temp': ('{d} à {v} K', '{d} to {v} K'), 'home.set_color': ('Changer la couleur : {d}', 'Colour of {d}'),
    'home.fan_speed': ('{d} à {v} %', '{d} to {v} %'), 'home.media_volume': ('Volume de {d} à {v}', '{d} volume to {v}'),
    'tv_volume_set': ('Volume de {d} à {v}', '{d} volume to {v}'),
    'home.media_next': ('Titre suivant sur {d}', 'Next track on {d}'),
    'home.media_previous': ('Titre précédent sur {d}', 'Previous track on {d}'),
    'home.media_pause': ('Pause sur {d}', 'Pause {d}'), 'home.media_play': ('Reprendre la lecture sur {d}', 'Resume {d}'),
    'vacuum.dock': ('Renvoyer {d} à sa base', 'Send {d} to its dock'),
    'home.vacuum_dock': ('Renvoyer {d} à sa base', 'Send {d} to its dock'),
    'app_launch': ('Ouvrir l’application sur {d}', 'Open the app on {d}'),
}
_LIMITS = {'home.set_brightness': (1, 100), 'home.set_temperature': (7, 30), 'home.set_color_temp': (2000, 6500),
           'home.fan_speed': (0, 100), 'home.media_volume': (0, 100), 'tv_volume_set': (0, 100)}


def _document(text, lang, **fields):
    from ..runtime import intent as I
    doc = dict(I.new_intent(text, lang), provenance={'parser': 'rules', 'model_id': None})
    doc.update(fields)
    return doc


def _order(home, text, lang, keys, named, skill_for, has_prior):
    """One resolved order, a question when several devices fit, or None."""
    from ..runtime import skills as S
    if not keys or (len(keys) > 1 and not named and has_prior):
        return None                                         # the previous turn may say which one
    labels = [home.devices[k].get('label') or k for k in keys]
    chosen = [skill_for(home.devices[k]) for k in keys]
    if None in chosen:
        return None
    if len(keys) > 1 and not (home.plural and all(c == chosen[0] for c in chosen)):
        names = ', '.join(sorted(labels)[:4])
        return _document(text, lang, status='needs_clarification', confidence=0.5,
                         clarifying_question=('Lequel : %s ?' if lang == 'fr' else 'Which one: %s ?') % names,
                         ambiguities=['several devices match that description'])
    skill, params = chosen[0]
    low, high = _LIMITS.get(skill, (None, None))
    if low is not None and not low <= params['value'] <= high:
        return None
    if skill == 'tv_volume_step':
        up = params['direction'] == 'up'
        phrase = ('Monter le son : {d}' if up else 'Baisser le son : {d}') if lang == 'fr' else \
            ('{d} volume up' if up else '{d} volume down')
    elif skill == 'home.media_mute':
        phrase = ('Couper le son : {d}' if params['value'] else 'Remettre le son : {d}') if lang == 'fr' else \
            ('Mute {d}' if params['value'] else 'Unmute {d}')
    else:
        phrase = _PHRASE[skill][0 if lang == 'fr' else 1]
    return _document(text, lang, status='resolved', skill_id=skill, params=params, confidence=0.93,
                     targets=[{'kind': 'device', 'ref': k} for k in keys],
                     risk_level=(S.get(skill) or {}).get('risk_level', 'medium'),
                     outcome=phrase.format(d=', '.join(labels[:4]), v=params.get('value')))


# ---------- the rules ----------

# Words around an order that carry no order, and everyday spellings of the same verb or object.
_BEFORE = re.compile(
    r'^(?:allez(?: hop)?|aller|vas y|bon|dis|hey|yo|right|alright|ok(?:ay)?|et|donc|alors|est ce que|tu peux|tu pourrais|'
    r'peux tu|pourrais tu|tu veux bien|tu vas|j aimerais(?: que tu)?|je veux|can you|could you|would you|will you|'
    r'go ahead and|just|steuplait|sois gentil|be a love and) ')
_AFTER = re.compile(
    r' (?:pls|ta|cheers|mate|thanks|thank you|for me|for us|will you|would you|merci(?: bien)?|steuplait|s il te plait|'
    r's il vous plait|vite fait|maintenant|du coup|hein|for a (?:second|minute|moment)|(?:une|deux) (?:secondes?|minutes?))$')
_SPOKEN = (
    (_PERCENT, 'pct'),
    (re.compile(r'\bt v\b'), 'tv'),
    (re.compile(r'^(?:cale|colle|pousse|programme)[rsz]?\b'), 'mets'),
    (re.compile(r'^(?:stick|whack|bump|crank|pop)\b'), 'put'),
    (re.compile(r'^(?:can we have|could we have|on peut avoir)\b'), 'mets'),
    (re.compile(r'\b(?:un poil|un petit peu|d un cran)\b'), 'un peu'),
    (re.compile(r'\b(?:a little(?: bit)?|a touch|a notch)\b'), 'a bit'),
)

def _through_ha(device):
    return str(device.get('ha_entity') or '').startswith('media_player.')


def _volume_skill(device, kind, value):
    if kind == 'tv' and not _through_ha(device):
        return 'tv_volume_set', {'value': value}
    return 'home.media_volume', {'value': value}


def _say(text):
    """Complete request, politeness removed, symbols spoken, numbers as digits."""
    t = re.sub(r'(\d)\s*[.,]\s*5\b(?!\d)', r'\1 demi', str(text))
    if re.search(r'\d[.,:]\d', t):
        return ''                                           # 19.3, 20:30: not a level these rules set
    t = t.replace('%', ' pour cent ').replace('°', ' degres ').replace('+', ' plus ')
    words = voice_orders.direct_words(t)
    for _ in range(3):                                      # "allez, tu peux ... s'il te plaît merci"
        words = _AFTER.sub('', _BEFORE.sub('', words)).strip()
    for rule, plain in _SPOKEN:
        words = rule.sub(plain, words)
    return re.sub(r'(\d) et demie?\b', r'\1 demi', re.sub(r'\s+', ' ', digits(words)).strip())


def _sound_order(home, text, lang, words, has_prior):
    kind_of = {key: kind for key, _d, kind, _n, _v in home.rows}
    sound = {'tv', 'media_player'}
    for value, rule in _MUTE:
        m = rule.fullmatch(words)
        if m:
            where = _SOUND.sub(' ', _where(m))
            keys, named = home.pick(where, sound)

            def mute(d, value=value):
                if kind_of.get(next(k for k in keys if home.devices[k] is d)) == 'tv' and not _through_ha(d) and value \
                        and (d.get('handles') or d.get('endpoints')):
                    return 'tv_volume_set', {'value': 0}    # no mute key over the relay; Undo restores the volume
                return 'home.media_mute', {'value': value}
            return _order(home, text, lang, keys, named, mute, has_prior)
    for skill, rule in _TRACK_ORDERS:
        m = rule.fullmatch(words)
        if m:
            where = re.sub(rf'\b(?:{_TRACK}|music|musique|lecture|playback)\b', ' ', _where(m))
            keys, named = home.pick(where, {'media_player'})
            return _order(home, text, lang, keys, named, lambda _d: (skill, {}), has_prior)
    m = _LOUDER.fullmatch(words)
    if m and not re.search(r'\d', words):
        g = m.groupdict()
        said = g.get('what') or _where(m)
        heard = bool(_SOUND.search(words)) or any(g[k] for k in ('up2', 'down2', 'up4', 'down4'))
        keys, named = home.pick(_SOUND.sub(' ', said), sound)
        if keys and (heard or all(kind_of[k] == 'tv' for k in keys)) and (heard or named):
            direction = 'up' if any(g[k] for k in ('up', 'up2', 'up3', 'up4')) else 'down'
            return _order(home, text, lang, keys, named, lambda d: ('tv_volume_step', {'direction': direction})
                          if kind_of[next(k for k in keys if home.devices[k] is d)] == 'tv' else None, has_prior)
    return None


def _level_order(home, text, lang, words, has_prior):
    """"<verb> <device> à <value>": brightness, temperature, white tone, fan speed or volume."""
    unit, value, rest = None, None, words
    for rule, level in _WORD_LEVELS:
        if rule.search(words) and not re.search(r'\d', words):
            unit, value, rest = 'pct', level, rule.sub(' ', words, count=1)
            break
    else:
        found = list(_VALUE.finditer(words))
        marked = [m for m in found if m['unit']] or [m for m in found if m['link']] or found[-1:]
        if len(marked) != 1:
            return None
        m = marked[0]
        if m['link'] in ('de', 'by') and not (_SOUND.search(words) or _BRIGHT.search(words)):
            return None                                     # "baisse de 20" is relative
        if m['link'] in ('de', 'by') and re.match(rf'{_UP}|{_DOWN}', words):
            return None
        unit = {'d': 'deg', 'c': 'deg', 'k': 'kelvin', 'p': 'pct'}.get((m['unit'] or ' ')[0])
        value = int(m['n']) + (0.5 if m['half'] else 0)
        if m['half'] and unit not in (None, 'deg'):
            return None
        rest = words[:m.start()] + ' ' + words[m.end():]
    rest = ' '.join(rest.split())
    sound, bright = bool(_SOUND.search(rest)), bool(_BRIGHT.search(rest))
    heat = unit == 'deg' or bool(re.search(r'\btemperature\b', rest))
    rest = ' '.join(_BRIGHT.sub(' ', _SOUND.sub(' ', re.sub(r'\bde (?=volume|son\b)', ' ', rest))).split())
    verb = next((v for v in sorted(_SET + _ON, key=len, reverse=True) if rest == v or rest.startswith(v + ' ')), None)
    if verb in _ON and unit is None:
        return None                                         # "allume la lampe à 20" may be a time
    said = rest[len(verb):].strip() if verb else rest
    said = re.sub(r'^(?:up|down) | (?:up|down)$', '', said) if verb in ('turn', 'bring', 'put') else said
    if voice_orders._JOIN.search(said) or voice_orders._DELAY.search(said) or voice_orders._ACTION.search(said):
        return None
    if sum((sound, bright or unit == 'kelvin', heat)) > 1:
        return None
    if unit == 'kelvin':
        kinds = {'light': lambda _d: ('home.set_color_temp', {'value': value})}
    elif heat:
        kinds = {'thermostat': lambda _d: ('home.set_temperature', {'value': value})}
    elif sound:
        kinds = {k: (lambda d, k=k: _volume_skill(d, k, value)) for k in ('tv', 'media_player')}
    else:
        kinds = {'light': lambda _d: ('home.set_brightness', {'value': value}),
                 'fan': lambda _d: ('home.fan_speed', {'value': value}),
                 'tv': lambda d: _volume_skill(d, 'tv', value),
                 'media_player': lambda d: _volume_skill(d, 'media_player', value)}
        if bright or verb in ('tamise', 'tamiser', 'dim', 'brighten'):
            kinds = {'light': kinds['light']}
        elif unit is None:
            kinds['thermostat'] = lambda _d: ('home.set_temperature', {'value': value})
    keys, named = home.pick(said, set(kinds))
    if not named and not (sound or heat or bright):
        return None                                         # "mets 20" says neither what nor where
    if not verb and unit is None and not sound and not (keys and all(
            home.DN._device_category(home.devices[k]) in ('thermostat', 'climate') for k in keys)):
        return None                                         # "télé 2" is a name, not an order
    if not keys and 'light' in kinds and (unit == 'pct' or bright):
        switch = home.switch_only(said)
        if switch is not None:
            label = switch.get('label') or ''
            return _document(text, lang, status='unsupported', ambiguities=[
                '%s s’allume et s’éteint, sans réglage de luminosité.' % label if lang == 'fr'
                else '%s only turns on and off: it has no brightness level.' % label])
    kind_of = {key: kind for key, _d, kind, _n, _v in home.rows}
    return _order(home, text, lang, keys, named,
                  lambda d: kinds[kind_of[next(k for k in keys if home.devices[k] is d)]](d), has_prior)


_COLOUR_RE = re.compile(
    r'(?:mets|met|mettre|passe|passer|allume|change|set|turn|make|put) (?P<where>.+?) (?:en |to |in |into )?'
    r'(?P<colour>' + '|'.join(_COLOURS) + r')')
_SWITCH = (
    (re.compile(r'(?:get|put|switch|turn) (?P<what>.+?) (?:back )?(?P<state>on|off)'), None),
    (re.compile(r'(?P<what>(?:the )?[a-z0-9 ]+?) (?P<state>on|off)'), None),
    (re.compile(r'(?:re)?mets (?P<what>.+?) (?:en marche|en route)|rallume (?P<what2>.+)'), 'on'),
    (re.compile(r'(?:kill|cut) (?P<what>.+)'), 'off'),
    (re.compile(r'(?:eteins|eteindre|eteignez|coupe|turn off|switch off) (?P<what>(?:toutes?|tous|all|every|both) .+)'), 'off'),
    (re.compile(r'(?:allume|allumer|allumez|turn on|switch on) (?P<what>(?:toutes?|tous|all|every|both) .+)'), 'on'),
)


def _switch_order(devices, text, lang, words):
    """Word orders the name rules do not read: "telly on", "get the big light off", "remets la télé en marche"."""
    from ..runtime import device_names as DN
    for rule, fixed in _SWITCH:
        m = rule.fullmatch(words)
        what = next((v for k, v in m.groupdict().items() if k.startswith('what') and v), '') if m else ''
        if what and not re.search(r'\b(?:on|off|up|down)\b', what):
            home = _Home(devices, words)
            kinds = {'light', 'plug', 'fan', 'tv', 'switch', 'appliance', 'media_player'}
            if home.plural and 'light' in _words(what, home.rooms):
                kinds = {'light', 'switch', 'plug'}         # "all the lights" never reaches a TV nicknamed "the big lamp"
            keys, named = home.pick(what, kinds)
            if not keys or not named or re.search(r'\b(?:music|radio)\b', words):
                return None                                 # "put some music on" plays, it does not switch
            if len(keys) > 1 and not home.plural:
                names = ', '.join(sorted(devices[k].get('label') or k for k in keys)[:4])
                return _document(text, lang, status='needs_clarification', confidence=0.5,
                                 clarifying_question=('Lequel : %s ?' if lang == 'fr' else 'Which one: %s ?') % names,
                                 ambiguities=['several devices match that description'])
            order = fixed or m['state']
            chosen = [DN.action_for(devices[k], order) for k in keys]
            if any(c[0] is None or c != chosen[0] for c in chosen):
                return None
            from ..runtime import skills as S
            labels = [devices[k].get('label') or k for k in keys]
            return _document(text, lang, status='resolved', skill_id=chosen[0][0], params=chosen[0][1], confidence=0.93,
                             targets=[{'kind': 'device', 'ref': k} for k in keys],
                             risk_level=(S.get(chosen[0][0]) or {}).get('risk_level', 'medium'),
                             outcome=DN._outcome_phrase(order, chosen[0][0], ', '.join(labels[:4]), lang))
    return None


def parse(devices, text, lang, has_prior=False):
    """A resolved setting, a question between real devices, a plain "this device cannot", or None."""
    if not isinstance(devices, dict) or not devices or not isinstance(text, str) or len(text) > 160:
        return None
    words = _say(text)
    if not words:
        return None
    if _ONLINE.fullmatch(words):
        return _document(text, lang, status='resolved', skill_id='fabric.status', params={}, confidence=0.95,
                         targets=[{'kind': 'category', 'ref': 'fabric'}], risk_level='low',
                         outcome='Compter les appareils en ligne' if lang == 'fr' else 'Count the devices online')
    if voice_orders.non_order(text) or voice_orders._JOIN.search(words):
        return None
    home = _Home(devices, words)
    m = _APP_RE.fullmatch(words)
    if m:
        keys, named = home.pick(m['where'] or '', {'tv'})
        return _order(home, text, lang, keys, named, lambda _d: ('app_launch', {'package': _APPS[m['app']]}), has_prior)
    doc = _sound_order(home, text, lang, words, has_prior)
    if doc is not None:
        return doc
    m = _DOCK.fullmatch(words)
    if m:
        keys, named = home.pick(m['where'], {'vacuum'})
        return _order(home, text, lang, keys, named, lambda d: (
            'home.vacuum_dock' if str(d.get('ha_entity') or '').startswith('vacuum.') else 'vacuum.dock', {}),
            has_prior) if named else None
    m = _COLOUR_RE.fullmatch(words)
    if m and not voice_orders._DELAY.search(words):
        keys, named = home.pick(m['where'], {'light'})
        return _order(home, text, lang, keys, named, lambda _d: ('home.set_color', {'value': _COLOURS[m['colour']]}),
                      has_prior) if named else None
    if re.search(r'\d', words) or any(rule.search(words) for rule, _v in _WORD_LEVELS):
        return _level_order(home, text, lang, words, has_prior)
    if voice_orders._DELAY.search(words):
        return None
    return _switch_order(devices, text, lang, words)
