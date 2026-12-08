> **Français** · [English](ANDROID_TV_ADAPTER.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Android TV / Google TV

Détection : mDNS `_androidtvremote2._tcp` et `_googlecast._tcp` (REAL_HARDWARE_VERIFIED sur le LAN du banc),
inventaire Freebox avec `host_type` `television`, et ADB (fonction `android.software.leanback` → catégorie tv,
absence de batterie gérée). États exposés : détecté mais non associé (mDNS seul, capacité `tv_remote_protocol`
NOT_SUPPORTED), ADB autorisé (parcours REAL d’inspection partagé avec les téléphones), companion installé
(panneau de relais). L’appairage ADB sans fil est guidé (`wifi_adb_pairing`) mais OpenBridge n’appaire ni ne se
connecte jamais tout seul. Le protocole de télécommande Android TV lui-même n’est pas implémenté.

État matériel : REAL_HARDWARE_VERIFIED sur l’Android TV du banc (Android 11) : connexion et inspection ADB Wi-Fi,
fusion forte avec son identité mDNS via l’adresse Bluetooth, installation du Companion, appairage LAN et scan du
relais BLE.
