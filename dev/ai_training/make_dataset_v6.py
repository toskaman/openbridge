"""Corpus of the v6 command model: whole homes, exact device names, one-line answers (src/ai/command_codec.py).

What v3 to v5 never showed the model, although production does: the list of the home's devices, the previous turns,
several actions in one sentence. Each row here draws a small home (French or English names, one or two rooms per kind,
brands, aliases), puts a hand-written phrase (bank/*.jsonl) on one of its devices, and asks for the exact name of that
device. When the words fit two devices, the right answer is a question that names both. When nothing fits, it is "-".

    python dev/ai_training/make_dataset_v6.py --bank E:/OpenBridgeAI/v6/bank --v5 E:/OpenBridgeAI/data_v5 \
        --exclude E:/OpenBridgeAI/v6/eval/independent.jsonl E:/OpenBridgeAI/v6/eval/independent_devices.jsonl \
        --out E:/OpenBridgeAI/data_v6

--exclude: requests of the held-out sets; any training sentence close to one (word Jaccard >= 0.7) is dropped.
"""
import argparse
import collections
import difflib
import json
import random
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.ai import command_codec as C  # noqa: E402
from src.runtime import intent as I  # noqa: E402
from src.runtime import nl_router as NR  # noqa: E402

# id: (French name in a label, "de/dans ..." forms, US words, UK words)
ROOMS = {
    'living room': ('salon', ['du salon', 'dans le salon', 'du séjour'], ['living room', 'family room'], ['lounge', 'living room']),
    'kitchen': ('cuisine', ['de la cuisine', 'dans la cuisine'], ['kitchen'], ['kitchen']),
    'bedroom': ('chambre', ['de la chambre', 'dans la chambre'], ['bedroom'], ['bedroom']),
    'office': ('bureau', ['du bureau', 'dans le bureau'], ['office'], ['study', 'office']),
    'bathroom': ('salle de bain', ['de la salle de bain', 'dans la salle de bain', 'de la sdb'], ['bathroom'], ['bathroom']),
    'hallway': ('couloir', ['du couloir', 'dans le couloir'], ['hallway'], ['hall', 'landing']),
    'entrance': ('entrée', ["de l'entrée", "dans l'entrée"], ['entryway'], ['porch']),
    'kids room': ('chambre enfants', ['de la chambre des enfants', 'chez les enfants'], ["kids' room", 'nursery'], ["kids' room", 'nursery']),
    'dining room': ('salle à manger', ['de la salle à manger'], ['dining room'], ['dining room']),
    'garage': ('garage', ['du garage', 'dans le garage'], ['garage'], ['garage']),
    'garden': ('jardin', ['du jardin', 'de la terrasse'], ['backyard'], ['garden']),
}
# kind: (registry categories, [(English ref, scope, French names, US names, UK names, brands)])
# scope "kind": the word also fits every other device of the kind ("la lumière"); "obj": only this object.
KINDS = {
    'light': (['light'], [
        ('light', 'kind', ['la lumière', "l'éclairage", 'la lampe'], ['the light', 'the lamp'], ['the light', 'the lamp'], ['Philips Hue', 'Ikea Tradfri', 'Lidl', 'Yeelight']),
        ('ceiling light', 'obj', ['le plafonnier'], ['the ceiling light', 'the overhead light'], ['the ceiling light', 'the big light'], []),
        ('bedside lamp', 'obj', ['la lampe de chevet'], ['the bedside lamp', 'the nightstand lamp'], ['the bedside lamp'], []),
        ('floor lamp', 'obj', ['le lampadaire'], ['the floor lamp'], ['the standard lamp', 'the floor lamp'], []),
        ('desk lamp', 'obj', ['la lampe de bureau'], ['the desk lamp'], ['the desk lamp'], []),
        ('led strip', 'obj', ['le ruban LED', 'la bande LED'], ['the LED strip', 'the light strip'], ['the LED strip'], ['Govee']),
        ('string lights', 'obj', ['la guirlande'], ['the string lights'], ['the fairy lights'], []),
        ('spotlights', 'obj', ['les spots'], ['the spotlights', 'the recessed lights'], ['the spotlights'], [])]),
    'plug': (['plug'], [
        ('plug', 'kind', ['la prise', 'la prise connectée'], ['the plug', 'the smart plug', 'the outlet'], ['the plug', 'the socket'], ['Sonoff', 'Shelly', 'TP-Link']),
        ('power strip', 'obj', ['la multiprise'], ['the power strip'], ['the extension lead'], [])]),
    'switch': (['switch'], [
        ('tuya socket', 'kind', ['la douille', 'la prise Tuya', "l'interrupteur"], ['the smart socket', 'the Tuya switch', 'the wall switch'], ['the bulb holder', 'the Tuya switch', 'the light switch'], ['Tuya', 'Livoo'])]),
    'appliance': (['appliance', 'plug'], [
        ('coffee machine', 'obj', ['la cafetière', 'la machine à café'], ['the coffee maker', 'the coffee machine'], ['the coffee machine'], ['Nespresso']),
        ('kettle', 'obj', ['la bouilloire'], ['the kettle'], ['the kettle'], []),
        ('air purifier', 'obj', ["le purificateur d'air", 'le purificateur'], ['the air purifier'], ['the air purifier'], []),
        ('dehumidifier', 'obj', ['le déshumidificateur'], ['the dehumidifier'], ['the dehumidifier'], []),
        ('washing machine', 'obj', ['le lave-linge', 'la machine à laver'], ['the washer', 'the washing machine'], ['the washing machine'], []),
        ('dishwasher', 'obj', ['le lave-vaisselle'], ['the dishwasher'], ['the dishwasher'], []),
        ('towel rail', 'obj', ['le sèche-serviettes'], ['the towel warmer'], ['the towel rail'], []),
        ('electric blanket', 'obj', ['la couverture chauffante'], ['the electric blanket'], ['the electric blanket'], [])]),
    'fan': (['fan'], [
        ('fan', 'kind', ['le ventilateur', 'le ventilo'], ['the fan'], ['the fan'], ['Dyson']),
        ('ceiling fan', 'obj', ['le ventilateur de plafond'], ['the ceiling fan'], ['the ceiling fan'], [])]),
    'speaker': (['media_player', 'speaker'], [
        ('speaker', 'kind', ["l'enceinte", 'le haut-parleur'], ['the speaker'], ['the speaker'], ['Sonos', 'Bose', 'JBL', 'Echo Dot', 'Google Home', 'HomePod']),
        ('soundbar', 'obj', ['la barre de son'], ['the soundbar'], ['the soundbar'], []),
        ('stereo', 'obj', ['la chaîne hi-fi', 'la chaîne'], ['the stereo'], ['the hi-fi', 'the stereo'], []),
        ('radio', 'obj', ['la radio'], ['the radio'], ['the radio'], [])]),
    'tv': (['tv'], [
        ('tv', 'kind', ['la télé', 'la TV', 'la télévision', 'le téléviseur'], ['the TV', 'the television'], ['the telly', 'the TV'], ['Philips', 'Sony Bravia', 'Samsung', 'LG', 'TCL', 'Mi Box', 'Chromecast'])]),
    'thermostat': (['thermostat', 'climate'], [
        ('thermostat', 'kind', ['le thermostat', 'le chauffage'], ['the thermostat', 'the heating'], ['the thermostat', 'the heating'], ['Netatmo', 'Nest', 'Tado']),
        ('radiator', 'obj', ['le radiateur'], ['the heater', 'the radiator'], ['the radiator'], []),
        ('air conditioning', 'obj', ['la clim', 'la climatisation', 'le climatiseur'], ['the AC', 'the air conditioner'], ['the air con'], ['Daikin'])]),
    'cover': (['cover'], [
        ('shutters', 'obj', ['le volet', 'les volets', 'le volet roulant'], ['the shutters'], ['the shutters'], ['Somfy']),
        ('blinds', 'obj', ['le store', 'les stores'], ['the blinds', 'the shades'], ['the blinds'], []),
        ('curtains', 'obj', ['le rideau', 'les rideaux'], ['the curtains', 'the drapes'], ['the curtains'], [])]),
    'lock': (['lock'], [
        ('front door', 'obj', ["la porte d'entrée", "la serrure de l'entrée"], ['the front door', 'the front door lock'], ['the front door'], ['Nuki', 'Yale']),
        ('back door', 'obj', ['la porte de derrière'], ['the back door'], ['the back door'], [])]),
    'vacuum': (['vacuum'], [
        ('vacuum', 'kind', ["l'aspirateur", "l'aspi", 'le robot', "l'aspirateur robot"], ['the vacuum', 'the robot vacuum'], ['the hoover', 'the robot hoover'], ['Dreame', 'Roborock', 'Xiaomi'])]),
    'robot': (['robot'], [
        ('robot vacuum', 'kind', ['le robot aspirateur', 'le robot', "l'aspirateur"], ['the robot vacuum', 'the robot'], ['the robot hoover', 'the robot'], ['Roomba', 'Ecovacs']),
        ('mop robot', 'obj', ['le robot laveur', 'le robot serpillière'], ['the mop robot'], ['the mop robot'], ['Braava'])]),
    'computer': (['computer'], [
        ('computer', 'kind', ["l'ordinateur", "l'ordi", 'le PC'], ['the computer', 'the PC'], ['the computer', 'the PC'], ['Dell', 'Asus']),
        ('laptop', 'obj', ['le portable', 'le PC portable'], ['the laptop'], ['the laptop'], []),
        ('server', 'obj', ['le serveur'], ['the server'], ['the server'], [])]),
    'phone': (['phone'], [('phone', 'kind', ['le téléphone', 'mon téléphone', 'mon portable'], ['the phone', 'my phone'], ['my mobile', 'my phone'], ['Pixel 8', 'Galaxy S23', 'Redmi Note'])]),
    'tablet': (['tablet'], [('tablet', 'kind', ['la tablette'], ['the tablet'], ['the tablet'], ['Galaxy Tab', 'Lenovo Tab'])]),
    'watch': (['watch'], [('watch', 'kind', ['la montre', 'ma montre'], ['the watch', 'my watch'], ['my watch'], ['Galaxy Watch7', 'Pixel Watch'])]),
    'glasses': (['glasses'], [('glasses', 'kind', ['les lunettes', 'mes lunettes'], ['the glasses', 'my glasses'], ['my glasses'], ['ENGO 3', 'ActiveLook'])]),
    'sensor': (['sensor'], [
        ('motion sensor', 'obj', ['le détecteur de mouvement', 'le capteur de mouvement'], ['the motion sensor'], ['the motion sensor'], ['Sonoff SNZB-03P']),
        ('door sensor', 'obj', ['le capteur de porte'], ['the door sensor'], ['the door sensor'], ['Sonoff SNZB-04P']),
        ('temperature sensor', 'obj', ['le capteur de température', 'le thermomètre'], ['the temperature sensor'], ['the thermometer'], ['Shelly HT']),
        ('air quality monitor', 'obj', ["le capteur de qualité de l'air", 'le capteur de CO2'], ['the air quality monitor'], ['the CO2 monitor'], ['AirGradient ONE'])]),
    'network': (['router', 'printer', 'nas'], [
        ('router', 'obj', ['la box', 'le routeur'], ['the router'], ['the router'], ['Livebox', 'Freebox']),
        ('printer', 'obj', ["l'imprimante"], ['the printer'], ['the printer'], ['HP', 'Epson']),
        ('nas', 'obj', ['le NAS'], ['the NAS'], ['the NAS'], ['Synology'])]),
}
ANY = [k for k in KINDS if k not in ('sensor', 'network')] + ['sensor', 'network']
ROOMLESS = {'phone', 'watch', 'glasses', 'tablet', 'lock', 'network', 'vacuum', 'robot'}
COMMON = ['light'] * 5 + ['plug', 'plug', 'tv', 'tv', 'speaker', 'cover', 'cover', 'thermostat', 'vacuum', 'phone', 'watch', 'computer', 'lock',
                          'switch', 'appliance', 'fan', 'robot', 'glasses', 'sensor', 'network', 'tablet']
