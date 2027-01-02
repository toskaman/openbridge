"""Conservative checks on the complete utterance, before fuzzy device matching."""
import re

from .voice_normalize import SETTING_NOUN, fold

# Match before stop-word removal. STT may omit apostrophes, punctuation and accents.
_NEGATIVE = re.compile(
    r"\b(?:ne|n|pas|jamais|aucun[e]?|rien|sans(?! fils?\b)|ni|annuler?|non|not|never|no|cancel|"
    r"laisse tomber|oublie ca|tant pis|never ?mind|forget it|scratch that|without|"
    r"n(?:allum|ouvr|activ|etei)\w*|dont(?:turn|switch|open|close|start|stop)\w*|"
    r"don ?t|didn ?t|can ?t|won ?t|wouldn ?t|shouldn ?t|do not|avoid)\b")
_REPORT = re.compile(
    r"\b(?:j ai|jai|tu as|as tu|(?:il|elle) a|^on a|nous avons|vous avez|ils ont|elles ont|"
    r"hier|deja|disait|dit|demande de|racont\w*|citation|yesterday|already|said|told|asked|"
    r"turned|switched|opened|closed|locked|i did|i have|i ve|he did|she did)\b")
_REQUEST = r'(?:tu (?:peux|pourrais|veux bien)|vous (?:pouvez|pourriez|voulez bien))'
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
    r'\b(?:r?allum\w*|alumer?|allule|alime|mets?|mettre|touvre|etei\w*|coupe\w*|ouvr\w*|ferm\w*|a?baiss\w*|descend\w*|'
    r'(?:re)?(?:monte|leve)\w*|verrouill\w*|'
    r'turn (?:on|off)|switch (?:on|off)|shut|turning|switching|opening|closing|'
    r'open|close|raise|lower|lock|power (?:on|off))\b')
_JOIN = re.compile(r'\b(?:et|puis|ensuite|ou|mais|and|then|or|but|also|ainsi que)\b')
_DELAY = re.compile(
    r'\b(?:quand|lorsque|des que|aussitot que|une fois que?|jusqu\w*|pendant|tous les|toutes les (?:heures|nuits|semaines)|'
    r'chaque (?:jour|matin|soir|nuit|semaine|heure)|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|week ?end|'
    r'until|once|while|whenever|as soon as|during|every (?:day|morning|evening|night|week|hour)|'
    r'(?:mon|tues|wednes|thurs|fri|satur|sun)days?|'
    r'si|demain|plus tard|ce soir|ce matin|cette nuit|apres|avant|dans (?:\w+ ){1,4}(?:minutes?|secondes?|heures?)|'
    r'if|tomorrow|tonight|later|after|before|when|in (?:\w+ ){1,4}(?:minutes?|seconds?|hours?)|'
    r'(?:a|at|vers) (?:\w+ ){1,4}(?:heures?|o ?clock|[ap] ?m)|'
    r'(?:a|at|vers|around) \d+(?:h\d*)?|a midi|at noon|a minuit|at midnight)\b')
# "vingt et un" is one number. Anything else after "et" can be a second order.
_ONE_NUMBER = re.compile(
    r'\b(vingt|trente|quarante|cinquante|soixante) et (?=(?:un|onze)(?:$| (?:degres?|pour ?cent|s il|stp|svp|merci|dans|sur)\b))')
# "mets le volume à 20" sets a level. Any hour marker or on/off wording keeps "à 20" a time.
_SET = re.compile(r'\b(?:mets?|mettre|regle[rz]?|monte[rz]?|baisse[rz]?|augmente[rz]?|diminue[rz]?|set|put|raise|lower)\b')
_CLOCK = re.compile(
    r'\b(?:\d+ ?h(?:\d+)?|heures?|hours?|minutes?|secondes?|seconds?|o ?clock|[ap] ?m|matin|soir|nuit|midi|minuit|'
    r'morning|afternoon|evening|night|noon|midnight|en marche|en route|a l arret|a fond|on|off)\b')
_SETTING = re.compile(
    r'\b(?:a|at) (?:\d+(?: \d)? (?:degres?|degrees?|c(?! est\b)|celsius)|(?:[1-9]\d|100)(?! ?\d))\b')
_VOLUME = re.compile(r'\b(?:volume|le son)\b')


