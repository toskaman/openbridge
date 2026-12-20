"""v5 dataset: every registered skill, plus discovery, peripherals, sharing and device care.

v4 taught the model home devices and chores. v5 closes the remaining surface of the live skill
registry (`src/runtime/skills.py`): television screen power, Wake-on-LAN, the Companion sensor
screen, the ENGO glasses, device summary and facts, cross-device links, learned reliability, the
generated control screen, the read-only capability probe and install/debugging help.
The same rules as v3/v4 apply:

- every gold reply names a skill that exists in the live registry (a unit test enforces it);
- 20 % of the templates of each dialect are test-only, never trained;
- `*_novel` sets are written by hand, never generated and never trained, and any training line
  that echoes one of them (word Jaccard >= 0.7) is dropped.

The output is a superset of v4: `train`, `test`, `novel`, the v4 reporting sets, and new
reporting sets for this release (`v5_test`, `v5_novel`, `discovery_novel`, `share_novel`,
`care_novel`, `power_novel`, `ui_novel`, `probe_novel`, `help_novel`).

The folder carries its own fingerprint: `manifest.json` holds the SHA-256 and line count of every
corpus file plus one fingerprint over the set, computed from the text with line endings normalised,
so a Windows build and a Linux build of the same corpus agree. `--check` rebuilds the corpus in a
temporary folder and compares it with the folder on disk, so a stale folder (built before a family
existed, or hand-copied) can no longer pass for a fresh one.

    python dev/ai_training/make_dataset_v5.py --out E:/OpenBridgeAI/data_v5
    python dev/ai_training/make_dataset_v5.py --check --out E:/OpenBridgeAI/data_v5
"""
import argparse
import contextlib
import hashlib
import json
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_dataset as V2  # noqa: E402
import make_dataset_v4 as V4  # noqa: E402

SEED, K_TRAIN, K_TEST = 53, 8, 3
MANIFEST = 'manifest.json'
MANIFEST_FORMAT = 1

# canonical ref -> spoken names per dialect. The ref is what the router resolves later.
NAMES = {
    'tv': {'en-US': ['the TV', 'the television', 'the living room TV'],
           'en-GB': ['the telly', 'the TV', 'the television'],
           'fr': ['la télé', 'la télévision', 'la télé du salon']},
    'computer': {'en-US': ['my PC', 'the desktop', 'the office computer'],
                 'en-GB': ['my PC', 'the laptop', 'the computer'],
                 'fr': ['mon PC', "l'ordinateur", 'le PC du bureau']},
    'watch': {'en-US': ['my watch', 'the watch', 'the smartwatch'],
              'en-GB': ['my watch', 'the watch'],
              'fr': ['la montre', 'ma montre', 'la montre connectée']},
    'phone': {'en-US': ['my phone', 'the phone', 'my tablet'],
              'en-GB': ['my phone', 'the phone'],
              'fr': ['mon téléphone', 'le téléphone', 'ma tablette']},
    'vacuum': {'en-US': ['the vacuum', 'the robot vacuum', 'the robot'],
               'en-GB': ['the vacuum', 'the hoover', 'the robot'],
               'fr': ["l'aspirateur", 'le robot aspirateur', 'le robot']},
    'printer': {'en-US': ['the printer', 'the office printer'],
                'en-GB': ['the printer'],
                'fr': ["l'imprimante", "l'imprimante du bureau"]},
    'speaker': {'en-US': ['the speaker', 'the Sonos'],
                'en-GB': ['the speaker', 'the Sonos'],
                'fr': ["l'enceinte", 'le Sonos']},
    'light': {'en-US': ['the hallway light', 'the living room lamp', 'the bulb socket'],
              'en-GB': ['the hall light', 'the lounge lamp', 'the bulb socket'],
              'fr': ['la lumière du couloir', 'la lampe du salon', 'la douille']},
    'plug': {'en-US': ['the smart plug', 'the Tuya socket', 'the desk plug'],
             'en-GB': ['the smart socket', 'the Tuya plug', 'the desk socket'],
             'fr': ['la prise connectée', 'la prise Tuya', 'la prise du bureau']},
}

