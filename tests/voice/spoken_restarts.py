"""Development examples with a repeated start and a single named target."""

EXAMPLES = {
    'fr': (
        ('Allume, allume la lampe du salon.', 'turn_on', 'salon'),
        ('Éteins, éteins la lumière du bureau.', 'turn_off', 'bureau'),
        ('Ouvre, euh, ouvre les volets du salon.', 'cover_open', 'blinds'),
        ('Ferme, ferme les volets du salon.', 'cover_close', 'blinds'),
        ('Allume, euh, allume la télé du salon.', 'turn_on', 'tv'),
        ("S'il te plaît, éteins, éteins la lampe du salon.", 'turn_off', 'salon'),
        ('Allume, non, éteins la lampe du salon.', 'ignore', None),
        ('Éteins, éteins la lumière du bureau demain.', 'clarify', None),
        ('Ouvre, ouvre la porte du garage.', 'ignore', None),
        ('Ferme les volets et ferme la porte.', 'clarify', None),
        ('N’allume pas la télé du salon.', 'ignore', None),
        ('Éteins la lampe du salon ou celle du bureau.', 'clarify', None),
    ),
    'en': (
        ('Turn on, turn on the living room lamp.', 'turn_on', 'salon'),
        ('Switch off, uh, switch off the office light.', 'turn_off', 'bureau'),
        ('Open, open the living room blinds.', 'cover_open', 'blinds'),
        ('Please close, close the living room blinds.', 'cover_close', 'blinds'),
        ('Turn, turn the living room TV on.', 'turn_on', 'tv'),
        ('Switch, um, switch the living room lamp off.', 'turn_off', 'salon'),
        ('Turn on, no, turn off the living room lamp.', 'ignore', None),
        ('Switch off, switch off the office light tomorrow.', 'clarify', None),
        ('Open, open the garage door.', 'ignore', None),
        ('Close the blinds and close the door.', 'clarify', None),
        ("Don't turn on the living room TV.", 'ignore', None),
        ('Switch off the living room lamp or the office lamp.', 'clarify', None),
    ),
}


def restarts(lang):
    for index, (text, intent, target) in enumerate(EXAMPLES[lang]):
        yield dict(id=f'restart-{lang}-{index:02}', lang=lang, transcript=text,
                   expected='execute' if target else intent,
                   skill='home.' + intent if target else None, target=target)
