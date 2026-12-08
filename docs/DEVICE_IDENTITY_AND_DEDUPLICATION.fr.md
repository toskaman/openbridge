> **Français** · [English](DEVICE_IDENTITY_AND_DEDUPLICATION.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Identité et déduplication des appareils

Identifiants forts (fusion autorisée s’ils sont égaux) : `android_serial` (ro.serialno), `freebox_uid` (api_domain), `mac_global` (adresse MAC universellement administrée uniquement), `mdns_host` (unique sur un lien par la résolution de conflits RFC 6762), `cast_id`, `hap_id`, `ble_address` (adresse aléatoire statique uniquement), `companion_key`. Tous sont pseudonymisés par HMAC avec un sel de 32 octets propre à l’installation (`%LOCALAPPDATA%/OpenBridge/fabric-salt.bin`) ; les valeurs brutes ne quittent jamais l’adaptateur.

Signaux faibles (jamais de fusion) : adresse IP, nom annoncé, MAC aléatoire, adresse BLE privée. Deux appareils qui partagent un signal faible sont signalés comme `possibly_same_as` ; l’interface affiche « doublon possible » et le détail explique qu’aucune action ne peut viser les deux.

Conflits : si une observation porte des identifiants forts appartenant à deux appareils existants différents, elle devient un troisième appareil avec des indices de conflit au lieu de les fusionner.

Companions appairés : un téléphone qui exécute le Companion OpenBridge est vu deux fois, une fois via adb (`android_serial`) et une fois par sa propre annonce mDNS (`companion_relay`, l’identifiant du relais). L’appairage prouve que les deux désignent le même appareil ; après la découverte, l’annonce est donc repliée dans l’entrée adb (`Registry.merge`, `discovery.merge_paired`) : la clé adb est conservée, afin que les profils et les liens qui l’utilisent survivent, et les identifiants, faits, capacités et liens sont transférés. Sans appairage, rien n’est fusionné. Tests : tests/fabric/test_registry_merge.py.

Les faits conservent une valeur par source ; la valeur affichée privilégie les lectures directes vérifiées, puis la confiance, puis la fraîcheur. Les faits manquants sont indiqués comme indisponibles, jamais devinés.

Tests : tests/fabric/test_identity.py (même téléphone en USB + Wi-Fi, deux IP, réutilisation d’IP, jumeaux du même modèle, MAC aléatoire, identité incomplète, conflit, conservation des sources, aucun identifiant brut, classement par catégorie).
Observation réelle : la TV LG est vue par mDNS et par l’inventaire Freebox et s’affiche comme doublon possible ; le téléphone Xiaomi vu en USB et dans l’inventaire Freebox n’est pas fusionné (aucun identifiant fort partagé).