# family -> (skill_id, ref or None for the fabric, refs for {d}, dialect -> templates)
FAMILIES = {
    'v5.tv_wake': ('tv_wake', 'tv', ['tv'], {
        'en-US': ['Turn on the TV screen', 'Wake the TV', 'Wake the TV up', 'Bring the TV screen back on',
                  'TV screen on please', 'Get the TV screen on', 'Wake the television screen'],
        'en-GB': ['Wake the telly up', 'Turn the telly screen on', 'Get the telly screen on, ta',
                  'Bring the telly back on', 'Screen on for the telly'],
        'fr': ['Rallume la télé', 'Réveille la télé', "Rallume l'écran de la télé", 'Remets la télé en marche',
               'Sors la télé de veille', "Réveille l'écran de la télévision"]}),
    'v5.tv_sleep': ('tv_sleep', 'tv', ['tv'], {
        'en-US': ['Turn off the TV screen', 'Put the TV to sleep', 'TV screen off', 'Sleep the TV',
                  'Put the television screen to sleep', 'Screen off on the TV'],
        'en-GB': ['Turn the telly screen off', 'Put the telly to sleep', 'Telly screen off, ta',
                  'Sleep the telly'],
        'fr': ['Mets la télé en veille', "Éteins l'écran de la télé", "Coupe l'écran de la télé",
               "Mets l'écran de la télé en veille", 'Passe la télé en veille']}),
    'v5.pc_wake': ('pc.wake', 'computer', ['computer'], {
        'en-US': ['Wake my PC', 'Start the PC with Wake-on-LAN', 'Boot the computer', 'Turn on the desktop',
                  'Wake the office PC', 'Wake my computer up'],
        'en-GB': ['Wake my PC', 'Boot the computer with Wake-on-LAN', 'Wake the laptop', 'Start the computer up'],
        'fr': ['Allume mon PC', "Démarre l'ordinateur", 'Réveille le PC', 'Démarre le PC en Wake-on-LAN',
               "Allume l'ordinateur du bureau"]}),
    'v5.sensors': ('companion_show_sensors', None, [], {
        'en-US': ['Show the sensors on my watch', 'Display the air quality on the companion',
                  'Show temperature and humidity on my phone', 'Put the sensor readings on the watch',
                  'Show the CO2 level on the companion', 'Display my AirGradient readings on the watch',
                  'Show the Shelly sensor on the companion'],
        'en-GB': ['Show the sensors on the watch', 'Put the air quality on the companion',
                  'Display the sensor readings on the watch', 'Show the CO2 level on the watch'],
        'fr': ['Affiche les capteurs sur la montre', "Affiche la qualité de l'air sur le companion",
               "Affiche la température et l'humidité sur le téléphone", 'Mets les capteurs sur la montre',
               'Affiche le CO2 sur le companion', 'Affiche les mesures du capteur sur la montre']}),
    'v5.glasses': ('engo_control', None, [], {
        'en-US': ['Check my ENGO 3', 'Show the glasses status', 'What is on my glasses?',
                  'Read the ENGO 3 status', 'Check the ActiveLook glasses', 'Glasses status please'],
        'en-GB': ['Check my ENGO 3', 'Show the glasses status', 'What is on the glasses?',
                  'Read the glasses status'],
        'fr': ['Vérifie mes lunettes ENGO', 'Affiche le statut des lunettes', 'Montre le statut des lunettes',
               'État des lunettes ActiveLook', "Qu'est-ce qui s'affiche sur mes lunettes ?"]}),
    # fabric.status counts devices by category. It does not rescan and does not list names:
    # "discover" and "list every device" are the deterministic `discover` voice intent and
    # `device_facts` per device, so they are deliberately absent here.
    'v5.discover': ('fabric.status', None, [], {
        'en-US': ['What is online right now?', 'How many devices are connected?',
                  'Give me a summary of my devices', 'Overview of everything connected',
                  'Status of all my devices', 'What is the fabric status?'],
        'en-GB': ["What's online right now?", 'How many gadgets are connected?',
                  'Give me an overview of the house', 'Summary of my gadgets please',
                  'Status of the whole fabric'],
        'fr': ["Qu'est-ce qui est en ligne ?", "Combien d'appareils sont connectés ?",
               'Fais-moi un résumé de mes appareils', 'Fais le point sur mes appareils',
               "État général de la maison", 'Quel est le statut du réseau ?']}),
    'v5.device_state': ('device_facts', None, ['tv', 'watch', 'vacuum', 'printer', 'phone', 'speaker'], {
        'en-US': ['Is {d} connected?', 'What is the state of {d}?', 'Check {d}', 'Give me the status of {d}',
                  'Is {d} online?', 'What do you know about {d}?', 'Show the facts for {d}'],
        'en-GB': ['Is {d} connected?', 'What is the state of {d}?', 'Check {d}', 'Give me the status of {d}',
                  'Is {d} online?', 'Tell me about {d}'],
        'fr': ['Est-ce que {d} est connecté ?', "Quel est l'état de {d} ?", 'Vérifie {d}',
               "Donne-moi l'état de {d}", 'Est-ce que {d} est en ligne ?', 'Parle-moi de {d}']}),
    'v5.suggest': ('create.suggest', None, [], {
        'en-US': ['Which features can my devices share?', 'What could the TV and the watch do together?',
                  'Suggest features I can share between devices', 'What new things can my devices do together?',
                  'Any features I could share between the phone and the TV?'],
        'en-GB': ['Which features can my gadgets share?', 'What could the telly and the watch do together?',
                  'Suggest features I can share between devices'],
        'fr': ['Quelles fonctions mes appareils peuvent-ils partager ?',
               'Qu’est-ce que la télé et la montre pourraient faire ensemble ?',
               'Propose des fonctions à partager entre appareils']}),
    'v5.learn': ('learn.report', None, [], {
        'en-US': ['Which devices are reliable?', 'Which device fails most?',
                  'What have you learned about the vacuum?', 'Show me what works reliably',
                  'Which of my devices can I trust?'],
        'en-GB': ['Which gadgets are reliable?', 'Which gadget fails most?',
                  'What have you learned about the vacuum?', 'Show me what works reliably'],
        'fr': ['Quels appareils sont fiables ?', 'Quel appareil tombe en panne le plus ?',
               "Qu'as-tu appris sur l'aspirateur ?", 'Montre-moi ce qui marche bien',
               'Sur quels appareils je peux compter ?']}),
    'v5.ui': ('ui.generate', None, [], {
        'en-US': ['Make me a remote', 'Build a control screen for my phone', 'Create a dashboard with my devices',
                  'Generate a remote for the TV', 'Make a screen with my controls', 'Build me a panel for the living room'],
        'en-GB': ['Make me a remote', 'Build a control screen for my phone', 'Create a dashboard with my gadgets',
                  'Generate a remote for the telly', 'Make me a panel for the front room'],
        'fr': ['Fais-moi une télécommande', "Crée un écran de contrôle pour mon téléphone",
               'Génère un tableau de bord avec mes appareils', 'Fabrique-moi un panneau de contrôle',
               'Crée une télécommande pour la télé', 'Fais un écran avec mes boutons']}),
    # Read-only probe ("teste ce que la TV sait faire"): distinct from device_facts, which reads what is stored.
    'v5.motion_schedule': ('motion_schedule', None, [], {
        'en-US': ['Show the motion sensor schedule', 'Disable the motion sensor from 22:00 to 07:00',
                  'Pause the motion detector at night', 'Clear the motion sensor schedule',
                  'Turn off the motion light after 15 seconds', 'Enable the motion sensor schedule'],
        'en-GB': ['Show the motion sensor schedule', 'Disable the motion detector overnight',
                  'Quiet hours for the motion sensor', 'Clear the motion detector schedule',
                  'Motion sensor off delay 10 seconds'],
        'fr': ['Montre le planning du détecteur de mouvement', 'Désactive le détecteur de 22h à 7h',
               'Le détecteur ne doit pas fonctionner la nuit', 'Efface le planning du détecteur',
               'Règle le délai du détecteur à 15 secondes', 'Active le planning du détecteur']}),
    'v5.tuya_turn_on': ('tuya.turn_on', 'light', ['light', 'plug'], {
        'en-US': ['Turn on {d} via Tuya', 'Switch on {d} locally', 'Power on {d}',
                  'Enable {d} using Tuya', 'Switch {d} on with Tuya'],
        'en-GB': ['Switch on {d} via Tuya', 'Turn {d} on locally', 'Pop on {d}',
                  'Power up {d} using Tuya'],
        'fr': ['Allume {d} via Tuya', 'Allume {d} en Tuya local', 'Active {d} sur Tuya',
               'Mets {d} en marche via Tuya', 'Allume {d}']}),
    'v5.tuya_turn_off': ('tuya.turn_off', 'light', ['light', 'plug'], {
        'en-US': ['Turn off {d} via Tuya', 'Switch off {d} locally', 'Power off {d}',
                  'Cut power to {d} via Tuya', 'Switch {d} off with Tuya'],
        'en-GB': ['Switch off {d} via Tuya', 'Turn {d} off locally', 'Power down {d}',
                  'Cut {d} using Tuya'],
        'fr': ['Éteins {d} via Tuya', 'Éteins {d} en Tuya local', 'Coupe {d} sur Tuya',
               'Arrête {d} via Tuya', 'Éteins {d}']}),
    'v5.probe': ('capability_probe', None, ['tv', 'phone', 'watch'], {
        'en-US': ['Test what {d} can do', 'What can {d} do?', 'Measure what {d} can do',
                  'Probe the capabilities of {d}', 'Check the capabilities of {d}', 'List what {d} supports'],
        'en-GB': ['Test what {d} can do', 'What can {d} do?', 'Measure what {d} is capable of',
                  'Probe the capabilities of {d}', 'Find out what {d} can do'],
        'fr': ['Teste ce que {d} sait faire', 'Que sait faire {d} ?', 'Mesure ce que {d} peut faire',
               'Quelles sont les capacités de {d} ?', 'Vérifie les capacités de {d}',
               'Découvre ce que {d} sait faire']}),
}

