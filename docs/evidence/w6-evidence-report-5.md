# Rapport de preuve — ChinaPC W6 vague 5 : recherche vague 2, purge recorder, telemetrie appareil, batterie (SIMULATED)
## Commandes exécutées
```shell
python -m unittest tests.unit.test_w6_eval_emulated.ResearchWave5   # exit code: 1 (rouge avant implementation : failures=1, errors=1)
python -m unittest tests.unit.test_w6_eval_emulated tests.unit.test_w6_eval tests.unit.test_ha_soak   # exit code: 0 (76 tests OK)
python -m dev.check_whats_new --fix   # exit code: 0 (trimmed README.md et README.fr.md)
python -m unittest tests.unit.test_whats_new tests.unit.test_partner_commitments   # exit code: 0 (17 tests OK)
python -m dev.check_docs   # exit code: 0 (106 paires)
python -m dev.device_registry --check   # exit code: 0 (59 rows)
python -m compileall -q dev/w6_eval.py tests/unit/test_w6_eval_emulated.py   # exit code: 0
```
Resume: recherche web vague 2 en 6 requetes paralleles (child aging herdsman, purge_keep_days, transmit_power, logging Z2M, DHCP/NTP, identifiants firmware appareil) ; decouverte critique : purge recorder par defaut 10 jours detruirait l historique Day 30 avant redaction, regle purge_keep_days >= 40 avant Day 0 desormais protocole et guide ; telemetrie appareil lue par la sonde (battery, linkquality, software_build_id, date_code) et batterie de porte depuis HA avec alertes a 20 ou moins ; lot W6 complet 76 OK ; gates verts.
## Rouge / Vert
- Rouge (avant implementation) : ResearchWave5 FAILED (failures=1, errors=1) exit 1 : champs telemetrie absents de la sonde, alertes batterie absentes.
- Vert (apres implementation) : ResearchWave5 2 OK ; lot W6 complet 76 tests OK exit 0 ; audit_test_diff PASS (0/0/0).
## Fichiers modifiés
- dev/w6_eval.py — _payload_fields (battery, linkquality numeriques ; software_build_id et date_code nettoyes des NUL) ; sonde etendue (door_battery depuis les attributs HA, z2m_device_battery/linkquality/software_build_id/date_code) ; alertes diagnose door_battery_low (couche 2) et device_battery_low (couche 3) a 20 ou moins avec base explicite.
- tests/unit/test_w6_eval_emulated.py — classe ResearchWave5 (2 tests : alertes pures, collecte contre FakeBroker reel avec payload telemetrie complet).
- docs/partners/chinapc/DAY14_DAY30_PROTOCOL.md — lignes purge_keep_days avant Day 0, stabilite d adresse DHCP, synchronisation NTP des deux machines avec decalage mesure, journal Z2M sur fichier avec copie a l incident, transmit_power effectif, END_DEVICE_POLL_TIMEOUT herdsman et symptome 0xe9, identifiants firmware appareil ; liste jamais publier (cle reseau, backup, token HA, mot de passe MQTT, IEEE brutes).
- docs/partners/chinapc/W6_REPRODUCIBILITY.md — section 3 renumerotee avec adresse stable, NTP deux machines, purge_keep_days 40, journal Z2M, une variable a la fois ; puces checklist purge, adresse/horloges, child aging ; compteur 54 tests emules.
- docs/partners/chinapc/README.md — liste de couverture emulee (alertes batterie).
- README.md, README.fr.md, CHANGELOG.md — entree 2026-12-14 17:39, bloc recoupe a 3 items.
## Mutation & statique
- Mutation testing : non rejoue dans cette vague (le mutant de la vague 4 sur le signe du recouvrement reste la preuve de mutation du diff courant ; les nouvelles branches batterie sont couvertes par rouge/vert et par les cas sains 87 pourcent dans les memes tests).
- Statique (types/lint/SAST) : Non execute — aucun gate lint invoque dans les commandes demandees ; compileall OK. Oracle : documentation officielle home-assistant.io (recorder purge_keep_days defaut 10, reseau DHCP reservation) et zigbee2mqtt.io (logging, OTA software_build_id optionnel), corroborees par des guides independants pour le child aging (valeur herdsman par defaut et symptome 0xe9).
## Couches du pipeline (§4) réellement couvertes
1 Statique : partiel (compileall seulement).
2 Unitaire + cas limites : oui (batterie absente, non numerique, bool rejetes par construction des types ; payloads sans champs ; NUL dans software_build_id nettoye).
3 Property-Based : non execute — pas de generateur dans le perimetre.
4 Fuzzing : partiel (payloads hostiles existants dans le lot relance).
5 Mutation ciblee diff : partiel (voir Mutation ci-dessus).
6 Integration et contrats : oui (collect_diagnosis contre FakeBroker TCP reel, payloads JSON reels).
7 Differentiel/Bit-exact : non execute — pas d oracle octet par octet pour un runner de banc.
8 Concurrence/determinisme/resilience : oui (suites existantes relancees dans le lot W6).
9 Systeme/E2E runtime : partiel (runner relance en boucle ; aucun materiel reel, aucune valeur Day 14/30 mesuree).
## Non testé / Limites d'environnement / Risques résiduels
- Materiel reel absent : tout est SIMULATED/EMULATED ; les gabarits Day 14 et Day 30 restent planning/not run, sans faux resultats.
- La valeur exacte de END_DEVICE_POLL_TIMEOUT et sa traduction en minutes dependent de la version herdsman installee : le protocole impose d enregistrer la valeur reelle et le symptome, pas une formule supposee.
- L unite de l attribut battery HA (pourcent ou volts selon l integration) reste a confirmer a l ecran le jour J ; l alerte couche 2 porte cette reserve dans son texte.
- La rotation exacte des logs Zigbee2MQTT (taille et nombre de fichiers) varie selon la version : le protocole impose la copie a chaque incident plutot qu un parametre suppose.
- Les suites fabric completes n ont pas ete relancees dans cette vague : aucun fichier src/ hors dev/w6_eval.py n a et change ; le lot W6 et les gates docs couvrent le diff.
