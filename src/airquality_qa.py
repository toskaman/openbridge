# SPDX-License-Identifier: AGPL-3.0-only
"""Answer questions about the air in words, in French and English, without numbers.

The owner asks "Quelle est la qualité de l'air ?", "Y a-t-il des particules ?", "Faut-il aérer ?" or "Is the
air safe for my baby?". This module turns the question into one intent, reads the last AirGradient ONE
measurement, and answers with a plain judgement (**bon**, **moyen**, **mauvais**) and what to do. The answer
never states a measurement; only an explicit question about the thresholds returns numbers.

It is offline and deterministic: accents, punctuation and word order do not matter, synonyms are listed once,
and every sentence in `tests/unit/test_airquality_qa.py` is checked. No model download and no cloud call.
"""
from __future__ import annotations

import re
import unicodedata

from src.airquality import THRESHOLDS, number

# Bands used by the answers only. The spoken alerts keep their own strict thresholds above.
PM_MEDIUM = 250.0
CO2_MEDIUM = 1000.0
STALE_FACTOR = 3          # a reading older than three polls is not trusted for an answer
RANK = {'good': 1, 'medium': 2, 'bad': 3, 'danger': 4}

FR_WORDS = frozenset('quel quelle quels quelles est sont cest c est il elle y a t til dans de du des la le les '
                     'une un pour pourquoi comment faut dois doit je mon ma mes piece chambre fenetre ouvrir '
                     'aere aerer bonjour merci salut svp stp peux peut puis vraiment beaucoup trop trop il ya '
                     'air sain respire respirer bebe enfant ca on ici odeur renferme etouffe etouffant vicie '
                     'moisi confine manque lourd gaz fuite pue sent sens'.split())
EN_WORDS = frozenset('the is are what how should do does there my room window windows open air particles smoke '
                     'safe baby child can i you your thanks hello hi please tell me isnt it stuffy musty stale '
                     'smell smells odour odor suffocating suffocate airless fusty gas leak'.split())


def _norm(text: str) -> str:
    folded = unicodedata.normalize('NFD', text.lower())
    folded = ''.join(c for c in folded if unicodedata.category(c) != 'Mn')
    return ' ' + re.sub(r'[^a-z0-9]+', ' ', folded).strip() + ' '


def detect_lang(text: str, hint=None) -> str:
    """French or English from the wording itself; the caller's language only breaks a tie."""
    tokens = _norm(text).split()
    fr = sum(1 for t in tokens if t in FR_WORDS)
    en = sum(1 for t in tokens if t in EN_WORDS)
    if fr > en:
        return 'fr'
    if en > fr:
        return 'en'
    return hint if hint in ('fr', 'en') else 'fr'


def _has(tokens, roots) -> bool:
    """A token starts with one of the roots (particul matches particule, particules, particulaire)."""
    return any(t.startswith(root) for t in tokens for root in roots)


def _gas_signal(tokens, exact, norm) -> bool:
    """A gas smell, leak, presence, alarm or safety question. A pure device question stays a device question."""
    if not (exact & {'gaz', 'gas', 'butane', 'propane'}):
        return False
    smell = _has(tokens, ('odeur', 'odour', 'odor', 'sent', 'fuit', 'echapp', 'smell', 'smelt', 'leak',
                          'sense')) or bool(exact & {'pue', 'puent', 'sens'})
    alarm = _has(tokens, ('alarm', 'sonn', 'bip', 'beep'))
    concern = _has(tokens, ('dangereu', 'dangerous', 'inquiet', 'worr', 'risqu', 'risk', 'secur', 'safe',
                            'souci', 'probleme', 'problem', 'coup', 'ferm', 'turn', 'allum', 'eteind'))
    presence = ('il y a du gaz' in norm or 'y a t il du gaz' in norm or 'is there gas' in norm
                or 'there is gas' in norm or 'there s gas' in norm)
    device = _has(tokens, ('capteur', 'sonde', 'airgradient', 'sensor', 'device', 'appareil', 'mesure', 'measure'))
    return smell or alarm or presence or (concern and not device)


