> **Français** · [English](HELTEC.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Heltec Automation × OpenBridge

**Vérification `Verified by OpenBridge` : obtenue le 2026-12-21** (valide jusqu’au 2027-06-19). L’exécution Jour 2 qualifiante est la session Wi-Fi du 2026-12-21 ([preuves](../evidence/heltec-v4r8-21dec.md)) : handshake scellé v5, ping p50=6,74 ms, Undo exact LED/SF, jeton horodaté OLED et compteur `tx_count` de l’appareil passant de 1 à 2 après un TX 868 MHz. **Limite de cette preuve :** les contrôles ont été lus sur le PC et dans les compteurs de la carte ; aucune photo de l’OLED n’a été conservée et son heure est notée `HH:MM` dans le relevé, si bien qu’un lecteur extérieur ne peut pas revérifier l’écran. Une session photographiée la renforcerait. La session du 11 décembre reste une exécution réelle mais non qualifiante (aucune observation indépendante) et n’est pas comptée ; voir le tableau.

**[Heltec Automation](https://heltec.org)** conçoit et fabrique du matériel de développement LoRa, ESP32 et IoT pour les makers et les équipes d’ingénierie, notamment la gamme WiFi LoRa 32 qui associe des microcontrôleurs ESP32-S3, des écrans OLED et des émetteurs-récepteurs sub-GHz Semtech SX1262.

| Matériel | Rôle dans OpenBridge |
|---|---|
| **Heltec WiFi LoRa 32 V4R8 (ESP32-S3R8 + SX1262 + FEM KCT8103L, 868 MHz)** | Nœud radio LoRa sub-GHz et terminal de télémétrie OLED en direct exécutant l’agent natif ESP-IDF v5 sealed d’OpenBridge (`ob-heltec-0.1`) en USB ou en TCP Wi-Fi STA. |

## Résumé en langage clair

Avec OpenBridge, la carte **Heltec WiFi LoRa 32 V4R8** devient une passerelle radio LoRa 868 MHz chiffrée et un afficheur de bureau en temps réel pilotables depuis Python ou des automatisations OpenBridge — sans exposer votre réseau et sans risquer de mauvais réglages radio.

Ce qui distingue cette intégration :

- **Double transport chiffré de bout en bout (`OpenBridge v5 sealed`) :** Branchez la carte en USB (`serial_gateway.py`) ou provisionnez le Wi-Fi une fois en NVS (`heltec.set_wifi`) pour qu’elle dialogue directement avec OpenBridge en TCP sur le réseau local, avec échange de clés `X25519` et chiffrement authentifié `XChaCha20-Poly1305` sur les deux transports.
- **Télémétrie OLED en direct et état matériel :** Affichez deux lignes de texte personnalisé sur l’écran OLED SSD1306 intégré (`heltec.oled`), pilotez la LED blanche embarquée (`heltec.led`) et lisez en temps réel la tension batterie (`vbat_mv`) ainsi que les compteurs radio (`tx_count`, `rx_count`, `sx1262_ok`).
- **LoRa 868 MHz + interopérabilité filaire Meshtastic EU868 LongFast :** Émettez des octets bruts ou du texte UTF-8 en bande EU868 (`863–870 MHz`) avec facteur d’étalement, bande passante, taux de codage, longueur de préambule et mot de synchronisation configurables — y compris un préréglage intégré `meshtastic_eu868_longfast` (`869,525 MHz`, `SF11`, `BW250`, `CR 4/5`, `preamble_len=16`, mot de synchronisation `0x24B4` pour `0x2B` sur 8 bits) avec interopérabilité bidirectionnelle vérifiée AES-128-CTR (`AQ==`) + Protobuf `TEXT_MESSAGE_APP` face au firmware officiel Meshtastic `v2.7.26`.
- **Vérification par relecture et Annulation (Undo) en un clic :** Chaque paramètre radio ou LED modifiable est relu sur la carte après écriture pour confirmer sa prise en compte, et `undo()` rétablit exactement l’état précédent. Les bornes de fréquence EU868 (`863–870 MHz`) et de puissance SX1262 (`-9..18 dBm`, protégeant l’amplificateur de puissance `KCT8103L`) sont vérifiées *avant* tout envoi.
- **Refus strict de l’exécution arbitraire (moindre privilège) :** L’adaptateur hôte ([`src/adapters/heltec_lora.py`](../../src/adapters/heltec_lora.py)) et le firmware ESP32-S3 appliquent une liste blanche stricte de 12 méthodes (`HELTEC_METHODS`). L’exécution arbitraire (`exec.run` / `run_job`) et la modification distante du firmware sont refusées immédiatement.

## Capacités

L’ensemble des méthodes, bornes et politiques ci-dessous correspond à [`src/adapters/heltec_lora.py`](../../src/adapters/heltec_lora.py) et au firmware `ob-heltec-0.1` :

| Domaine | Opérations et bornes prises en charge | Remarques |
|---|---|---|
| **Transport chiffré** | `OpenBridge v5 sealed` (`X25519` + `HKDF-SHA256` + `XChaCha20-Poly1305`) via USB-Serial-JTAG (`OB-SER-SYNC`) et TCP Wi-Fi STA (`wifi_link.c`) | `require_sealed=True` par défaut ; provisionnement Wi-Fi NVS via `heltec.set_wifi` |
| **Méthodes RPC autorisées (`HELTEC_METHODS`)** | `sys.ping`, `sys.diag`, `heltec.info`, `heltec.wifi_status`, `heltec.led`, `heltec.oled`, `heltec.set_wifi`, `lora.status`, `lora.diag`, `lora.config`, `lora.send`, `lora.poll` | Toute méthode hors liste (y compris `exec.run`) est refusée avant envoi |
| **Télémétrie en lecture (`READ`)** | `freq_hz`, `sf`, `bw_khz`, `cr`, `sx_power_dbm`, `sync_mode`, `sync_word`, `preset`, `led`, `sx1262_ok`, `fem_chip`, `vbat_mv` (mV), `tx_count`, `rx_count`, `firmware` | Retournée via `HeltecLora.facts()` à partir de `heltec.info` + `lora.status` en direct |
| **Paramètres réversibles (`WRITABLE`)** | `freq_hz` (`863 000 000..870 000 000 Hz`), `sf` (`7..12`), `bw_khz` (`125, 250, 500`), `cr` (`5..8` pour `4/5..4/8`), `sx_power_dbm` (`-9..18 dBm`), `sync_mode` (`private` `0x1424`, `public` `0x3444`, `meshtastic` `0x24B4`), `led` (`on`/`off`) | `set_reversible()` relit l’état et conserve la valeur précédente exacte pour `undo()` |
| **Préréglages RF LoRa (`LORA_PRESETS`)** | `eu868_default` (`868,0 MHz`, `SF7`, `BW125`, `CR 4/5`, `private`), `meshtastic_eu868_longfast` (`869,525 MHz`, `SF11`, `BW250`, `CR 4/5`, `preamble_len=16`, `meshtastic`) | Applique des paramètres validés via `lora.config` ; `build_meshtastic_text_frame` assure le cadrage AES-128-CTR + Protobuf |
| **Commandes (`COMMANDS`)** | `identify` (OLED `OPENBRIDGE` / `IDENTIFY` + LED allumée), `send_text` (`1..200` octets UTF-8), `oled_text` (`line2`, jusqu’à `21` caractères), `poll_rx` (vidage de la file RX) | `lora.send` accepte aussi `payload_b64` (`1..200` octets bruts) via `HeltecLoraBridge` |
| **Sécurité et politique de refus (`POLICY`)** | Refuse `exec.run` / `run_job`, refuse toute modification du firmware (`('firmware', '*')`), bloque les fréquences hors bande et les puissances PA excessives (`HeltecLoraBlocked` / `BridgeUnavailable`) | Contrôlé avant qu’aucune trame ne quitte l’hôte ; également appliqué dans le firmware |

## État sur matériel réel

Comme pour chaque appareil dans OpenBridge, rien n’est revendiqué avant d’être vérifié sur le matériel réel, et les règles du label décrites dans [VERIFIED.fr.md](VERIFIED.fr.md) sont appliquées strictement sans exception.

| Jalon | État | Détails |
|---|---|---|
| **Vérification matérielle Jour 1 (`2026-12-09`)** | **Vérifié `REAL_HARDWARE` (Jour 1, 4 exécutions)** | Testé sur deux vraies cartes Heltec WiFi LoRa 32 V4R8 (`ESP32-S3R8` rév. v0.2, Flash QIO `16MB`, PSRAM OPI `8MB`, `SX1262` + `KCT8103L`) en USB (`COM13`/`COM14`), en TCP Wi-Fi STA (port LAN `9876`), en RX/TX LoRa OTA bi-nœuds `ob-heltec-0.1` et en interopérabilité filaire bidirectionnelle face au firmware officiel `meshtastic/firmware` `v2.7.26.54e0d8d` (`HELTEC_V4_R8`, `EU_868`). |
| **Transport USB (`COM13`)** | **Vérifié (`2026-12-09`)** | `sys.ping` (n=10) : `p50=2.0 ms`, `max=20.95 ms` ; `vbat_mv=3699` ; émission TX 868 MHz SF9 `20 octets / 200 ms` ; Undo réversible `SF9 → SF10 → SF9` (`exact=True`) ; `device_errors=0`, `chip_status=82`. |
| **TCP Wi-Fi STA (port LAN `9876`)** | **Vérifié (`2026-12-09`)** | `sys.ping` (n=10) : `p50=4.98 ms`, `max=24.72 ms` ; `vbat_mv=3689` ; émission TX 868 MHz `20 octets / 200 ms` ; émission TX avec préréglage RF Meshtastic EU868 LongFast (`869525000 Hz`, `SF11`, `BW250`, `CR5`, `sx_power_dbm=10`, `sync_mode="meshtastic"`, `sync_word=0x24B4`) `30 octets / 429 ms` ; `device_errors=0`, `chip_status=82`. |
| **LoRa OTA bi-nœuds et interopérabilité filaire Meshtastic officiel `v2.7.26.54e0d8d`** | **Interopérabilité filaire bidirectionnelle vérifiée face au firmware officiel Meshtastic `v2.7.26.54e0d8d` (`HELTEC_V4_R8`, `EU_868`, `preamble_len=16`, AES-128-CTR + Protobuf) (`2026-12-09`)** | **Exécution C (`ob-heltec-0.1` ↔ `ob-heltec-0.1`) :** OTA bidirectionnel EU868 par défaut (`868,0 MHz`, `SF7`, `BW125`, `0x1424`, `18 o` / `69 ms`, RSSI `-75 dBm`, SNR `+11,75/+12,25 dB`) et Meshtastic EU868 LongFast (`869,525 MHz`, `SF11`, `BW250`, `0x24B4`, `31 o` / `429 ms`, RSSI `-75/-73 dBm`, SNR `+5,5/+6,0 dB`, `crc_err_count=0`). **Exécution D (Nœud A `ob-heltec-0.1` ↔ firmware officiel `meshtastic/firmware` `v2.7.26.54e0d8d` `firmware-heltec-v4-r8-oled` sur `COM14`, `region=EU_868`, `LNA_MODE=1`) :** (1) Meshtastic d’origine a émis en diffusion `TEXT_MESSAGE_APP` `"Mesh->OB Check!"` (`id=0x86642dea`, `37 o`, TX `518 ms`) ; OpenBridge a reçu via `lora.poll()`, déchiffré AES-128-CTR (clé par défaut `AQ==` `d4f1bb3a20290759f0bcffabcf4e6901`), décodé Protobuf `Data(portnum=1)` et restitué `"Mesh->OB Check!"` (`rssi_dbm=-3`, `snr_x4=23` / `+5,75 dB`, `channel_hash=8`, `crc_err_count=0`, `device_errors=0`, `chip_status=82`). (2) OpenBridge a émis `build_meshtastic_text_frame` `"OpenBridge->Meshtastic 2.7.26 Live!"` (`55 o`, TX `659 ms`, `pkt_id=0xe9acb9c9`, `sender=0x4f424801`, `dest=0xffffffff`, `hop_limit=3`, `channel_hash=8`) ; le journal RX du firmware officiel Meshtastic `2.7.26` a confirmé `[RadioIf] Lora RX (id=0xe9acb9c9 ... len=55 rxSNR=5.25 rxRSSI=-45 hopStart=3)`, `[Router] Use channel 0 (hash 0x8)`, `[Router] decoded message (Portnum=1)` et `STOCK_RX` sans erreur. |
| **Session sur un deuxième jour UTC en Wi-Fi STA TCP (`2026-12-11`)** | **Session réelle, non qualifiante pour le badge** | Session Wi-Fi `v5 sealed` sur le port LAN `9876`, sans passerelle série : `sys.ping` n=10 `p50=5,54 ms`, `max=22,19 ms` ; diagnostics ESP32-S3 ; `vbat_mv=3660` ; LED off→on et SF9→SF10 avec Undo exact ; OLED `ok=true` ; `exec.run` refusé ; aucune TX LoRa. Oracle : même lecture Wi-Fi OpenBridge uniquement ; aucune observation indépendante. [Preuve](../evidence/heltec-v4r8-wifi-11dec.md) |
| **Session sur un deuxième jour UTC en Wi-Fi STA TCP (`2026-12-21`)** | **Vérifié — Jour 2 qualifiant pour le badge** | Session Wi-Fi `v5 sealed` sur le port LAN `9876` : `sys.ping` n=10 p50=6,74 ms ; LED et SF9→SF10 avec Undo exact (`exact=True`) ; jeton horodaté OLED ; un TX 868 MHz avec compteur `tx_count` de l’appareil passant de 1 à 2 ; compteurs radio propres (`crc_err_count=0`). Oracle : session du listener PC + compteurs de l’appareil + texte OLED (aucune photo conservée, heure notée `HH:MM`). [Preuve](../evidence/heltec-v4r8-21dec.md) |
| **Badge `Verified by OpenBridge`** | **Obtenu le 2026-12-21** | `verified_label.py` : **5 exécutions qualifiantes, 2 jours UTC, 23 opérations**, dernière exécution le 2026-12-21, valide jusqu’au 2027-06-19. La session du 11 déc. reste non comptée (aucune observation indépendante). [Règles](VERIFIED.fr.md) · [Badge](../assets/badges/verified-heltec-v4r8-01.svg) |
| **Retour technique pour Heltec** | **Envoyé le 2026-12-09** | Accusé de réception de Heltec le 2026-12-10, transmis à son équipe R&D. [Rapport](heltec/TECHNICAL_FEEDBACK.md) |

**Suivi, 2027-01-01.** Contrôle en direct `v5 sealed` via W6 : `ob-heltec-0.1`, `v5_selftest=0`, `sx1262_ok=true`, `KCT8103L`, `vbat_mv=3660`, OLED `2027-01-01T15:07:38Z` / `OB-H4-678BF0` (la photo OLED après reconnexion affiche `WIFI v5 SEALED`, `SX1262:OK FEM:ON`, `TX:1 RX:0`, pas le timestamp/token temporaire), 1 TX LoRa (`tx_count` `0`→`1`, `224 ms`, `device_errors=0`), `exec.run` refusé ([preuve](../evidence/heltec-v4r8-2027-01-01.md) · [photo](../evidence/heltec-v4r8-2027-01-01/oled-tx1-v5-sealed.webp)).

## Aperçu rapide de l’installation

1. **Branchez d’abord l’antenne 868 MHz :** Connectez l’antenne 868 MHz sur le **connecteur IPEX situé à côté de l’écran OLED** (et non sur le port 2,4 GHz sous la carte) avant toute émission LoRa afin que l’amplificateur `KCT8103L` soit correctement chargé.
2. **Flashez l’agent natif (`ob-heltec-0.1`) :** Compilez et flashez [`BridgeWindows-v4/agents/esp32-ob/heltec_v4/`](https://github.com/toskaman/BridgeWindows-v4/tree/main/agents/esp32-ob/heltec_v4) avec ESP-IDF 5.5.6 (configuration Flash QIO `16MB` + PSRAM OPI `8MB` ; activez `OB_HELTEC_GC1109=1` uniquement sur les cartes V4.2 équipées d’un `GC1109`).
3. **Connectez en USB ou en Wi-Fi STA :**
   - **USB :** Lancez `serial_gateway.py` sur le port USB-Serial-JTAG de la carte (`COM13` sur notre poste de test Windows) pour relier la session reverse-TCP chiffrée à `HeltecLoraBridge`.
   - **Wi-Fi STA :** Provisionnez une seule fois le SSID, le mot de passe, l’adresse IP hôte et le port en NVS via `bridge.set_wifi(...)`, puis alimentez la carte sur n’importe quel chargeur USB pour une liaison TCP directe sur le réseau local.
4. **Pilotez en sécurité via `HeltecLora` :** Utilisez `facts()` pour lire la télémétrie, `set_reversible()` / `undo()` pour des modifications radio vérifiées, et `command('send_text', ...)` ou `command('oled_text', ...)` pour l’émission et l’affichage.

Pour les instructions détaillées de flashage, les vérifications matérielles et les exemples de code, consultez le tutoriel complet : **[Tutoriel 07 — Heltec WiFi LoRa 32 V4](../tutorials/07-heltec-wifi-lora-v4.fr.md)**.

## Analyse d’ingénierie et R&D

Lors de la mise en route de la Heltec WiFi LoRa 32 V4R8 sous ESP-IDF 5.5.6 et des tests d’interopérabilité filaire face au firmware officiel Meshtastic, nous avons documenté plusieurs constats matériels, RF et firmware directement utiles aux équipes R&D et expérience développeur de Heltec Automation :

- **Décalage de brochage lié à la PSRAM OPI (`GPIO33–37`) et différence V4.2 :** Confirmation du brochage V4R8 (`Vext_Ctrl=GPIO40` actif à l’état BAS, `VGNSS_Ctrl=GPIO42`, `White LED=GPIO46`, `VBAT ADC=GPIO1`, SSD1306 `17/18/21`, SX1262 `8–14`) et mise en évidence du chevauchement sur `GPIO46` entre la LED blanche V4R8 et le pilotage FEM `GC1109` sur V4.2.
- **Séquence d’alimentation du FEM :** Vérification que le `KCT8103L` impose `VFEM_Ctrl=GPIO7` à l’état HAUT et `FEM_CSD=GPIO2` à l’état HAUT *avant* l’initialisation du `SX1262` (`PA_CTX=GPIO5`), donnant `device_errors=0` et `chip_status=82`.
- **Recommandations PIRE EU868 et marge PA :** Explication de notre bridage SX1262 à `-9..18 dBm` en amont du PA `KCT8103L` selon les sous-bandes ETSI (`868,0–868,6 MHz` 14 dBm / 1 % vs `869,4–869,65 MHz` 27 dBm / 10 %), accompagnée d’une recommandation de publier des tables de gain FEM par région ainsi que des fichiers `sdkconfig.defaults` officiels pour ESP-IDF 5.5.x.
- **Interopérabilité filaire avec Meshtastic officiel `v2.7.26.54e0d8d` (`HELTEC_V4_R8`, `EU_868`) :** Confirmation de la nécessité de `preamble_len=16` symboles + en-tête explicite + CRC ON en plus de `0x24B4` (`0x2B`), du chiffrement AES-128-CTR (nonce `<QII`), de `channel_hash=0x08` et de la diffusion `0xFFFFFFFF`, ainsi que du comportement `ROUTING_APP NO_RESPONSE` / ID de nœud éphémère observé sur `2.8.3.65961e2 Alpha` par rapport à `2.7.26.54e0d8d Beta`.

Consultez le rapport d’ingénierie complet avec mesures silicium et recommandations R&D dans **[Retour technique d’ingénierie et R&D (en anglais)](./heltec/TECHNICAL_FEEDBACK.md)**.

## Contact

info@lepcpro.fr (anglais ou français).
