> **Français** · [English](ROADMAP.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Feuille de route OpenBridge

Où va OpenBridge ensuite, et où les partenaires peuvent l’orienter. Les priorités évoluent avec le matériel que
les partenaires fournissent : **un appareil sur le banc passe en tête de liste.**

Légende des statuts : 🟢 livré · 🟡 en cours · 🔵 suivant · ⚪ plus tard / concept

## Maintenant

| | Élément | Statut |
|---|---|---|
| 🕶️ | **Lunettes connectées ENGO (ActiveLook) :** la vraie ENGO 3 Photochromic est sur le banc : liaison Bluetooth, menus, notifications et Oracle VoiceAI testés les 26 et 27 novembre 2026, écrans industriels filmés le 3 décembre 2026 ([preuves](evidence/engo3-industrial-03dec.md)). Ensuite : les appuis du porteur filmés à la caméra, mesures de latence et d’autonomie sur la paire physique. | 🟡 sur le banc |
| 🖥️ | **Elecrow CrowPanel Advance 4.3 (ESP32-S3) + ESP32-H2 :** panneau de contrôle OpenBridge sur l’écran tactile, puis tests Matter / Thread, publiés sous forme de [notes pour Elecrow](partners/elecrow/ESP32-H2_MATTER_THREAD.md). [Page partenaire](partners/ELECROW.fr.md) | 🟡 en cours |
| 📊 | **Rapports de benchmark publics par appareil :** latence, taux de réussite, justesse des refus, reliés aux exécutions CI. [Rapports](benchmark/devices/README.md) : exécutions d’émulateur en CI (`python -m dev.device_bench --check`, artefact `device-bench`) plus exécutions enregistrées sur matériel réel. Ensuite : plus d’appareils, et des exécutions chronométrées sur matériel réel pour chacun. | 🟡 premiers rapports |
| 🏠 | **Passerelle Home Assistant :** lumières, prises, thermostats, lecteurs multimédias, stores, serrures et robots connus de Home Assistant (Matter, Zigbee et Thread inclus), avec consentement, relecture de l’état et annulation exacte. [Guide](HOME_ASSISTANT.fr.md) | 🟢 livré, vérifié sur une vraie instance Home Assistant (appareils de démonstration) |
| 🧰 | **Kit d’intégration partenaire :** `openbridge partner new` génère un adaptateur, un émulateur et des tests qui passent. [Guide](INTEGRATE_YOUR_DEVICE.fr.md) | 🟢 livré |
| 🤝 | **Programme partenaire :** un adaptateur, un émulateur et une suite de tests par appareil partenaire, avec un rapport de compatibilité vérifié. | 🟡 ouvert |
| 📥 | **Installation en une commande** (Windows, Linux, macOS, Docker), testée sur des machines neuves en CI ; les téléchargements publics exécutent l’édition démo (modèles publics uniquement). [Contribuer](../.github/CONTRIBUTING.fr.md) | 🟢 livré dans la 0.6.0 |

## Usage quotidien : installation, premiers pas, retours clairs

Ce qui rend OpenBridge facile à démarrer et agréable à utiliser au quotidien. Suivi dans les issues GitHub avec le label `ux`.

| | Élément | Statut |
|---|---|---|
| 📱 | **Écrans personnalisés sur le Companion** (onglets, sections, interrupteurs, curseurs, thème) et **modification depuis le téléphone** | 🟢 livré, exécution sur téléphone réel ([preuves](evidence/companion-layout-v3-28nov.md)) |
| 💬 | **Messages clairs dans la langue de l’écran** (FR/EN) au lieu de codes de route ; appareils inactifs revérifiés au lieu d’être refusés | 🟢 livré |
| ⬆️ | **Mises à jour du Companion depuis le PC** (version signalée, `adb install -r` automatique quand l’appareil est branché) | 🟢 livré |
| 🔎 | **Sonde automatique en lecture seule après la découverte** (plage de volume, applications, écran) : les fonctionnalités sont prêtes sans étape manuelle | 🟢 livré |
| 📚 | **Tutoriels par tâche** avec de vraies captures ([docs/tutorials](tutorials/README.fr.md)) | 🟢 quatre premiers |
| 🧪 | **Banc matériel nocturne** : installer l’APK, appliquer un écran, appuyer, prendre une capture, comparer, sur un vrai téléphone via le pont Windows | 🟡 script livré, planification ensuite |
| 🔗 | **Appairage par QR code** : le PC affiche un QR code, le Companion le scanne (aucun code à saisir) | 🟢 livré (Companion 0.17) |
| 📦 | **Versions signées du Companion** sur GitHub Releases, puis F-Droid | 🟡 workflow de publication livré, F-Droid ensuite |
| 📺 | **Disposition v3 sur matériel Android TV et Wear OS** (rendu, exécutions avec D-pad et écran rond) | 🔵 suivant, matériel disponible |
| 🗂️ | **Profils d’appareils en JSON** (recettes par modèle sans Python), proposés par la communauté | 🟢 livré ([guide](DEVICE_PROFILES.fr.md)) |
| 📡 | **Médias Google Cast et DLNA** pour les TV et enceintes déjà vues par la découverte (SSDP / mDNS) : lecture/pause/stop/suivant/précédent, chargement d’une URL média, volume/mute avec annulation exacte. Vérifié contre des émulateurs wire (CASTV2 TLS avec codec indépendant, SOAP HTTP avec description via le vrai parseur SSDP), via la pile des primitives et via les entités `media_player` de Home Assistant ([preuves](evidence/cast-dlna-wire-emulation-12dec.md)) ; ensuite : un récepteur et un moteur réels sur le LAN du banc | 🟢 livré, essai matériel en attente |
| 🆕 | **« Nouveautés » dans l’application** (PC et Companion) | 🟢 livré |

## Ensuite

| | Famille d’appareils | Intégrations prévues | Statut |
|---|---|---|---|
| 🏠 | Standards de la maison connectée | Contrôleur Matter natif (lumières ESPHome : adaptateur écrit, validé par émulateur, matériel en attente ; les appareils Matter, Thread et Zigbee fonctionnent déjà via la passerelle Home Assistant) | 🔵 |
| 🌐 | Réseau | Davantage de box FAI (OpenWrt et FRITZ!Box : adaptateurs en lecture seule écrits, validés par émulateur, matériel en attente) | 🔵 |
| 📺 | Écrans | Companions TV Tizen + webOS (un seul kit web), davantage de modèles Android TV / Google TV, boîtiers décodeurs, projecteurs, barres de son. [Plan des plateformes](COMPANION_PLATFORMS.fr.md) | 🔵 |
| ⌚ | Objets connectés | Davantage de lunettes connectées et de HUD, bagues, capteurs de fitness, davantage de montres Wear OS | 🔵 |
| 📱 | Systèmes du Companion | Client Linux en barre système d’abord, puis le cœur Swift (iOS + macOS), variante AAOS, prototype Playdate. [Plan des plateformes](COMPANION_PLATFORMS.fr.md) | 🔵 |
| 🤖 | Robots | Davantage de marques de robots aspirateurs et laveurs, tondeuses, robots de piscine | 🔵 |

Déjà construit et testé, en attente de davantage de matériel réel : transplantation de capacités, migration de contrôles, composeur de workflows, routage adaptatif, diagnostics d’appareils, tableaux de bord portables (voir le [README](../README.fr.md)).

## Plus tard

| | Élément | Statut |
|---|---|---|
| 📡 | **OpenBridge sans PC :** les appareils s’utilisent directement entre eux via un client sur mesure qui se met à jour tout seul et un serveur OpenBridge sur Internet. [Concept](concepts/PC_LESS_OPENBRIDGE.md) | ⚪ concept |
| 🚗 | Mobilité : bornes de recharge de VE, interfaces automobiles et de vélos électriques | ⚪ |
| 🏭 | Industrie : passerelles et bancs de test. Première étape livrée : [HUD industriel](INDUSTRIAL_HUD.fr.md) sur lunettes ENGO (MQTT, webhook HTTP, Modbus TCP en lecture seule) | 🟡 |

## Ce que les partenaires peuvent influencer

- **Priorité :** votre catégorie d’appareil remonte dès que le matériel est sur le banc.
- **Orientation des fonctionnalités :** quelles fonctionnalités inter-appareils sont construites en premier pour votre produit.
- **Scénarios de test et de benchmark :** les cas qui comptent pour votre QA et vos clients.
- **Publication :** ce qui est publié, et quand. Le matériel partagé sous NDA reste privé.
- **Profondeur de l’émulateur :** fidélité avec laquelle votre appareil est modélisé pour vos développeurs, votre QA et vos démonstrations commerciales.

Un appareil devrait figurer sur cette liste ? → [Programme partenaire](partners/README.fr.md) ·
**[info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Roadmap)** ·
[Demandes partenaires sur Discussions](https://github.com/toskaman/openbridge/discussions)

<sub>Cette feuille de route exprime des intentions, pas des engagements ni des dates. Voir le [journal des modifications](../CHANGELOG.md) pour ce qui a été livré.</sub>