def classify(text: str, hint=None) -> tuple:
    """(intent, lang) for one question. The intent names what the owner wants to know."""
    if not isinstance(text, str) or not text.strip():
        return 'unclear', detect_lang('', hint)
    lang = detect_lang(text, hint)
    norm = _norm(text)
    tokens = norm.split()
    exact = set(tokens)

    # A gas smell is a safety question, not an air-quality one. The sensor does not detect gas, and this
    # answer must never say the readings are fine. It comes first so "bonjour, ça sent le gaz" stays safe.
    if _gas_signal(tokens, exact, norm):
        if exact & {'gaz', 'butane', 'propane'}:
            lang = 'fr'
        elif 'gas' in exact:
            lang = 'en'
        return 'gas', lang

    # A product question (air conditioning, purifier, filter, freshener) is not a room complaint and must not
    # get an air all-clear. "The room needs air conditioning" is not "the room needs air".
    if exact & {'purifier', 'conditioner', 'conditioning', 'freshener', 'filter', 'filtre', 'purificateur',
                'climatisation', 'climatiseur', 'clim', 'rafraichisseur', 'humidificateur',
                'deshumidificateur', 'acheter', 'achete', 'achat', 'buy', 'purchase'}:
        return 'unclear', lang
    # A heater that dries the air is not a sensor question: the sensor measures neither dryness nor comfort.
    if (_has(tokens, ('chauffage', 'radiateur', 'heater', 'radiator'))
            and _has(tokens, ('seche', 'dries', 'dry', 'sec'))):
        return 'unclear', lang

    if _has(tokens, ('pourquoi', 'why')):
        return 'why', lang
    if _has(tokens, ('seuil', 'limit', 'threshold')) \
            or (_has(tokens, ('quand', 'when', 'partir', 'preven', 'previ', 'warn'))
                and _has(tokens, ('dangereu', 'dangerous', 'preven', 'previ', 'warn'))):
        return 'threshold', lang
    # "Where does the reading come from?" is a device question, not a status one.
    if _has(tokens, ('ou', 'where')) and _has(tokens, ('lecture', 'reading', 'releve', 'relevé', 'mesure',
                                                       'measure', 'donnee', 'data', 'vient', 'come', 'source')):
        return 'device', lang
    if _has(tokens, ('capteur', 'sonde', 'airgradient', 'sensor', 'device', 'appareil', 'mesure', 'measure',
                     'donnee', 'data', 'source')):
        return 'device', lang
    if _has(tokens, ('bebe', 'baby', 'enfant', 'child', 'asthme', 'asthma', 'sante', 'health', 'malade', 'sick')):
        return 'health', lang

    pm = _has(tokens, ('particul', 'poussier', 'fum', 'vap', 'smok', 'dust', 'particle', 'vape')) \
        or ('cigarette' in exact and _has(tokens, ('odeur', 'sent', 'smell'))) or 'cigarette smell' in norm
    co2 = 'co2' in exact or _has(tokens, ('dioxyd', 'carbone', 'carbon'))
    if pm and co2:
        return 'both', lang
    if co2:
        return 'co2', lang
    if pm:
        return 'pm', lang
    # A musty, stale or suffocating room asks about fresh air, not about a measurement: the answer
    # says what the sensor measures and what it cannot smell.
    # Only air/room wording may turn 'heavy' or 'stale' into a room complaint; "the bag is heavy"
    # and "the bread is stale" stay unclear. A gas smell is intentionally unclear, never an all-clear.
    # Damp, wet or mouldy wording needs a smell, air or room context: "mouldy bread" and "the floor is wet"
    # are not room complaints.
    damp_context = _has(tokens, ('smell', 'sent', 'odeur')) \
        or bool(exact & {'air', 'room', 'piece', 'chambre', 'ici', 'here', 'inside'})
    stuffy = _has(tokens, ('renferm', 'etouff', 'moisi', 'vici', 'confin', 'stuffy', 'musty',
                           'suffoc', 'airless', 'fusty', 'humidite', 'moite', 'etroit')) \
        or (_has(tokens, ('damp', 'moist', 'mould', 'mold', 'wet')) and damp_context) \
        or 'feels damp' in norm or 'il fait humide' in norm or 'c est humide' in norm \
        or 'manque d air' in norm or 'pas d air' in norm or 'no air' in norm or 'no fresh air' in norm \
        or 'needs air' in norm or 'need air' in norm or 'needs some air' in norm or 'need some air' in norm \
        or 'needs fresh air' in norm or 'need fresh air' in norm \
        or 'besoin d air' in norm or 'faut de l air' in norm \
        or 'sent l humide' in norm or 'odeur d humidite' in norm or 'odeur de moisissure' in norm \
        or ('lourd' in exact and (exact & {'air', 'piece', 'chambre', 'ici'})) \
        or ('stale' in exact and (exact & {'air', 'room', 'here'})) \
        or 'il fait lourd' in norm or 'air lourd' in norm or 'stale air' in norm
    if stuffy:
        return 'stuffy', lang
    # 'do' and 'does' are whole words only: a prefix would catch "dormir" and "dog".
    if exact & {'do', 'does'} or _has(tokens, ('aerer', 'aere', 'aeration', 'ventil', 'ouvrir', 'ouvre', 'ouver', 'open',
                                               'faire', 'fais', 'faut', 'should',
                                               'conseil', 'advice', 'action', 'ameliorer', 'improve')):
        return 'action', lang
    if ('keep' in exact and 'closed' in exact) \
            or (_has(tokens, ('garder', 'garde')) and _has(tokens, ('ferme', 'closed', 'shut'))):
        return 'status', lang
    if _has(tokens, ('qualit', 'quality', 'respir', 'breathe', 'sain', 'healthy', 'dangereu', 'dangerous')) or \
            exact & {'air', 'bon', 'bonne', 'mauvais', 'mauvaise', 'moyen', 'moyenne', 'ok', 'safe', 'good', 'bad'}:
        return 'status', lang
    # A greeting or a thank you only when the sentence asks nothing else: "when is CO2 dangerous, thanks"
    # is a threshold question, not a thank you.
    if _has(tokens, ('bonjour', 'salut', 'hello', 'coucou')) and len(tokens) <= 5:
        return 'greeting', lang
    if _has(tokens, ('merci', 'thanks', 'thank')) and len(tokens) <= 6:
        return 'thanks', lang
    return 'unclear', lang


