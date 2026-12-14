# Rapport de preuves vague 6 — audit complet, nettoyage sûr, boucles d'amélioration

Date : 2026-12-14 (heure de Paris). Banc : ChinaPC (SZBOX) W6 + Sonoff ZBDongle-E.
Tout est SIMULATED / EMULATED en loopback. Aucune case de `DAY_14_REPORT.md`,
`DAY_30_REPORT.md`, `DEVICE_EVIDENCE.json`, `HARDWARE_TEST_MATRIX.md` remplie :
le matériel réel est toujours en transit.

## Sauvegarde avant audit

- `E:\Hackatons\OpenBridge\backups\openbridge-20261214-174627.zip` : 16465 fichiers,
  source 2973391803 octets, zip 2169143266 octets.
- SHA256 `7a9a2f2570d5c77acecdac71a37109c8132d5e635fe65d4d310adc4ee0bd5318`.
- Exclus : `__pycache__`, caches pytest/ruff/node uniquement.

## Rouge avant / Vert après

Loop 1 (bugs réels, quantité déjà rapportée aux vagues 2 à 5 pour le détail) :
- STT : `push-to-talk clip ... at most 15 s` en rouge, puis clamp
  `size=min(size, MAX_SECONDS*RATE*2)` dans `_split_chunks` ; suite worker 18 OK.
- UPnP : XML tronqué produisait un `ParseError` brut en rouge, puis
  `IGDBlocked('malformed XML refused')` ; suite interop 6 OK.

Loop 2 (fidélité des émulateurs), rouge d'abord :
- `tests.partners.test_httpfake_faults` avant implémentation :
  `Ran 4 tests ... FAILED (failures=3)`, chemin rapide vert.
- Après implémentation : `Ran 8 tests ... OK` (2 Sonoff availability +
  1 FakeHA 400 + 5 httpfake). Correctifs : `availability_payload()` sur
  `Snzb02ldEmulator`/`Snzb06pEmulator`, `bridge_state_payload(state=)` et
  `mqtt_payloads(state='online')` validés par `ValueError` sur
  `ZbdongleEBridgeEmulator` ; FakeHA POST JSON invalide ou non-dict → 400 sans
  appliquer d'appel ; `Quiet.latency_s` / `trickle_s` additifs dans
  `tests/partners/httpfake.py`, défauts 0.0 donc chemin rapide inchangé.
- Régression : `test_home_assistant + test_mqtt_z2m_sensors` = 44 tests OK ;
  partners = 141 tests OK (136 + 5 nouveaux, delta exact).

Loop 3 (tests rapides purs + déflake), par 4 sous-agents à propriété exclusive :
- c1 : `inside` Event + scrutation `sys._current_frames()` bornée avec assert ;
  `ConcurrentSamePress` 5 PASS consécutifs, module OK. Vérifié par l'orchestrateur :
  module dans le lot ci-dessous.
- f90 : snapshot `threading.enumerate()` + scrutation bornée 5 s, échec explicite ;
  module 17 tests × 5 PASS consécutifs côté agent. Assertions inchangées.
- `tests/unit/test_report_plain_text.py` créé : 55 tests (report 26, plain_text 29),
  `Ran 55 tests in 0.002s OK` côté agent.
- `tests/fabric/test_cpace_edges.py` créé : 28 tests de bord non couverts par
  `test_cpace.py`/`test_cpace_vectors.py`.
- Vérification orchestrateur : `test_report_plain_text + test_cpace_edges +
  test_cpace + test_cpace_vectors` = 105 tests OK (55+28+22, 1 skip vecteurs
  brouillon absent) ; `test_c1_amplify_probe + test_f90_http_harden` = 22 tests OK.

Loop 4 (micro-correctif issu de la Loop 3) :
- Rouge : `Leb128NegativeTests` échoue proprement, thread toujours vivant après 2 s
  (`leb128(-1) did not return within 2 s`, `FAILED (failures=1)`), sans accrocher la suite.
- Vert : garde `if n < 0: raise ValueError` dans `src/fabric/cpace.py:leb128`
  (unique appelant interne `lv()` avec `len(data)`, donc zéro changement pour les
  entrées valides) ; `test_cpace_edges` = 29 tests, lot CPace = 51 tests OK.

Boucles finales relancées après toutes les modifications :
- Lot W6 : `test_w6_eval + test_w6_eval_emulated + test_ha_soak` = 76 tests OK
  (54 émulés + 18 existants + 4 soak, delta exact).
- Jeu fabric étape 5 : `test_chaos_network + test_mqtt + test_mqtt_z2m_sensors +
  test_home_assistant + test_watchers + test_transactions` = 89 tests OK
  (86 + 2 availability + 1 FakeHA 400), relancé une seconde fois après la
  réécriture du broker ci-dessous : 89 OK.
