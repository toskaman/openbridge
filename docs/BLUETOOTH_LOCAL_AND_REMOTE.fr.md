> **Français** · [English](BLUETOOTH_LOCAL_AND_REMOTE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Bluetooth local et distant

Local (PC) : `bleak` 3.0.2 en option, scan passif des annonces ≤10 s, jamais de connexion ; seules les adresses
statiques aléatoires constituent une identité forte. Ce PC n’a pas d’adaptateur Bluetooth → BLE_UNAVAILABLE.
Bluetooth Classic : non implémenté (aucune API inter-OS fiable ici).

Distant : protocole de relais v1 + Companion Android (RELAY_SECURITY.md, ANDROID_COMPANION.md). Les appareils
relayés sont liés `appareil relais -> appareil BLE` avec des autorisations d’observation seule. Énergie : scans
uniquement sur demande, bornés, sans interrogation périodique (le Companion peut tourner en arrière-plan depuis
la 0.32).
