"""Conservative checks on the complete utterance, before fuzzy device matching."""
import re

from .voice_normalize import fold

# Match before stop-word removal. STT may omit apostrophes, punctuation and accents.
_NEGATIVE = re.compile(
    r"\b(?:ne|n|pas|jamais|aucun[e]?|rien|sans|ni|annuler?|non|not|never|no|cancel|"
    r"laisse tomber|oublie ca|tant pis|never ?mind|forget it|"
    r"don ?t|didn ?t|can ?t|won ?t|wouldn ?t|shouldn ?t|do not|avoid)\b")
_REPORT = re.compile(
    r"\b(?:j ai|jai|tu as|as tu|(?:il|elle) a|^on a|nous avons|vous avez|ils ont|elles ont|"
    r"hier|deja|disait|dit|demande de|racont\w*|citation|yesterday|already|said|told|asked|"
    r"turned|switched|opened|closed|locked|i did|i have|i ve|he did|she did)\b")
_REQUEST = r'(?:tu (?:peux|pourrais)|vous (?:pouvez|pourriez))'
_QUESTION = re.compile(
    rf"^(?:qui|quoi|quand|comment|pourquoi|faut il|est ce que (?!{_REQUEST} )|"
    r"la .+ est|les .+ sont|who|what|when|where|why|how|did|has|have|is|was|were|are|should)\b")


def non_order(text):
    words = fold(text)
    return bool(_NEGATIVE.search(words) or _REPORT.search(words) or _QUESTION.search(words))


def declined(lang):
    return ("Je n’ai rien lancé. Donne un ordre direct." if lang == 'fr'
            else "Nothing ran. Please give a direct command.")


_ACTION = re.compile(
    r'\b(?:allum\w*|alume|etei\w*|coupe\w*|ouvr\w*|ferm\w*|a?baiss\w*|descend\w*|'
    r'(?:re)?(?:monte|leve)\w*|verrouill\w*|'
    r'turn (?:on|off)|switch (?:on|off)|open|close|raise|lower|lock|power (?:on|off))\b')
_JOIN = re.compile(r'\b(?:et|puis|ensuite|ou|mais|and|then|or|but|also|ainsi que)\b')
_DELAY = re.compile(
    r'\b(?:si|demain|plus tard|ce soir|ce matin|cette nuit|apres|avant|dans \w+ (?:minutes?|secondes?|heures?)|'
    r'if|tomorrow|tonight|later|after|before|when|in \w+ (?:minutes?|seconds?|hours?)|'
    r'(?:a|at) \d+(?:h\d*)?|a midi|at noon|a minuit|at midnight)\b')


def one_order(lang):
    return ("Quel appareil et quelle action maintenant ? Donne un seul ordre."
            if lang == 'fr' else "Which device and action now? Give one order at a time.")


def needs_single_order(text):
    words = fold(text)
    actions = _ACTION.findall(words)
    if not actions:
        return bool(re.search(r'\b(?:turn|switch|power) .+ (?:on|off)\b', words)
                    and (_JOIN.search(words) or _DELAY.search(words)))
    if _JOIN.search(words) or _DELAY.search(words):
        return True
    # In "close the office lock", the final noun names the target. A second
    # imperative ("close the blinds lock the door") must still be rejected.
    if actions == ['close', 'lock'] and re.fullmatch(r'close (?:the|my) (?:\w+ )*lock', direct_words(text)):
        return False
    return len(actions) > 1


_POLITE = re.compile(
    r'\b(?:s il (?:te|vous) plait|s te plait|please|merci|svp|stp|euh|'
    r'tu peux|peux tu|pourrais tu|vous pouvez|pouvez vous|pourriez vous|'
    r'je voudrais|(?:can|could|would) you)\b')
_LEVEL = re.compile(r'\b(?:pour cent|percent|per cent|moitie|half|dim|luminosite|brightness)\b')
_ALL = re.compile(r'\b(?:tout|tous|toutes|all|every|everything)\b')
_ACCESS = re.compile(r'\b(?:deverrouill\w*|unlock\w*)\b|'
                     r'\b(?:ouvr\w*|open|raise|lift|(?:re)?(?:monte|leve)\w*)\b.*'
                     r'\b(?:garages?|portails?|portaux|portes?|doors?|gates?)\b')