- Partners : 141 tests OK après nettoyage.

## Mutation testing

Script `%TEMP%\mutate_sonoff.py` (validation availability supprimée dans les deux
classes, exécution, restauration octet pour octet) :
- Muté : `Ran 2 tests ... FAILED (failures=2, errors=2)`.
- Restauré : `Ran 2 tests ... OK`, `file_restored_identical=True`.
Le mutant est tué. Les injections httpfake ont leur rouge/vert documenté ci-dessus.

## Oracle indépendant

Les comptages se recoupent par addition de deltas connus (76, 89, 141, 105 ci-dessus),
pas par la seule auto-déclaration des scripts de test. Le serveur UI a été sondé
hors du check : `status=200 openbridge_in_body=True len=46632` sans `_site`,
ce qui a exclu le nettoyage comme cause de l'échec clean-install initial.

## Audit du diff de tests

- Arbre complet contre HEAD : FAIL (high=7 medium=11 low=11). Triage : les findings
  hors fichiers de la vague 6 (`test_voice`, `test_stt_worker`, `test_edition`,
  `test_glasses_industrial`, `test_conversation_context`) sont du WIP du propriétaire
  non commité, pas écrits par cette vague.
- Diff scopé vague 6 (`git diff HEAD -- <9 fichiers>`, octets bruts via Python) :
  FAIL initial (high=4, les `except` vides du `LoopbackBroker` de
  `test_mqtt_z2m_sensors.py`, code des vagues 1 à 5 non commité). Corrigé pour de vrai :
  boucles d'acceptation et de lecture réécrites avec `select.select` sur l'état
  observable, erreurs socket réelles enregistrées dans `broker.errors` au lieu d'être
  avalées. Résultat : PASS (high=0 medium=0 low=6), et `test_mqtt_z2m_sensors`
  (11 tests) OK après réécriture.
- Les 6 LOW restants sont documentés, pas masqués : 3 `sleep` du httpfake sont
  l'injection de panne elle-même (`latency_s`/`trickle_s`) ; 2 intervalles de
  scrutation bornée 0.01 des tests déflakés c1/f90, toujours couplés à une assertion
  sur deadline ; 1 `sleep(0.01)` de `test_home_assistant.py` hors des hunks de la vague.
- Les 3 nouveaux fichiers de tests (untracked) n'ont produit aucun finding dans
  l'audit arbre complet.

## Nettoyage sûr

Inventaire avant suppression : 77 cibles, 92,52 Mo. Supprimés : tous les
`__pycache__`, `.pytest_cache`, `.ruff_cache`, `.neon_artifacts`, `dist/`, `_site/`.
Résultat : `REMOVED=77 FAILED=0`, `PYCACHE_LEFT=0`.
Preuve d'innocuité : `git status` sans aucune suppression de fichier suivi ;
conservés intacts : `artifacts/` (captures), `runs/` (modèles entraînés),
`FRONTIER_LAB/` (labo de recherche), `readme-review/`, le film du site.
Le premier audit scopé avait rapporté un PASS vide à cause d'un diff écrit en
UTF-16 par PowerShell ; il a été régénéré en octets bruts et a alors correctement
échoué avant le correctif broker. L'incident est consigné ici, pas passé sous silence.

## Gates

- `tests.unit.test_whats_new + test_partner_commitments` : 17 tests OK ;
  `dev.check_whats_new --fix` a tronqué les deux README (bloc à 3 entrées).
- `dev.device_registry --check` : `registry OK (59 rows), matrix in sync`.
- `scripts/verify/clean_install_check.py` : premier essai 7/8, `server-start-ui`
  en échec. Diagnostic prouvé : le port par défaut 18799 est tenu par un serveur
  du propriétaire préexistant (PID 10524, démarré le 2026-12-13, `-m src.server`,
  réponse 401 sur `/`) ; le serveur du check mourait donc sur bind. Relancé avec
  `--port 18947` (vérifié libre) : 8/8 PASS. Aucune modification du code produit.
- `dev.check_docs` : FAIL `AGENTS.fr.md: heading levels differ from English`.
  Prouvé préexistant et hors vague : `git status` montre `AGENTS.md` modifié par le
  propriétaire (+23 lignes, 4 titres Token Shield ajoutés) et `AGENTS.fr.md` intact.
  La vague 6 n'a touché ni l'un ni l'autre ; correction laissée au propriétaire.

## Commandes exécutées

Toutes depuis `E:\Hackatons\OpenBridge\OpenBridge`, Python 3.14 stdlib uniquement :

