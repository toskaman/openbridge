> **Français** · [English](DEVICE_FABRIC_UX.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Expérience du Device Fabric et étapes guidées

Les dialogues guidés sont générés par src/fabric/guidance.py : déterministes, adaptés au fournisseur (Xiaomi/Redmi/POCO, Samsung, Oppo/Realme/OnePlus/vivo, Huawei/Honor, Google, Sony, Motorola, génériques) et à la version d’Android (Android 12+ « Appareils à proximité » contre Localisation sur Android 11 et antérieur), avec des variantes pour TV (chemins des préférences de l’appareil, utilisables à la télécommande). Chaque dialogue affiche : l’objectif, pourquoi c’est nécessaire, ce qu’OpenBridge a déjà tenté automatiquement, l’action minimale demandée au propriétaire, et comment l’attente se termine (événement ou nouvelle tentative bornée). Aucun modèle ne génère ces étapes.

Problèmes couverts : usb_debugging_off, usb_authorization_pending, companion_install_blocked, companion_not_running, bluetooth_off, ble_permission, owner_scan_disabled, wifi_adb_pairing, tv_network_debugging, tv_debug_prompt, watch_wireless_debugging, watch_pair_failed, freebox_pending. Les erreurs d’installation d’adb sont classées (par exemple INSTALL_FAILED_USER_RESTRICTED -> companion_install_blocked) et OpenBridge réessaie toutes les 15 s pendant 10 minutes tant que le guide est affiché.

Cas réel à l’origine de ce parcours : sur le Xiaomi du banc, `adb install` a échoué avec INSTALL_FAILED_USER_RESTRICTED tant que l’option MIUI « Install via USB » n’était pas activée ; le guide Xiaomi nomme désormais précisément ce commutateur.
Tests : tests/fabric/test_guidance.py ; interface : tests/e2e/fabric_smoke.py, guided_smoke.py.