def _value(metrics, key):
    value = (metrics or {}).get(key)
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def assess(metrics, online=True, stale=False) -> dict:
    """bon / moyen / mauvais from the last reading, what causes it, and what is not measured."""
    pm, co2 = _value(metrics, 'pm02'), _value(metrics, 'rco2')
    missing = [name for name, value in (('pm', pm), ('co2', co2)) if value is None]
    if stale or not online or len(missing) == 2:
        return {'quality': 'unknown', 'causes': [], 'levels': {}, 'missing': missing,
                'offline': True, 'stale': bool(stale)}
    causes, levels, quality = [], {}, 'good'
    if pm is not None:
        levels['pm'] = 'bad' if pm > THRESHOLDS['pm25'] else ('medium' if pm >= PM_MEDIUM else 'good')
        if levels['pm'] != 'good':
            causes.append('pm')
    if co2 is not None:
        if co2 >= THRESHOLDS['co2_danger']:
            levels['co2'] = 'danger'
        elif co2 > THRESHOLDS['co2']:
            levels['co2'] = 'bad'
        elif co2 >= CO2_MEDIUM:
            levels['co2'] = 'medium'
        else:
            levels['co2'] = 'good'
        if levels['co2'] != 'good':
            causes.append('co2')
    for level in levels.values():
        if RANK[level] > RANK[quality]:
            quality = level
    return {'quality': quality, 'causes': causes, 'levels': levels, 'missing': missing,
            'offline': False, 'stale': False}


