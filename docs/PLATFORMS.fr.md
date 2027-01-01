> **Français** · [English](PLATFORMS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Résumé des plateformes OpenBridge

OpenBridge fonctionne sous Windows, Linux et macOS, en x64 et ARM64. Le
runtime de l’application repose uniquement sur la bibliothèque standard de Python 3.14 — aucun paquet tiers
à installer, aucun compilateur nécessaire (version 3.14.4 épinglée en CI ; les versions antérieures ne sont
ni testées ni prises en charge). Utilisez `python3` là où un guide écrit
`python` sous Linux/macOS.

## Couverture CI (ce qui est prouvé, pas seulement affirmé)

- `verify.yml` : suite unitaire complète (`python -m unittest discover -s tests`) plus
  `compileall` sur les runners Windows, Ubuntu et macOS Intel, à chaque changement.
- `macos-weekly.yml` : la même suite sur puce Apple (`macos-26`), une fois par semaine.
- `cleanroom.yml` (déclenchement manuel, lourd) : construit ARTIFACT A une fois, puis
  installe et exécute le laboratoire clean-room en 8 contrôles
  (`scripts/verify/clean_install_check.py` : venv isolé, imports limités à la bibliothèque standard,
  démarrage → CLI → UI → démo hors ligne → diagnostics → arrêt propre
  avec contrôle des processus orphelins) sur 6 cibles hébergées — `windows-2025`, `ubuntu-24.04`,
  `macos-15-intel`, `macos-26`, `ubuntu-24.04-arm`, `windows-11-arm` — plus un
  conteneur Debian. La dernière exécution verte et les preuves par cible sont référencées
  dans [RELEASE_STATUS.md](archive/RELEASE_STATUS.md).
- CI navigateur : Playwright Chromium sous Ubuntu, plus Chromium et WebKit sous
  macOS (`tests/e2e/*_smoke.py`).
- `android.yml` : compilation de l’APK Companion et contrôles appareil/émulateur.

Le premier lancement de l’interface graphique sous macOS est couvert par la CI, pas testé à la main.

## Notes par plateforme

| Domaine | Windows | Linux | macOS |
|---|---|---|---|
| Runtime | Pris en charge, principal hôte de développement | Pris en charge | Pris en charge |
| Liaison serveur | Uniquement en loopback `127.0.0.1:18765` (ou `--port`) sur toutes les plateformes |
| Coffre de secrets | Windows DPAPI (chiffrement par utilisateur) | Aucun coffre de l’OS intégré : autorisation Freebox désactivée | Identique à Linux |
| Bluetooth PC | `bleak` + projections BLE Windows | `bleak` | `bleak` (selon l’adaptateur) |
| Relais Companion | Toutes les plateformes : un relais Android appairé remplace l’adaptateur du PC |
| `adb` | Platform-tools dans le PATH sur toutes les plateformes | | |

## Companion Android

Application Java native (`companion/android`), sans bibliothèque tierce, compilée avec
les outils du SDK uniquement (`python -m dev.build_companion`). `minSdk 26`, `targetSdk 34`.
Vérifiée sur un vrai téléphone (Android 14), Android TV 11 et Galaxy Watch7 ; voir
[ANDROID_COMPANION.md](ANDROID_COMPANION.fr.md) et les notes de version dans
`docs/release/COMPANION_0_*.md`. La couverture émulateur (images AVD officielles) est
étiquetée EMULATOR partout où elle apparaît et n’est jamais présentée comme une preuve matérielle.
L’émulateur de casque PICO (PICO OS 6) est couvert de la même manière : voir
[PICO_EMULATOR.md](PICO_EMULATOR.fr.md).

## Modèles par plateforme

Les modèles Meta locaux fonctionnent partout où Ollama fonctionne (les trois plateformes de bureau).
Glimmer 30B nécessite environ 14 Go de VRAM pour le déport sur GPU et un réglage propre à l’hôte
(voir [TROUBLESHOOTING.md](TROUBLESHOOTING.fr.md)) ; Llama 3.2 3B fonctionne sur
CPU. Aucun modèle payant n’est intégré ; une IA que vous connectez manuellement
([AI_PROVIDERS.md](AI_PROVIDERS.fr.md)) fonctionne sur n’importe quelle plateforme (coffre de secrets de l’OS
sous Windows, variable d’environnement ailleurs). Les empreintes des modèles sont épinglées dans `config/runtime_models.json` et
vérifiées avant toute inférence sur chaque plateforme.
