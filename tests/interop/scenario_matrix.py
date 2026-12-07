"""Deterministic, realistic interoperability scenarios for OpenBridge.

The matrix drives the REAL adapter classes (`HomeAssistant`, MQTT typed devices,
`TuyaVacuum`) over in-process simulated transports, plus the real French/English
quick-intent resolver. It is deliberately labelled SIMULATED: a scenario proves
adapter behaviour and fail-closed routing, never a physical device effect.

Coverage:
  * Home Assistant actions for every mapped domain and every allowlisted action;
  * value boundaries for light brightness/colour temperature/hue, fan speed,
    media volume, climate temperature and thermostats' modes;
  * exact Undo after reversible actions;
  * policy refusals (garage/gate, lock unlock/open, alarms) and read-only sensors;
  * MQTT Tasmota/Shelly/Zigbee2MQTT state, reversible writes and Undo;
  * Tuya-local vacuum settings, Undo and every typed command;
  * FR/EN name orders, polite variants and room+category orders through
    `device_names.quick_intent` (never a wrong device or wrong skill);
  * transport faults (Home Assistant down, stale read-back, MQTT/Tuya offline):
    every one of them must end without a success claim.

One row per behaviour: the action and policy rows are not duplicated per language,
because no test parses their text (the FR/EN parsing coverage lives in the intent
suite, where the text is the input).

Run the inventory:
    python -m tests.interop.scenario_matrix
"""
from __future__ import annotations

from collections import Counter

from src.adapters.home_assistant import ACTIONS, actions_for, domain_of
from src.adapters.sim_fleet import FakeHA

# The rooms are labels for realistic phrases; the actual fixture entities are
# still the stable `*.sim_*` ids from FakeHA. Each domain gets one device per
# room before a room repeats, so aliases stay unambiguous.
ROOMS = (
    ('salon', 'du salon', 'living room'),
    ('cuisine', 'de la cuisine', 'kitchen'),
    ('chambre', 'de la chambre', 'bedroom'),
    ('bureau', 'du bureau', 'office'),
    ('salle_de_bain', 'de la salle de bain', 'bathroom'),
    ('entree', "de l'entree", 'entrance'),
    ('garage', 'du garage', 'garage'),
    ('jardin', 'du jardin', 'garden'),
    ('buanderie', 'de la buanderie', 'laundry room'),
    ("chambre_d_amis", "de la chambre d'amis", 'guest room'),
    ('terrasse', 'de la terrasse', 'terrace'),
    ('atelier', "de l'atelier", 'workshop'),
    ('salon_tv', 'du salon tv', 'TV room'),
    ('cuisine_arriere', 'de la cuisine arriere', 'back kitchen'),
    ('chambre_parentale', 'de la chambre parentale', 'master bedroom'),
    ('bureau_etage', 'du bureau etage', 'upstairs office'),
    ('salle_a_manger', 'de la salle a manger', 'dining room'),
    ('couloir', 'du couloir', 'hallway'),
    ('cave', 'de la cave', 'cellar'),
    ('grenier', 'du grenier', 'attic'),
)

DEVICE_NOUNS = {
    'light': (('la lampe', 'lamp'), ('le plafonnier', 'ceiling light'), ('le spot', 'spotlight')),
    'switch': (('la prise', 'plug'), ('la multiprise', 'power strip')),
    'fan': (('le ventilateur', 'fan'),),
    'climate': (('le thermostat', 'thermostat'),),
    'media_player': (("l'enceinte", 'speaker'), ('la tele', 'TV')),
    'cover': (('le volet', 'blind'), ('le store', 'shutter'), ('le rideau', 'curtain')),
    'lock': (('la serrure', 'lock'),),
    'vacuum': (('le robot aspirateur', 'robot vacuum'),),
    'sensor': (('le capteur', 'sensor'),),
    'binary_sensor': (('le detecteur', 'sensor'),),
    'alarm_control_panel': (("l'alarme", 'alarm'),),
}