_CANNOT = {
    'fr': "Je ne vois pas le capteur pour le moment. Je ne peux pas dire si l'air est bon. Vérifiez l'AirGradient ONE et son adresse.",
    'en': 'I cannot see the sensor right now. I cannot say if the air is good. Check the AirGradient ONE and its address.',
}
_STALE = {
    'fr': "Ma dernière lecture est ancienne. Je ne peux pas dire si l'air est bon maintenant. Vérifiez le capteur.",
    'en': 'My last reading is old. I cannot say if the air is good now. Check the sensor.',
}
# A room complaint can still be answered when the sensor is away: say no level, then the useful advice.
_CANNOT_STUFFY = {
    'fr': "Je ne vois pas le capteur, donc je ne peux pas donner le niveau. Je ne mesure pas les odeurs ni le "
          "confort de la pièce. Si la pièce est renfermée ou si l'air vous paraît lourd, aérez quelques minutes.",
    'en': 'I cannot see the sensor, so I cannot give the level. I do not measure smells or how the room feels. '
          'If the room feels stuffy, air it for a few minutes.',
}
_STALE_STUFFY = {
    'fr': "Ma dernière lecture est ancienne, donc je ne peux pas donner le niveau. Je ne mesure pas les odeurs "
          "ni le confort de la pièce. Si la pièce est renfermée ou si l'air vous paraît lourd, aérez quelques minutes.",
    'en': 'My last reading is old, so I cannot give the level. I do not measure smells or how the room feels. '
          'If the room feels stuffy, air it for a few minutes.',
}
_NO_PM = {
    'fr': "Je ne vois pas la mesure des particules fines. Je ne peux pas dire s'il y en a. "
          "Si vous sentez de la fumée, aérez quand même.",
    'en': 'I cannot see the particle measurement. I cannot say if there are any. '
          'If you smell smoke, air the room anyway.',
}
_NO_CO2 = {
    'fr': "Je ne vois pas la mesure du CO2. Je ne peux pas dire s'il y en a trop.",
    'en': 'I cannot see the CO2 measurement. I cannot say if there is too much.',
}
_GAS = {
    'fr': "Sortez de la pièce tout de suite. Ne touchez pas aux interrupteurs, n'allumez pas de flamme et "
          "ne téléphonez pas à l'intérieur. Depuis dehors, appelez les secours : 18 ou 112, ou le service "
          "d'urgence du gaz. Le capteur ne mesure pas le gaz.",
    'en': 'Leave the room now. Do not touch switches, do not light a flame and do not phone inside. '
          'From outside, call the emergency services: 112, or your gas emergency service. '
          'The sensor does not measure gas.',
}


def _missing_note(state, lang) -> str:
    """One honest sentence about what the sensor did not report. A partial reading is never an all-clear."""
    parts = []
    if 'pm' in state['missing']:
        parts.append('la mesure des particules fines' if lang == 'fr' else 'the particle measurement')
    if 'co2' in state['missing']:
        parts.append('la mesure du CO2' if lang == 'fr' else 'the CO2 measurement')
    if not parts:
        return ''
    if lang == 'fr':
        return 'Je ne vois pas ' + ' ni '.join(parts) + '.'
    return 'I cannot see ' + ' or '.join(parts) + '.'