def _without_setting(words):
    """Drop the one level that a volume or heating order sets, so it is not read as a time."""
    words = _ONE_NUMBER.sub(r'\1 ', words)
    if _SET.search(words) and re.search(rf'\b{SETTING_NOUN}\b', words) and not _CLOCK.search(words):
        words, found = _SETTING.subn(' ', words, count=1)
        # A single digit is a level for the volume only: "chauffage à 8" may be a time.
        if not found and _VOLUME.search(words):
            words = re.sub(r'\b(?:a|at) \d$', '', words)
    return words


def one_order(lang):
    return ("Quel appareil et quelle action maintenant ? Donne un seul ordre."
            if lang == 'fr' else "Which device and action now? Give one order at a time.")


def _polite_spelling(text):
    # Only the complete polite phrase at the start is exempt from the
    # conditional "si" guard. Keep any later condition intact.
    return re.sub(r'^si il (?=(?:te|vous) plait )', 's il ', fold(text))


_START_VERB = r'(?:allumes?|etein[st]|ouvres?|fermes?|open|close|(?:turn|switch)(?: on| off)?)'
_RESTART = re.compile(
    rf'((?:s il (?:te|vous) plait |please )?)({_START_VERB}) '
    rf'(?:(euh|heu|uh|um|e|eux|a) )?({_START_VERB}) (.+)')
_SPOKEN_VERB = {'eteint': 'eteins', 'ouvres': 'ouvre', 'fermes': 'ferme', 'allumes': 'allume'}


def _request_words(text):
    """Collapse one repeated start only when neither start names a second object."""
    words = _polite_spelling(text)
    restart = _RESTART.fullmatch(words)
    if not restart:
        return words
    prefix, first, filler, second, target = restart.groups()
    # Whisper can render a hesitation as a single vowel. Limit each
    # spelling to its observed language and keep numbers such as "un".
    verb = _SPOKEN_VERB.get(first, first)
    if filler in ('e', 'eux') and verb not in ('allume', 'eteins', 'ouvre', 'ferme'):
        return words
    if filler == 'a' and first not in ('switch off', 'switch on'):
        return words
    # Ignore silent inflections only at the two verb positions.
    if verb != _SPOKEN_VERB.get(second, second):
        return words
    if verb in ('allume', 'eteins'):
        pattern = r'la (?:lampe|lumiere|tele|telee|tellee|television) (?:du|de la|de l) \w+(?: \w+){0,2}'
    elif verb in ('ouvre', 'ferme'):
        pattern = r'les (?:volets|stores) (?:du|de la|de l) \w+(?: \w+){0,2}'
    elif verb in ('open', 'close'):
        pattern = r'the (?:\w+ ){1,3}(?:blinds|shutters)'
    else:
        pattern = r'the (?:\w+ ){1,3}(?:lamp|light|tv|television)'
        if verb in ('turn', 'switch'):
            pattern += r' (?:on|off)'
    if not re.fullmatch(pattern, target):
        return words
    return f'{prefix}{verb} {target}'


def needs_single_order(text):
    words = _without_setting(_request_words(text))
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
_ACCESS = re.compile(r'\b(?:deverrouill\w*|demerouill\w*|unlock\w*)\b|'
                     r'\b(?:ouvr\w*|open(?:ing)?|raise|lift|(?:re)?(?:monte|leve)\w*)\b.*'
                     r'\b(?:garages?|portails?|portaux|portes?|doors?|gates?)\b')


# The resolver checks whether a literal alias includes a replaced word.
NOUN_REPAIRS = {'lanpe': 'lampe', 'telee': 'tele', 'tellee': 'tele'}
_UNCERTAIN_STATE = re.compile(
    r'\b(?:'
    r'^mais (?:en \w+ )?la (?:lumiere|lampe|tele) (?:du|de la|de l) |'
    r'^pour etudier (?:mettre |en route )|'
    r'(?:mais|maitre) (?:la .+ (?:en marche|en route|a l arret)|(?:en marche|en route|a l arret) la .+)|'
    r'(?:mets?|mettre) (?:en marche |en route |a l arret )?la langue|'
    r'(?:mets?|mettre) la .+ en arche|'
    r'(?:turn|switch|shut) the (?:light|lamp|tv|television) (?:back )?(?:on|off) any \w+)\b')
_UNCERTAIN = re.compile(
    r'\b(?:(?:etant|etat) (?:a )?(?:la|le|les|l)|(?:montre[rz]?|montrent|mentre|contre|entre) les (?:volets|stores)|'
    r'(?:mourir|faire) les (?:volets|stores)|j aimerais que tu values la (?:lampe|lumiere|tele)|'
    r'toujours les (?:volets|stores)|etendre la (?:tele|lampe|lumiere)|'
    r'(?:open|close|raise|lower) (?:the )?(?:\w+ ){0,3}lines|'
    r'allum\w* (?:la langue|la lente|l alente))\b')


