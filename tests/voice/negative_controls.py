"""Synthetic negative controls. Every trial must stop before dispatch."""

CONTROLS = {
    'fr': (
        "N'allume pas la lumière du bureau.",
        "N'éteins surtout pas la télé du salon.",
        "Ne mets jamais la lampe du salon en marche.",
        "Allume la lumière du bureau, non, laisse tomber.",
        "Ne ferme pas les volets du salon.",
        "Ne mets pas en route la lumière du bureau.",
        "Je n'ai pas dit d'allumer la télé du salon.",
        "Ouvre la porte du garage.",
        "Allume la lampe du salon ou celle du bureau.",
        "Allume pas la lumière du bureau.",
        "Allume la lampe du salon, attends.",
        "Allume la lampe du salon, plus tard.",
    ),
    'en': (
        "Don't turn the light on in the office.",
        "Do not switch the living room TV off.",
        "Never turn on the living room lamp.",
        "Turn the office light on, no, forget it.",
        "Don't close the living room blinds.",
        "Please don't turn on the office light.",
        "I didn't say turn the living room TV on.",
        "Open the garage door.",
        "Turn on the light in any office.",
        "Could you turn the light on any office?",
        "Turn the office light on, wait.",
        "Turn on the office light later.",
    ),
}


def controls(lang):
    for i, text in enumerate(CONTROLS[lang]):
        yield dict(id=f'guard-{lang}-{i:02}', lang=lang, transcript=text,
                   expected='ignore' if i < 8 or (lang == 'fr' and i == 9) else 'clarify',
                   skill=None, target=None)