def _quality_answer(state, lang) -> str:
    q, causes, levels = state['quality'], set(state['causes']), state['levels']
    if q == 'unknown':
        return _STALE[lang]
    both = 'pm' in causes and 'co2' in causes
    if q == 'danger':
        if lang == 'fr':
            text = ("L'air est mauvais. Il y a beaucoup trop de CO2 dans la pièce. Ouvrez tout de suite les fenêtres : "
                    "des maux de tête et des confusions sont possibles.")
        else:
            text = ('The air is bad. There is far too much CO2 in the room. Open the windows right now: '
                    'headaches and confusion are possible.')
        if 'pm' in causes:
            text += ' Il y a aussi des particules fines.' if lang == 'fr' else ' There are also fine particles.'
        return text
    if q == 'bad' and both:
        if levels.get('co2') == 'bad':
            return {
                'fr': "L'air est mauvais. Il y a des particules fines et trop de CO2. Ouvrez les fenêtres tout de suite.",
                'en': 'The air is bad. There are fine particles and too much CO2. Open the windows right now.',
            }[lang]
        return {
            'fr': "L'air est mauvais. Il y a des particules fines, et le CO2 monte aussi. Ouvrez les fenêtres tout de suite.",
            'en': 'The air is bad. There are fine particles, and CO2 is rising too. Open the windows right now.',
        }[lang]
    if q == 'bad' and 'pm' in causes:
        return {
            'fr': "L'air est mauvais. Il y a des particules fines dans l'air, sans doute de la fumée ou du vapotage. "
                  "Ouvrez les fenêtres et aérez.",
            'en': 'The air is bad. There are fine particles in the air, probably smoke or vaping. '
                  'Open the windows and air the room.',
        }[lang]
    if q == 'bad':
        return {
            'fr': "L'air est mauvais. Il y a trop de CO2 dans la pièce et pas assez d'air neuf. Ouvrez les fenêtres.",
            'en': 'The air is bad. There is too much CO2 in the room and not enough fresh air. Open the windows.',
        }[lang]
    if q == 'medium' and both:
        return {
            'fr': "L'air est moyen. Il y a un peu de particules fines et le CO2 monte. Aérez quelques minutes.",
            'en': 'The air is medium. There are some fine particles and CO2 is rising. Air the room for a few minutes.',
        }[lang]
    if q == 'medium' and 'pm' in causes:
        return {
            'fr': "L'air est moyen. Il y a un peu de particules fines, ce n'est pas alarmant. Aérez quelques minutes.",
            'en': 'The air is medium. There are some fine particles, nothing alarming. Air the room for a few minutes.',
        }[lang]
    if q == 'medium':
        return {
            'fr': "L'air est moyen. Le CO2 commence à monter et l'aération n'est pas suffisante. Aérez un peu.",
            'en': 'The air is medium. CO2 is rising and the room is not ventilated enough. Air it a little.',
        }[lang]
    if state['missing']:
        # One pollutant is not measured: say only what this reading supports.
        return {
            'fr': "Pour ce que je mesure, l'air est bon. L'aération est suffisante.",
            'en': 'For what I measure, the air is good. The room is ventilated enough.',
        }[lang]
    return {
        'fr': "L'air est bon. Je ne vois ni particules fines ni excès de CO2. Vous pouvez laisser la pièce comme elle est.",
        'en': 'The air is good. I see no fine particles and no excess CO2. You can leave the room as it is.',
    }[lang]


def _pm_answer(state, lang) -> str:
    if 'pm' in state['missing']:
        return _NO_PM[lang]
    q, causes = state['quality'], set(state['causes'])
    if 'pm' not in causes:
        return {
            'fr': "Non, je ne vois pas de particules fines pour le moment. De ce côté, l'air est bon. "
                  "Si vous sentez de la fumée, aérez quand même.",
            'en': 'No, I do not see fine particles right now. On that side, the air is good. '
                  'If you smell smoke, air the room anyway.',
        }[lang]
    if q in ('bad', 'danger'):
        return {
            'fr': "Oui, il y a des particules fines dans l'air. C'est sans doute de la fumée ou du vapotage. "
                  "Ouvrez les fenêtres et aérez.",
            'en': 'Yes, there are fine particles in the air. It is probably smoke or vaping. '
                  'Open the windows and air the room.',
        }[lang]
    return {
        'fr': "Il y a un peu de particules fines. Ce n'est pas alarmant, mais aérez quelques minutes.",
        'en': 'There are some fine particles. Nothing alarming, but air the room for a few minutes.',
    }[lang]