```
python -m unittest tests.partners.test_httpfake_faults            # rouge: FAILED (failures=3), puis vert dans le lot de 8
python -m unittest tests.fabric.test_mqtt_z2m_sensors.SonoffAvailabilityPayloadTests tests.fabric.test_home_assistant.Configuration.test_garbage_post_body_is_400_not_a_handler_crash tests.partners.test_httpfake_faults   # Ran 8 tests OK
python -m unittest tests.fabric.test_home_assistant tests.fabric.test_mqtt_z2m_sensors   # Ran 44 tests OK
python -m unittest discover -s tests/partners -t .                # Ran 141 tests OK (×2, avant et après nettoyage)
python -m unittest tests.unit.test_report_plain_text tests.fabric.test_cpace_edges tests.fabric.test_cpace tests.fabric.test_cpace_vectors   # Ran 105 tests OK (skipped=1)
python -m unittest tests.runtime.test_c1_amplify_probe tests.runtime.test_f90_http_harden   # Ran 22 tests OK
python -m unittest tests.fabric.test_cpace_edges.Leb128NegativeTests   # rouge: FAILED (failures=1), puis vert après garde
python -m unittest tests.unit.test_w6_eval tests.unit.test_w6_eval_emulated tests.unit.test_ha_soak   # Ran 76 tests OK
python -m unittest tests.fabric.test_chaos_network tests.fabric.test_mqtt tests.fabric.test_mqtt_z2m_sensors tests.fabric.test_home_assistant tests.runtime.test_watchers tests.unit.test_transactions   # Ran 89 tests OK (×2)
python -m unittest tests.unit.test_whats_new tests.unit.test_partner_commitments   # Ran 17 tests OK
python -m unittest tests.fabric.test_cpace_edges tests.unit.test_report_plain_text   # Ran 84 tests OK, code de sortie 0 (LASTEXITCODE=0, sans pipeline)
python -m dev.check_whats_new --fix                               # trimmed README.md / README.fr.md
python -m dev.device_registry --check                             # registry OK (59 rows)
python -m dev.check_docs                                          # FAIL préexistant (voir Gates)
python scripts/verify/clean_install_check.py --venv %TEMP%\ob-clean-venv6 --port 18947   # 8/8 PASS, code de sortie 0
python %TEMP%\mutate_sonoff.py %TEMP%\sonoff_backup.py            # muté FAILED, restauré OK, fichier identique
python <skill>\scripts\audit_test_diff.py --diff-file %TEMP%\wave6.diff   # PASS (high=0 medium=0 low=6)
```

Codes de sortie explicites : les boucles déflake des agents ont rapporté
`EXIT 0` à chacune des 5 répétitions (c1 et f90) ; le relancement sans pipeline
`test_cpace_edges + test_report_plain_text` a rendu `LASTEXITCODE=0` ;
le clean-install sur port libre a rendu le code de sortie 0 de l'outil ;
le premier clean-install (port 18799 déjà pris) a rendu 7/8 avec échec prouvé
de collision, pas un code 0. Les verdicts `Ran N tests ... OK` cités dans le
texte sont la sortie unittest elle-même ; le code du pipeline PowerShell
(`Select-String`) est pollué par l'encodage et n'est jamais cité comme preuve.

## Non testé / Limites / Risques résiduels

- Aucune preuve matérielle : BIOS Restore-on-AC/photo, énumération froide du dongle
  `1a86:55d4` sur le W6 réel, `/dev/serial/by-id` réel, firmware coordinateur livré
  et variante de flux, reprise porte `unknown` → événement, `power_on_behavior`
  réel de la prise, intégrité SQLite HA après coupures réelles, les trois durées
  d'attente de readiness, persistance USB autosuspend sous mises à jour HAOS,
  correspondance minutes du `END_DEVICE_POLL_TIMEOUT` herdsman (valeur à enregistrer,
  formule non supposée), unité de l'attribut batterie HA (pourcent contre volts).
  Même liste que les rapports de vagues 2 à 5 : rien n'a été vérifié sur matériel.
- Voix : aucun audio réel transcrit (WER non mesuré). LLM : aucune latence Ollama réelle.
- CPace : comportements documentés non corrigés, relevés par les tests de bord —
  garde `t == 0` d'`elligator2` inatteignable pour ce P ; `x25519`/`share` acceptent
  scalaire nul et u d'ordre faible (seul `isk` refuse le secret nul) ; asymétrie
  `decode_u`/`encode_u` au-dessus de P. Le garde `t == 0` mort et les entrées d'ordre
  faible sont hors périmètre de cette vague et relèvent d'une décision protocole.
- Échec préexistant hors vague : `test_ai_training_dataset_v5.
  test_prompt_carries_the_live_catalog` (WIP `src/runtime/nl_router.py` du propriétaire).
- `unittest discover` complet non lancé localement ; les changements CI (cache pip,
  `compileall` en premier) ne sont ni poussés ni exécutés sur GitHub.
- Sur cette machine, tout futur `clean_install_check.py` sans `--port` échouera tant
  que le serveur du propriétaire tiendra le 18799 : utiliser un port libre vérifié.