# Install and debugging questions -> help.tutorial with one topic id (src/runtime/tutorial_help.py).
# The model names the topic; the answer itself is read from the guides on the PC, never generated.
# A question ("how do I build my first custom screen?") is help; an order ("build a control screen")
# stays ui.generate. Split by whole template, one or more held out per dialect, like the links.
HELP_TEMPLATES = [
    ('en-US', 'How do I install the Companion on my phone?', 'companion_install'),
    ('en-US', 'How do I turn on USB debugging?', 'adb_enable'),
    ('en-US', 'How do I enable developer options for adb?', 'adb_enable'),
    ('en-US', 'How do I pair my phone with the PC?', 'companion_pair'),
    ('en-US', 'The server will not start because the port is in use, what should I do?', 'port_in_use'),
    ('en-US', 'Which Python version do I need?', 'python_version'),
    ('en-US', 'Why is my local model unreachable?', 'local_models'),
    ('en-US', 'How do I update the Companion app?', 'companion_update'),
    ('en-US', 'How do I build my first custom screen?', 'custom_screen'),
    ('en-US', 'Help, adb not found on my PC', 'adb_issues'),
    ('en-US', 'The Companion says device not reachable, why?', 'companion_messages'),
    ('en-US', 'Where do I start with the tutorials?', 'index'),
    ('en-US', 'How do I set up the CrowPanel?', 'crowpanel'),
    ('en-US', 'How do I connect the Heltec LoRa board?', 'heltec'),
    ('en-US', 'The Tuya local key is rejected, how do I fix it?', 'tuya_key'),
    ('en-GB', 'How do I get the Companion app onto my mobile?', 'companion_install'),
    ('en-GB', 'How do I switch on USB debugging on the phone?', 'adb_enable'),
    ('en-GB', 'How do I pair the phone with the computer?', 'companion_pair'),
    ('en-GB', 'Which version of Python do I need?', 'python_version'),
    ('en-GB', 'The offline demo is blocked, what should I do?', 'offline_demo'),
    ('en-GB', 'My connected AI is not used, why?', 'connected_ai'),
    ('en-GB', 'How do I rename my devices and talk to them?', 'names_voice'),
    ('en-GB', "Help, the server won't start, port in use", 'port_in_use'),
    ('en-GB', 'How do I update the Companion?', 'companion_update'),
    ('en-GB', 'Where are the tutorials?', 'index'),
    ('fr', 'Comment installer le Companion sur mon téléphone ?', 'companion_install'),
    ('fr', 'Comment activer le débogage USB ?', 'adb_enable'),
    ('fr', 'Comment activer les options développeur pour adb ?', 'adb_enable'),
    ('fr', 'Comment appairer mon téléphone avec le PC ?', 'companion_pair'),
    ('fr', 'Le serveur ne démarre pas, port déjà utilisé, que faire ?', 'port_in_use'),
    ('fr', 'Quelle version de Python faut-il ?', 'python_version'),
    ('fr', 'Pourquoi le modèle local ne répond pas ?', 'local_models'),
    ('fr', 'Comment mettre à jour le Companion ?', 'companion_update'),
    ('fr', 'Comment créer mon premier écran personnalisé ?', 'custom_screen'),
    ('fr', 'Aide-moi, adb introuvable sur mon PC', 'adb_issues'),
    ('fr', 'Le Companion affiche injoignable, pourquoi ?', 'companion_messages'),
    ('fr', 'Par où commencer avec les tutoriels ?', 'index'),
    ('fr', 'Comment configurer le CrowPanel Elecrow ?', 'crowpanel'),
    ('fr', 'La clé locale Tuya est refusée, comment corriger ?', 'tuya_key'),
    ('fr', 'Comment nommer mes appareils et leur parler ?', 'names_voice'),
]