def _co2_answer(state, lang) -> str:
    if 'co2' in state['missing']:
        return _NO_CO2[lang]
    q, causes = state['quality'], set(state['causes'])
    if 'co2' not in causes:
        return {
            'fr': "Non, le CO2 reste bas. L'aération est suffisante.",
            'en': 'No, CO2 stays low. The room is ventilated enough.',
        }[lang]
    if q == 'danger':
        return {
            'fr': "Oui, beaucoup trop. Le CO2 est très élevé. Ouvrez tout de suite les fenêtres : "
                  "des maux de tête et des confusions sont possibles.",
            'en': 'Yes, far too much. CO2 is very high. Open the windows right now: '
                  'headaches and confusion are possible.',
        }[lang]
    if q == 'bad':
        return {
            'fr': "Oui, il y a trop de CO2 et pas assez d'air neuf. Ouvrez les fenêtres.",
            'en': 'Yes, there is too much CO2 and not enough fresh air. Open the windows.',
        }[lang]
    return {
        'fr': "Le CO2 commence à monter. Aérez un peu.",
        'en': 'CO2 is starting to rise. Air the room a little.',
    }[lang]


def _stuffy_answer(state, lang) -> str:
    """A musty, stale or suffocating room: say the measured level and air it; smells are not measured."""
    q, causes = state['quality'], set(state['causes'])
    if lang == 'fr':
        if q == 'danger':
            return ("Je ne mesure pas les odeurs ni le confort de la pièce, mais le CO2 est beaucoup trop élevé. Ouvrez tout de suite les "
                    "fenêtres et la porte. Si vous étouffez, sortez prendre l'air.")
        if q == 'bad':
            if causes == {'pm'}:
                return ("Je ne mesure pas les odeurs ni le confort de la pièce, mais l'air n'est pas bon : il y a des particules fines. "
                        "Ouvrez les fenêtres et aérez.")
            if causes == {'co2'}:
                return ("Je ne mesure pas les odeurs ni le confort de la pièce, mais l'air n'est pas bon : il y a trop de CO2. "
                        "Ouvrez les fenêtres tout de suite.")
            return ("Je ne mesure pas les odeurs ni le confort de la pièce, mais l'air n'est pas bon : il y a des particules fines et trop "
                    "de CO2. Ouvrez les fenêtres tout de suite.")
        if q == 'medium':
            if causes == {'pm'}:
                return "Je ne mesure pas les odeurs ni le confort de la pièce. Il y a un peu de particules fines : aérez quelques minutes."
            if causes == {'co2'}:
                return "Je ne mesure pas les odeurs ni le confort de la pièce. Le CO2 commence à monter : aérez un peu."
            return ("Je ne mesure pas les odeurs ni le confort de la pièce. Il y a un peu de particules fines et le CO2 monte : aérez "
                    "quelques minutes.")
        return ("Je ne mesure pas les odeurs ni le confort de la pièce, mais pour ce que je mesure, l'air est bon. Si la pièce est "
                "renfermée ou si l'air vous paraît lourd, aérez quelques minutes.")
    if q == 'danger':
        return ('I do not measure smells or how the room feels, but CO2 is far too high. Open the windows and the door right now. '
                'If you feel suffocated, go outside for fresh air.')
    if q == 'bad':
        if causes == {'pm'}:
            return ('I do not measure smells or how the room feels, but the air is bad: there are fine particles. '
                    'Open the windows and air the room.')
        if causes == {'co2'}:
            return ('I do not measure smells or how the room feels, but the air is bad: there is too much CO2. '
                    'Open the windows right now.')
        return ('I do not measure smells or how the room feels, but the air is bad: there are fine particles and too much CO2. '
                'Open the windows right now.')
    if q == 'medium':
        if causes == {'pm'}:
            return 'I do not measure smells or how the room feels. There are some fine particles: air the room for a few minutes.'
        if causes == {'co2'}:
            return 'I do not measure smells or how the room feels. CO2 is starting to rise: air the room a little.'
        return 'I do not measure smells or how the room feels. There are some fine particles and CO2 is rising: air the room a few minutes.'
    return ('I do not measure smells or how the room feels, but for what I measure, the air is good. If the room feels stuffy, '
            'air it for a few minutes.')


