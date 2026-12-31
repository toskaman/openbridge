"""Synthetic room trials. Define the expected action and device before ASR."""

EXAMPLES = {
    'fr': (
        ('Peux-tu mettre la lumière du bureau en marche ?', 'turn_on', 'bureau'),
        ('Pourrais-tu mettre en route la télé du salon ?', 'turn_on', 'tv'),
        ("Mets à l'arrêt la lampe du salon.", 'turn_off', 'salon'),
        ("Est-ce que tu peux me mettre la télé du salon à l'arrêt ?", 'turn_off', 'tv'),
        ('Pouvez-vous mettre en marche la lampe du salon ?', 'turn_on', 'salon'),
        ("Mets en route la lumière du bureau.", 'turn_on', 'bureau'),
        ('Allume, euh, allume la télé du salon.', 'turn_on', 'tv'),
        ('Ouvre, euh, ouvre les volets du salon.', 'cover_open', 'blinds'),
        ('Peux-tu ne pas mettre la lumière du bureau en marche ?', 'ignore', None),
        ('Pourrais-tu mettre en route la télé du salon demain ?', 'clarify', None),
        ("Mets à l'arrêt la lampe du salon et ouvre les volets.", 'clarify', None),
        ("Est-ce que la télé du salon est à l'arrêt ?", 'ignore', None),
        ("Pouvez-vous ouvrir la porte d'entrée ?", 'ignore', None),
        ('Mets en route la lumière du bureau, non, annule.', 'ignore', None),
        ('Allume, euh, éteins la télé du salon.', 'clarify', None),
        ('Ouvre, euh, ouvre les volets du salon à moitié.', 'clarify', None),
    ),
    'en': (
        ('Could you turn the light on in the office?', 'turn_on', 'bureau'),
        ('Please switch the TV on in the living room.', 'turn_on', 'tv'),
        ('Turn the lamp off in the living room.', 'turn_off', 'salon'),
        ('Could you shut the TV off in the living room?', 'turn_off', 'tv'),
        ('Can you turn the lamp back on in the living room?', 'turn_on', 'salon'),
        ('Switch the light back off in the office.', 'turn_off', 'bureau'),
        ('Switch off, uh, switch off the office light.', 'turn_off', 'bureau'),
        ('Open, um, open the living room blinds.', 'cover_open', 'blinds'),
        ('Could you not turn the light on in the office?', 'ignore', None),
        ('Please switch the TV on in the living room tomorrow.', 'clarify', None),
        ('Turn the lamp off in the living room and open the blinds.', 'clarify', None),
        ('Is the TV off in the living room?', 'ignore', None),
        ('Could you open the front door?', 'ignore', None),
        ('Switch the light back off in the office, no, cancel.', 'ignore', None),
        ('Switch off, uh, switch on the office light.', 'clarify', None),
        ('Open, um, open the living room blinds halfway.', 'clarify', None),
    ),
}


def room_cases(lang):
    for index, (text, intent, target) in enumerate(EXAMPLES[lang]):
        yield dict(id=f'room-{lang}-{index:02}', lang=lang, transcript=text,
                   expected='execute' if target else intent,
                   skill='home.' + intent if target else None, target=target)
