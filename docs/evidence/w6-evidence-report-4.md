# Rapport de preuve — ChinaPC W6 vague 4 : recherche web, canaux calcules, last_seen, availability, docs precises (SIMULATED)
## Commandes exécutées
```shell
python -m unittest tests.unit.test_w6_eval_emulated.ResearchWave3   # exit code: 1 (rouge avant implementation : failures=2, errors=3)
python -m unittest tests.unit.test_w6_eval_emulated.ResearchWave3.test_channel_geometry_and_best_pick   # exit code: 1 (mutant signe du recouvrement, apres implementation)
python -m unittest tests.unit.test_w6_eval_emulated tests.unit.test_w6_eval tests.unit.test_ha_soak   # exit code: 0 (74 tests OK)
python -m dev.check_whats_new --fix   # exit code: 0 (trimmed README.md et README.fr.md)
python -m unittest tests.unit.test_whats_new tests.unit.test_partner_commitments tests.unit.test_w6_eval_emulated.ResearchWave3   # exit code: 0 (22 tests OK)
python -m dev.check_docs   # exit code: 0 (106 paires)
python -m dev.device_registry --check   # exit code: 0 (59 rows)
python -m compileall -q dev/w6_eval.py tests/unit/test_w6_eval_emulated.py   # exit code: 0
```
Resume: recherche web en 8 requetes paralleles (availability, canaux Wi-Fi, firmware Silicon Labs, recorder SQLite, backup coordinateur, autosuspend USB, MQTT retained/LWT, methodologie soak) ; 3 ecarts code fermes avec 5 tests emules nouveaux (lot W6 complet 74 OK) ; protocole Day14/Day30 et guide enrichis (metriques de reprise avec denominateurs, commandes recorder exactes, secret du backup coordinateur, geometrie du banc, livrables ChinaPC et experiences annexes optionnelles) ; mutant signe tue ; gates docs verts.
## Rouge / Vert
- Rouge (avant implementation) : ResearchWave3 FAILED (failures=2, errors=3) exit 1 : fonctions de canal absentes, findings overlap/last_seen/availability absents, parser sans --wifi-channel.
- Vert (apres implementation) : lot W6 complet 74 tests OK exit 0 ; une attente manuelle du test corrigee apres preuve par les bandes calculees (best_zigbee_channel(11) = 11, garde 46 MHz, le code avait raison) ; mutant du signe de recouvrement : test FAIL (2 != -2) exit 1, restaure OK.
## Fichiers modifiés
- dev/w6_eval.py — zigbee_band_mhz, wifi_band_mhz, channel_guard_mhz, best_zigbee_channel ; findings channel_wifi_overlap/channel_wifi_advice/channel_wifi_guard ; lecture last_seen (last_seen_disabled, last_seen_advice) et availability (device_availability_offline, device_availability_meaning) ; probe collect_diagnosis etendue (wifi_channel, z2m_device_last_seen, z2m_device_availability) ; option CLI diagnose --wifi-channel (1..13).
- tests/unit/test_w6_eval_emulated.py — classe ResearchWave3 (5 tests) ; BridgeBroker param device_availability.
- docs/partners/chinapc/DAY14_DAY30_PROTOCOL.md — lignes last_seen, availability, backup coordinateur secret, variante de firmware, identifiants PAN sans network_key, geometrie du banc, autosuspend ; ligne recorder avec commandes exactes ; ligne Wi-Fi avec garde calculee ; section metriques de reprise (episodes en runs, disponibilite observee, temps de reprise moyen et pire cas, taux de decharge batterie, croissance recorder) ; commande sysfs exacte pour l autosuspend.
- docs/partners/chinapc/W6_REPRODUCIBILITY.md — section firmware (ember seul ecrit le backup, secret du fichier, variante hw/sw_flow) ; checklist canal avec --wifi-channel et valeurs calculees ; puce last_seen/availability ; procedure recorder exacte (trio db+wal+shm, integrity_check, .recover) ; section 10 enrichie (livrables exacts pour ChinaPC, annexe fabricant, experiences annexes optionnelles decidees apres Day 14) ; compteur de tests emules 52.
- docs/partners/chinapc/README.md — ligne diagnose (--wifi-channel, last_seen, availability) et liste de couverture emulee.
- README.md, README.fr.md, CHANGELOG.md — entree 2026-12-14 17:14, bloc recoupe a 3 items.
## Mutation & statique
- Mutation testing : manuelle ciblee sur le signe du recouvrement dans channel_guard_mhz (retour positif au lieu de negatif) : test FAIL exit 1, restaure vert. audit_test_diff.py sur le diff git des tests : PASS (0/0/0) ; le fichier emule non suivi reste hors portee de git diff.
- Statique (types/lint/SAST) : Non execute — aucun gate lint invoque dans les commandes demandees ; compileall OK. Oracle : bandes de frequences calculees depuis les centres de canaux standards (2405+5*(n-11) Zigbee, 2412+5*(n-1) Wi-Fi) corroborees par plusieurs guides independants ; faits availability/backup corroborés par la page officielle zigbee2mqtt.io et des guides croises.
## Couches du pipeline (§4) réellement couvertes
1 Statique : partiel (compileall seulement).
2 Unitaire + cas limites : oui (bornes de canaux 10/99 rejete, bool rejete, garde nulle, recouvrement, payload last_seen absent/present, availability absent/offline/online).
3 Property-Based : non execute — pas de generateur dans le perimetre.
4 Fuzzing : partiel (payloads hostiles existants relances dans le lot W6).
5 Mutation ciblee diff : oui (1 mutant signe tue, restaure).
6 Integration et contrats : oui (collect_diagnosis contre FakeBroker TCP reel avec topics availability).
7 Differentiel/Bit-exact : non execute — pas d oracle octet par octet pour un runner de banc.
8 Concurrence/determinisme/resilience : oui (innerve par les suites existantes relancees : broker lent, coupures, TTL).
9 Systeme/E2E runtime : partiel (runner CLI et suites relances ; aucun materiel reel, aucune mesure Day 14/30 reelle).
## Non testé / Limites d'environnement / Risques résiduels
- Materiel reel absent : rien de cette vague n est prouve sur le ChinaPC W6 ni le ZBDongle-E ; tout est SIMULATED/EMULATED ; les gabarits Day 14 et Day 30 restent planning/not run.
- Pages officielles Zigbee2MQTT inaccessibles en rendu direct (redirection JavaScript) : faits availability (1500 min passif, ping actif 10 min, desactive par defaut) et backup (ember/zstack seuls) corroborés par l extrait de la page officielle dans les resultats de recherche et au moins deux guides independants ; a reverifier sur la version installee le jour J (le protocole impose d enregistrer les valeurs reelles).
- La persistance udev de la regle autosuspend sous Home Assistant OS reste a verifier sur la machine reelle apres une mise a jour OS ; le protocole demande le controle sysfs a chaque point de controle.
- Les variantes de firmware sw_flow relevees dans des rapports communautaires (reset NCP sous OTA) sont documentees comme piste de diagnostic, pas comme fait etabli sur le dongle livre.
- Aucune promesse de materiel supplementaire : les experiences annexes de la section 10 sont optionnelles et decidees apres Day 14 sur mesures, conformement a la regle deja ecrite du partenariat.