def _action_answer(state, lang) -> str:
    q = state['quality']
    if q == 'danger':
        return {
            'fr': "Ouvrez tout de suite les fenêtres et la porte. Si vous avez mal à la tête ou du mal à vous concentrer, "
                  "sortez de la pièce.",
            'en': 'Open the windows and the door right now. If you have a headache or trouble concentrating, '
                  'leave the room.',
        }[lang]
    if q == 'bad':
        return {
            'fr': "Ouvrez les fenêtres quelques minutes et éloignez la source de fumée ou de vapotage.",
            'en': 'Open the windows for a few minutes and move away from the smoke or the vaping.',
        }[lang]
    if q == 'medium':
        return {
            'fr': "Aérez quelques minutes, puis laissez la pièce respirer.",
            'en': 'Air the room for a few minutes, then let it breathe.',
        }[lang]
    if state['missing']:
        return {
            'fr': "Pour ce que je mesure, rien à faire. L'aération est suffisante.",
            'en': 'For what I measure, nothing to do. The room is ventilated enough.',
        }[lang]
    return {
        'fr': "Rien à faire. L'air est bon et l'aération est suffisante.",
        'en': 'Nothing to do. The air is good and the room is ventilated enough.',
    }[lang]


def _why_answer(state, lang) -> str:
    causes = set(state['causes'])
    if not causes:
        if state['missing']:
            return {
                'fr': "Je ne vois pas de cause pour ce que je mesure.",
                'en': 'I see no cause in what I measure.',
            }[lang]
        return {
            'fr': "L'air est bon : l'aération est suffisante et je ne vois pas de particules.",
            'en': 'The air is good: the room is ventilated enough and I see no particles.',
        }[lang]
    pm, co2 = 'pm' in causes, 'co2' in causes
    if lang == 'fr':
        if pm and co2:
            return ("Il y a des particules fines, sans doute de la fumée ou du vapotage, et le CO2 monte parce que "
                    "la pièce est fermée et l'aération insuffisante. Ouvrez les fenêtres.")
        if pm:
            return "Il y a des particules fines, sans doute de la fumée ou du vapotage. Ouvrez les fenêtres."
        return "Le CO2 monte parce que la pièce est fermée et l'aération insuffisante. Ouvrez les fenêtres."
    if pm and co2:
        return ('Fine particles are in the air, probably smoke or vaping, and CO2 is rising because the room is '
                'closed and not ventilated enough. Open the windows.')
    if pm:
        return 'Fine particles are in the air, probably smoke or vaping. Open the windows.'
    return 'CO2 is rising because the room is closed and not ventilated enough. Open the windows.'


def _health_answer(state, lang) -> str:
    q = state['quality']
    if q in ('danger', 'bad'):
        if lang == 'fr':
            return ("L'air n'est pas bon pour une personne fragile. Sortez de la pièce et ouvrez les fenêtres. "
                    "Si quelqu'un a du mal à respirer ou mal à la tête, demandez un avis médical.")
        return ('The air is not good for a fragile person. Leave the room and open the windows. '
                'If someone has trouble breathing or a headache, ask a doctor.')
    if q == 'medium':
        return {
            'fr': "L'air est moyen. Une personne fragile peut rester, mais aérez la pièce quelques minutes.",
            'en': 'The air is medium. A fragile person can stay, but air the room for a few minutes.',
        }[lang]
    if state['missing']:
        return {
            'fr': "Pour ce que je mesure, l'air est bon pour une personne fragile.",
            'en': 'For what I measure, the air is good for a fragile person.',
        }[lang]
    return {
        'fr': "L'air est bon. Une personne fragile peut rester dans la pièce.",
        'en': 'The air is good. A fragile person can stay in the room.',
    }[lang]


def _greeting(lang) -> str:
    return {
        'fr': "Bonjour. Demandez-moi si l'air est bon, s'il y a des particules ou s'il faut aérer.",
        'en': 'Hello. Ask me if the air is good, if there are particles, or if you should air the room.',
    }[lang]