def direct_words(text):
    """Repair only a small, unambiguous vocabulary. Never guess a room or number."""
    words = re.sub(r'^(?:s il (?:te|vous) plait|svp|stp|euh) ', '', fold(text))
    request = rf'^(?:(?:est ce que )?{_REQUEST}|peux tu|pourrais tu|pouvez vous|pourriez vous) '
    if re.match(request, words):
        words = re.sub(request, '', words)
        words = re.sub(r'^(?:m (?=allumer |eteindre |ouvrir )|me (?=fermer |couper |baisser |monter ))', '', words)
    words = ' '.join(_POLITE.sub(' ', words).split())
    # Only remove the speaker pronoun next to an imperative or at the end
    # of an English request. Keep every device and room qualifier intact.
    words = re.sub(r'^(allume|eteins|ouvre|ferme|coupe|monte|baisse) moi (?=la |le |les |l )', r'\1 ', words)
    if words.startswith(('turn ', 'switch ', 'power ', 'open ', 'close ', 'raise ', 'lower ')):
        words = words.removesuffix(' for me')
    # Strip immediate timing only at the boundaries of an otherwise complete order.
    words = re.sub(r'^(?:maintenant|right now|now) | (?:maintenant|right now|now)$', '', words)

    # Spoken topic first ("la lampe du bureau, allume-la"). Accept only
    # matching pronouns and carry the entire named target into the resolver.
    for pattern in (
        r'(la (?:lampe|lumiere|tele|television) (?:du|de la|de l) \w+(?: \w+){0,2}) (allume|eteins) la',
        r'(les (?:volets|stores) (?:du|de la|de l) \w+(?: \w+){0,2}) (ouvre|ferme|monte|baisse) les',
        r'(the \w+(?: \w+){0,2} (?:lamp|light|tv)) (turn|switch) it (on|off)',
        r'(the \w+(?: \w+){0,2} (?:blinds|shutters)) (open|close|raise|lower) them',
    ):
        topic = re.fullmatch(pattern, words)
        if topic:
            target, verb, *particle = topic.groups()
            words = ' '.join([verb, *particle, target])
            break

    # Move a single explicit room next to a bare device noun. Never drop a
    # second qualifier or turn an arbitrary sentence into an imperative.
    room_first = re.fullmatch(
        r'(?:dans le|dans la|au|in the) ([a-z0-9]+(?: [a-z0-9]+){0,2}) '
        r'(allume|eteins|ouvre|ferme|monte|baisse|(?:switch|turn) (?:on|off)|open|close) '
        r'(?:la |le |les |the )?(lampe|lumiere|tele|volets?|stores?|lamp|light|tv|blinds?)', words)
    if room_first:
        room, verb, noun = room_first.groups()
        words = f'{verb} {noun} {room}'
    # English particles may follow the complete object. Require one particle.
    split = re.fullmatch(r'(turn|switch|power) (.+) (on|off)', words)
    if split and not re.search(r'\b(?:on|off|and|or|then)\b', split[2]):
        words = f'{split[1]} {split[3]} {split[2]}'
    words = re.sub(r'^alume\b', 'allume', words)
    return re.sub(r'\blanpe\b', 'lampe', words)


def screen(text, lang):
    """A refusal or question must take priority over a substring that looks actionable."""
    words = fold(text)
    if non_order(text):
        return 'unsupported', declined(lang)
    if _ACCESS.search(words):
        return 'unsupported', ("Je ne peux pas ouvrir ou déverrouiller cet accès."
                               if lang == 'fr' else "I can't open or unlock that entrance.")
    if needs_single_order(text) or (_ACTION.search(words) and _ALL.search(words)):
        return 'needs_clarification', one_order(lang)
    if ('%' in text or _LEVEL.search(words) or
            re.search(r'\b(?:monte|baisse|raise|lower)\b.*\b(?:lampe|lumiere|lamp|light)\b', words)):
        return 'needs_clarification', (
            "Aucun réglage appliqué. Veux-tu allumer ou éteindre un appareil ?"
            if lang == 'fr' else "No level applied. Do you want to switch a device on or off?")
    return None
