"""Conservative agreement checks for noisy Companion microphone orders.

A spelling match only allows a third local decode with generic nouns.
Only an actual reading repeated by that decode can pass this extra check.
"""
import re
from collections import Counter

from . import voice_orders
from .voice_normalize import fold


_FRENCH = ('lampe', 'télé', 'volets', 'lumière', 'télévision', 'stores')
_ENGLISH = ('lamp', 'TV', 'blinds', 'light', 'television', 'shutters')


def _french(words):
    # Limit device homophones to the noun immediately before a room.
    words = re.sub(r'\bla (?:langue|lente) (?=du |de la |de l )', 'la lampe ', words)
    words = re.sub(r'\bla lignere (?=du |de la |de l )', 'la lumiere ', words)
    words = re.sub(r'\b(?:les voles|l evolee) (?=du |de la |de l )', 'les volets ', words)
    words = re.sub(r'^allure (?=la (?:lampe|tele) )', 'allume ', words)
    words = re.sub(r'^etant (?=eux etant la )', 'eteins ', words)
    words = re.sub(r'^(eteins eux )?etant (?=la )', r'\1eteins ', words)
    words = re.sub(r'^mais (?=(?:la .+ (?:en marche|en route|a l arret)$|'
                   r'(?:en marche|en route|a l arret) la ))', 'mets ', words)
    # A restart must repeat the same verb without an intervening object.
    words = re.sub(r'^(allume|eteins|ouvre|ferme)s? le \1 ', r'\1 ', words)
    words = re.sub(r' (?:peut|peux) tu les tindre$', ' peut tu l eteindre', words)
    words = re.sub(r'\bm ?ouvrir les volets ', 'ouvrir les volets ', words)
    words = re.sub(r'\ballumes (?=la lampe )', 'allume ', words)
    return re.sub(r' matenant$', ' maintenant', words)


def _english(words):
    words = re.sub(r'^(?:please )?(?:turn|switch) the life (?=(?:on|off) in the )',
                   lambda m: m[0].replace(' life ', ' light '), words)
    return re.sub(r'\b(open|close) the (\w+(?: \w+){0,2}) (?:lines|blind)$', r'\1 the \2 blinds', words)


def vocabulary(heard, plain, lang, names):
    """Match the whole utterance, including the room. Never discard unknown words."""
    if lang not in ('fr', 'en') or not plain or max(len(plain), len(heard)) > 240:
        return ()
    a, b = fold(heard), fold(plain)
    if (voice_orders.screen(heard, lang) or voice_orders.non_order(plain)
            or re.search(r'[\d%°]', plain + heard) or voice_orders._DELAY.search(b)):
        return ()
    # A word that appears in any actual label or alias may be meaningful.
    removed = Counter(b.split()) - Counter(a.split())
    if not removed or any(removed.keys() & set(fold(n).split()) for n in names):
        return ()
    if lang == 'en':
        if not re.search(r'\bthe (?:\w+ ){1,3}(?:lamp|light|blinds)\b|\bin the \w+', a):
            return ()
        return _ENGLISH if _english(b) == a else ()
    if not re.search(r'\b(?:lampe|tele|lumiere|volets) (?:du|de la|de l) \w+', a):
        return ()
    if _french(b) != _french(a):
        return ()
    # Rotate the example verbs for state phrases and cover requests.
    if b.startswith('mais ') or 'les voles' in b:
        return ('volets', 'lampe', 'télé', 'lumière')
    return _FRENCH


def unclear_start(heard, lang, names):
    """Check a broken start or decoder loop. The result can only compare two new readings."""
    if len(heard) > 240 or re.search(r'[\d%°]', heard) or voice_orders.non_order(heard):
        return None
    words = fold(heard)
    if lang == 'fr':
        restart = re.fullmatch(
            r'(allume|eteins) (?:peut \1|l alume) (la (?:tele|lampe|lumiere) (?:du|de la|de l) \w+)', words)
        if restart and (' l alume ' not in words or restart[1] == 'allume'):
            candidate = f'{restart[1]} {restart[2]}'
            nouns = _FRENCH
        elif re.fullmatch(r'mais (?:en route|en marche|a l arret) la (?:lumiere|lampe|tele) '
                          r'(?:du|de la|de l) \w+', words):
            # Neither a repeated "mais" nor a statement about a device is enough.
            candidate = 'mets ' + words.removeprefix('mais ')
            nouns = ('volets', 'lampe', 'télé', 'lumière')
        else:
            return None
        removed = (Counter(words.split()) - Counter(candidate.split())).keys()
        if any(removed & set(fold(n).split()) for n in names):
            return None
    elif lang == 'en':
        # Only complete, identical sentences qualify. A partial tail might
        # be a cancellation, and two sentences might be intentional.
        parts = heard.strip().removesuffix('.').split('. ')
        if len(parts) < 3 or len(set(parts)) != 1:
            return None
        candidate = fold(parts[0])
        if not re.fullmatch(r'(?:switch|turn) (?:on|off) the (?:\w+ ){1,2}(?:tv|television|lamp|light)', candidate):
            return None
        nouns = _ENGLISH
    else:
        return None
    if voice_orders.screen(candidate, lang) or voice_orders._DELAY.search(candidate):
        return None
    return candidate, nouns


