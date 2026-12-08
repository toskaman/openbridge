> **Français** · [English](DEVICE_CAPABILITIES.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Capacités des appareils — catalogue et mesures (27 oct. 2026, nuit)

Le catalogue est servi sur `GET /api/v2/catalog` ; la prise en charge par appareil est mesurée avec la primitive `device_capabilities`. Les nouvelles fonctions sont construites en composant des actions du catalogue : `device_macro` (Android, jusqu’à 20 étapes sous un seul consentement qui les énumère), `tuya_command`/`tuya_setting`, et `pc_job`. Chaque écriture exige le consentement du propriétaire ; les réglages dont la valeur est lisible sont restaurés exactement, tout le reste est déclaré irréversible.

## Android (téléphone, Android TV, montre Wear OS) — `device_action`
| Famille | Actions |
|---|---|
| Touches de télécommande | power, wakeup, sleep, home, back, menu, search, app switch, D-pad + OK, volume ±, mute, channel ±, last channel, play/pause, stop, next, previous, rewind, fast-forward, TV input, settings, guide, info, captions, notifications, chiffres 0–9 (43 touches sur TV, 37 ailleurs) |
| Souris / tactile | tap, appui long, swipe/drag à des fractions de l’écran (touchpad dans l’interface) |
| Texte | saisie de texte dans le champ qui a le focus |
| Applications / web | liste des applications lançables, lancement d’une application, ouverture d’une URL http(s) |
| Réglages (annulation exacte) | volume multimédia, luminosité de l’écran, délai d’extinction de l’écran |
| État | écran allumé/éteint/économiseur d’écran et application au focus |

## Mesures sur les appareils du propriétaire
| Appareil | Sonde | Exercé | Résultat |
|---|---|---|---|
| Android TV (Android 11) | 43 touches, tactile, texte, 17 applications lançables, luminosité + délai lisibles ; volume multimédia non lisible via `cmd media_session` | réveil, volume ±, mute ×2, D-pad, home, chaîne ±, info, retour, liste des applications, lancement de YouTube, swipe + tap sur le touchpad, extinction, rallumage | **tout VERIFIED / EXECUTED** (deuxième exécution, TV réveillée) : YouTube est devenue l’application au focus ; extinction → `asleep`, rallumage → `awake` avec le lanceur au focus. La première exécution s’est bloquée uniquement parce que la TV était en veille profonde. |
| Téléphone (Xiaomi, Android 14) | 37 touches, tactile, 85 applications, les 3 réglages lisibles | touches, volume, luminosité, lancement d’application, swipe, tap | lectures et lancement d’application OK. Même avec « USB debugging (Security settings) » activé, Android a continué à refuser `INJECT_EVENTS` / `WRITE_SETTINGS` : MIUI ne l’applique qu’après le renouvellement de l’autorisation de débogage USB (débrancher/rebrancher et accepter sur le téléphone). La plage de volume multimédia est lue depuis l’appareil (0..150 ici). Toujours refusé après rebranchement (23:20) : les écritures d’entrée et de réglages nécessitent que l’option MIUI prenne effet (souvent seulement après un redémarrage). |
| Téléphone 2 (Blackview BV9300 Pro, débogage ADB sans fil) | 37 touches, tactile en 1080×2388, 89 applications, les 3 réglages lisibles | volume ±, mute ×2, D-pad, home, volume multimédia exact 0 → 1 → 0, luminosité 80 → 100 → 80 (exacte), lancement de YouTube (application au focus relue), swipe, tap | **tout VERIFIED / EXECUTED** (23:27). |
| Galaxy Watch7 (Wear OS) | 37 touches, tactile en 480×480, 29 applications, les 3 réglages lisibles | volume ±, mute, D-pad, home, volume multimédia exact (14 → 13 via les touches de volume, restauré à 14 exactement), lancement des Paramètres (application au focus relue), swipe, tap | **VERIFIED** sur deux exécutions. Les touches envoyées pendant que la montre sommeille peuvent dépasser le délai ADB de 8 s ; elles passent une fois la montre réveillée (une troisième exécution à 23:27 a commencé avec la montre en veille : les touches ont expiré, le tactile et le lancement d’application ont réussi). |
| Aspirateur Tuya | — | niveau d’eau bas → retour, retour du mode de travail, volume max → annulation exacte, seek | VERIFIED ; `work_mode both_work` refusé par le robot (aucun module de lavage signalé). Plus tôt : démarrage, pause, déplacements manuels, dock, changement d’aspiration + annulation. Non exercé volontairement : réinitialisation des consommables (effacerait de vrais compteurs d’usure), vidage du bac (aucune station d’auto-vidage signalée). |
| PC 2 (Windows 10 LTSC, Celeron N3060, 3,9 Go) | — | `hostname`, requête OS/CPU/RAM via `pc_job` | VERIFIED, code de sortie 0 |