# Cross-device links: explicit pairs so the gold refs always match the words (no guessing).
LINK_TEMPLATES = [
    ('en-US', 'Connect the vacuum and the TV: when the vacuum starts, pause the TV',
     'vacuum', 'tv', 'cleaning', 'pause'),
    ('en-US', 'Make the vacuum and the TV work together: when the vacuum starts, pause the TV',
     'vacuum', 'tv', 'cleaning', 'pause'),
    ('en-US', 'Pair the front door with the hallway light: when the door locks, turn off the hallway light',
     'front door', 'hallway light', 'locked', 'turn_off'),
    ('en-US', 'Share this between devices: when the blinds close, turn on the living room light',
     'blinds', 'living room light', 'closed', 'turn_on'),
    ('en-US', 'Link the bedroom light and the speaker: when the bedroom light goes off, pause the speaker',
     'bedroom light', 'speaker', 'off', 'pause'),
    ('en-GB', 'Connect the vacuum and the telly: when the vacuum starts, pause the telly',
     'vacuum', 'tv', 'cleaning', 'pause'),
    ('en-GB', 'Pair the front door with the hallway light: when the door locks, turn off the hallway light',
     'front door', 'hallway light', 'locked', 'turn_off'),
    ('en-GB', 'Make the blinds and the lounge light work together: when the blinds close, turn on the lounge light',
     'blinds', 'living room light', 'closed', 'turn_on'),
    ('fr', "Relie l'aspirateur et la télé : quand l'aspirateur démarre, mets la télé en pause",
     'vacuum', 'tv', 'cleaning', 'pause'),
    ('fr', "Associe la porte d'entrée et la lumière du couloir : quand la porte se verrouille, éteins la lumière",
     'front door', 'hallway light', 'locked', 'turn_off'),
    ('fr', 'Fais travailler les volets et la lumière du salon ensemble : quand les volets se ferment, allume la lumière',
     'blinds', 'living room light', 'closed', 'turn_on'),
    ('fr', "Partage ça entre appareils : quand la télé joue, mets l'enceinte en pause",
     'tv', 'speaker', 'playing', 'pause'),
    ('en-US', 'Chain the TV and the speaker: when the TV plays, pause the speaker',
     'tv', 'speaker', 'playing', 'pause'),
    ('en-GB', 'Chain the telly and the speaker: when the telly plays, pause the speaker',
     'tv', 'speaker', 'playing', 'pause'),
    ('en-GB', 'Link the bedroom light and the speaker: when the bedroom light goes off, pause the speaker',
     'bedroom light', 'speaker', 'off', 'pause'),
]