OWNERS = ['Papa', 'Maman', 'Invités', 'Studio', '2', 'gauche', 'droite']
OWNERS_EN = ['Guest', 'Left', 'Right', '2', 'Main']
ALIASES = [('la grosse lampe', 'the big lamp'), ('la veilleuse', 'the night light'), ('le bazar', 'the thing'), ('Gaston', 'Gaston'), ('Robby', 'Robby'),
           ('la petite', 'the little one'), ('Alfred', 'Alfred'), ('la déco', 'the mood light')]
APPS_FALLBACK = {'YouTube': {'package': 'com.google.android.youtube.tv', 'names': ['youtube', 'you tube']}}
ARTICLE = re.compile(r"^(la |le |les |l'|the |mon |ma |mes |my )", re.I)
NAMED = {'fr': 'dans la maison', 'en': 'at home'}

# Skills registered after the training: the prompt describes them and the model must read the description.
NEW_SKILLS = [
    ('mower.start', 'Start the robot lawn mower', [('fr', 'lance la tondeuse'), ('fr', "tonds la pelouse s'il te plaît"), ('en', 'start the lawn mower'), ('en', 'mow the lawn')], 'mower'),
    ('mower.dock', 'Send the robot lawn mower back to its base', [('fr', 'ramène la tondeuse à sa base'), ('en', 'send the mower home')], 'mower'),
    ('sprinkler.start', 'Water the garden with the sprinklers', [('fr', 'arrose le jardin'), ('fr', "mets l'arrosage"), ('en', 'turn the sprinklers on'), ('en', 'water the garden')], 'sprinkler'),
    ('sprinkler.stop', 'Stop the sprinklers', [('fr', "coupe l'arrosage"), ('en', 'stop the sprinklers')], 'sprinkler'),
    ('printer.test_page', 'Print a test page on the printer', [('fr', 'imprime une page de test'), ('en', 'print a test page')], 'printer'),
    ('camera.snapshot', 'Take a still picture with a camera', [('fr', 'prends une photo avec la caméra'), ('en', 'take a snapshot from the camera')], 'camera'),
    ('doorbell.mute', 'Silence the doorbell', [('fr', 'mets la sonnette en silencieux'), ('en', 'silence the doorbell')], 'doorbell'),
    ('aquarium.feed', 'Feed the fish with the automatic feeder', [('fr', 'nourris les poissons'), ('en', 'feed the fish')], 'fish feeder'),
    ('pet.feed', 'Drop one portion from the pet feeder', [('fr', 'donne une ration au chat'), ('en', 'feed the cat')], 'pet feeder'),
    ('oven.preheat', 'Preheat the oven', [('fr', 'préchauffe le four'), ('en', 'preheat the oven')], 'oven'),
    ('router.reboot', 'Restart the internet router', [('fr', 'redémarre la box'), ('en', 'reboot the router')], 'router'),
    ('phone.ring', 'Make the phone ring so it can be found', [('fr', 'fais sonner mon téléphone'), ('en', 'ring my phone')], 'phone'),
    ('tv.screenshot', 'Take a screenshot of the TV', [('fr', "fais une capture d'écran de la télé"), ('en', 'take a screenshot of the TV')], 'tv'),
    ('scene.movie', 'Start the movie scene', [('fr', 'lance le mode cinéma'), ('en', 'start movie mode')], 'fabric'),
    ('scene.night', 'Start the night scene', [('fr', 'mode nuit'), ('fr', 'on va se coucher, mets le mode nuit'), ('en', 'good night mode')], 'fabric'),
    ('ev.charge', 'Start charging the electric car', [('fr', 'charge la voiture'), ('en', 'start charging the car')], 'car charger'),
    ('pool.heat', 'Heat the swimming pool', [('fr', 'chauffe la piscine'), ('en', 'heat the pool')], 'pool'),
    ('clock.sync', 'Set the clocks to the right time', [('fr', "remets les horloges à l'heure"), ('en', 'sync the clocks')], 'clock'),
]

