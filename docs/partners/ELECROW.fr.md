> **Français** · [English](ELECROW.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Elecrow × OpenBridge

![Vérifié par OpenBridge — elecrow-crowpanel43-01](../assets/badges/verified-elecrow-crowpanel43-01.svg)

**[Elecrow](https://www.elecrow.com)** est un partenaire matériel d’OpenBridge. Elecrow conçoit et fabrique du matériel ouvert pour les makers et les équipes produit, notamment la gamme CrowPanel d’écrans tactiles ESP32.

| Matériel | Rôle dans OpenBridge |
|---|---|
| **[CrowPanel Advance 4,3 pouces HMI (ESP32-S3)](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)** | Écran tactile IPS 800×480 avec ESP32-S3, Wi-Fi et Bluetooth LE. Objectif : un panneau de commande OpenBridge mural ou de bureau qui affiche les contrôles créés par OpenBridge et exécute l’agent ESP32 natif. |
| **Module sans fil ESP32-H2** | Radio Thread et Zigbee (IEEE 802.15.4) pour la CrowPanel. Objectif : tester Matter over Thread et Zigbee sans passer par un hub tiers. |

## Résumé

CrowPanel Advance 4,3 pouces HMI (ESP32-S3) vérifié sur matériel réel (`Verified by OpenBridge`, 5–6 déc. 2026). Panneau de remplacement (`V1.4`, MAC `98:c3:77:b1:e2:e8`) reçu le `2026-12-31` avec un sélecteur `K1` sain ; **Test 1 ESP32-H2 (`ot_rcp`) VÉRIFIÉ** le `2027-01-01` (identité Spinel HDLC-Lite, relecture radio, refus et stabilité `20/20`, [preuve](../evidence/elecrow-h2-v14-01jan.md)). Les Tests 2–6 ne sont pas encore exécutés (nécessitent un hôte OpenThread Border Router et un appareil Matter over Thread physique) ; le Test 7 (Zigbee) n’est pas pris en charge par `ot_rcp`.

## État

| Étape | État |
|---|---|
| Partenariat conclu | Fait, 24 novembre 2026 |
| Rapports envoyés à Elecrow | Premier rapport d’avancement envoyé le 2026-12-05 ; vidéo du défaut du sélecteur envoyée le 2026-12-09 |
| Intégration CrowPanel Advance 4.3 | Firmware natif IDF v5 sealed + adaptateur OpenBridge (`ob-crowpanel-0.2`, chaînes UI assainies en ASCII pur) vérifiés sur la vraie carte en USB (`COM7`) et en TCP Wi-Fi STA (`p50 4.46 ms`) les 5–6 décembre (`Verified by OpenBridge`, 3 exécutions matérielles réelles / 2 jours UTC distincts) : tuiles, taps, état, liste des appareils, boîte de confirmation Approve/Reject, audio du micro, Wi-Fi NVS `panel.set_wifi`, reconnexions rapides ([USB jour 1](../evidence/crowpanel-43-05dec.md), [fonctionnalités](../evidence/crowpanel-43-features-05dec.md), [double transport Wi-Fi](../evidence/crowpanel-43-wifi-06dec.md), [guide d’installation](../tutorials/06-crowpanel-control-panel.fr.md)) ; le 4 décembre, le modèle ESPHome Hub/Bridge, le panneau Web UI `CrowPanelBridge` et la STT française hors ligne ont aussi été vérifiés ([preuve du hub](../evidence/elecrow-crowpanel-43-04dec.md), [modèle](elecrow/crowpanel-43.yaml), [exemple de secrets](elecrow/secrets.yaml.example)). Panneau de remplacement `V1.4` reçu le `2026-12-31` (`MAC 98:c3:77:b1:e2:e8` ; `V1.4.sch` identique octet pour octet à `V1.3.sch` ; flash usine 16 Mo sauvegardée à 460800 bauds). |
| Tests Matter / Thread de l’ESP32-H2 | **Test 1 VÉRIFIÉ (`2027-01-01`) sur le panneau de remplacement `V1.4` :** le sélecteur `K1` (`1=S1`, `2=S0`) fonctionne normalement en `0 0` et `0 1` ; `wm.probe` détecte Spinel sur `rx=19, tx=20, baud=460800` (`spinel=61`) ; relecture Spinel HDLC-Lite complète (`4.3`, `openthread-esp32/-; esp32h2;  2026-12-08 13:01:36 UTC`, `THREAD`, `74:4d:bd:ff:fe:6a:3f:7d`, canaux `11..26`), relecture radio (`PHY_ENABLED=1`, `CHAN=15`, `PANID=0x1234`), refus `GET 0x7FFF` → `STATUS_PROP_NOT_FOUND (13)`, écart de validation firmware `SET PROP_PHY_CHAN=99` documenté, et stabilité RCP `20/20` (`p50 125,69 ms`, `p95 126,32 ms`, `max 127,67 ms`, 100 % FCS valide). **Tests 2–3** pas encore exécutés (nécessitent un hôte `ot-cli` / `otbr-agent`) ; **Tests 4–6** pas encore exécutés (nécessitent un appareil Matter over Thread physique) ; **Test 7 (Zigbee)** non pris en charge par `ot_rcp` ; **Test 8** stabilité RCP vérifiée `20/20`, cycles marche/arrêt Matter pas encore exécutés. [Preuve](../evidence/elecrow-h2-v14-01jan.md), [notes ESP32-H2](elecrow/ESP32-H2_MATTER_THREAD.md), [retour technique](elecrow/TECHNICAL_FEEDBACK.md). |
| Entrée dans le [rapport de compatibilité matérielle](../HARDWARE_TEST_MATRIX.md) | Inscrit comme partenaire avec elecrow-crowpanel43-01 (exécutions natives du 5 décembre) et crowpanel-advance-43-01 (exécutions Hub/Bridge du 4 décembre) |

Comme pour chaque appareil, rien n’est revendiqué avant d’être vérifié sur le matériel réel. Les résultats d’émulateur, s’il y en a, sont étiquetés comme résultats d’émulateur.

## Note de banc : 11 décembre 2026 (aucune nouvelle vérification du panneau)

La CrowPanel a participé à un banc Wi-Fi multi-appareils le 11 décembre 2026, mais aucune session avec le panneau
n’a été établie. Il s’agit d’une note de banc et d’environnement ; elle ne confirme ni n’infirme les résultats des
5–6 décembre.

| Contrôle | Observé |
|---|---|
| COM7 (CH340) | Présent sur le PC |
| Jeton CrowPanelBridge | Configuré ; écoute LAN sur 18799 |
| `crowpanel_ip` | `null` |
| Hub via l’API de statut 18765 | 2 appareils (Companion + émulateur hors ligne) ; aucune session du panneau |
| `/crowpanel/hub` sur 18799 | 0 appareil |
| `/crowpanel/scan` | Délai dépassé après 30 s |
| `/crowpanel/push_message` | `400` ; aucune IP de panneau connue |
| IP du panneau | Non confirmée. Un hôte visible en ARP mais ne répondant ni au ping ni en HTTP n’a pas été identifié comme le panneau |

Le reçu complet est dans [la preuve croisée](../evidence/wifi-cross-device-11dec.md). La dernière preuve réelle du
panneau reste [USB jour 1](../evidence/crowpanel-43-05dec.md),
[fonctionnalités](../evidence/crowpanel-43-features-05dec.md) et
[double transport Wi-Fi](../evidence/crowpanel-43-wifi-06dec.md).

### Ce qui faciliterait le prochain banc

1. **Un seul objet de santé.** C’est maintenant implémenté et testé unitairement : `/api/v2/crowpanel/status` et
   `/crowpanel/hub` exposent le même objet `health` avec `crowpanel_ip`, `last_scan`, `last_scan_at`, `state` et
   `reason` (`NO_PANEL` quand aucune adresse de panneau n’est connue). Le champ `ok` du hub reflète `health.ok` : false
   pour `NO_PANEL` ou `NO_LISTENER`, true pour `READY`. Un envoi sans panneau renvoie `409 NO_PANEL` au lieu d’un `400`
   générique. L’écouteur refuse aussi une deuxième écoute sur son port. Ce n’est pas rejoué sur le panneau physique.
2. **Une passerelle série prise en charge.** Le chemin USB natif utilise `serial_gateway.py` du dépôt
   BridgeWindows-v4 ; packager une commande supportée dans OpenBridge, ou épingler la version et le chemin exacts.
3. **Découverte.** Annoncer le panneau natif en mDNS, ou documenter l’IP statique / la réservation DHCP attendue
   par `OPENBRIDGE_CROWPANEL_IP`, pour ne pas avoir à deviner l’adresse.
4. **Un seul écouteur par port.** Deux processus serveur écoutaient sur 18799 pendant le banc et exposaient des
   comptes de hub différents (2 contre 0). Échouer vite sur un second bind, ou indiquer quel processus possède le port.
5. **Garder le jeton.** Le contrôle par jeton a fonctionné ; restez obligatoire et affichez la source du jeton dans
   la console sans imprimer sa valeur.

## Comment fonctionne le panneau

La CrowPanel exécute l’agent ESP32 d’OpenBridge avec un écran tactile allant jusqu’à 8 tuiles, une liste allant jusqu’à 12 appareils et une boîte de dialogue Approve / Reject, sur une liaison chiffrée avec le PC ([firmware](https://github.com/toskaman/BridgeWindows-v4/tree/main/agents/esp32-ob/crowpanel), [guide d’installation](../tutorials/06-crowpanel-control-panel.fr.md)). Elle prend en charge deux transports : branchement USB (`serial_gateway.py`) ou provisionnement NVS du Wi-Fi une fois via `panel.set_wifi`, pour que le panneau se connecte directement à OpenBridge en TCP LAN lorsqu’il est débranché et alimenté par un chargeur USB. Dans OpenBridge, `src/adapters/crowpanel.py` envoie les tuiles et lit les taps, et `PanelLoop` lie chaque tuile à une fonction Python, afin qu’un tap sur le panneau puisse piloter n’importe quel appareil contrôlé par OpenBridge. Le panneau ne peut qu’afficher des tuiles et signaler des taps : les commandes, les fichiers et les autres méthodes de l’agent sont refusés à la fois par l’adaptateur et par le firmware. `src/adapters/crowpanel_emulator.py` parle le même protocole pour les tests sans la carte.

La version ESPHome du panneau (le [modèle](elecrow/crowpanel-43.yaml)) rejoint OpenBridge via `CrowPanelBridge` sur le port 18799. ESPHome ne peut pas utiliser la liaison chiffrée ; ce pont parle donc HTTP en clair avec un jeton partagé : depuis le 6 décembre 2026, son port réseau ne s’ouvre que si le PC connaît le même jeton que le panneau (`OPENBRIDGE_CROWPANEL_TOKEN`, ou l’entrée de coffre `crowpanel-bridge-token`, égale à `ob_hub_token` dans le `secrets.yaml` du panneau), le jeton n’est lu que dans l’en-tête `X-OpenBridge-Token`, et `OPENBRIDGE_CROWPANEL_IP` refuse toute autre adresse. Préférez le firmware natif ci-dessus lorsque le réseau du panneau est partagé.

Le 30 décembre 2026, le réglage et l’annulation (Undo) du rétroéclairage de la version ESPHome (luminosité et alimentation) ont été vérifiés sur le vrai panneau ([compte rendu, en anglais](../evidence/crowpanel-43-esphome-undo-30dec.md)). Aucun casque n’a été utilisé.

### Panneau ESPHome : configurer le jeton sur le PC (obligatoire depuis le 6 décembre 2026)

Si vous utilisez la version ESPHome du panneau, donnez à OpenBridge la même valeur que `ob_hub_token` dans le `secrets.yaml` du panneau. Sinon, OpenBridge n’ouvre pas le port 18799 et le panneau ne peut plus se connecter.

```powershell
# Windows, recommended, from the OpenBridge folder: kept encrypted in the vault (asks for the value, nothing in the shell history)
python -c "import getpass; from src.fabric.credential_vault import Vault; Vault().put('crowpanel-bridge-token', getpass.getpass('ob_hub_token: '))"
# or, any system: an environment variable (PowerShell shown; Linux and macOS: export OPENBRIDGE_CROWPANEL_TOKEN=...)
setx OPENBRIDGE_CROWPANEL_TOKEN "<same value as ob_hub_token>"
```

Redémarrez ensuite OpenBridge. Sa console affiche `[CrowPanelBridge] Listening on 0.0.0.0:18799 (token from vault, ...)` (ou `from environment`) en cas de succès, et `[CrowPanelBridge] No LAN listener: no token configured` sinon. Facultatif : `OPENBRIDGE_CROWPANEL_IP=<adresse du panneau>` refuse toute autre machine.

## Ce à quoi OpenBridge s’est engagé

Ces engagements sont suivis dans [partners.json](partners.json) et vérifiés en CI ([COMMITMENTS.md](COMMITMENTS.fr.md)), afin qu’ils ne puissent pas disparaître silencieusement.

1. **Crédit partenaire.** Elecrow est inscrit comme partenaire matériel dans la section partenaires du README, avec un lien direct vers la page produit CrowPanel Advance 4,3 pouces.
2. **Crédit dans le dépôt et les rapports.** Elecrow est crédité, avec un lien vers elecrow.com, dans le [README](../../README.fr.md), le [guide d’installation](../QUICKSTART.fr.md) et le [rapport de compatibilité matérielle](../HARDWARE_TEST_MATRIX.md), ainsi que sur le site du projet.
3. **Rapport ESP32-H2.** Un court rapport technique sur les tests Matter et Thread de l’ESP32-H2, publié dans [elecrow/ESP32-H2_MATTER_THREAD.md](elecrow/ESP32-H2_MATTER_THREAD.md) une fois les tests exécutés.
4. **Autorisation média.** Voir ci-dessous.

## Autorisation média

Accordée le 24 novembre 2026 par l’auteur d’OpenBridge : **Elecrow peut réutiliser les captures d’écran et les vidéos des démonstrations d’intégration OpenBridge sur ses canaux officiels.**

Une mention « OpenBridge » avec un lien vers https://github.com/toskaman/openbridge est appréciée. Les images de démonstration peuvent montrer en arrière-plan des appareils d’autres marques (TV, montres, téléphones) ; ceux-ci restent les marques de leurs propriétaires.

## Contact

info@lepcpro.fr (anglais ou français).
