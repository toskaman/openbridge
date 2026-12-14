# Rapport de preuve — ChinaPC W6 vague 2 : recherche web, soak, Day14/Day30, voix et LLM (SIMULATED)
## Commandes exécutées
```shell
python -m unittest tests.unit.test_w6_eval_emulated -v   # exit code: 1 (rouge vague 2, avant correctifs gaps)
python -m unittest tests.unit.test_w6_eval_emulated tests.unit.test_w6_eval   # exit code: 0 (49 tests)
python -m unittest tests.unit.test_ha_soak   # exit code: 0 (3 tests)
python -m unittest tests.unit.test_voice tests.unit.test_voice_oracle tests.unit.test_device_voice tests.unit.test_stt_worker tests.unit.test_mic_oracle tests.unit.test_voice_media tests.runtime.test_f90_voice_worker tests.runtime.test_stt_vram_admission tests.runtime.test_voice_layout tests.interop.test_nlu_voice tests.voice.test_partner_voice tests.voice.test_voice_e2e_simulated tests.voice.test_voice_flow_corpus tests.voice.test_voice_normalize tests.voice.test_voice_robust tests.voice.test_voice_drain_screens tests.fabric.test_audio_state tests.fabric.test_pc_audio tests.partners.test_crowpanel_audio   # exit code: 1 (279 tests, 16 erreurs preexistantes test_stt_worker)
python -m unittest tests.runtime.test_command_center   # exit code: 0 (86 tests)
python -m unittest tests.unit.test_whats_new tests.unit.test_partner_commitments   # exit code: 0 (17 tests)
python -m dev.check_docs   # exit code: 0 (106 paires)
python -m dev.check_whats_new --fix   # exit code: 0 (trimmed README.md et README.fr.md)
```
Resume: vague 2 emulee finale 42 tests + existants 18 + ha soak 4 = 64 OK (apres corrections de revue adversariale: session broker avec reconnexion, pont perime non active en preflight, unknown plug en INCOMPLETE, portes compare sans delta, latence hors fenetre indisponible, parseurs hostiles, phase4 sparse, soak borne); voix 279 executes dont 263 OK et 16 erreurs preexistantes prouvees contre HEAD (version HEAD du fichier test_stt_worker relancee isolement: 9 tests OK), relance independante identique; LLM 518 testes dont 517 OK et 1 echec preexistant OwnModelIdentity (own_model.py modifie dans l'arbre ajoute v4/v5, test HEAD inchange), relance independante identique; adaptateurs 141 OK; fabric 86 OK; docs et whats-new OK; flakiness emulee 3 passages identiques OK.
## Rouge / Vert
- Rouge (avant correctif) : python -m unittest tests.unit.test_w6_eval_emulated (vague 2) → exit code 1, FAILED (errors=2 puis failures=1 en corrections successives) : FakeClient sans cached(), constat diagnose en tuple au lieu d'objet, canal sain degrade en WARN. Auparavant vague 1 : 20 tests FAILED (failures=3, errors=13) exit 1.
- Vert (apres correctif) : python -m unittest tests.unit.test_w6_eval_emulated tests.unit.test_w6_eval tests.unit.test_ha_soak → exit code 0, 64 tests OK. Mutation vague 1 : garde info desactivee → RetainedStale FAILED exit 1, restaure OK exit 0. Mutation vague 2 sur la borne d'age du read-back : survivante annoncée — la borne cache de 30 s de l'adaptateur MQTT rend la garde equivalente (power deja None par l'adaptateur), la garde reste par defense en profondeur avec l'age rapporte.
## Fichiers modifiés
- dev/w6_eval.py — vague 2 : commande soak (echantillons JSONL flushes, tags, reboots), bridge_info_flags + ember_firmware_ok (plancher 7.4.4), alertes diagnose permit_join/canal/firmware/coordinateur, branche auth 401 layer 1, branche subscribe refuse layer 3, _wait_topics borne au lieu de spin fixe, age du read-back borne a 30 s, read-back refuse = mismatch, reboot compare sur horloge W6 des deux cotes, clock_suspect sur uptime negatif, portes firmware/appareils dans compare, preflight/trials refus config propre.
- tests/unit/test_w6_eval_emulated.py — 31 tests : 11 cas vague 1 + gaps recherche (firmware, join, canal, 401, refus subscribe, retained lent, age readback, horloge W6, portes compare) + soak (flap, reboot, hote mort, parser), cycles de puissance passes de 3 a 5.
- tests/unit/test_ha_soak.py — nouveau, 3 tests : gate consentement CLI ha soak (sans test avant), filtre entite, Undo exact sur FakeHA loopback.
- docs/partners/chinapc/DAY14_DAY30_PROTOCOL.md — nouveau : protocole de donnees precis Jour 14 et Jour 30, champs exacts, sources, unites, destination dans les gabarits.
- docs/partners/chinapc/W6_REPRODUCIBILITY.md — plancher firmware 7.4.4 et rtscts off, backup Zigbee avant flash et avant bascule, canal 15/20/25, availability, persistance Mosquitto, autosuspend USB, DB recorder deplacee, section 10 partenariat ChinaPC.
- docs/partners/chinapc/README.md — ligne protocole, ligne soak, paragraphe tests mis a jour.
- docs/partners/chinapc/DAY_14_REPORT.md et DAY_30_REPORT.md — lignes ajoutees vides (not run), aucun resultat rempli.
- README.md, README.fr.md, CHANGELOG.md — entrees whats-new 15:02 et 16:06, bloc recoupe a 3 items.
## Mutation & statique
- Mutation testing : manuelle ciblee vague 1 sur bridge_freshness (garde info desactivee) → FAILED exit 1, restaure OK. Pas de nouvel outil installe vague 2.
- Statique (types/lint/SAST) : Non execute — aucun gate lint invoque dans les commandes demandees ; py_compile OK sur dev/w6_eval.py et les fichiers de tests touches. Oracle : sous-agents independants (audits vague 0, revue adversariale vague fanout, verificateurs de suites separes de l'implementeur).
## Couches du pipeline (§4) réellement couvertes
1 Statique : partiel (py_compile seulement).
2 Unitaire + cas limites : oui (401, refus subscribe, horloges croisees, firmware aux bornes, None).
3 Property-Based : non execute — pas de generateur dans le perimetre.
4 Fuzzing : partiel (chaos HTTP et broker lent/refusant, sans corpus longue duree).
5 Mutation ciblee diff : oui vague 1 (1 mutant tue) ; vague 2 couverte par les tests gaps qui echouaient en rouge avant implementation.
6 Integration et contrats : oui (serveurs HTTP/TCP loopback reels, FakeBroker reel, FakeHA reel, vrai Executor).
7 Differentiel/Bit-exact : non execute — pas d'oracle octet par octet pour un runner de banc.
8 Concurrence/determinisme/resilience : oui (horloge injectee, broker lent 1.5 s, coupures, soak flap).
9 Systeme/E2E runtime : partiel (CLI diagnose et soak reels en loopback ; suites voix/LLM/adaptateurs completes executees ; pas de materiel reel ni de modele audio reel garanti).
## Non testé / Limites d'environnement / Risques résiduels
- Materiel reel absent : W6, ZBDongle-E, capteur et prise en transit ; preuve entierement SIMULATED/EMULATED ; DAY_14, DAY_30, DEVICE_EVIDENCE.json et HARDWARE_TEST_MATRIX.md intacts cote resultats (gabarits Day seulement completes en lignes vides not run).
- Voix reelle : les 279 tests voix sont sur mocks/stubs/workers factices ; le test piper conditionnel depend d'un exe et d'une voix presents sur la machine ; aucun WER mesure sur audio reel dans cette session (metrique documentee par la recherche, non chiffree ici).
- LLM reel : les 518 tests de routage executes passent par des brokers et transports injectes ; aucun Ollama reel ni modele .gguf reel exige ; les latences de modeles reels ne sont pas mesurees ici.
- Deux rouges preexistants de l'arbre de travail, prouves contre HEAD et laisses a leur auteur : 16 erreurs tests.unit.test_stt_worker (constantes BACKEND_ENV attendues par des tests non valides absentes de src/ai/stt_local.py ; la version HEAD du meme fichier passe 9/9 en isolement) et 1 echec tests.unit.test_ai_device_matrix.OwnModelIdentity (src/ai/own_model.py modifie ajoute openbridge-intent:v4 et :v5 a names(), le test HEAD attend l'ancien ensemble).
- Arbre git deja sale a l'ouverture (46 fichiers modifies, 16 non suivis) : les echecs ci-dessus et les diffs README/CHANGELOG melangent ce travail anterieur ; aucun de ces fichiers n'a ete ecrase par ce chantier (editions par correspondance exacte).
- Revue adversariale vague fanout : terminee et integree. 5 majeurs, 6 moyens et 3 mineurs sur dev/w6_eval.py corriges (session broker avec retry dans power-after et soak, stale non active en preflight/trials, comportement prise inconnu en INCOMPLETE, probe porte seule, compare sans delta quand incomparable, summarize compte VERIFIED sans latence, latence hors fenetre indisponible, constructeurs MQTT gardes, parseurs hostiles, etat de pont inattendu jamais OK, phase4 sparse et etat initial invalide, chemin auth de diagnose probe le broker malgre tout, plages CLI validees, ent() de soak garde, ask EOF garde, cfg.get en preflight, basis porte conditionnelle) avec 10 tests de regression. Les constats moyens restants de la revue des tests (couverture fine : branches battery/temp du soak, payloads watchers, timeouts wait_ready) sont acceptes comme risques residuels : les comportements sont ceux de l'adaptateur deja teste ailleurs et de la logique simple exercee par les cas principaux.