FR_UNITS = ['zéro', 'un', 'deux', 'trois', 'quatre', 'cinq', 'six', 'sept', 'huit', 'neuf', 'dix', 'onze', 'douze', 'treize', 'quatorze', 'quinze',
            'seize', 'dix-sept', 'dix-huit', 'dix-neuf']
FR_TENS = {2: 'vingt', 3: 'trente', 4: 'quarante', 5: 'cinquante', 6: 'soixante'}
EN_UNITS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve', 'thirteen', 'fourteen',
            'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen']
EN_TENS = ['', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety']


def number_words(n, fr):
    if not 0 <= n <= 100:
        return str(n)
    if not fr:
        if n == 100:
            return 'a hundred'
        return EN_UNITS[n] if n < 20 else EN_TENS[n // 10] + (' ' + EN_UNITS[n % 10] if n % 10 else '')
    if n == 100:
        return 'cent'
    if n < 20:
        return FR_UNITS[n]
    if n < 70:
        t, u = divmod(n, 10)
        return FR_TENS[t] + ('' if not u else ' et un' if u == 1 else '-' + FR_UNITS[u])
    if n < 80:
        return 'soixante' + (' et onze' if n == 71 else '-' + FR_UNITS[n - 60])
    return 'quatre-vingt' + ('s' if n == 80 else '-' + FR_UNITS[n - 80])


def strip_accents(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text.replace('œ', 'oe')) if not unicodedata.combining(c))


def fr_fix(text):
    for a, b in (('de le ', 'du '), ('de les ', 'des '), ('à le ', 'au '), ('à les ', 'aux '), ('De le ', 'Du '), ('À le ', 'Au ')):
        text = re.sub(r'(?<!\w)' + a, b, text)
    return text


def cap(text):
    return text[:1].upper() + text[1:]


class Device:
    def __init__(self, kind, obj, room, fr, rng, registry_rooms):
        self.kind, self.obj, self.room = kind, obj, room
        ref, self.scope, fr_names, us, gb, brands = obj
        self.ref = ref
        self.brand = rng.choice(brands) if brands and rng.random() < 0.45 else None
        name = ARTICLE.sub('', rng.choice(fr_names if fr else us + gb))
        place = '' if not room else ROOMS[room][0] if fr else rng.choice(ROOMS[room][2])
        if self.brand and rng.random() < 0.6:
            name = self.brand if kind not in ('light', 'plug', 'tv') or rng.random() < 0.3 else \
                ('%s %s' % (name, self.brand) if fr else '%s %s' % (self.brand, name))
        if fr:
            self.label = cap(name) + (' ' + (rng.choice(ROOMS[room][1][:1]) if rng.random() < 0.3 else place) if place and rng.random() < 0.85 else '')
        else:
            self.label = ' '.join(w if w.isupper() else cap(w) for w in ((place + ' ' if place and rng.random() < 0.85 else '') + name).split())
        if rng.random() < 0.06:
            self.label = self.label.lower()
        self.alias = rng.choice(ALIASES) if rng.random() < 0.12 else None
        self.row = {'label': self.label, 'category': rng.choice(KINDS[kind][0])}
        if room and registry_rooms:
            self.row['room'] = place
        if self.alias:
            self.row['aliases'] = [self.alias[0 if fr else 1]]
        self.fr = fr
        # The room the prompt lets the model see: in the room column or inside the label.
        self.seen_room = room if room and (registry_rooms or place.lower() in self.label.lower()) else None

    def safe(self):
        return C.safe_label(self.label)


def make_home(rng, want=(), size=None, fr=None):
    fr = rng.random() < 0.55 if fr is None else fr
    size = size or rng.choice([2, 3, 4, 5, 6, 6, 7, 8, 9, 10, 12, 14, 18, 24])
    kinds = list(want) + [rng.choice(COMMON) for _ in range(max(0, size - len(want)))]
    if 'vacuum' in kinds and 'robot' in kinds:            # one robot family per home, as in a real registry
        keep = 'robot' if 'robot' in want else 'vacuum'
        kinds = [keep if k in ('vacuum', 'robot') else k for k in kinds]
    registry_rooms = rng.random() < 0.4
    out, labels = [], set()
    for kind in kinds:
        for _ in range(6):
            room = None if kind in ROOMLESS or rng.random() < 0.12 else rng.choice(list(ROOMS)[:9])
            dev = Device(kind, rng.choice(KINDS[kind][1]), room, fr, rng, registry_rooms)
            if dev.kind in ROOMLESS and any(o.kind == dev.kind and o.ref == dev.ref for o in out):
                dev.label = dev.row['label'] = '%s %s' % (dev.label, rng.choice(OWNERS if fr else OWNERS_EN))
            key = dev.safe().casefold()
            if key and key not in labels:
                labels.add(key)
                out.append(dev)
                break
    rng.shuffle(out)
    return out


def mention(dev, home, dialect, rng):
    """(words with article, every device those words fit). The words never use a room the prompt does not show."""
    fr = dialect == 'fr'
    names = dev.obj[2] if fr else dev.obj[3] if dialect == 'en-US' else dev.obj[4]
    pick = rng.random()
    peers = [d for d in home if d.kind == dev.kind or {d.kind, dev.kind} <= {'plug', 'switch', 'appliance'}]
    if dev.alias and pick < 0.5:
        words = dev.alias[0 if fr else 1]
        if fr == dev.fr or dev.alias[0] == dev.alias[1]:
            return words, [d for d in home if d.alias == dev.alias]
    if pick > 0.86 and fr == dev.fr:                       # the label itself
        label = dev.label if rng.random() < 0.5 else dev.label.lower()
        art = 'le ' if fr and ARTICLE.match(names[0]) and names[0].startswith('le ') else 'la ' if fr and names[0].startswith('la ') else '' if fr else 'the '
        return art + label, [dev]
    if dev.brand and dev.brand.lower() in dev.label.lower() and pick > 0.74:
        same = [d for d in home if d.brand == dev.brand]
        art = 'la ' if names[0].startswith('la ') else 'le ' if names[0].startswith('le ') else "l'enceinte " if dev.kind == 'speaker' else ''
        words = (art if fr else 'the ') + dev.brand
        if dev.seen_room and len(same) > 1:
            words += ' ' + ROOMS[dev.room][1][0] if fr else ' in the ' + ROOMS[dev.room][2][0]
            same = [d for d in same if d.room == dev.room]
        return words, same
    generic = dev.scope == 'kind' or (dev.kind in ('light', 'plug', 'fan', 'tv', 'robot') and rng.random() < 0.15)
    if generic:
        obj = KINDS[dev.kind][1][0]
        names = obj[2] if fr else obj[3] if dialect == 'en-US' else obj[4]
        fits = [d for d in peers if d.kind == dev.kind]
        if dev.kind in ('plug', 'switch'):
            fits = [d for d in peers if d.kind == dev.kind]
    else:
        fits = [d for d in home if d.kind == dev.kind and d.ref == dev.ref]
    words = rng.choice(names)
    if dev.seen_room and (len(fits) > 1 and rng.random() < 0.8 or rng.random() < 0.45):
        if fr:
            words += ' ' + rng.choice(ROOMS[dev.room][1])
        else:
            place = rng.choice(ROOMS[dev.room][2 if dialect == 'en-US' else 3])
            words = 'the %s %s' % (place, ARTICLE.sub('', words)) if rng.random() < 0.6 else '%s in the %s' % (words, place)
        fits = [d for d in fits if d.room == dev.room]
        if not all(d.seen_room for d in fits):
            fits = [dev] if len(fits) == 1 else fits
    return words, fits


def bare_mention(kinds, dialect, rng):
    """Without a device list: the canonical English reference, as in v3 to v5."""
    kind = rng.choice(kinds)
    dev = Device(kind, rng.choice(KINDS[kind][1]), None if kind in ROOMLESS or rng.random() < 0.5 else rng.choice(list(ROOMS)[:9]), dialect == 'fr', rng, False)
    names = dev.obj[2] if dialect == 'fr' else dev.obj[3] if dialect == 'en-US' else dev.obj[4]
    words, ref = rng.choice(names), {'tuya socket': 'socket'}.get(dev.ref, dev.ref)
    if dev.room:
        ref = '%s %s' % (dev.room, ref)
        if dialect == 'fr':
            words += ' ' + rng.choice(ROOMS[dev.room][1])
        else:
            place = rng.choice(ROOMS[dev.room][2 if dialect == 'en-US' else 3])
            words = 'the %s %s' % (place, ARTICLE.sub('', words)) if rng.random() < 0.6 else '%s in the %s' % (words, place)
    return words, ref


def named_in(text, kinds, fr):
    """(object, room) written in a phrase that has no {d}: "ferme les volets du salon" -> shutters, living room."""
    low = strip_accents(text).lower()

    def has(words):
        return re.search(r'(?<!\w)%s(?!\w)' % re.escape(strip_accents(words).lower()), low)
    found = [(len(name), kind, obj) for kind in kinds for obj in KINDS[kind][1] for name in (ARTICLE.sub('', n) for n in (obj[2] if fr else obj[3] + obj[4])) if has(name)]
    rooms = [(len(words), room) for room, r in ROOMS.items() for words in ([r[0]] if fr else r[2] + r[3]) if has(words)]
    best = max(found, key=lambda f: f[0]) if found else None
    return (best[1], best[2]) if best else None, max(rooms)[1] if rooms else None


def fill_values(text, params, fr, rng, apps, skill=None):
    """Replace {n} {m} {t} {k} {app} in the text and in the params; numbers are sometimes spelled out."""
    values = {'n': rng.choice([rng.randint(1, 100), rng.randrange(5, 101, 5), rng.randrange(10, 101, 10)]), 'm': rng.randrange(5, 101, 5),
              't': rng.randint(16, 25) if rng.random() < 0.8 else rng.randint(7, 30), 'k': rng.randrange(2000, 6501, 100)}
    app = rng.choice(list(apps))
    out = {}
    for key, value in (params or {}).items():
        if isinstance(value, str) and value.startswith('{') and value.endswith('}'):
            slot = value[1:-1]
            value = apps[app]['package'] if slot == 'app' else values[slot]
        out[key] = value
    for slot, value in values.items():
        spoken = number_words(value, fr) if slot != 'k' and rng.random() < 0.3 else str(value)
        text = text.replace('{%s}' % slot, spoken)
    if '{app}' in text:
        text = text.replace('{app}', rng.choice([app] + list(apps[app].get('names') or [])))
    return text, out


# Verbs and nouns as Whisper tiny writes them when it hears them wrong (v6/audit/stt.md).
MISHEARD = {
    'fr': {'éteins': ['étant', 'étends', 'éteint', 'atteins', 'et teint'], 'éteindre': ['étendre', 'et teindre', 'atteindre', 'teindre'],
           'allume': ['alume', 'allumes', 'à lume', 'halume'], 'allumer': ['alumer', 'allumé', 'à lumer'], 'mets': ['mais', 'met', 'mes'],
           'baisse': ['besse', 'baisses'], 'monte': ['mont', 'montent'], 'ferme': ['fermes', 'fermé'], 'ouvre': ['ouvres', 'oeuvre'],
           'lampe': ['lamp', 'langue', 'lampes'], 'télé': ['télée', 'tellé', 'thé lait'], 'volets': ['volés', 'volet'], 'store': ['estor', 'stores']},
    'en': {'lamp': ['lam', 'land', 'lamb'], 'light': ['lights', 'lite', 'like'], 'off': ['of'], 'turn': ['torn', 'tern'], 'dim': ['deem', 'dimm'],
           'blinds': ['blind', 'blines'], 'plug': ['plugs', 'pluck'], 'heating': ['eating', 'heeding']}}


def mishear(text, lang, rng):
    words = [w for w in MISHEARD[lang] if re.search(r'(?<!\w)%s(?!\w)' % w, text, re.I)]
    if not words:
        return text
    word = rng.choice(words)
    return re.sub(r'(?<!\w)%s(?!\w)' % word, rng.choice(MISHEARD[lang][word]), text, count=1, flags=re.I)


def finish(text, dialect, style, rng, noise):
    fr = dialect == 'fr'
    text = fr_fix(text) if fr else text
    if (style == 'stt' or rng.random() < 0.08) and len(text.split()) > 2:
        if rng.random() < 0.22:
            text = mishear(text, 'fr' if fr else 'en', rng)
        if rng.random() < 0.10:                             # the speaker starts twice
            first = ' '.join(text.split()[:rng.choice([1, 2, 2, 3])])
            text = '%s%s %s' % (first, rng.choice([',', '', ' euh' if fr else ' uh']), text[:1].lower() + text[1:])
    if style == 'stt' or rng.random() < 0.18:
        text = re.sub(r"[.,;:!?«»\"]", ' ', text).lower()
        if rng.random() < 0.6:
            text = strip_accents(text)
        if rng.random() < 0.35:
            text = text.replace("'", ' ').replace('-', ' ')
        options = [(c, h) for c, h in noise['fr' if fr else 'en'] if re.search(r'(?<!\w)%s(?!\w)' % re.escape(c), text)]
        if options and rng.random() < 0.45:
            clean, heard = rng.choice(options)
            text = re.sub(r'(?<!\w)%s(?!\w)' % re.escape(clean), lambda _: heard, text, count=1)
    else:
        if rng.random() < 0.7:
            text = cap(text)
        if len(text) > 12 and rng.random() < 0.10:          # one typing slip
            i = rng.randrange(1, len(text) - 1)
            if text[i].isalpha() and text[i - 1].isalpha():
                text = text[:i] + (text[i] if rng.random() < 0.4 else '') * 2 + text[i + 1:]
    return re.sub(r'\s+', ' ', text).strip()


def slips(clean, heard):
    """The slip as a whole phrase, plus its changed words alone ("l'aspirateur" heard "la spirateur")."""
    out = [(clean, heard)]
    a, b = clean.split(), heard.split()
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        old, new = ' '.join(a[i1:i2]), ' '.join(b[j1:j2])
        if op == 'replace' and i2 - i1 <= 2 and j2 - j1 <= 3 and len(old) >= 4 and not re.search(r'\d|\bon\b|\boff\b', old + ' ' + new):
            out.append((old, new))
    return out


def words_of(text):
    return frozenset(re.findall(r'[a-z0-9]+', strip_accents(text).lower()))


class Builder:
    def __init__(self, bank, noise, apps, seed):
        self.rng, self.bank, self.noise, self.apps = random.Random(seed), bank, noise, apps

    def row(self, family, text, dialect, style, answer, home=None, context=None, extra=None):
        lang = 'fr' if dialect == 'fr' else 'en'
        if context is None and family not in ('ask', 'none'):
            context = self.past(home)
        text = finish(text, dialect, style, self.rng, self.noise)
        devices = [d.row for d in home] if home else None
        return {'family': family, 'lang': lang, 'dialect': dialect, 'text': text, 'devices': devices, 'context': context,
                'prompt': C.build_prompt(text, lang, devices=devices, context=context, extra_skills=extra), 'answer': answer}

    def kinds(self, row, key='kinds'):
        out = []
        for k in row.get(key) or ['any']:
            out += ANY if k == 'any' else [k] if k in KINDS else []
        return out or ANY

    def target(self, kinds, dialect, home):
        """(words, refs or None, candidates): one device of the home, or several candidates when the words are unclear."""
        dev = self.rng.choice([d for d in home if d.kind in kinds])
        words, fits = mention(dev, home, dialect, self.rng)
        return words, dev, fits

    @staticmethod
    def line(skill, refs, params):
        return C._action_line(skill, refs, params)

    def history(self, home, n=1):
        """Earlier turns on devices of this home, in the shape the PC keeps them."""
        turns = []
        for _ in range(n):
            dev = self.rng.choice(home)
            fr = dev.fr
            options = [('home.turn_on', {}, 'allume %s', 'turn on %s'), ('home.turn_off', {}, 'éteins %s', 'switch off %s')]
            if dev.kind == 'cover':
                options = [('home.cover_open', {}, 'ouvre %s', 'open %s'), ('home.cover_close', {}, 'ferme %s', 'close %s')]
            elif dev.kind == 'light':
                value = self.rng.randrange(10, 101, 10)
                options.append(('home.set_brightness', {'value': value}, 'mets %s à ' + str(value) + ' %%', 'set %s to ' + str(value) + '%%'))
            elif dev.kind in ('tv',):
                options = [('tv_wake', {}, 'allume %s', 'turn on %s'), ('tv_sleep', {}, 'éteins %s', 'turn off %s')]
            elif dev.kind not in ('plug', 'switch', 'fan', 'speaker', 'appliance'):
                continue
            skill, params, french, english = self.rng.choice(options)
            turns.append({'text': (french if fr else english) % dev.label.lower(), 'skill_id': skill,
                          'devices': [{'label': dev.label}], 'params': params})
        return turns

    def past(self, home):
        """Often there was an earlier, unrelated order: it must not change the answer."""
        turns = self.history(home, self.rng.choice([1, 1, 2, 3])) if home and self.rng.random() < 0.25 else []
        return {'recent_turns': turns} if turns else None

    def simple(self, t):
        """One bank phrase on a home, or without a device list."""
        rng, dialect, fr = self.rng, t['dialect'], t['dialect'] == 'fr'
        skill, kinds = t.get('skill'), self.kinds(t)
        text, params = fill_values(t['text'], t.get('params'), fr, rng, self.apps, skill)
        family = skill or ('ask' if t.get('ask') else 'none')
        slots = [s for s in ('{d}', '{d1}', '{d2}') if s in text]
        listed = rng.random() < 0.75
        home = make_home(rng) if listed else None
        if not skill:
            if '{d}' in text and listed:                    # the device exists: the reason to do nothing is the sentence
                home = make_home(rng, want=[rng.choice(kinds)])
                text = text.replace('{d}', self.target(kinds, dialect, home)[0])
            elif '{d}' in text:
                text = text.replace('{d}', bare_mention(kinds, dialect, rng)[0])
            return self.row(family, text, dialect, t.get('style'), '?' + t['ask'] if t.get('ask') else C.UNSUPPORTED, home)
        if not slots:
            ref = t.get('ref') or ''
            if ref.startswith('*') or ref in ('any', 'relay', ''):
                return self.row(family, text, dialect, t.get('style'), self.line(skill, [ref] if ref else [], params), home)
            seen, room = named_in(text, kinds, fr)
            if seen or room:                                # the phrase names the object or the room: so does the answer
                kind, obj = seen or (kinds[0], KINDS[kinds[0]][1][0])
                if not listed:
                    ref = '%s %s' % (room, obj[0]) if room else obj[0] if kind not in ('vacuum', 'robot') else ref
                    return self.row(family, text, dialect, t.get('style'), self.line(skill, [ref], params))
                home = [d for d in make_home(rng) if d.kind not in kinds and {d.kind, kind} != {'vacuum', 'robot'}]
                home.insert(rng.randint(0, len(home)), Device(kind, obj, room, fr if rng.random() < 0.85 else not fr, rng, rng.random() < 0.4))
                dev = next(d for d in home if d.kind == kind)
                if len({d.safe().casefold() for d in home}) < len(home):
                    return None
                return self.row(family, text, dialect, t.get('style'), self.line(skill, [dev.safe()], params), home)
            if not listed:
                return self.row(family, text, dialect, t.get('style'), self.line(skill, [ref], params))
            home = make_home(rng, want=[rng.choice(kinds)])
            fits = [d for d in home if d.kind in kinds]
            answer = self.line(skill, [fits[0].safe()], params) if len(fits) == 1 else '?device|' + ';'.join(d.safe() for d in fits[:4])
            return self.row(family, text, dialect, t.get('style'), answer, home)
        if not listed:
            refs = []
            for slot, key in (('{d}', 'kinds'), ('{d1}', 'kinds1'), ('{d2}', 'kinds2')):
                if slot in text:
                    words, ref = bare_mention(self.kinds(t, key), dialect, rng)
                    text = text.replace(slot, words)
                    refs.append(ref)
            return self.row(family, text, dialect, t.get('style'), self.line(skill, refs, params))
        wants = {s: rng.choice(self.kinds(t, {'{d}': 'kinds', '{d1}': 'kinds1', '{d2}': 'kinds2'}[s])) for s in slots}
        home = make_home(rng, want=list(wants.values()))
        refs, unclear = [], None
        for slot in slots:
            words, dev, fits = self.target([wants[slot]], dialect, home)
            text = text.replace(slot, words)
            refs.append(dev.safe())
            if len(fits) > 1 and not unclear:
                unclear = '?device|' + ';'.join(d.safe() for d in home if d in fits[:4] or d in fits)
        return self.row(family, text, dialect, t.get('style'), self.cut(unclear) if unclear else self.line(skill, refs, params), home)

    @staticmethod
    def cut(question, limit=4):
        head, _, rest = question.partition('|')
        return head + '|' + ';'.join(rest.split(';')[:limit])

    def whole_room(self):
        """"toutes les lumières du salon": every light of that room, and nothing else that is in it."""
        rng = self.rng
        dialect = rng.choice(['fr', 'fr', 'en-US', 'en-GB'])
        fr, kind = dialect == 'fr', rng.choice(['light', 'light', 'light', 'cover'])
        home = make_home(rng, want=[kind] * 4 + ['tv', 'speaker'], size=rng.choice([8, 10, 12, 16]), fr=fr if rng.random() < 0.8 else None)
        rooms = collections.Counter(d.seen_room for d in home if d.kind == kind and d.seen_room)
        rooms = [r for r, n in rooms.items() if 2 <= n <= 6 and all(d.seen_room for d in home if d.kind == kind and d.room == r)]
        if not rooms:
            return None
        room = rng.choice(rooms)
        place = rng.choice(ROOMS[room][1]) if fr else rng.choice(ROOMS[room][2 if dialect == 'en-US' else 3])
        value = rng.randrange(10, 101, 10)
        if kind == 'cover':
            things = ['tous les volets', 'tous les stores', 'les volets'] if fr else ['all the blinds', 'every blind', 'all the shutters']
            options = [('home.cover_open', {}, 'ouvre %s', 'open %s'), ('home.cover_close', {}, 'ferme %s', 'close %s')]
        else:
            things = ['toutes les lumières', 'toutes les lampes', 'les lumières', 'tout l\'éclairage'] if fr else ['all the lights', 'every light', 'the lights', 'all the lamps']
            options = [('home.turn_on', {}, 'allume %s', 'turn on %s'), ('home.turn_off', {}, 'éteins %s', 'turn off %s'),
                       ('home.turn_off', {}, 'coupe %s', 'switch %s off'), ('home.set_brightness', {'value': value}, 'mets %s à ' + str(value) + ' %%', 'set %s to ' + str(value) + ' percent')]
        skill, params, french, english = rng.choice(options)
        thing = '%s %s' % (rng.choice(things), place) if fr else \
            (lambda w: re.sub(r'(the|every) ', r'\1 %s ' % place, w, count=1) if rng.random() < 0.6 else '%s in the %s' % (w, place))(rng.choice(things))
        refs = [d.safe() for d in home if d.kind == kind and d.seen_room == room]
        return self.row('whole_room', (french if fr else english) % thing, dialect, None, self.line(skill, refs, params), home)

    def absent(self, t):
        """A device the home does not have: no action, never the nearest device."""
        kinds = self.kinds(t)
        if not t.get('skill') or '{d}' not in t['text'] or len(kinds) > 4:
            return None
        family = {'plug': 'power', 'switch': 'power', 'appliance': 'power', 'vacuum': 'robot', 'robot': 'robot', 'fan': 'power', 'light': 'power'}
        gone = {family.get(k, k) for k in kinds}
        home = [d for d in make_home(self.rng) if family.get(d.kind, d.kind) not in gone]
        if len(home) < 2:
            return None
        text, _ = fill_values(t['text'], t.get('params'), t['dialect'] == 'fr', self.rng, self.apps)
        text = text.replace('{d}', bare_mention(kinds, t['dialect'], self.rng)[0])
        return self.row('absent', text, t['dialect'], t.get('style'), C.UNSUPPORTED, home)

    def multi(self, t):
        rng, dialect = self.rng, t['dialect']
        slots = {}
        for a in t['actions']:
            for s in a.get('slots') or [a['slot']]:
                slots[s] = rng.choice(self.kinds(a))
        text, home = t['text'], None
        listed = rng.random() < 0.75
        if listed:
            home = make_home(rng, want=list(slots.values()), size=max(len(slots) + 1, rng.choice([4, 6, 8, 10, 14])))
        names, used = {}, set()
        for s, kind in slots.items():
            if listed:
                for _ in range(12):
                    words, dev, fits = self.target([kind], dialect, home)
                    if len(fits) == 1 and dev.safe() not in used:
                        break
                else:
                    return None
                used.add(dev.safe())
                names[s] = dev.safe()
            else:
                words, names[s] = bare_mention([kind], dialect, rng)
            text = text.replace('{%s}' % s, words)
        params = {}
        for i, a in enumerate(t['actions']):
            params.update({'%d/%s' % (i, k): v for k, v in (a.get('params') or {}).items()})
        text, params = fill_values(text, params, dialect == 'fr', rng, self.apps)
        lines = []
        for i, a in enumerate(t['actions']):
            mine = {k.split('/', 1)[1]: v for k, v in params.items() if k.startswith('%d/' % i)}
            lines.append(self.line(a['skill'], [names[s] for s in (a.get('slots') or [a['slot']])], mine))
        return self.row('multi', text, dialect, t.get('style'), '\n'.join(lines), home)

    def fix(self, t):
        rng, dialect = self.rng, t['dialect']
        kinds = self.kinds(t)
        kind = rng.choice(kinds)
        text, params = fill_values(t['text'], t.get('params'), dialect == 'fr', rng, self.apps)
        if '{d}' not in text and '{x}' not in text:
            return self.simple(dict(t, text=t['text'].replace('{m}', str(rng.randrange(5, 100, 5)))))
        home = make_home(rng, want=[kind, kind])
        for _ in range(12):
            words, dev, fits = self.target([kind], dialect, home)
            if len(fits) == 1:
                break
        else:
            return None
        if '{x}' in text:
            for _ in range(12):
                other, odev, _ = self.target([kind], dialect, home)
                if odev is not dev:
                    break
            else:
                return None
            text = text.replace('{x}', other)
        return self.row('fix', text.replace('{d}', words), dialect, t.get('style'), self.line(t['skill'], [dev.safe()], params), home)

    def follow(self, t):
        rng, dialect = self.rng, t['dialect']
        b = t['before']
        kind = rng.choice(self.kinds(b))
        if t.get('ref') or b.get('ref'):
            return self.follow_rooms(t, kind)
        shape = {'f': ('la ',), 'm': ('le ',), 'plural': ('les ',)}.get(t.get('agree'))
        for _ in range(60):                                 # "rallume-la" needs a feminine name, "ferme-les" a plural one
            home = make_home(rng, want=[kind, kind] if t.get('target') == 'other' else [kind])
            words, dev, fits = self.target([kind], dialect, home)
            if len(fits) == 1 and (not shape or words.startswith(shape)):
                break
        else:
            return None
        before_text, before_params = fill_values(b['text'].replace('{d}', words), b.get('params'), dialect == 'fr', rng, self.apps)
        text, params = fill_values(t['text'], t.get('params'), dialect == 'fr', rng, self.apps)
        turn = {'text': finish(before_text, dialect, 'plain', rng, self.noise), 'skill_id': b['skill'], 'devices': [{'label': dev.label}], 'params': before_params}
        if t.get('ask'):
            answer = '?' + t['ask']
            text = text.replace('{d2}', bare_mention([kind], dialect, rng)[0])
        elif t.get('target') == 'other':
            for _ in range(12):
                words2, dev2, fits2 = self.target([kind], dialect, home)
                if len(fits2) == 1 and dev2 is not dev:
                    break
            else:
                return None
            text = text.replace('{d2}', words2).replace('{d}', words2)
            answer = self.line(t['skill'], [dev2.safe()], params)
        else:
            text = text.replace('{d}', words)
            answer = self.line(t['skill'], [dev.safe()], params) if t.get('skill') else C.UNSUPPORTED
        return self.row('follow', text, dialect, t.get('style'), answer, home, {'recent_turns': self.history(home, rng.choice([0, 0, 1, 2])) + [turn]})

    def follow_rooms(self, t, kind):
        """"et celle de la chambre aussi": the two devices carry the names written in the phrase file."""
        rng, dialect, b = self.rng, t['dialect'], t['before']
        first, second = b.get('ref'), t.get('ref')
        if not first or t.get('target') == 'other' and not second:
            return None
        home = [d for d in make_home(rng) if d.kind != kind]
        for name in dict.fromkeys(n for n in (first, second) if n):
            dev = Device(kind, KINDS[kind][1][0], None, dialect == 'fr', rng, False)
            dev.label = dev.row['label'] = cap(name)
            dev.row.pop('aliases', None)
            home.append(dev)
        rng.shuffle(home)
        before_text, before_params = fill_values(b['text'], b.get('params'), dialect == 'fr', rng, self.apps)
        text, params = fill_values(t['text'], t.get('params'), dialect == 'fr', rng, self.apps)
        turn = {'text': before_text, 'skill_id': b['skill'], 'devices': [{'label': cap(first)}], 'params': before_params}
        name = second if t.get('target') == 'other' else first
        answer = '?' + t['ask'] if t.get('ask') else self.line(t['skill'], [C.safe_label(cap(name))], params) if t.get('skill') else C.UNSUPPORTED
        return self.row('follow', text, dialect, t.get('style'), answer, home, {'recent_turns': [turn]})

    def new_skill(self):
        rng = self.rng
        skill, desc, phrases, ref = rng.choice(NEW_SKILLS)
        lang, text = rng.choice(phrases)
        shown = rng.sample([s for s in NEW_SKILLS if s[0] != skill], rng.randint(0, 3))
        known = rng.random() < 0.7                          # described: use it; not described: nothing does it
        lines = [{'skill_id': s[0], 'description': s[1]} for s in shown + ([(skill, desc)] if known else [])]
        rng.shuffle(lines)
        target = '*fabric' if ref == 'fabric' else ref
        home = None
        if known and rng.random() < 0.4:
            home = make_home(rng, size=5)
        return self.row('new_skill', text, 'fr' if lang == 'fr' else rng.choice(['en-US', 'en-GB']), 'plain',
                        self.line(skill, [target], {}) if known else C.UNSUPPORTED, home, extra=lines)


def load_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').split('\n') if line.strip()] if Path(path).exists() else []


def usable(row):
    """The gold answer goes through the production gate: it must be a decision, not a contract error."""
    try:
        reply = C.decode(row['answer'], row['lang'], row['devices'])
    except C.CodecError:
        return False
    if row['family'] == 'new_skill':
        return True
    status = NR._interpret(I.new_intent(row['text'], row['lang']), reply, 'local', 'gold', devices=row['devices'])['status']
    want = 'resolved' if reply['skill_id'] else 'needs_clarification' if reply['clarifying_question'] else 'unsupported'
    return status == want


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--bank', required=True)
    ap.add_argument('--v5', default=None, help='v5 corpus folder: its rows are kept, in the new format')
    ap.add_argument('--v5-rows', type=int, default=2000)
    ap.add_argument('--noise', default=None, help='speech slips: [{"clean","heard","lang"}]')
    ap.add_argument('--exclude', nargs='*', default=[])
    ap.add_argument('--per-skill', type=int, default=200)
    ap.add_argument('--out', required=True)
    ap.add_argument('--seed', type=int, default=6)
    a = ap.parse_args(argv)
    bank = Path(a.bank)
    noise = {'fr': [], 'en': []}
    for p in (json.loads(Path(a.noise).read_text(encoding='utf-8')) if a.noise else []):
        noise[p['lang'][:2]] += slips(p['clean'].lower(), p['heard'].lower())
    apps = json.loads((bank / 'apps.json').read_text(encoding='utf-8')) if (bank / 'apps.json').exists() else APPS_FALLBACK
    rng = random.Random(a.seed)
    phrases = collections.defaultdict(list)
    for name in ('lights', 'media', 'home', 'system'):
        for t in load_jsonl(bank / (name + '.jsonl')):
            phrases[t.get('skill') or ('ask' if t.get('ask') else 'none')].append(t)
    phrases['none'] += load_jsonl(bank / 'none.jsonl') + load_jsonl(bank / 'round2_none.jsonl') * 2
    special = {k: load_jsonl(bank / (k + '.jsonl')) + load_jsonl(bank / ('round2_%s.jsonl' % k)) for k in ('multi', 'fix', 'follow')}
    held = {}
    for group in (phrases, special):                         # whole phrases are kept for validation, never both sides
        for key, items in group.items():
            rng.shuffle(items)
            cut = max(1, len(items) // 25) if len(items) >= 10 else 0
            held[key], group[key] = items[:cut], items[cut:]
    builder = Builder(phrases, noise, apps, a.seed)
    excluded = [words_of(r['text']) for path in a.exclude for r in load_jsonl(path)]

    def close(text):
        w = words_of(text)
        return any(w and len(w & e) / len(w | e) >= 0.7 for e in excluded)

    # Families with many forms (41 glasses commands, 20 help topics) and the orders people give all day get more rows.
    counts = {'none': 2700, 'ask': 700, 'engo_control': 750, 'help.tutorial': 330, 'motion_schedule': 330, 'ui.generate': 260,
              'home.turn_on': 550, 'home.turn_off': 550, 'home.set_brightness': 450, 'home.cover_open': 300, 'home.cover_close': 300,
              'home.set_temperature': 300, 'media_open_app': 300, 'media_volume': 300, 'tv_wake': 260, 'tv_sleep': 260}
    stats, seen = collections.Counter(), set()

    def add(rows, row):
        if row is None:
            stats['skipped'] += 1
        elif not usable(row):
            stats['refused by the gate: ' + row['family']] += 1
        elif row['prompt'] in seen:
            stats['duplicate'] += 1
        elif not row['devices'] and len(words_of(row['text'])) > 1 and close(row['text']) or row['devices'] and close(row['text']):
            stats['close to a held-out request'] += 1
        else:
            seen.add(row['prompt'])
            rows.append(row)

    def build(groups, extra, scale):
        rows = []
        for key, items in sorted(groups.items()):
            n = int(counts.get(key, a.per_skill) * scale)
            for i in range(n if items else 0):
                add(rows, builder.simple(items[i % len(items)]))
        for key, make, n in (('multi', builder.multi, 1300), ('fix', builder.fix, 500), ('follow', builder.follow, 1300)):
            for i in range(int(n * scale) if extra[key] else 0):
                add(rows, make(extra[key][i % len(extra[key])]))
        flat = [t for items in groups.values() for t in items if t.get('skill')]
        for _ in range(int(500 * scale) if flat else 0):
            add(rows, builder.absent(builder.rng.choice(flat)))
        for _ in range(int(400 * scale)):
            add(rows, builder.new_skill())
        for _ in range(int(700 * scale)):
            add(rows, builder.whole_room())
        return rows

    train = build(phrases, special, 1.0)
    val = build({k: v for k, v in held.items() if k not in special}, {k: held[k] for k in special}, 0.05)
    if a.v5:
        old = load_jsonl(Path(a.v5) / 'train.jsonl')
        rng.shuffle(old)
        # v4 taught "allume la lumière" as unsupported next to "éteins toutes les lumières": keep only the actions.
        old = [r for r in old if r['reply']['skill_id'] or r['reply']['clarifying_question'] or r['family'] in ('home.chores', 'unsupported')]
        for r in old[:a.v5_rows]:
            add(train, {'family': 'v5.' + r['family'], 'lang': r['lang'], 'dialect': r.get('dialect') or r['lang'], 'text': r['text'], 'devices': None,
                        'context': None, 'prompt': C.build_prompt(r['text'], r['lang']), 'answer': C.encode(r['reply'])})
    rng.shuffle(train)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (('train', train), ('val', val)):
        (out / (name + '.jsonl')).write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8', newline='\n')
    skills = collections.Counter(line.split('|')[0] for r in train for line in r['answer'].split('\n'))
    report = {'train': len(train), 'val': len(val), 'with_devices': sum(bool(r['devices']) for r in train),
              'lang': collections.Counter(r['dialect'] for r in train), 'dropped': stats, 'answers': dict(skills.most_common())}
    (out / 'report.json').write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
