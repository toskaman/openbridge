> **Français** · [English](MATTER_PLAN.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Contrôleur Matter natif : plan par phases

Les appareils Matter, Thread et Zigbee appairés dans Home Assistant fonctionnent déjà aujourd’hui via le
[pont Home Assistant](HOME_ASSISTANT.fr.md). Un contrôleur OpenBridge *natif* (sans Home Assistant
nécessaire) est un projet important, conditionné par le matériel ; cette page présente le plan, phase par phase, avec des
conditions honnêtes. Rien ici n’est affirmé avant d’avoir tourné contre de vrais appareils ou le programme officiel de
certification.

## Phase 0 — Vocabulaire (terminée)

- `src/fabric/matter_tlv.py` : encodage/décodage Tag-Length-Value avec bornes et erreurs en mode fail-closed.
- `tests/fabric/test_matter_tlv.py` : vecteurs dérivés à la main (dans les deux sens), batterie d’entrées malformées,
  fuzz de round-trip à graine fixe, et chargeur facultatif pour les vecteurs officiels
  (`tests/fabric/matter_tlv_vectors.json`, ignoré par git ; à extraire des exemples de la spécification Matter
  ou de TestTLV de connectedhomeip).

## Phase 1 — Sécurité des sessions (suivante, sans matériel)

- PASE (mise en service par code d’appairage) : SPAKE2+ sur P-256 avec les vecteurs de test officiels. Nécessite une implémentation
  P-256 (nouvelle ; `cpace.py` ne contient que X25519) ou une décision sur une dépendance éprouvée.
- CASE (sessions opérationnelles) : handshake de type Sigma, validation de la chaîne NOC contre la racine Rene.
- Couche de messages : paquets chiffrés avec identifiants de session, compteurs et retransmission, d’abord en boucle locale, puis avec un vrai appareil.
- Condition : interopérabilité du handshake avec un vrai appareil Matter (ampoule ou prise) sur le banc.

## Phase 2 — Mise en service (nécessite matériel + radio)

- Canal de mise en service BLE (ce PC n’a pas d’adaptateur Bluetooth aujourd’hui ; il faut un dongle ou un
  canal téléphone relayé), ou mise en service via des réseaux Wi-Fi/Thread déjà intégrés.
- Analyse de QR code / code manuel, provisionnement réseau, émission de NOC, bootstrap ACL.
- Découverte mDNS des nœuds prêts à la mise en service (`_matterc._udp`) en étendant `src/fabric/mdns.py`.
- Condition : mettre en service un appareil réinitialisé en usine depuis OpenBridge seul, deux fois de suite.

## Phase 3 — Clusters utiles (nécessite du matériel)

- OnOff, LevelControl, ColorControl, Thermostat, DoorLock (verrouillage uniquement, jamais de déverrouillage — même politique
  que Home Assistant), WindowCovering, bases de MediaPlayback.
- Pour chaque cluster : tables d’adaptateur typées (READ/WRITABLE/COMMANDS/POLICY), vérification par relecture,
  Undo exact lorsque c’est réversible, testé en soak comme le pont HA.
- Condition : l’équivalent de `ha soak` contre des appareils Matter natifs, avec le même niveau d’honnêteté.

## Phase 4 — Position de certification (bien plus tard)

- Exécutions du programme de test officiel, dossier de certification, scénario de routeur de frontière Thread.
- Non commencé, non planifié ; le pont Home Assistant reste la voie Matter prise en charge.

## Non-objectifs

- Remplacer le pont Home Assistant (il reste : plus de types d’appareils, intégrations communautaires).
- Toucher aux alarmes, caméras, portes de garage ou portails (même politique partout dans OpenBridge).