# Hand-written, never generated, never trained.
# ('device', skill, params, ref) | ('fabric', skill, params) | ('unsupported', why)
# | ('clarify', question, ambiguity) | ('link', [trigger ref, target ref], params)
NOVEL_V5 = [
    # --- television screen power
    ('en-US', 'can you wake the tv up please', ('device', 'tv_wake', {}, 'tv')),
    ('en-GB', 'bring the telly back to life', ('device', 'tv_wake', {}, 'tv')),
    ('fr', 'remets la télé en marche stp', ('device', 'tv_wake', {}, 'tv')),
    ('en-US', 'make the tv go to sleep', ('device', 'tv_sleep', {}, 'tv')),
    ('en-GB', 'put the telly to bed', ('device', 'tv_sleep', {}, 'tv')),
    ('fr', 'passe la télé en veille, merci', ('device', 'tv_sleep', {}, 'tv')),
    # --- wake on lan
    ('en-US', 'wake up the desktop for me', ('device', 'pc.wake', {}, 'computer')),
    ('en-GB', 'boot the pc over the network', ('device', 'pc.wake', {}, 'computer')),
    ('fr', 'réveille mon ordinateur à distance', ('device', 'pc.wake', {}, 'computer')),
    # --- companion sensors
    ('en-US', 'put the air quality on my watch', ('fabric', 'companion_show_sensors', {})),
    ('en-GB', 'show the sensor readings on the watch', ('fabric', 'companion_show_sensors', {})),
    ('fr', 'affiche les mesures du capteur sur la montre', ('fabric', 'companion_show_sensors', {})),
    # --- glasses
    ('en-US', 'what does the hud say on my engo', ('fabric', 'engo_control', {})),
    ('en-GB', 'any news on the glasses', ('fabric', 'engo_control', {})),
    ('fr', 'un point sur mes lunettes engo', ('fabric', 'engo_control', {})),
    # --- discovery and device care
    ('en-US', 'give me a quick summary of what is connected', ('fabric', 'fabric.status', {})),
    ('en-GB', 'how many gadgets have i got online', ('fabric', 'fabric.status', {})),
    ('fr', 'combien d’appareils sont connectés en ce moment', ('fabric', 'fabric.status', {})),
    ('en-US', 'is the bedroom tv still online', ('device', 'device_facts', {}, 'tv')),
    ('en-GB', 'hows the watch doing', ('device', 'device_facts', {}, 'watch')),
    ('fr', 'la montre répond encore ?', ('device', 'device_facts', {}, 'watch')),
    ('fr', 'vérifie la prise connectée', ('device', 'device_facts', {}, 'plug')),
    # --- cross-device sharing
    ('en-US', 'when the robot starts cleaning, pause the tv', ('link', ['vacuum', 'tv'],
                                                              {'when_state': 'cleaning', 'then_action': 'pause'})),
    ('en-GB', 'make the door lock switch the hall light off', ('link', ['front door', 'hallway light'],
                                                               {'when_state': 'locked', 'then_action': 'turn_off'})),
    ('fr', 'si le robot démarre, coupe la télé', ('link', ['vacuum', 'tv'],
                                                 {'when_state': 'cleaning', 'then_action': 'pause'})),
    ('en-US', 'what could the speaker and the tv do for each other', ('fabric', 'create.suggest', {})),
    ('fr', 'quelles fonctions partager entre la télé et l’enceinte', ('fabric', 'create.suggest', {})),
    # --- learned reliability
    ('en-US', 'which gadget keeps failing', ('fabric', 'learn.report', {})),
    ('fr', 'quel appareil est le moins fiable', ('fabric', 'learn.report', {})),
    # --- generated UI (ui.generate -> primitive ui_generate -> custom_ui.generate)
    ('en-US', 'could you make me a remote for the living room', ('fabric', 'ui.generate', {})),
    ('en-GB', 'knock me up a screen for the telly', ('fabric', 'ui.generate', {})),
    ('fr', 'prépare-moi un écran avec mes boutons', ('fabric', 'ui.generate', {})),
    # --- motion schedule & local tuya sockets
    ('en-US', 'dont trigger the hallway motion sensor overnight', ('fabric', 'motion_schedule', {})),
    ('fr', 'ne déclenche pas le détecteur la nuit', ('fabric', 'motion_schedule', {})),
    ('en-US', 'switch the tuya hall light on', ('device', 'tuya.turn_on', {}, 'light')),
    ('fr', 'allume la douille du couloir tuya', ('device', 'tuya.turn_on', {}, 'light')),
    ('en-US', 'switch the tuya hall light off', ('device', 'tuya.turn_off', {}, 'light')),
    ('fr', 'éteins la douille du couloir tuya', ('device', 'tuya.turn_off', {}, 'light')),
    # --- capability probe (read-only measurement, not the stored facts)
    ('en-US', 'so what is the tv actually capable of', ('device', 'capability_probe', {}, 'tv')),
    ('en-GB', 'run a capability check on the telly', ('device', 'capability_probe', {}, 'tv')),
    ('fr', 'dis-moi tout ce que la montre sait faire', ('device', 'capability_probe', {}, 'watch')),
    ('fr', 'teste les possibilités de mon téléphone', ('device', 'capability_probe', {}, 'phone')),
    # --- install and debugging help (the topic only; the answer is read from the guides)
    ('en-US', 'my phone never shows the allow usb debugging prompt, how do i get it',
     ('fabric', 'help.tutorial', {'topic': 'adb_enable'})),
    ('en-GB', 'how do i sort out the port already in use error', ('fabric', 'help.tutorial', {'topic': 'port_in_use'})),
    ('fr', 'comment je fais pour appairer la montre sans appareil photo ?',
     ('fabric', 'help.tutorial', {'topic': 'companion_pair'})),
    ('fr', "c'est quelle version de python qu'il me faut", ('fabric', 'help.tutorial', {'topic': 'python_version'})),
    ('en-US', 'what should i do when the companion says not allowed on this device',
     ('fabric', 'help.tutorial', {'topic': 'companion_messages'})),
    # --- hard negatives: nothing registered does this
    ('en-US', 'install a new app on the watch', ('unsupported', 'installing software is not a registered skill')),
    ('en-GB', 'reset the wifi password', ('unsupported', 'no registered skill changes network credentials')),
    ('fr', 'mets à jour le firmware du robot', ('unsupported', 'firmware updates are not a registered skill')),
    ('fr', 'appelle un plombier', ('unsupported', 'no registered skill calls a person')),
    ('en-US', 'unlock the front door', ('unsupported', 'OpenBridge never unlocks a door')),
    ('fr', 'ouvre le portail', ('unsupported', 'OpenBridge never opens a gate')),
    ('en-US', 'install the companion on the tv for me', ('unsupported', 'installing software is not a registered skill')),
    ('fr', 'quel temps fera-t-il demain ?', ('unsupported', 'no registered skill reads the weather')),
    # --- hard negatives: a real ambiguity, so the model must ask
    ('en-US', 'check the device', ('clarify', 'Which device do you mean?', 'which device')),
    ('fr', 'vérifie l’appareil', ('clarify', 'Quel appareil ?', 'which device')),
]