VALUE_CASES = {
    'set_brightness': (1, 100) + tuple(range(5, 100, 5)),  # 1 and 100 are real boundaries too
    'set_color_temp': tuple(range(2000, 6501, 250)),  # 285 cases at 15 colour lights
    'set_color': tuple(range(0, 346, 15)),           # 360 cases at 15 colour lights
    'set_volume': tuple(range(0, 101, 5)),           # 168 cases at 8 speakers
    'set_temperature': tuple(range(7, 31)),           # 144 cases at 6 thermostats
    'set_speed': tuple(range(0, 101, 5)),            # 126 cases at 6 fans
}

POLICY_REASONS = {
    ('lock', 'unlock'): 'never unlocks a door',
    ('lock', 'open'): 'never opens a lock',
    ('alarm_control_panel', '*'): 'read-only',
    ('cover', 'sensitive'): 'Garage doors and gates',
}

MQTT_FAMILIES = (('tasmota', 8), ('shelly', 6), ('z2m', 6))
TUYA_COMMANDS = ('start', 'pause', 'mode', 'dock', 'move', 'seek', 'empty_dust',
                 'reset_side_brush', 'reset_main_brush', 'reset_filter',
                 'water_level', 'work_mode')
TUYA_COMMAND_VALUES = {'mode': 'smart', 'move': 'forward', 'water_level': 'middle',
                       'work_mode': 'both_work'}

_QUICK_NOUNS = {
    'light': ('la lumiere', 'the light'),
    'plug': ('la prise', 'the plug'),
    'fan': ('le ventilateur', 'the fan'),
    'cover': ('le volet', 'the blind'),
    'lock': ('la serrure', 'the lock'),
}

# Skills that the room+category resolver can actually reach. A category outside this
# set would only ever abstain (the resolver filters it), so it is not a scenario.
_GENERIC_CATEGORIES = frozenset({'light', 'plug', 'fan', 'cover', 'lock'})

FAULTS = (
    # id, transport, operation, transport mode
    ('ha-unavailable-read', 'home_assistant', 'read', 'down'),
    ('ha-unavailable-act', 'home_assistant', 'act', 'down'),
    ('ha-stale-readback', 'home_assistant', 'act', 'stale'),
    ('mqtt-offline-read', 'mqtt', 'read', 'down'),
    ('mqtt-offline-act', 'mqtt', 'act', 'down'),
    ('mqtt-offline-undo', 'mqtt', 'undo', 'down'),
    ('tuya-offline-read', 'tuya', 'read', 'down'),
    ('tuya-offline-setting', 'tuya', 'setting', 'down'),
    ('tuya-stale-readback', 'tuya', 'setting', 'stale'),
    ('tuya-stale-command', 'tuya', 'command', 'stale'),
    ('tuya-offline-command', 'tuya', 'command', 'down'),
)

_FAULT_TEXT = {
    'read': 'read the device while the transport is %s',
    'act': 'turn the device on while the transport is %s',
    'undo': 'undo the last change while the transport is %s',
    'setting': 'change the vacuum suction while the transport is %s',
    'command': 'start the vacuum while the transport is %s',
}

_VERB = {
    'fr': {'on': 'allume', 'off': 'eteins', 'open': 'ouvre', 'close': 'ferme'},
    'en': {'on': 'turn on', 'off': 'turn off', 'open': 'open', 'close': 'close'},
}
_INF = {'fr': {'on': 'allumer', 'off': 'eteindre', 'open': 'ouvrir', 'close': 'fermer'},
        'en': {'on': 'turn on', 'off': 'turn off', 'open': 'open', 'close': 'close'}}


def _slug(text):
    return ''.join(c if c.isalnum() else '-' for c in text.lower()).strip('-')


def ha_states():
    """The stable FakeHA inventory, read through the real Home Assistant REST shape."""
    fake = FakeHA()
    return fake.http('GET', FakeHA.BASE + '/api/states', FakeHA.TOKEN)


