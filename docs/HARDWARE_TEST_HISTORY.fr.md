> **Français** · [English](HARDWARE_TEST_HISTORY.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Historique des tests matériels (26–28 oct. 2026, archivé)

> Lignes historiques conservées telles quelles. Certaines affirmations sont remplacées par la
> matrice générée ci-dessus (aspirateur désormais lié au propriétaire et piloté, multi-PC
> implémenté, Companion 0.10.0, flotte de VM prouvée). Voir `DEVICE_EVIDENCE.json`.

# Matrice des tests matériels (archive)

| Scénario | Statut | Preuve |
|---|---|---|
| Découverte et inspection USB Android (12 faits) | REAL_HARDWARE_VERIFIED | Xiaomi 11T Pro (Android 14) ; phase A de EVIDENCE_LEDGER |
| Android ADB Wi-Fi (`adb connect <ip>:5555` classique) | REAL_HARDWARE_VERIFIED | Android TV, section TV de EVIDENCE_LEDGER ; appairage du débogage sans fil (`_adb-tls-connect`) : REAL_HARDWARE_VERIFIED sur une Galaxy Watch7 (code saisi par le propriétaire) |
| Modification d’une application facultative + annulation exacte | REAL_HARDWARE_VERIFIED | physical-package-receipt.json, agent-loop-receipt.json |
| Crash pendant une transaction + récupération | REAL_HARDWARE_VERIFIED | crash-recovery-receipt.json |
| Android TV via ADB Wi-Fi (autorisé après une invite à l’écran) | REAL_HARDWARE_VERIFIED | section TV de EVIDENCE_LEDGER |
| Android TV comme relais BLE sur le LAN | REAL_HARDWARE_VERIFIED (6 annonceurs) | fabric-tv-relay-redacted-1440.png |
| TV avec/sans autorisation BLE | INTEGRATION_VERIFIED (logique d’état du Companion) | — |
| Freebox non authentifiée | REAL_HARDWARE_VERIFIED | API publique + mDNS |
| Inventaire LAN autorisé de la Freebox | REAL_HARDWARE_VERIFIED | 127 hôtes / 12 actifs |
| Jeton Freebox révoqué | INTEGRATION_VERIFIED | test_freebox_auth.py |
| OpenWrt / routeur inconnu | NOT_SUPPORTED | non implémenté |
| BLE local (PC) | NOT_SUPPORTED sur ce PC (aucun adaptateur) | ble_local status BLE_UNAVAILABLE |
| BLE via relais Android | REAL_HARDWARE_VERIFIED (téléphone Xiaomi, 9–13 annonceurs) | section relais de EVIDENCE_LEDGER |
| BLE via proxy ESPHome | NOT_SUPPORTED | non implémenté |
| Même appareil via plusieurs transports | REAL_HARDWARE_VERIFIED (Freebox : mDNS ×3 + API) | captures du fabric |
| Appareil visible uniquement dans l’inventaire LAN | REAL_HARDWARE_VERIFIED | 12 hôtes visibles uniquement par la Freebox |

Historique (26 oct.), depuis tous terminés — voir EVIDENCE_LEDGER. Anciennes procédures matérielles en attente : (1) activer « Installer via USB » dans MIUI, installer le Companion depuis le panneau du relais, activer le Bluetooth, autoriser « Appareils à proximité », appairer avec le code affiché à l’écran, activer les scans, scanner 8 s ; (2) sur l’Android TV, activer Options pour les développeurs > Débogage sans fil et appairer ; (3) débrancher le câble USB pendant l’état EXECUTING d’une modification d’état d’application et vérifier la récupération du journal.

## Device Runtime v2 (branche feat/device-runtime-v2)

| Scénario | Statut | Preuve / reproduction |
|---|---|---|
| Diagnostics Freebox en lecture seule (connexion, optique FTTH, capteurs système, état Wi-Fi, présence LAN) | REAL_HARDWARE_VERIFIED | commit ed3c0f8, Freebox v7 fw 4.13.1 : `python -m dev.freebox_diag` (toutes les constatations OBSERVED) |
| Diagnostics Android (batterie, stockage, durée de fonctionnement, Wi-Fi, CPU, mémoire, niveau de correctif) | REAL_HARDWARE_VERIFIED sur Android TV et téléphone Xiaomi | dev/runtime_v2_smoke.py |
| Lien ADB perdu pendant une lecture (TV, Wi-Fi) | REAL_HARDWARE_VERIFIED | dev/transport_loss_smoke.py → PARTIAL, DEVICE_UNAVAILABLE, réattachement par identité |
| Transport USB perdu pendant une écriture | REAL_HARDWARE_VERIFIED : débranchement physique du câble (pendant la phase d’annulation) et `adb reconnect` côté hôte ; les deux QUARANTINED → récupération exacte | dev/link_loss_write_smoke.py, EVIDENCE_LEDGER |
| Appareil remplacé sur le même lien/IP | SIMULATED_VERIFIED | `test_device_replaced_under_same_link` → IDENTITY_CHANGED |
| Relais qui disparaît / est révoqué, TV éteinte, timeout, requêtes concurrentes, relecture incohérente, redémarrage du serveur | SIMULATED_VERIFIED | `tests/runtime/test_primitives.py` |
| Vieillissement du relais, adresses tournantes, indicateurs anti-usurpation | SIMULATED_VERIFIED | `tests/runtime/test_relay_health.py` |
| PC Windows via l’agent BridgeWindows du propriétaire (liste blanche en lecture seule : sys.diag, nombre de proc.list, 4 valeurs de registre) | REAL_HARDWARE_VERIFIED (second PC, Windows 10 build 17763 x64, agent x86) | `python -m dev.windows_bridge_smoke` + `tests/runtime/test_windows_bridge.py` |

## Ajouts du 27 oct.
| Scénario | Statut | Preuve |
|---|---|---|
| Galaxy Watch7 44 mm (SM-L310, Android 16) appairée par débogage sans fil, catégorie `watch`, read_facts 15 constatations | REAL_HARDWARE_VERIFIED | PR #15 |
| Exercice de crash : 5 points d’arrêt de processus pendant une vraie écriture, récupération du journal avec relecture exacte | REAL_HARDWARE_VERIFIED (téléphone, 5/5) | PR #12, #13 |
| PC Windows via l’agent BridgeWindows, en lecture seule ; auto-mise à jour de l’agent 64 bits | REAL_HARDWARE_VERIFIED | PR #8, #11 |
| Conseil en direct de l’API Meta Model (`muse-spark-1.3`, faits synthétiques) | REAL (API en direct) | PR #16 |
| Aspirateur robot Tuya | DISCOVERED uniquement (inventaire Freebox) | nécessite la clé Tuya IoT locale du propriétaire ; jamais contournée |

## Mises à jour matérielles ultérieures — 27 octobre 2026

Les lignes originales ci-dessus décrivent leurs révisions enregistrées. Les [balayages de capacités par appareil](DEVICE_CAPABILITIES.fr.md) et le [registre des preuves](evidence/EVIDENCE_LEDGER.md) plus récents consignent :

- Touches, lancement d’application, tactile et état d’alimentation de l’Android TV exercés lorsqu’il est éveillé ; l’échec précédent en veille est conservé.
- Blackview BV9300 Pro : touches, tactile, lancement de YouTube, modification et restauration exactes du volume et de la luminosité.
- Galaxy Watch7 : actions ADB directes PC-vers-montre et restauration exacte du volume lorsqu’elle est éveillée ; la mise en veille peut expirer. Ce n’est pas une preuve de contrôle Montre-vers-TV.
- Xiaomi : les écritures d’entrée/réglages sont restées refusées ; les faits lisibles et le lancement d’application autorisé sont des résultats distincts.
- BridgeWindows v4 : authentification mutuelle et MAC des messages, sans chiffrement des charges utiles ; les lignes remplacées ne décrivent pas le protocole actuel. L’intégration multi-PC d’OpenBridge reste non implémentée.

Ce sont des résultats matériels existants enregistrés par des contributeurs, et non de nouvelles expériences matérielles répétées pendant cet audit. Voir le [travail restant](archive/RELEASE_STATUS.md) pour les portes d’intégration ouvertes.
