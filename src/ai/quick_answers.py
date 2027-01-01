"""Answers that need no model and no network: the time, the date and simple arithmetic, in French and English.

Every pattern must match the complete sentence. An order, a place ("à Tokyo") or a delay never matches, so this
can run before the order parser without hiding anything from it. Nothing here touches a device."""
import re
from datetime import datetime

from .voice_normalize import fold

_FR_ASK = (r'(?:s il (?:te|vous) plait )?(?:(?:peux tu|tu peux|pouvez vous|vous pouvez) (?:me )?(?:dire|donner) |'
           r'(?:dis|dites|donne|donnez) moi )?')
_FR_END = r'(?: (?:maintenant|actuellement|la|aujourd hui))?(?: (?:s il (?:te|vous) plait|stp|svp))?'
_EN_ASK = r'(?:please )?(?:(?:can|could) you (?:please )?tell me |tell me |do you know )?'
_EN_END = r'(?: (?:now|right now|today|currently))?(?: please)?'

_TIME = {
    'fr': re.compile(_FR_ASK + r'(?:(?:il est )?quelle heure(?: (?:est il|il est|est ce|il est exactement))?|l heure(?: qu il est)?)'
                     + _FR_END),
    'en': re.compile(_EN_ASK + r'(?:what time (?:is it|it is)|what s the time|what is the time|the time|what the time is)'
                     + _EN_END),
}
_DATE = {
    'fr': re.compile(_FR_ASK + r'(?:quel jour (?:sommes nous|on est|est on|nous sommes|est ce)|(?:on est|nous sommes) quel jour|'
                     r'on est le combien|quelle (?:est la )?date(?: (?:sommes nous|on est|est on))?|la date(?: du jour)?)'
                     + _FR_END),
    'en': re.compile(_EN_ASK + r'(?:what (?:day|date) (?:is it|it is|is today)|what s the date|what is the date|the date|'
                     r'what s today s date|what is today s date)' + _EN_END),
}
_DAYS = {'fr': ('lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche'),
         'en': ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')}
_MONTHS = {'fr': ('janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre',
                  'novembre', 'décembre'),
           'en': ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
                  'November', 'December')}
_NUM = r'\d{1,12}(?:[.,]\d{1,6})?'
_OP = r'(?:\+|-|\*|/|x|×|÷|fois|plus|moins|divisé par|divise par|multiplié par|multiplie par|times|minus|divided by)'
_SUM = re.compile(r'(?:(?:combien (?:font|fait|vaut)|ça fait combien|calcule|calculate|compute|what is|what\'s|how much is)\s+)?'
                  rf'({_NUM}(?:\s*{_OP}\s*{_NUM}){{1,6}})')


def clock(text, now=None):
    """The PC's local time or date when the whole sentence asks for it, else None."""
    words = fold(text)
    for lang in ('fr', 'en'):
        if _TIME[lang].fullmatch(words):
            t = now or datetime.now()
            return f'Il est {t.hour} h {t.minute:02d}.' if lang == 'fr' else f'It is {t.hour}:{t.minute:02d}.'
        if _DATE[lang].fullmatch(words):
            t = now or datetime.now()
            day, month = _DAYS[lang][t.weekday()], _MONTHS[lang][t.month - 1]
            if lang == 'fr':
                return f"Nous sommes {day} {'1er' if t.day == 1 else t.day} {month} {t.year}."
            return f'It is {day}, {t.day} {month} {t.year}.'
    return None


def arithmetic(text):
    """The result of a written sum such as "combien font 12 fois 8 ?", else None."""
    found = _SUM.fullmatch(re.sub(r'\s+', ' ', str(text or '').lower().replace('’', "'")).strip(' ?.!='))
    if found is None:
        return None
    from .oracle import _try_math
    expr = re.sub(r'(?<=\d),(?=\d)', '.', found.group(1)).replace('×', '*').replace('÷', '/')
    result = _try_math(re.sub(r'(?<=[\d ])x(?=[\d ])', '*', expr))
    return None if result is None else f'= {result}'


def answer(text, now=None):
    return clock(text, now) or arithmetic(text)


_NO_MODEL = ('all local tiers failed', 'no local command model is running', 'no registered skill matches',
             'No registered skill matches')


def plain_failure(reason, lang):
    """A sentence the owner can read in place of the router's internal reason, else the reason unchanged."""
    if not str(reason or '').startswith(_NO_MODEL):
        return reason
    if lang == 'fr':
        return "Rien de lancé : je n’ai pas reconnu d’ordre. Je ne sais pas répondre à cette question depuis ce PC."
    return "Nothing ran: I did not recognise an order. I can't answer that question from this PC."