def _metadata():
    """{entity_id: {room, label_fr, label_en, room_fr, room_en, domain}}."""
    out, seen = {}, Counter()
    for state in ha_states():
        eid = state['entity_id']
        domain = domain_of(eid)
        n = seen[domain]
        seen[domain] += 1
        room_id, room_fr, room_en = ROOMS[n % len(ROOMS)]
        nouns = DEVICE_NOUNS.get(domain, DEVICE_NOUNS['sensor'])
        fr_noun, en_noun = nouns[n % len(nouns)]
        out[eid] = {
            'room': room_id,
            'room_fr': room_fr,
            'room_en': room_en,
            'label_fr': '%s %s' % (fr_noun, room_fr),
            'label_en': 'the %s %s' % (room_en, en_noun),
            'domain': domain,
        }
    return out


def _value(state, action):
    attrs = state.get('attributes') or {}
    if action == 'set_brightness':
        return 60
    if action == 'set_color_temp':
        return 3000
    if action == 'set_color':
        return 30
    if action == 'set_volume':
        return 30
    if action == 'set_temperature':
        return 21
    if action == 'set_speed':
        return 40
    if action == 'set_mute':
        return 1
    if action == 'set_mode':
        modes = attrs.get('hvac_modes') or ['off']
        return state.get('state') if state.get('state') in modes else modes[0]
    return None


def _actionable(state, action):
    if action in ('next', 'previous') and state.get('state') not in ('playing', 'paused'):
        return False
    return True


def _text(meta, action, value, lang):
    label = meta['label_fr'] if lang == 'fr' else meta['label_en']
    if lang == 'fr':
        base = {
            'turn_on': 'allume %s', 'turn_off': 'eteins %s',
            'set_brightness': 'mets %s a %s pour cent',
            'set_color_temp': 'regle %s a %s kelvins',
            'set_color': 'regle %s sur la teinte %s',
            'set_volume': 'mets %s a %s',
            'set_temperature': 'regle %s a %s degres',
            'set_speed': 'mets %s a %s pour cent',
            'set_mode': 'mets %s en mode %s',
            'set_mute': 'coupe le son de %s',
            'play': 'joue %s', 'pause': 'mets %s en pause',
            'next': 'chanson suivante sur %s', 'previous': 'chanson precedente sur %s',
            'open': 'ouvre %s', 'close': 'ferme %s', 'stop': 'arrete %s',
            'lock': 'verrouille %s', 'start': 'demarre %s',
            'return_to_base': 'renvoie %s a sa base',
        }.get(action, 'execute %s')
        return base % ((label, value) if base.count('%s') == 2 else (label,))
    base = {
        'turn_on': 'turn on %s', 'turn_off': 'turn off %s',
        'set_brightness': 'set %s to %s percent',
        'set_color_temp': 'set %s to %s kelvin',
        'set_color': 'set %s to hue %s',
        'set_volume': 'set %s to %s',
        'set_temperature': 'set %s to %s degrees',
        'set_speed': 'set %s to %s percent',
        'set_mode': 'set %s to mode %s',
        'set_mute': 'mute %s',
        'play': 'play %s', 'pause': 'pause %s',
        'next': 'next track on %s', 'previous': 'previous track on %s',
        'open': 'open %s', 'close': 'close %s', 'stop': 'stop %s',
        'lock': 'lock %s', 'start': 'start %s', 'return_to_base': 'send %s back to base',
    }.get(action, 'run %s')
    if base.count('%s') == 2:
        return base % (label, value)
    return base % label


def _scenario(**kw):
    kw.setdefault('value', None)
    kw.setdefault('lang', 'en')
    kw.setdefault('text', '')
    kw.setdefault('undo', False)
    kw.setdefault('reason', None)
    kw['id'] = _slug(kw['id'])
    return kw