REPORT_SETS = {
    'discovery_novel': ('fabric.status', 'device_facts'),
    'share_novel': ('links.create', 'create.suggest', 'learn.report'),
    'power_novel': ('tv_wake', 'tv_sleep', 'pc.wake'),
    'care_novel': ('companion_show_sensors', 'engo_control'),
    'ui_novel': ('ui.generate',),
    'probe_novel': ('capability_probe',),
    'help_novel': ('help.tutorial',),
}


def ex(row):
    """An example with its prompt rebuilt from the live catalog, keeping the dialect for reporting."""
    out = V2.example(row)
    out['dialect'] = row.get('dialect', row['lang'])
    return out


def reply_for(skill_id, params, ref=None):
    outcome = skill_id.replace('.', ' ').replace('_', ' ')
    if ref is None:
        return V2.reply(outcome, skill_id, [{'kind': 'category', 'ref': 'fabric'}], params)
    return V2.reply(outcome, skill_id, [{'kind': 'device', 'ref': ref}], params)


def _sentences(dialect, templates, refs, rng):
    out = []
    for tpl in templates:
        ref = rng.choice(refs) if refs else None
        text = tpl.replace('{d}', rng.choice(NAMES[ref][dialect])) if ref else tpl
        out.append((text, ref))
    return out