def matches_start(candidate, reading, lang):
    """For an English loop both checks must hear the same restarted verb."""
    if lang == 'en':
        verb = candidate.partition(' the ')[0]
        return any(fold(reading) == f'{verb} {filler}{candidate}' for filler in ('', 'um ', 'uh '))
    return voice_orders._request_words(reading) == candidate


def missing_location_preposition(words):
    return re.fullmatch(r'please turn the light (on|off) the \w+(?: \w+)?', words)


def unprompted_check(heard, lang, audio):
    """Specify what both other readings must say. Never send this pattern to a parser."""
    from .voice_signal import faster_audio, lead_in
    if len(heard) > 240:
        return None
    a = fold(heard)
    room = r'(?:du|de la|de l) \w+(?: \w+){0,2}'
    if lang == 'fr':
        nouns = _FRENCH
        if re.fullmatch(rf'est ce que tu peux me mettre la tele {room} a la re', a):
            candidate = a.removesuffix('a la re') + 'a l arret'
        elif re.fullmatch(rf'mets dans route la (?:lumiere|lampe|tele) {room}', a):
            candidate = a.replace('mets dans route ', 'mets en route ', 1)
            nouns = ('volets', 'lampe', 'télé', 'lumière')
        elif re.fullmatch(rf'faudrez vous mettre en marche la (?:lampe|lumiere) {room}', a):
            candidate = a.replace('faudrez vous ', 'vous pouvez vous ', 1)
            audio = lead_in(audio, 500)
        elif re.fullmatch(rf'petit mettre la (?:lumiere|lampe) {room} en marche', a):
            candidate = a.replace('petit ', 'peut tu ', 1)
            audio = faster_audio(audio, 1.05)
        elif re.fullmatch(rf'(?:beutu|vetue) bien allumee? la (?:lumiere|lampe) {room}', a):
            candidate = re.sub(r'^\w+ bien allumee? ', 'veux tu bien allumer ', a)
            if a.startswith('vetue '):
                nouns = ('volets', 'lampe', 'télé', 'lumière')
                audio = faster_audio(audio, 1.08)
        elif re.fullmatch(rf'est ce que vous pourriez mouvrir les volets {room}', a):
            candidate = a.replace(' mouvrir ', ' m ouvrir ', 1)
        elif re.fullmatch(rf'veux tu bien allumer l alumniere {room}', a):
            candidate = a.replace(' l alumniere ', ' la lumiere ', 1)
        elif re.fullmatch(rf'(allume|eteins) eux la (?:tele|lampe|lumiere) {room}', a):
            candidate = re.sub(r'^(\w+) eux ', r'\1 eux \1 ', a)
            audio = lead_in(audio, 150)
        else:
            return None
    elif lang == 'en':
        nouns = _ENGLISH
        if location := missing_location_preposition(a):
            candidate = a.replace(f' {location[1]} the ', f' {location[1]} in the ', 1)
            audio = faster_audio(audio, 1.08)
        elif re.fullmatch(r'(?:please )?(?:turn|switch) the live (?:on|off) in the \w+(?: \w+){0,2}', a):
            candidate = a.replace(' the live ', ' the light ', 1)
        elif re.fullmatch(r'(?:turn|switch) (on|off) the (?:\w+ ){1,3}(?:lamp|light|tv|television) \1 please', a):
            candidate = re.sub(r'^(turn|switch) (on|off) ', r'\1 ', a)
        else:
            return None
    else:
        return None
    return candidate, audio, nouns


def matches_unprompted(heard, plain, candidate, names):
    """Compare every word, including the room. Never discard a possible alias."""
    if not plain or len(plain) > 240 or re.search(r'[\d%°]', heard + plain):
        return False
    a, b = fold(heard), fold(plain)
    if a.startswith('mets dans route ') and b.startswith('met en route '):
        b = 'mets ' + b.removeprefix('met ')
    if candidate != b or voice_orders._DELAY.search(a) or voice_orders._DELAY.search(b):
        return False
    changed = (Counter(a.split()) - Counter(b.split())).keys()
    if location := missing_location_preposition(a):
        changed = changed | {location[1]}
    if ' eux ' in a:
        changed = changed | {'eux'}
    return not any(changed & set(fold(n).split()) for n in names)


def same_request(heard, third, lang, *, exact=False):
    """The third voice must repeat every word, apart from silent French variants."""
    def words(text):
        text = fold(text)
        if lang == 'fr' and exact and text.startswith('met en route la '):
            text = 'mets ' + text.removeprefix('met ')
        if lang == 'fr' and not exact:
            text = re.sub(r'\ballumes (?=la lampe )', 'allume ', text)
            text = re.sub(r'\bm ouvrir les volets ', 'ouvrir les volets ', text)
        return text

    return words(heard) == words(third)