def _ha_scenarios(meta, states):
    for state in states:
        eid = state['entity_id']
        m = meta[eid]
        actions = actions_for(state)
        for action in sorted(actions):
            if not _actionable(state, action):
                continue
            value = _value(state, action)
            yield _scenario(
                id='ha-action-%s-%s' % (eid, action),
                suite='ha', kind='action', entity=eid, domain=m['domain'],
                room=m['room'], device=m['label_en'],
                action=action, value=value, lang='en',
                text=_text(m, action, value, 'en'),
                expected='verified',
            )
        for action, values in VALUE_CASES.items():
            if action not in actions:
                continue
            for value in values:
                lang = 'fr' if (value + len(eid)) % 2 else 'en'
                yield _scenario(
                    id='ha-value-%s-%s-%s' % (eid, action, value),
                    suite='ha', kind='value', entity=eid, domain=m['domain'],
                    room=m['room'], device=m['label_fr' if lang == 'fr' else 'label_en'],
                    action=action, value=value, lang=lang,
                    text=_text(m, action, value, lang),
                    expected='verified', undo=True,
                )
        yield _scenario(
            id='ha-read-%s' % eid, suite='ha', kind='read', entity=eid, domain=m['domain'],
            room=m['room'], device=m['label_fr'], action='read', expected='read',
        )


def _policy_scenarios(meta, states):
    for state in states:
        eid = state['entity_id']
        domain = domain_of(eid)
        m = meta[eid]
        attempts = []
        if domain == 'cover':
            if (state.get('attributes') or {}).get('device_class') in ('garage', 'gate', 'door'):
                attempts = [('open', POLICY_REASONS[('cover', 'sensitive')]),
                            ('close', POLICY_REASONS[('cover', 'sensitive')]),
                            ('stop', POLICY_REASONS[('cover', 'sensitive')])]
        elif domain == 'lock':
            attempts = [('unlock', POLICY_REASONS[('lock', 'unlock')]),
                        ('open', POLICY_REASONS[('lock', 'open')])]
        elif domain == 'alarm_control_panel':
            attempts = [('turn_on', POLICY_REASONS[('alarm_control_panel', '*')]),
                        ('disarm', POLICY_REASONS[('alarm_control_panel', '*')])]
        for action, reason in attempts:
            yield _scenario(
                id='ha-policy-%s-%s' % (eid, action),
                suite='ha', kind='policy', entity=eid, domain=domain,
                room=m['room'], device=m['label_en'],
                action=action, lang='en',
                text=_text(m, action, None, 'en'), expected='blocked', reason=reason,
            )


def _mqtt_scenarios():
    for family, count in MQTT_FAMILIES:
        for i in range(count):
            yield _scenario(
                id='mqtt-%s-%02d-facts' % (family, i), suite='mqtt', kind='mqtt_facts',
                family=family, index=i, expected='facts',
                text='read %s %d' % (family, i),
            )
            if i % 4 == 0:
                setting, value = ('brightness', 50) if family in ('tasmota', 'z2m') else ('power', 'on')
                yield _scenario(
                    id='mqtt-%s-%02d-set-%s-%s' % (family, i, setting, value),
                    suite='mqtt', kind='mqtt_set', family=family, index=i,
                    setting=setting, value=value, expected='verified',
                    text='set %s %d %s to %s' % (family, i, setting, value),
                )


def _tuya_scenarios():
    # Settings first: a robot that is cleaning refuses reversible settings.
    for setting, value in (('suction', 'strong'), ('volume', 'vol_max')):
        yield _scenario(id='tuya-setting-%s-%s' % (setting, value), suite='tuya',
                        kind='tuya_setting', setting=setting, value=value,
                        expected='verified', text='robot %s %s' % (setting, value))
    for name in TUYA_COMMANDS:
        yield _scenario(id='tuya-command-%s' % name, suite='tuya', kind='tuya_command',
                        action=name, value=TUYA_COMMAND_VALUES.get(name),
                        expected='command', text='robot %s' % name)


def _quick_orders(domain):
    if domain == 'cover':
        return ('open', 'close', 'off')       # off == stop in the quick grammar
    if domain == 'lock':
        return ('close',)                    # close == lock, never unlock
    if domain in ('light', 'switch', 'fan', 'climate', 'media_player'):
        return ('on', 'off')
    return ()


def _quick_skill(domain, order):
    if domain == 'cover':
        return {'open': 'home.cover_open', 'close': 'home.cover_close',
                'off': 'home.cover_stop'}[order]
    if domain == 'lock':
        return 'home.lock'
    return 'home.turn_on' if order == 'on' else 'home.turn_off'