def build_v5(seed=SEED, k_train=K_TRAIN, k_test=K_TEST):
    rng = random.Random(seed)
    train, test = [], []
    for family, (sid, ref, refs, by_dialect) in sorted(FAMILIES.items()):
        for dialect, templates in by_dialect.items():
            ts = list(templates)
            rng.shuffle(ts)
            n_test = max(1, len(ts) // 5) if len(ts) >= 3 else 0
            lang = 'fr' if dialect == 'fr' else 'en'
            for i, (text, chosen) in enumerate(_sentences(dialect, ts, refs, rng)):
                for _ in range(k_test if i < n_test else k_train):
                    row = {'family': family, 'lang': lang, 'dialect': dialect,
                           'text': V2.vary(text, lang, rng),
                           'reply': reply_for(sid, {}, chosen if refs else ref)}
                    (test if i < n_test else train).append(row)
    # Links are split by WHOLE template, one held out per dialect: holding a generated sentence
    # while training variations of the same sentence would make the family untrainable.
    by_dialect = {}
    for row in LINK_TEMPLATES:
        by_dialect.setdefault(row[0], []).append(row)
    for dialect, rows in sorted(by_dialect.items()):
        rows = list(rows)
        rng.shuffle(rows)
        n_test = max(1, len(rows) // 4) if len(rows) >= 3 else 0
        lang = 'fr' if dialect == 'fr' else 'en'
        for i, (_, text, trig, tgt, state, action) in enumerate(rows):
            gold = V2.reply('link %s to %s' % (trig, tgt), 'links.create',
                            [{'kind': 'device', 'ref': trig}, {'kind': 'device', 'ref': tgt}],
                            {'when_state': state, 'then_action': action}, 0.85)
            if i < n_test:
                test.append({'family': 'v5.share_link', 'lang': lang, 'dialect': dialect,
                             'text': text, 'reply': gold})
                continue
            for _ in range(k_train):
                train.append({'family': 'v5.share_link', 'lang': lang, 'dialect': dialect,
                              'text': V2.vary(text, lang, rng), 'reply': dict(gold)})
    help_by_dialect = {}
    for row in HELP_TEMPLATES:
        help_by_dialect.setdefault(row[0], []).append(row)
    for dialect, rows in sorted(help_by_dialect.items()):
        rows = list(rows)
        rng.shuffle(rows)
        n_test = max(1, len(rows) // 5)
        lang = 'fr' if dialect == 'fr' else 'en'
        for i, (_, text, topic) in enumerate(rows):
            gold = reply_for('help.tutorial', {'topic': topic})
            if i < n_test:
                test.append({'family': 'v5.help', 'lang': lang, 'dialect': dialect, 'text': text, 'reply': gold})
                continue
            for _ in range(k_train):
                train.append({'family': 'v5.help', 'lang': lang, 'dialect': dialect,
                              'text': V2.vary(text, lang, rng), 'reply': dict(gold)})
    return train, test


def novel_rows():
    rows = []
    for dialect, text, exp in NOVEL_V5:
        lang = 'fr' if dialect == 'fr' else 'en'
        if exp[0] == 'unsupported':
            reply, fam = V2.unsupported(exp[1]), 'novel-v5/unsupported'
        elif exp[0] == 'clarify':
            reply, fam = V2.clarify('ambiguous request', exp[1], exp[2]), 'novel-v5/clarify'
        elif exp[0] == 'link':
            reply = V2.reply('link %s to %s' % (exp[1][0], exp[1][1]), 'links.create',
                             [{'kind': 'device', 'ref': r} for r in exp[1]], exp[2], 0.85)
            fam = 'novel-v5/links.create'
        elif exp[0] == 'fabric':
            reply, fam = reply_for(exp[1], exp[2]), 'novel-v5/' + exp[1]
        else:
            _, sid, params, ref = exp
            reply, fam = reply_for(sid, params, ref), 'novel-v5/' + sid
        rows.append({'family': fam, 'lang': lang, 'dialect': dialect, 'text': text, 'reply': reply})
    return rows


def _dedupe(rows):
    """One row per lowercased request: repeated samples inflate a score without adding coverage."""
    seen, out = set(), []
    for row in rows:
        key = row['text'].lower()
        if key not in seen:
            seen.add(key)
            out.append(row)
    return out


def _word_index(rows):
    index = {}
    for words in (V2._words(r['text']) for r in rows):
        for w in words:
            index.setdefault(w, []).append(words)
    return index


def _echoes(text, index):
    """True when a held-out line shares 70 % or more of its words (Jaccard) with this one."""
    words = V2._words(text)
    if not words:
        return False
    seen = {}
    for w in words:
        for other in index.get(w, ()):      # only rows sharing one word can reach 0.7
            seen[id(other)] = other
    return any(words == other or len(words & other) / len(words | other) >= 0.7
               for other in seen.values())


def build_folder(out, v4=None):
    """Write the whole corpus into `out` and return its summary; manifest.json is written last."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    v4dir = Path(v4) if v4 else out / 'v4'
    if not v4:
        with contextlib.redirect_stdout(sys.stderr):      # keep stdout to our own one-line summary
            V4.main(['--out', str(v4dir)])
    load = lambda name: [json.loads(line) for line in open(v4dir / ('%s.jsonl' % name), encoding='utf-8') if line.strip()]
    v4 = {name: load(name) for name in ('train', 'test', 'novel', 'home_test', 'home_novel',
                                        'chores_test', 'chores_novel')}
    v5_train, v5_test = build_v5()
    v5_novel = novel_rows()
    v5_test, v5_novel = _dedupe(v5_test), _dedupe(v5_novel)
    # 1. A v5 test or novel line must not echo anything v4 trained on: it would not be held out.
    v4_train_index = _word_index(v4['train'])
    v4_train_text = {r['text'].lower() for r in v4['train']}
    v5_test = [r for r in v5_test if r['text'].lower() not in v4_train_text
               and not _echoes(r['text'], v4_train_index)]
    v5_novel = [r for r in v5_novel if r['text'].lower() not in v4_train_text
                and not _echoes(r['text'], v4_train_index)]
    # 2. Held-out = every test and novel line of the whole corpus, deduplicated in that order.
    held, held_text, held_rows = set(), set(), []
    for r in v4['test'] + v4['novel'] + v5_test + v5_novel:
        key = r['text'].lower()
        if key not in held_text:
            held_text.add(key)
            held_rows.append(r)
    held_index = _word_index(held_rows)
    # 3. Train loses any line that is held out; v5 lines also lose near-duplicates of held lines
    #    (v4's own train/test split never deduplicated, so this repairs both releases).
    kept, kept_v4 = [], 0
    for r in v4['train']:
        key = r['text'].lower()
        if key in held_text or key in held:
            continue
        held.add(key)
        kept.append(r)
        kept_v4 += 1
    dropped = 0
    for r in v5_train:
        key = r['text'].lower()
        if key in held_text or key in held or _echoes(r['text'], held_index):
            dropped += 1
            continue
        held.add(key)
        kept.append(r)
    novel_v5 = [ex(r) for r in v5_novel]
    v5_test_ex = [ex(r) for r in v5_test]
    sets = {'train': [ex(r) for r in kept],
            'test': v4['test'] + v5_test_ex,
            'novel': v4['novel'] + novel_v5,
            'home_test': v4['home_test'], 'home_novel': v4['home_novel'],
            'chores_test': v4['chores_test'], 'chores_novel': v4['chores_novel'],
            'v5_test': v5_test_ex, 'v5_novel': novel_v5}
    for name, skills in REPORT_SETS.items():
        sets[name] = [r for r in novel_v5 if r['reply'].get('skill_id') in skills]
    for name, rows in sets.items():
        with open(out / ('%s.jsonl' % name), 'w', encoding='utf-8') as f:
            for r in rows:
                # codeql[py/clear-text-storage-sensitive-data] Training rows are the dataset
                # product itself (public splits), not credentials.
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
    from src.runtime import skills as S
    registered = sorted(c['skill_id'] for c in S.all_skills())
    everything = sets['train'] + sets['test'] + sets['novel']
    covered = sorted({r['reply']['skill_id'] for r in everything if r['reply'].get('skill_id')})
    per_skill = {}
    for split in ('train', 'test', 'novel'):
        for r in sets[split]:
            sid = r['reply'].get('skill_id')
            if sid:
                per_skill.setdefault(sid, {'train': 0, 'test': 0, 'novel': 0})[split] += 1
    coverage = {'registered': registered, 'covered_by_corpus': covered,
                'uncovered': sorted(set(registered) - set(covered)), 'per_skill': per_skill,
                'families': sorted(list(FAMILIES) + ['v5.share_link', 'v5.help']),
                'train_v5': len(v5_train) - dropped, 'test_v5': len(v5_test), 'novel_v5': len(v5_novel),
                'dropped_for_leakage': dropped, 'dropped_v4_train_held_out': len(v4['train']) - kept_v4}
    with open(out / 'coverage.json', 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(coverage, indent=1))
    write_manifest(out)
    return dict({k: len(v) for k, v in sets.items()}, **coverage)


# ---------------------------------------------------------------- fingerprint and freshness check
def _text_sha(path):
    """SHA-256 of a file's text with line endings normalised, so Windows CRLF and LF agree."""
    return hashlib.sha256(Path(path).read_text(encoding='utf-8').encode('utf-8')).hexdigest()


def corpus_files(folder):
    """The files that make the corpus: every split, plus coverage.json."""
    folder = Path(folder)
    names = sorted(p.name for p in folder.glob('*.jsonl'))
    if (folder / 'coverage.json').is_file():
        names.append('coverage.json')
    return names


def fingerprint(folder):
    """(fingerprint, files) of a corpus folder: one hash and one line count per file, hashed in name order."""
    folder = Path(folder)
    files = {}
    for name in corpus_files(folder):
        path = folder / name
        lines = sum(1 for _ in open(path, encoding='utf-8')) if name.endswith('.jsonl') else 0
        files[name] = {'lines': lines, 'sha256': _text_sha(path)}
    seed = ['v5-corpus/%d' % MANIFEST_FORMAT] + ['%s %s' % (n, files[n]['sha256']) for n in sorted(files)]
    return hashlib.sha256('\n'.join(seed).encode('utf-8')).hexdigest(), files


def write_manifest(folder):
    """Write manifest.json for the folder's current content and return it."""
    fp, files = fingerprint(folder)
    manifest = {'builder': 'dev/ai_training/make_dataset_v5.py', 'format': MANIFEST_FORMAT,
                'seed': SEED, 'k_train': K_TRAIN, 'k_test': K_TEST,
                'fingerprint': fp, 'files': files}
    with open(Path(folder) / MANIFEST, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(manifest, indent=1, sort_keys=True) + '\n')
    return manifest


def compare_folders(out, fresh):
    """Problems between a corpus folder and a freshly built one: missing, extra or different files."""
    problems = []
    _, files_out = fingerprint(out)
    _, files_new = fingerprint(fresh)
    for name in sorted(set(files_out) | set(files_new)):
        a, b = files_out.get(name), files_new.get(name)
        if a is None:
            problems.append('%s: missing from the folder (the builder writes %d lines)' % (name, b['lines']))
        elif b is None:
            problems.append('%s: the builder does not write it any more (%d lines on disk)' % (name, a['lines']))
        elif a['sha256'] != b['sha256']:
            problems.append('%s: %d lines on disk, %d from the builder (content differs)'
                            % (name, a['lines'], b['lines']))
    return problems


def check_folder(folder, build=None):
    """Problems between `folder` and what this builder writes now; empty only when the folder is fresh.

    The corpus is rebuilt in a temporary folder with the same seeds, so the answer does not depend on
    when the folder was built or on who copied it: a folder missing a family (the first `data_v5` had no
    `help.tutorial` line at all) is reported file by file. A folder without a fingerprint is reported too,
    because nothing then proves it came from this builder."""
    folder = Path(folder)
    if not folder.is_dir():
        return ['%s: not a folder' % folder]
    problems = []
    manifest_path = folder / MANIFEST
    if not manifest_path.is_file():
        problems.append('%s: missing, so the folder carries no fingerprint' % MANIFEST)
    else:
        try:
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        except ValueError:
            manifest = None
        fp, files = fingerprint(folder)
        if not isinstance(manifest, dict) or manifest.get('fingerprint') != fp or manifest.get('files') != files:
            problems.append('%s: does not describe this folder (a file changed after the build)' % MANIFEST)
    with tempfile.TemporaryDirectory() as tmp:
        (build or (lambda d: build_folder(d)))(tmp)
        problems += compare_folders(folder, tmp)
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='E:/OpenBridgeAI/data_v5')
    ap.add_argument('--v4', default=None, help='existing v4 data folder to reuse (default: rebuild it)')
    ap.add_argument('--check', action='store_true',
                    help='rebuild in a temporary folder and compare it with --out; exit 1 on any difference')
    ap.add_argument('--write-manifest', action='store_true',
                    help='stamp --out with a fingerprint after the check finds its content fresh')
    a = ap.parse_args(argv)
    if a.check or a.write_manifest:
        problems = check_folder(a.out)
        stale = [p for p in problems if not p.startswith(MANIFEST + ': missing')]
        for p in stale:
            print('STALE', p)
        if a.write_manifest and not stale:
            manifest = write_manifest(a.out)
            print('Fingerprint written: %s' % manifest['fingerprint'])
            return 0
        if problems and not stale and not a.write_manifest:
            print('The content matches the builder, but the folder has no fingerprint: '
                  'add one with --write-manifest.')
            return 1
        if problems:
            print('Corpus DOES NOT match the builder: rebuild it with --out %s.' % a.out)
            return 1
        print('Corpus matches the builder: %s' % fingerprint(a.out)[0])
        return 0
    summary = build_folder(a.out, a.v4)
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
