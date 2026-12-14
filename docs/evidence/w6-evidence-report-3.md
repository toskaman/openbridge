# Rapport de preuve — ChinaPC W6 vague 3 : backend STT, dette W6, optimisations, relances completes (SIMULATED)
## Commandes exécutées
```shell
python -m unittest tests.unit.test_stt_worker   # exit code: 0 (16 tests OK, apres correctif compute_type env)
python -m unittest tests.unit.test_ai_device_matrix.OwnModelIdentity   # exit code: 0 (5 tests OK)
python -m unittest tests.unit.test_w6_eval_emulated tests.unit.test_w6_eval tests.unit.test_ha_soak   # exit code: 0 (69 tests OK)
python -m unittest tests.fabric.test_chaos_network tests.fabric.test_mqtt tests.fabric.test_mqtt_z2m_sensors tests.fabric.test_home_assistant tests.runtime.test_watchers tests.unit.test_transactions   # exit code: 0 (86 tests OK)
python -m unittest tests.unit.test_voice tests.unit.test_voice_oracle tests.unit.test_device_voice tests.unit.test_stt_worker tests.unit.test_mic_oracle tests.unit.test_voice_media tests.runtime.test_f90_voice_worker tests.runtime.test_stt_vram_admission tests.runtime.test_voice_layout tests.interop.test_nlu_voice tests.voice.test_partner_voice tests.voice.test_voice_e2e_simulated tests.voice.test_voice_flow_corpus tests.voice.test_voice_normalize tests.voice.test_voice_robust tests.voice.test_voice_drain_screens tests.fabric.test_audio_state tests.fabric.test_pc_audio tests.partners.test_crowpanel_audio   # exit code: 0 (279 tests OK)
python -m unittest <lot LLM elargi 16 modules>   # exit code: 0 (365 tests OK)
python -m unittest <lot LLM adjacent 7 modules>   # exit code: 1 (84 tests, 1 echec preexistant dataset_v5, voir ci-dessous)
python -m unittest discover -s tests/partners   # exit code: 0 (136 tests OK)
python -m unittest tests.interop.test_sim_fleet tests.integration.test_nightly_soak_cycle tests.unit.test_nightly_soak tests.unit.test_nightly_bench   # exit code: 0 (31 tests OK)
python -m dev.check_whats_new --fix   # exit code: 0 (trimmed README.md et README.fr.md)
python -m unittest tests.unit.test_whats_new tests.unit.test_partner_commitments   # exit code: 0 (17 tests OK)
python -m dev.device_registry --check   # exit code: 0 (59 rows)
python -m dev.check_docs   # exit code: 0 (106 paires)
python scripts/verify/clean_install_check.py --venv %TEMP%\ob-w6-clean-venv2 --port 18901   # exit code: 0 (8/8 PASS)
python -m compileall -q <fichiers touches>   # exit code: 0
```
Resume: STT 16/16 OK (rouge 16 erreurs avant implementation) ; own_model solde (attente test alignee sur v4/v5 du code) ; W6 emule 47 tests (42 + 5 dette) et lot W6 complet 69 OK ; fabric etape 5 : 86 OK ; voix 279/279 OK (ete 263 OK + 16 erreurs vague 2) ; LLM elargi 365 OK ; adaptateurs partenaires 136 OK + sim/nightly 31 OK ; docs et whats-new OK ; installation propre 8/8 PASS ; mutation couche 1 tuee puis restauree.
## Rouge / Vert
- Rouge (avant correctif) : tests.unit.test_stt_worker 16 ERROR (BackendSelection, IdleTTL, Chunked, SupervisedWorker) ; test_names_cover_cli_spellings FAIL (v4/v5/Python) ; lot voix FAILED failures=1 errors=10 apres implementation STT (double _RecordingWorker sans kwarg backend) corrige par alignement de signature ; mutant couche 1 (garde ha_error desactivee) : test_layer1_warns FAILED exit 1.
- Vert (apres correctif) : test_stt_worker 16 OK ; OwnModelIdentity 5 OK ; lot voix 279 OK ; ReviewDebt 5 OK apres restauration du mutant ; audit_test_diff PASS (high=0 medium=0 low=0).
## Fichiers modifiés
- src/ai/stt_local.py — selection de backend (OB_STT_BACKEND, OB_STT_WHISPER_MODEL, OB_STT_WHISPER_COMPUTE), chargement faster-whisper cote worker, TTL d'inactivite par worker (OB_STT_IDLE_TTL_S), transcribe_chunks/transcribe_stream bornees, plancher RAM whisper 1 Go.
- tests/unit/test_ai_device_matrix.py — attente names() alignee sur OWN.V4_MODEL_ID/V5_MODEL_ID.
- tests/runtime/test_f90_voice_worker.py — signature _RecordingWorker alignee (device/backend) sur le nouveau contrat.
- dev/w6_eval.py — couche 1 WARN si /api/config refuse apres ping OK ; _wait_topics pre-check cache ; _z2m_session reconnexion client mort + throttle 2 s injectable ; run_soak ordonnancement par echeances ; cmd_soak fsync par echantillon.
- tests/unit/test_w6_eval_emulated.py — ports morts bind-and-hold, serve_forever poll_interval=0.05, spin fixes remplaces par _wait_topics borne asserte, payloads watchers assertes, classe ReviewDebt (5 tests).
- tests/fabric/test_chaos_network.py, tests/fabric/test_home_assistant.py, tests/partners/httpfake.py — serve_forever poll_interval=0.05.
- scripts/verify/clean_install_check.py — attente readiness bornee 60 s a 0.25 s, serveur toujours termine en finally.
- .github/workflows/verify.yml — cache pip sur le job test, compileall avant la suite.
- README.md, README.fr.md, CHANGELOG.md — entree 2026-12-14 16:54, bloc recoupe a 3 items.
## Mutation & statique
- Mutation testing : manuelle ciblee sur la nouvelle garde couche 1 (if ha_error -> if False) : test_layer1_warns FAILED exit 1, restaure OK (ReviewDebt 5 OK). audit_test_diff.py sur le diff des fichiers de tests suivis par git : PASS (0/0/0) ; le fichier emule non suivi est hors portee de git diff.
- Statique (types/lint/SAST) : Non execute — aucun gate lint invoque dans les commandes demandees ; compileall OK sur les fichiers touches. Oracle : suites du depot elles-memes et mutant manuel.
## Couches du pipeline (§4) réellement couvertes
1 Statique : partiel (compileall seulement).
2 Unitaire + cas limites : oui (selection backend, TTL, chunked invalides, timeouts wait_ready, session morte).
3 Property-Based : non execute — pas de generateur dans le perimetre.
4 Fuzzing : partiel (chaos HTTP et broker lent/refusant des suites existantes relancees).
5 Mutation ciblee diff : oui (1 mutant couche 1 tue, restaure).
6 Integration et contrats : oui (serveurs HTTP/TCP loopback reels, FakeBroker reel, vrai Executor).
7 Differentiel/Bit-exact : non execute — pas d oracle octet par octet pour un runner de banc.
8 Concurrence/determinisme/resilience : oui (horloge injectee, TTL reel 0.25 s, broker lent, coupures).
9 Systeme/E2E runtime : partiel (CLI et suites completes relancees ; pas de materiel reel, pas d audio reel, pas de modele LLM reel).
## Non testé / Limites d'environnement / Risques résiduels
- Materiel reel absent : W6 ChinaPC (SZBOX), ZBDongle-E Sonoff et charges Zigbee en transit ; preuve entierement SIMULATED/EMULATED ; DAY_14_REPORT.md, DAY_30_REPORT.md, DEVICE_EVIDENCE.json et HARDWARE_TEST_MATRIX.md sans faux resultats.
- Voix reelle : aucun audio reel transcrit par Whisper ou MMS dans cette session (workers stubs) ; aucun WER mesure ; le test piper conditionnel depend de la machine.
- LLM reel : aucun Ollama ni modele reel sollicite ; latences reelles non mesurees.
- Echec preexistant trouve dans le lot LLM adjacent (hors lot vague 2) : tests.unit.test_ai_training_dataset_v5.DatasetV5.test_prompt_carries_the_live_catalog FAIL (tv_volume_step absent du prompt). Cause prouvee hors diff de cette vague : src/runtime/nl_router.py modifie dans l arbre (+493 lignes vs HEAD, WIP du proprietaire), test inchange vs HEAD. Laisse a son auteur.
- Discover complet du depot non execute dans cette vague : lots cibles ci-dessus (voix 279, LLM 365+84, W6 69, fabric 86, partenaires 167) relances ; un run discover complet reste la validation CI.
- CI modifiee non poussee : cache pip et ordre compileall valides par lecture, pas par un run GitHub reel.
