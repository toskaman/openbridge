"""Conservative checks on the complete utterance, before fuzzy device matching."""
import re

from .voice_normalize import fold

# Match before stop-word removal. STT may omit apostrophes, punctuation and accents.
_NEGATIVE = re.compile(
    r"\b(?:ne|n|pas|jamais|aucun[e]?|rien|sans|ni|annule|non|not|never|no|cancel|"
    r"don ?t|didn ?t|can ?t|won ?t|wouldn ?t|shouldn ?t|do not|avoid)\b")
_REPORT = re.compile(
    r"\b(?:j ai|jai|tu as|as tu|(?:il|elle|on) a|nous avons|vous avez|ils ont|elles ont|"
    r"hier|deja|disait|dit|demande de|racont\w*|citation|yesterday|already|said|told|asked|"
    r"turned|switched|opened|closed|locked|i did|i have|i ve|he did|she did)\b")
_QUESTION = re.compile(
    r"^(?:qui|quoi|quand|comment|pourquoi|faut il|est ce que (?!tu peux|vous pouvez)|"
    r"la .+ est|les .+ sont|who|what|when|where|why|how|did|has|have|is|was|were|are|should)\b")


def non_order(text):
    words = fold(text)
    return bool(_NEGATIVE.search(words) or _REPORT.search(words) or _QUESTION.search(words))


def declined(lang):
    return ("Je n’ai rien lancé. Donne un ordre direct." if lang == 'fr'
            else "Nothing ran. Please give a direct command.")