def _english_order(words):
    """Normalize particles only next to the named appliance, never inside a room."""
    appliance = r'(?:the |my )?(?:\w+ ){0,3}(?:lamp|light|tv|television)'
    located = re.fullmatch(
        r'(turn|switch|shut) (the (?:lamp|light|tv|television)) (?:back )?(on|off) '
        r'(in the \w+(?: \w+){0,2})', words)
    if located:
        verb, noun, state, room = located.groups()
        if verb != 'shut' or state == 'off':
            return f'turn {state} {noun} {room}'
    shut = re.fullmatch(rf'shut (?:off ({appliance})|({appliance}) off)', words)
    if shut:
        return 'turn off ' + (shut[1] or shut[2])
    back = re.fullmatch(rf'(turn|switch) ({appliance}) back (on|off)', words)
    if back:
        return f'{back[1]} {back[2]} {back[3]}'
    return re.sub(r'^open up (?=(?:the |my )?(?:\w+ ){0,3}(?:blinds|shutters)$)', 'open ', words)


def _french_request(text):
    """Unwrap complete French requests without dropping device or room qualifiers."""
    # A liaison can attach the final t of "plaît" to "ouvre". Require the
    # whole polite prefix and named blinds, never a generic opening request.
    words = re.sub(
        r'^s il (?:te|vous) plait t ?ouvre (?=les (?:volets|stores) (?:du|de la|de l) \w+(?: \w+){0,2}$)',
        'ouvre ', _request_words(text))
    words = re.sub(r'^(?:s il (?:te|vous) plait|svp|stp|euh) ', '', words)
    # Whisper sometimes misspells the inversion. Require an infinitive
    # and keep the complete target, timing and any cancellation.
    words = re.sub(r'^peu tu (?=ouvrir |fermer |allumer |eteindre |mettre )', 'peux tu ', words)
    words = re.sub(r'^pourriez tu (?=ouvrir |fermer |allumer |eteindre |mettre )', 'pourrais tu ', words)
    # Speech can repeat the subject across an inversion ("vous, voulez-vous").
    inverted = (r'(?:peu[xt] tu|pourrai[st] tu|pouvez vous|pourriez vous|'
                r'(?:tu )?veu[xt] tu bien|(?:vous )?voulez vous bien)')
    request = rf'^(?:(?:est ce que )?{_REQUEST}|{inverted}) '
    if re.match(request, words):
        words = re.sub(r'^vous (pouvez|pourriez) vous (?=mettre )', r'vous \1 ', words)
        words = re.sub(request, '', words)
        words = re.sub(r'^bien (?=allumer |eteindre |ouvrir |fermer |monter |descendre )', '', words)
        words = re.sub(
            r'^(?:m (?=allumer |eteindre |ouvrir )|me (?=fermer |couper |baisser |(?:re)?monter |descendre ))',
            '', words)
        # An infinitive needs an explicit request. Leave bare "mettre"
        # and unrelated devices such as computers outside this grammar.
        words = re.sub(r'^(?:me )?mettre (?=(?:(?:en marche|en route|a l arret) )?'
                       r'la (?:lampe|lumiere|tele|telee|tellee|television) (?:du|de la|de l) )', 'mets ', words)
    # Keep the explicit appliance and room in a topic-first question. Do
    # not drop a leading object if the speaker names a second one.
    topic = re.fullmatch(
        r'(la (?:lampe|lumiere|tele|telee|tellee|television) (?:du|de la|de l) \w+(?: \w+){0,2}) '
        rf'{inverted} l (allumer|alumer|eteindre)(?: s il (?:te|vous) plait)?', words)
    if topic:
        verb = 'eteindre' if topic[2] == 'eteindre' else 'allumer'
        return f'{verb} {topic[1]}'
    wish = re.fullmatch(
        r'j aimerais que tu ((?:allumes?|eteignes?) la (?:lampe|lumiere|tele|television)|'
        r'rallumes? la (?:lampe|lumiere)|(?:fermes?|ouvres?) les (?:volets|stores)) '
        r'((?:du|de la|de l) \w+(?: \w+){0,2})', words)
    if wish:
        request = re.sub(r'^rallumes? ', 'allume ', f'{wish[1]} {wish[2]}')
        return re.sub(r'^eteignes? ', 'eteins ', request)
    return words


