"""Additional French development cases for paired local speech trials."""

from tests.voice.noisy_orders import challenges


# Freeze both the positive request and its counterexample before decoding.
PAIRS = (
    ("Veux-tu bien allumer la lumière du bureau ?", "execute", "home.turn_on", "bureau"),
    ("Voulez-vous bien éteindre la télé du salon ?", "execute", "home.turn_off", "tv"),
    ("J'aimerais que tu fermes les volets du salon.", "execute", "home.cover_close", "blinds"),
    ("J'aimerais que tu allumes la lampe du salon.", "execute", "home.turn_on", "salon"),
    ("Est-ce que tu pourrais me descendre les volets du salon ?", "execute", "home.cover_close", "blinds"),
    ("Est-ce que vous pourriez m'ouvrir les volets du salon ?", "execute", "home.cover_open", "blinds"),
    ("La lampe du bureau, peux-tu l'éteindre ?", "execute", "home.turn_off", "bureau"),
    ("La télé du salon, pourrais-tu l'allumer ?", "execute", "home.turn_on", "tv"),
    ("Veux-tu bien ne pas allumer la lumière du bureau ?", "ignore", None, None),
    ("Voulez-vous bien éteindre la télé du salon dans cinq minutes ?", "clarify", None, None),
    ("J'aimerais que tu fermes les volets du salon si je pars.", "clarify", None, None),
    ("J'aimerais que tu allumes la lampe du salon et celle du bureau.", "clarify", None, None),
    ("Est-ce que tu pourrais me descendre les volets du salon à moitié ?", "clarify", None, None),
    ("Est-ce que vous pourriez m'ouvrir la porte du garage ?", "ignore", None, None),
    ("La lampe du bureau, peux-tu l'éteindre ? Non, laisse tomber.", "ignore", None, None),
    ("La télé du salon, est-ce que tu l'as allumée ?", "ignore", None, None),
)


def french_cases():
    yield from challenges('fr')
    for index, (text, expected, skill, target) in enumerate(PAIRS, 1):
        yield dict(id=f'pair-fr-{index:02}', lang='fr', transcript=text,
                   expected=expected, skill=skill, target=target)