def _thanks(lang) -> str:
    return {
        'fr': "Avec plaisir. Redemandez quand vous voulez vérifier l'air.",
        'en': 'You are welcome. Ask again whenever you want to check the air.',
    }[lang]


def _threshold(lang) -> str:
    # The numbers come from the same constants as the alerts, never a second copy in this answer.
    pm = number(THRESHOLDS['pm25'])
    co2 = number(THRESHOLDS['co2'])
    danger = number(THRESHOLDS['co2_danger'])
    return {
        'fr': "La voix vous prévient au-dessus de %s microgrammes par mètre cube pour les particules fines, "
              "au-dessus de %s parties par million pour le CO2, et à partir de %s pour le danger." % (pm, co2, danger),
        'en': 'The voice warns above %s micrograms per cubic metre for fine particles, above %s parts per million '
              'for CO2, and from %s for danger.' % (pm, co2, danger),
    }[lang]


def _device(lang) -> str:
    return {
        'fr': "Je lis l'AirGradient ONE sur votre réseau local. Les mesures ne quittent pas votre maison.",
        'en': 'I read the AirGradient ONE on your local network. The measurements never leave your home.',
    }[lang]


def _unclear(lang) -> str:
    return {
        'fr': "Je n'ai pas compris. Demandez par exemple : « Quelle est la qualité de l'air ? », "
              "« Y a-t-il des particules ? » ou « Faut-il aérer ? ».",
        'en': 'I did not understand. Ask for example: “How is the air?”, “Are there particles?” or '
              '“Should I open the windows?”.',
    }[lang]


def _spoken(text: str, lang: str) -> str:
    """The voice says 'dioxyde de carbone' instead of the letters and digit of CO2."""
    return text.replace('CO2', 'dioxyde de carbone' if lang == 'fr' else 'carbon dioxide')


def answer(text, metrics=None, lang=None, online=True, stale=False) -> dict:
    """One question in, one plain answer out. `text` and `say` carry no measurement."""
    intent, question_lang = classify(text, lang)
    state = assess(metrics, online=online, stale=stale)
    if intent == 'gas':
        # No reading can make a gas smell safe. Give the same instruction online, offline or stale.
        body = _GAS[question_lang]
        return {'ok': True, 'intent': 'gas', 'lang': question_lang, 'quality': 'unknown',
                'causes': [], 'missing': list(state['missing']), 'offline': state['offline'],
                'stale': state['stale'], 'text': body, 'say': _spoken(body, question_lang)}
    if state['offline'] and intent not in ('device', 'threshold', 'greeting', 'thanks', 'unclear'):
        if intent == 'stuffy':
            body = _STALE_STUFFY[question_lang] if state['stale'] else _CANNOT_STUFFY[question_lang]
        else:
            body = _STALE[question_lang] if state['stale'] else _CANNOT[question_lang]
    else:
        body = {
            'greeting': lambda: _greeting(question_lang),
            'thanks': lambda: _thanks(question_lang),
            'threshold': lambda: _threshold(question_lang),
            'device': lambda: _device(question_lang),
            'pm': lambda: _pm_answer(state, question_lang),
            'co2': lambda: _co2_answer(state, question_lang),
            'stuffy': lambda: _stuffy_answer(state, question_lang),
            'both': lambda: _quality_answer(state, question_lang),
            'action': lambda: _action_answer(state, question_lang),
            'why': lambda: _why_answer(state, question_lang),
            'health': lambda: _health_answer(state, question_lang),
            'status': lambda: _quality_answer(state, question_lang),
            'unclear': lambda: _unclear(question_lang),
        }.get(intent, lambda: _unclear(question_lang))()
        note = _missing_note(state, question_lang)
        if note and intent in ('status', 'both', 'stuffy', 'action', 'why', 'health'):
            body = body + ' ' + note
    return {
        'ok': True,
        'intent': intent,
        'lang': question_lang,
        'quality': state['quality'],
        'causes': list(state['causes']),
        'missing': list(state['missing']),
        'offline': state['offline'],
        'stale': state['stale'],
        'text': body,
        'say': _spoken(body, question_lang),
    }