def _intent_text(label, order, lang, style):
    verb = _VERB[lang][order]
    inf = _INF[lang][order]
    plain = '%s %s' % (verb, label)
    if style == 'plain':
        return plain
    if style == 'polite':
        return ('peux-tu %s %s' if lang == 'fr' else 'could you %s %s') % (inf, label)
    return '%s, %s' % (plain, 'merci' if lang == 'fr' else 'please')


def _intent_scenarios(meta):
    for eid, m in meta.items():
        domain = m['domain']
        for order in _quick_orders(domain):
            for lang in ('fr', 'en'):
                label = m['label_fr'] if lang == 'fr' else m['label_en']
                for style in ('plain', 'polite', 'suffix'):
                    yield _scenario(
                        id='intent-name-%s-%s-%s-%s' % (eid, order, lang, style),
                        suite='intent', kind='intent', entity=eid, domain=domain,
                        room=m['room'], device=label, action=order, lang=lang,
                        text=_intent_text(label, order, lang, style),
                        expected=_quick_skill(domain, order), target=eid,
                    )


def _intent_generic(meta):
    seen = set()
    for eid, m in meta.items():
        domain = m['domain']
        cat = {'switch': 'plug'}.get(domain, domain)
        if cat not in _QUICK_NOUNS or cat not in _GENERIC_CATEGORIES:
            continue
        key = (m['room'], cat)
        if key in seen:
            continue
        seen.add(key)
        for order in _quick_orders(domain):
            for lang in ('fr', 'en'):
                noun = _QUICK_NOUNS[cat][0 if lang == 'fr' else 1]
                room = m['room_fr'] if lang == 'fr' else m['room_en']
                if lang == 'fr':
                    text = '%s %s %s' % (_VERB[lang][order], noun, room)
                else:
                    text = '%s the %s %s' % (_VERB[lang][order], room, noun[4:])
                    noun = 'the %s %s' % (room, noun[4:])
                yield _scenario(
                    id='intent-room-%s-%s-%s-%s' % (m['room'], cat, order, lang),
                    suite='intent', kind='intent_generic', domain=domain,
                    room=m['room'], device=noun, action=order, lang=lang,
                    text=text, expected=_quick_skill(domain, order), target=eid,
                )


def _fault_scenarios():
    for fid, transport, operation, mode in FAULTS:
        yield _scenario(
            id='fault-%s' % fid, suite='fault', kind='fault', fault=fid,
            transport=transport, operation=operation, mode=mode,
            expected='failed',
            text=_FAULT_TEXT[operation] % ('offline' if mode == 'down' else 'not applying the change'),
        )


def build_scenarios():
    """All scenarios, in deterministic order. Pure: no I/O outside FakeHA's in-memory data."""
    states = ha_states()
    meta = _metadata()
    out = []
    out.extend(_ha_scenarios(meta, states))
    out.extend(_policy_scenarios(meta, states))
    out.extend(_mqtt_scenarios())
    out.extend(_tuya_scenarios())
    out.extend(_intent_scenarios(meta))
    out.extend(_intent_generic(meta))
    out.extend(_fault_scenarios())
    return tuple(out)


def summary(scenarios=None):
    scenarios = build_scenarios() if scenarios is None else scenarios
    suites = Counter(s['suite'] for s in scenarios)
    kinds = Counter(s['kind'] for s in scenarios)
    return {'schema': 1, 'total': len(scenarios), 'unique_texts': len({s['text'] for s in scenarios}),
            'suites': dict(sorted(suites.items())), 'kinds': dict(sorted(kinds.items())), 'simulated': True}


def prepare_registry(registry):
    """Put the scenario rooms and FR/EN aliases on an ingested FleetServer registry."""
    meta = _metadata()
    for state in ha_states():
        eid = state['entity_id']
        m = meta[eid]
        d = next((d for d in registry.devices.values() if d.get('ha_entity') == eid), None)
        if d is None:
            continue
        d['room'] = m['room']
        d['aliases'] = [m['label_fr'], m['label_en']]
    return meta


if __name__ == '__main__':
    import json
    print(json.dumps(summary(), indent=2, sort_keys=True))
