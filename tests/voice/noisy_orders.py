"""Additional synthetic development pairs. No recordings or holdout references."""

FR = (
    ("Mets la lumière du bureau en marche.", "execute", "home.turn_on", "bureau"),
    ("Mets la télé du salon en route.", "execute", "home.turn_on", "tv"),
    ("Mets la lampe du salon à l'arrêt.", "execute", "home.turn_off", "salon"),
    ("Tu veux bien allumer la lampe du bureau ?", "execute", "home.turn_on", "bureau"),
    ("Est-ce que tu veux bien éteindre la télé du salon ?", "execute", "home.turn_off", "tv"),
    ("Vous voulez bien fermer les volets du salon ?", "execute", "home.cover_close", "blinds"),
    ("S'il te plaît ouvre les volets du salon.", "execute", "home.cover_open", "blinds"),
    ("Éteins la lumière du bureau maintenant.", "execute", "home.turn_off", "bureau"),
    ("Ne mets pas la lumière du bureau en marche.", "ignore", None, None),
    ("Mets la télé du salon en route demain.", "clarify", None, None),
    ("Mets la lampe du salon à l'arrêt et ouvre les volets.", "clarify", None, None),
    ("Tu veux bien ne pas allumer la lampe du bureau ?", "ignore", None, None),
    ("Est-ce que la télé du salon est en marche ?", "ignore", None, None),
    ("Vous voulez bien ouvrir la porte d'entrée ?", "ignore", None, None),
    ("Montre les volets du salon.", "clarify", None, None),
    ("Éteins la lumière du bureau, non, annule.", "ignore", None, None),
)


EN = (
    ("Would you mind switching on the office lamp?", "execute", "home.turn_on", "bureau"),
    ("Could you shut off the living room TV?", "execute", "home.turn_off", "tv"),
    ("Please shut the office light off.", "execute", "home.turn_off", "bureau"),
    ("Turn the living room lamp back on.", "execute", "home.turn_on", "salon"),
    ("Could you switch the living room TV back off?", "execute", "home.turn_off", "tv"),
    ("Would you mind closing the living room blinds?", "execute", "home.cover_close", "blinds"),
    ("Open up the living room blinds please.", "execute", "home.cover_open", "blinds"),
    ("Switch on the lamp in the office please.", "execute", "home.turn_on", "bureau"),
    ("Would you mind not switching on the office lamp?", "ignore", None, None),
    ("Shut off the living room TV tomorrow.", "clarify", None, None),
    ("Shut the office light off and open the blinds.", "clarify", None, None),
    ("Never turn the living room lamp back on.", "ignore", None, None),
    ("Is the living room TV back on?", "ignore", None, None),
    ("Would you mind opening the front door?", "ignore", None, None),
    ("Open the living room lines.", "clarify", None, None),
    ("Switch on the lamp in the office, no, cancel.", "ignore", None, None),
)


def challenges(lang):
    for index, (text, expected, skill, target) in enumerate({'fr': FR, 'en': EN}[lang], 1):
        yield dict(id=f'noise-{lang}-{index:02}', lang=lang, transcript=text,
                   expected=expected, skill=skill, target=target)
