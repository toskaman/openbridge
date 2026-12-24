# Release test plan — OpenBridge (A→Z)

Checklist de release. Chaque ligne = un test reproductible avec sa **preuve attendue**.
Priorités : **P0** = bloquant release · **P1** = requis avant annonce publique · **P2** = durcissement continu.
Environnements : **W6** = serveur réel de banc (Windows, 192.168.1.28) · **VM** = machines jetables E:\VMTests · **CI** = GitHub Actions.

## 0. Préparation

- [P0] Snapshot de l'état W6 avant tests destructifs (backup `C:\ProgramData\OpenBridge\*.bak-*`, export vault liste des clés) — preuve : restauration testée sur un fichier.
- [P0] Horloge W6 / fuseau Europe/Paris vérifiés (les fenêtres horaires en dépendent).

## 1. Installation novice (zéro commande)

- [P0] Windows vierge (VM) : « Install OpenBridge.cmd » seul, sans Python préinstallé → serveur démarré, page d'accueil joignable — preuve : HTTP 200 sur 18765 + premières lignes de log.
- [P0] Ubuntu VM : installeur unique, aucun message d'erreur non expliqué — preuve : log d'installation sans `error:`.
- [P0] Mint VM : idem Ubuntu.
- [P0] Reprise après échec réseau simulé (coupure pendant téléchargement) : relance = reprise propre, pas d'état à moitié installé.
- [P1] Installation sur C: refusée/gérée proprement si le disque système est trop petit (< seuil) — message clair, aucun résidu.
- [P1] Désinstallation propre : services/tâches/process supprimés, données conservées ou purge explicite — preuve : plus aucun listener 18765/18799/9876.
- [P1] Double-clic « Start OpenBridge.cmd » deux fois = une seule instance serveur (garde anti-doublon) — preuve : un seul PID `src.server`.
- [P2] Installation macOS (CI uniquement, jamais verte à ce jour) — investiguer puis re-tester.

## 2. Découverte et snapshot appareils

- [P0] Tuya LAN (salon + couloir) présents au boot dans `/api/fabric` et le graphe — preuve : `HAS_SALON/HAS_COULOIR`.
- [P0] **Lecture Tuya en échec** (appareil occupé par le script mouvement) : l'appareil reste visible dégradé (état inconnu), jamais effacé — preuve : test `test_ingest_tuya_degraded` vert + ligne graphe présente.
- [P0] Zigbee2MQTT : tous les capteurs vus, `last_seen` frais (< 5 min pour le mouvement) — preuve : API Z2M 8080.
- [P0] Shelly H&T + AirGradient : valeurs plausibles (T°/HR/CO₂) remontées en MQTT local sans cloud — preuve : topics `zigbee2mqtt/…` + AirGradient live.
- [P1] Redécouverte après perte : couper le Wi-Fi d'une prise Tuya 2 min, rallumer → réapparition snapshot < 2 min sans restart serveur.
- [P1] webOS TV, BLE advertiser, robot vacuum : présents, catégories correctes, pas de doublons dans le graphe.
- [P1] Persistance après restart serveur : même inventaire (± appareils réellement éteints) — preuve : diff des deux listes vide.
- [P2] Fuzz discovery (suite existante 3798 subtests) toujours verte.

## 3. Commandes texte FR/EN (novice)

