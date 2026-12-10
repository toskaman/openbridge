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
                     'air sain respire respirer bebe enfant'.split())
EN_WORDS = frozenset('the is are what how should do does there my room window windows open air particles smoke '
                     'safe baby child can i you your thanks hello hi please tell me isnt it'.split())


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


def classify(text: str, hint=None) -> tuple:
    """(intent, lang) for one question. The intent names what the owner wants to know."""
    if not isinstance(text, str) or not text.strip():
        return 'unclear', detect_lang('', hint)
    lang = detect_lang(text, hint)
    norm = _norm(text)
    tokens = norm.split()
    exact = set(tokens)

    if _has(tokens, ('bonjour', 'salut', 'hello', 'coucou')) and len(tokens) <= 5:
        return 'greeting', lang
    if _has(tokens, ('merci', 'thanks', 'thank')) and len(tokens) <= 6:
        return 'thanks', lang
    if _has(tokens, ('pourquoi', 'why')):
        return 'why', lang
    if _has(tokens, ('seuil', 'limite', 'threshold', 'limits')):
        return 'threshold', lang
    if _has(tokens, ('capteur', 'sonde', 'airgradient', 'sensor', 'device', 'appareil', 'mesure', 'measure',
                     'donnee', 'data', 'source')):
        return 'device', lang
    if _has(tokens, ('bebe', 'baby', 'enfant', 'child', 'asthme', 'asthma', 'sante', 'health', 'malade', 'sick')):
        return 'health', lang

    pm = _has(tokens, ('particul', 'poussier', 'fum', 'vap', 'smoke', 'dust', 'particle', 'vape'))
    co2 = 'co2' in exact or _has(tokens, ('dioxyd', 'carbone', 'carbon'))
    if pm and co2:
        return 'both', lang
    if co2:
        return 'co2', lang
    if pm:
        return 'pm', lang
    # 'do' and 'does' are whole words only: a prefix would catch "dormir" and "dog".
    if exact & {'do', 'does'} or _has(tokens, ('aerer', 'aere', 'aeration', 'ventil', 'ouvrir', 'ouvre', 'open',
                                               'window', 'fenetr', 'faire', 'faut', 'should', 'conseil', 'advice',
                                               'action', 'ameliorer', 'improve')):
        return 'action', lang
    if _has(tokens, ('qualit', 'quality', 'respir', 'breathe', 'sain', 'healthy', 'dangereu', 'dangerous')) or \
            exact & {'air', 'bon', 'bonne', 'mauvais', 'mauvaise', 'moyen', 'moyenne', 'ok', 'safe', 'good', 'bad'}:
        return 'status', lang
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
_NO_PM = {
    'fr': "Je ne vois pas la mesure des particules fines. Je ne peux pas dire s'il y en a.",
    'en': 'I cannot see the particle measurement. I cannot say if there are any.',
}
_NO_CO2 = {
    'fr': "Je ne vois pas la mesure du CO2. Je ne peux pas dire s'il y en a trop.",
    'en': 'I cannot see the CO2 measurement. I cannot say if there is too much.',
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
            'fr': "Non, je ne vois pas de particules fines dans l'air. De ce côté, l'air est bon.",
            'en': 'No, I do not see fine particles in the air. On that side, the air is good.',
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
    if state['offline'] and intent not in ('device', 'threshold', 'greeting', 'thanks', 'unclear'):
        body = _STALE[question_lang] if state['stale'] else _CANNOT[question_lang]
    else:
        body = {
            'greeting': lambda: _greeting(question_lang),
            'thanks': lambda: _thanks(question_lang),
            'threshold': lambda: _threshold(question_lang),
            'device': lambda: _device(question_lang),
            'pm': lambda: _pm_answer(state, question_lang),
            'co2': lambda: _co2_answer(state, question_lang),
            'both': lambda: _quality_answer(state, question_lang),
            'action': lambda: _action_answer(state, question_lang),
            'why': lambda: _why_answer(state, question_lang),
            'health': lambda: _health_answer(state, question_lang),
            'status': lambda: _quality_answer(state, question_lang),
            'unclear': lambda: _unclear(question_lang),
        }.get(intent, lambda: _unclear(question_lang))()
        note = _missing_note(state, question_lang)
        if note and intent in ('status', 'both', 'action', 'why', 'health'):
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