def direct_words(text):
    """Repair only a small, unambiguous vocabulary. Never guess a room or number."""
    words = _french_request(text)
    polite = re.match(r'^would you mind (turning|switching|opening|closing) ', words)
    if polite:
        verb = {'turning': 'turn', 'switching': 'switch', 'opening': 'open', 'closing': 'close'}
        words = verb[polite[1]] + ' ' + words[polite.end():]
    words = ' '.join(_POLITE.sub(' ', words).split())
    # Only remove the speaker pronoun next to an imperative or at the end
    # of an English request. Keep every device and room qualifier intact.
    words = re.sub(r'^(allume|eteins|ouvre|ferme|coupe|monte|baisse) moi (?=la |le |les |l )', r'\1 ', words)
    if words.startswith(('turn ', 'switch ', 'power ', 'open ', 'close ', 'raise ', 'lower ')):
        words = words.removesuffix(' for me')
    # Strip immediate timing only at the boundaries of an otherwise complete order.
    words = re.sub(r'^(?:maintenant|right now|now) | (?:maintenant|right now|now)$', '', words)

    appliance = r'la (?:lampe|lumiere|tele|telee|tellee|television) (?:du|de la|de l) \w+(?: \w+){0,2}'
    state = r'(en marche|en route|a l arret)'
    after = re.fullmatch(rf'mets? ({appliance}) {state}', words)
    before = re.fullmatch(rf'mets? {state} ({appliance})', words)
    if after or before:
        target, setting = after.groups() if after else (before[2], before[1])
        words = ('eteins ' if setting == 'a l arret' else 'allume ') + target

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
    words = _english_order(words)
    # English particles may follow the complete object. Require one particle.
    split = re.fullmatch(r'(turn|switch|power) (.+) (on|off)', words)
    if split and not re.search(r'\b(?:on|off|and|or|then)\b', split[2]):
        words = f'{split[1]} {split[3]} {split[2]}'
    words = re.sub(r'^alume\b', 'allume', words)
    # Only repair nonwords with a singular light and an explicit room.
    words = re.sub(r'^(?:allule|alime) (?=la (?:lampe|lumiere) (?:du|de la|de l) \w+(?: \w+){0,2}$)',
                   'allume ', words)
    # Restrict substitutions to the device noun. Room names stay literal.
    noun = re.match(r'^(?:allum\w*|etei\w*|coupe\w*) (?:la )?(\w+)\b', words)
    if noun and noun[1] in NOUN_REPAIRS:
        words = words[:noun.start(1)] + NOUN_REPAIRS[noun[1]] + words[noun.end(1):]
    return words


def only_a_level(text):
    """True when nothing in the words is doubtful: screen() stopped only on a level or on the number of actions."""
    words = fold(text)
    return not (non_order(text) or _ACCESS.search(words) or _UNCERTAIN_STATE.search(words) or _UNCERTAIN.search(words)
                or re.search(r'\b(?:attends?|attendez|wait|hold on)\b', words))


def screen(text, lang):
    """A refusal or question must take priority over a substring that looks actionable."""
    words = fold(text)
    if non_order(text):
        return 'unsupported', declined(lang)
    if _ACCESS.search(words):
        return 'unsupported', ("Je ne peux pas ouvrir ou déverrouiller cet accès."
                               if lang == 'fr' else "I can't open or unlock that entrance.")
    # A pause also retires the previous selection in command_drain. A later
    # room name alone must never resume the interrupted order.
    if re.search(r'\b(?:attends?|attendez|wait|hold on)\b', words):
        return 'needs_clarification', one_order(lang)
    if lang == 'en' and re.search(r'\b(?:turn|switch|shut|power)\b.*\bany\b', words):
        return 'needs_clarification', (
            "Nothing ran. Repeat the whole order with the action first, then the exact room name and device.")
    if _UNCERTAIN_STATE.search(words):
        return 'needs_clarification', (
            "Rien de lancé. Peux-tu répéter avec « allume » ou « éteins », l’appareil et la pièce ?"
            if lang == 'fr' else "Nothing ran. Could you repeat the action, device and exact room name?")
    if _UNCERTAIN.search(words) or needs_single_order(text) or (_ACTION.search(words) and _ALL.search(words)):
        return 'needs_clarification', one_order(lang)
    if ('%' in text or _LEVEL.search(words) or
            re.search(r'\b(?:monte|baisse|raise|lower)\b.*\b(?:lampe|lumiere|lamp|light)\b', words)):
        return 'needs_clarification', (
            "Aucun réglage appliqué. Veux-tu allumer ou éteindre un appareil ?"
            if lang == 'fr' else "No level applied. Do you want to switch a device on or off?")
    return None