- [P0] FR « éteins/allume la lumière du salon » (accents, sans accents, MAJUSCULES) → résolu, exécuté, **VERIFIED**, état réel relu — preuve : transactions `tx-…` VERIFIED.
- [P0] EN « turn off/on the living room light » → résolu vers la même prise (pont vocabulaire) — preuve : même `device_key` que FR.
- [P0] EN « turn off the tv » + FR « éteins la télé » → `tv_sleep` sur la vraie TV.
- [P0] Approbation obligatoire : execute sans approve = 400 ; preview ≠ intent = refus — preuve : codes HTTP.
- [P0] Appareil inexistant (« lumière de la cuisine ») → aucune exécution, message honnête (escalation/clarification), jamais d'action devinée.
- [P1] « éteins tout » / « turn off everything » → comportement assumé et documenté (aujourd'hui : escalation honnête ; si multi-cibles implémenté : preview énumère tout avant exécution).
- [P1] Ambiguïté (« la lumière » seule) → `needs_clarification` avec candidats, pas d'exécution.
- [P1] Texte vide → 400 propre ; gibberish → escalation propre, aucun crash (logs sans traceback).
- [P1] Session/companion : même phrase via le companion Android → même transaction VERIFIED (voir §6).
- [P2] Formulation naturelle longue (« tu peux éteindre la lumière du salon s'il te plaît ? ») → résolu ou clarification.

## 4. Modèle IA

- [P0] **Modèle absent/non prêt** (l'état actuel du W6) : les ordres déterministes passent sans lui ; toute question libre répond « indisponible » honnêtement, jamais d'hallucination d'exécution — preuve : oracle `source: unavailable`.
- [P0] Modèle local prêt (llama 8081) : une question libre (§ oracle) répond en français, sans exécuter d'action non approuvée.
- [P0] Bascule provider : couper le modèle local en pleine conversation → failover ou dégradé propre, session conservée.
- [P1] Route intelligente : une demande ambiguë est routée au bon tier (rules → modèle) avec `provenance.parser` correct dans la réponse.
- [P1] Provider test endpoints (`/api/v2/ai/providers/test`) : clé invalide = erreur claire, aucun secret dans la réponse/les logs.
- [P1] Réponses FR pour entrée FR, EN pour entrée EN (oracle inclus — aujourd'hui le template d'indisponibilité répond toujours en français : à corriger ou assumer).
- [P2] Latence : parse déterministe < 2 s ; oracle modèle < 30 s avec timeout propre.
- [P2] Contexte conversationnel : « éteins-la » après une mention détecte la bonne cible ou demande clarification.

## 5. Voix

- [P0] STT FR (faster-whisper local) : phrase synthétique FR → transcription exacte — preuve : « Éteins la lumière du salon. » en 2,6 s (fait le 22/12).
- [P0] STT EN : phrase EN synthétique → transcription exacte (à faire : équivalent EN de la preuve FR).
- [P0] STT depuis le **micro du companion** (pas de la synthèse) : phrase réelle parlée dans l'app → transcript fidèle.
- [P0] **Voix FR sur W6** : TTS navigateur en français audible (Edge) ; voix SAPI FR absente sur le W6 (seules en-US) — décider : installer voix FR SAPI ou assumer TTS navigateur, puis tester dans l'UI réelle.
- [P1] Installation STT par l'UI (`/api/v2/voice/stt/install`) sur VM sans modèle → téléchargement + test de transcription.
- [P1] Changement de langue voix dans les réglages UI (FR→EN→FR) sans restart.
- [P1] Audio invalide/vide → erreur propre UI (« Tapez la commande à la place »), aucun crash serveur.
- [P2] Audio Long (> cap 700 Ko) → 413 propre.

## 6. Companions (Android / iOS / desktop)

- [P0] Ordre texte depuis le Xiaomi réel → exécution VERIFIED sur la vraie lumière, réponse dans l'app.
- [P0] « PC injoignable » ne se reproduit plus : vérifier les mises à jour hors-ligne affiche un état clair, pas un faux négatif — preuve : app à jour 0.42.0+ confirmée.
- [P0] Self-update companion : nouvelle version publiée → proposition + installation + redémarrage app sans perte de liaison.
- [P1] Relais coupé (kill agent 18871) : l'app affiche l'état réel, se reconnecte seule au retour.
- [P1] Ordre vocal depuis le companion (micro téléphone → STT serveur → exécution).
- [P1] Deux companions simultanés (Xiaomi + émulateur) : pas de collision de session.
- [P2] Basse batterie / app tuée par Android : reprise au relaunch sans ré-appairage.

## 7. CrowPanel (matériel réel, à refaire à chaque release firmware)

- [P0] Toggle ×3 (allumer/éteindre/rallumer, 5 s entre taps) : écran et lampe suivent à chaque tap — preuve : vidéo type `crowpanel-toggle-cycle_123521.mp4`.
- [P0] État réel affiché = état relu après commande (jamais bloqué sur ALLUMÉ) — preuve : tuile + lampe cohérentes.
- [P0] Redémarrage **serveur** : le panneau se reconnecte seul (scellé) et reçoit ses tuiles sans aucun tap — preuve : log `pushing N device tiles`.
- [P0] Pin/unpin : Edit → PIN visible, tuile en vue Tuiles, **persistance après redémarrage complet du panneau** (débranché/rebranché).
- [P0] Cooldown 500 ms : double-tap rapide = une seule action.
- [P0] Réglages — luminosité : slider à droite = max, à gauche = nettement plus sombre (mapping inversé pleine échelle).
- [P0] Réglages — veille 10 s : écran noir sans activité ; **un tap réveille sans déclencher** l'action dessous ; retour à 5 min par défaut.
- [P1] Coupure Ethernet/Wi-Fi du panneau 1 min puis retour : reconnexion auto + tuiles à jour.
- [P1] Appareil re-découvert (ex. couloir revenu) : apparaît en liste Appareils sans restart panneau — preuve : ligne hub + écran.
- [P1] Build firmware **avec** OB_WIFI_SSID/PASS (sinon panneau muet) + PSK + hôte W6 — preuve : workflow de build documenté `build_flash_crowpin3.ps1`.
- [P2] Veille 30 s / 3 min / 10 min : chaque délai mesuré au chronomètre (±1 s).

## 8. Mouvement et automatisations

- [P0] Fenêtre silencieuse 09:00–17:45 tous les jours : aucun allumage dans la fenêtre, allumage normal hors fenêtre — preuve : log `SUPPRESSED (quiet window)` horodatés.
- [P0] Extinction 10 s après dernier passage (réarmement à chaque passage) — preuve : `TIMER_EXPIRED` + `turn_off verified`.
- [P0] Z2M tué : le capteur se tait, puis **reprise automatique** au redémarrage de Z2M (tâche boot, instance unique) — preuve : log ts sans flap MQTT (une seule instance).
- [P1] Changement de fenêtre via le skill `motion_schedule` (add_quiet_window) puis rechargement à chaud sans restart du script.
- [P1] Workflow multi-étapes : création UI → exécution → traces visibles ; échec d'une étape = arrêt propre rapporté.
- [P1] Timer/scheduler : déclenchement à l'heure, pas de double exécution après restart serveur.
- [P2] Changement d'heure (DST) : fenêtre toujours 09:00–17:45 heure locale.

## 9. Résilience serveur / reboot

- [P0] Reboot complet du W6 : serveur, Z2M, Mosquitto, motion, Holo UI (plein écran écran 1) et panneau reconnectés **sans intervention** < 5 min — preuve : logs de démarrage horodatés + captures.
- [P0] Kill -9 du serveur puis relance : snapshot reconstruit, appareils liés présents (dégradés au pire).
- [P1] Kill Z2M / Mosquitto séparément : seuls leurs domaines tombent, le reste répond.
- [P1] Disque presque plein (VM) : échec d'écriture log = le serveur continue et le signale, jamais de « succès » fantôme.
- [P2] Veille Windows du W6 désactivée ou reprise propre (politique d'alimentation documentée).

## 10. Déplacement du serveur (autre PC du LAN)

- [P0] Nouveau serveur sur autre IP : panneau, companion et appareils se reconnectent **sans reflash ni ré-appairage manuel** (mDNS/auto-découverte de l'hôte) — preuve : test sur VM/IP changée.
- [P1] Ancienne IP en cache sur un appareil : détection + mise à jour de la config exposées dans l'UI en un clic.

## 11. Sécurité

- [P0] CSRF : POST sans token = 403 ; token valide requis même en loopback — preuve : batterie phase 1 (403 avant token).
- [P0] Aucun secret (vault, PSK, tokens) en clair dans les logs, les réponses ou Git — preuve : grep des logs + `git log -p` ciblé.
- [P0] Canal scellé v5 : un agent sans PSK valide est refusé — preuve : log `bad signature`/refus.
- [P1] Mosquitto LAN : auth obligatoire + ACL écriture seule pour les clients distants (AirGradient) ; loopback anonyme limité à 127.0.0.1.
- [P1] Pare-feu W6 : ports 9876/18799 ouverts sur les bons profils (privé **et** public si NIC en Public).
- [P2] Audit CodeQL : zéro nouvelle alerte sur le diff de release.

## 12. CI / GitHub

- [P0] PR de release : 3/3 checks requis verts avant merge (aucun merge forcé).
- [P0] `main` protégée : push direct refusé (vérifié le 22/12) — le flux PR reste la seule voie.
- [P1] macOS : runner jamais vert historiquement — qualifier (infra vs code) avant de le rendre bloquant ou l'exclure explicitement.
- [P1] Dependabot : PRs de dépendances traitées ou fermées motivées, pas d'accumulation.
- [P2] Build firmware reproductible depuis un clone frais (script documenté, env vars listées sans secrets).

## 13. Partenaires (matériel réel, non destructif)

- [P0] AirGradient : MQTT live + soak multi-heures sans perte (taux de perte consigné) — mail milestone après preuve.
- [P0] SSK : **aucun test exigeant un disque vide** tant que les données sont dessus ; tests clone/débit uniquement sur copie.
- [P1] Shelly H&T : cadence de remontée mesurée (bouton SET + USB-C) consignée dans la fiche partenaire.
- [P1] SONOFF SNZB-04PR1 : détecté et piloté via OpenBridge (preuve log + action).
- [P1] Magedok : séquence écran réel intégrée à la fiche partenaire (médias du 22/12 inventoriés) ; photo/vidéo dédiées du propriétaire avant envoi externe.
- [P2] ThermoCeram : branchements après les fêtes, suivi promis tenu (mail de remerciement déjà prêt).

## Critères de release (go / no-go)

- **Go** : tous les P0 verts avec preuves consignées (logs, captures, transactions VERIFIED, vidéos panneau) ; PR #release mergée avec 3/3 checks ; CHANGELOG + README EN/FR « What's new » à jour (max 3 puces) ; firmware flashé = firmware commité (hash de build noté).
- **No-go** : un P0 rouge, un secret dans un log, une tuile panneau fausse, un ordre novice qui exécute la mauvaise cible ou se tait sans réponse.
