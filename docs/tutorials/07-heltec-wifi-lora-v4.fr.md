> **Français** · [English](07-heltec-wifi-lora-v4.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Utiliser un Heltec WiFi LoRa 32 V4R8 avec OpenBridge

**Durée :** 15 à 25 min la première fois. **Il vous faut :** une carte Heltec WiFi LoRa 32 V4R8 (`ESP32-S3R8` + `SX1262` + FEM `KCT8103L`, 868 MHz) avec son antenne bâton 868 MHz, un câble USB-C de données, un PC Windows, Linux ou macOS avec OpenBridge, Python 3 avec `pyserial`, ainsi qu’ESP-IDF 5.5.6 si vous compilez le firmware depuis les sources.

Avec OpenBridge, la carte devient un nœud radio LoRa 868 MHz chiffré de bout en bout (`v5 sealed`) et un afficheur d’état OLED en direct, en USB ou en Wi-Fi — avec vérification par relecture automatique, annulation (`Undo`) en un appel, garde-fous radio EU868 et préréglage RF `meshtastic_eu868_longfast` intégré.

## Partie 1 — Prise en main (sans soudure)

### 1. Déballage et sécurité matérielle

Ouvrez le coffret et vérifiez le raccordement de l’antenne **avant** de mettre la carte sous tension :

1. **Branchez l’antenne bâton 868 MHz sur le connecteur IPEX situé à côté de l’écran OLED.** Ce connecteur IPEX sur la face supérieure alimente la radio LoRa sub-GHz `SX1262` + `KCT8103L`.
2. **Ne branchez jamais l’antenne 868 MHz sur le connecteur IPEX 2,4 GHz situé sous la carte** (dédié au Wi-Fi/BLE) et **n’émettez jamais de paquets LoRa sans antenne 868 MHz connectée** — faire émettre l’amplificateur `KCT8103L` sans charge risque d’endommager l’étage RF.
3. **Laissez les barrettes de broches dans la boîte.** Les connecteurs mâles fournis dans le kit n’ont **pas** besoin d’être soudés pour piloter l’écran OLED, la LED blanche intégrée, l’ADC batterie, la liaison USB, la liaison Wi-Fi ou l’émetteur-récepteur LoRa 868 MHz depuis OpenBridge.

### 2. Alimentation USB et mode Wi-Fi

La Heltec V4R8 prend en charge deux transports OpenBridge chiffrés (`OpenBridge v5 sealed`, via `X25519` + `HKDF-SHA256` + `XChaCha20-Poly1305`) :

- **USB-C sur le PC (première mise en route, flash et pont USB) :** branchez le câble USB-C sur le PC. Il alimente la carte, expose le port USB-Serial-JTAG intégré (par exemple `COM13` sous Windows ou `/dev/ttyACM0` sous Linux) pour le flashage, et transporte la liaison OpenBridge chiffrée via `serial_gateway.py`.
- **Wi-Fi STA TCP sans fil (après un provisionnement unique) :** une fois les identifiants Wi-Fi et l’adresse IP LAN du PC enregistrés dans la NVS de la carte via `heltec.set_wifi` (le mot de passe reste uniquement dans la NVS et n’est jamais renvoyé), vous pouvez arrêter `serial_gateway.py` et laisser la carte branchée en USB-C sur **n’importe quelle alimentation 5 V** — ou sur le PC uniquement pour l’alimentation — pendant qu’OpenBridge communique sans fil en TCP Wi-Fi chiffré (`port 9876`).

### 3. Commandes sûres depuis OpenBridge

Connectez-vous depuis Python avec `HeltecLoraBridge` (`require_sealed=True` par défaut) et la façade sûre `HeltecLora` :

```python
from src.adapters.heltec_lora import HeltecLora, HeltecLoraBridge, HeltecLoraTransport
from src.fabric.credential_vault import Vault

psk = Vault().get('windows-bridge-psk')
# Utilisez '127.0.0.1' avec serial_gateway.py (USB), ou '<PC_LAN_IP>' en Wi-Fi STA TCP direct
bridge = HeltecLoraBridge(psk, '127.0.0.1', port=9876, require_sealed=True).start()
dev = HeltecLora(HeltecLoraTransport(bridge))
```

Chaque commande modifiable relit l’état matériel réel après écriture et conserve la valeur précédente exacte pour `undo()` :

- **Affichage d’état OLED (`heltec.oled` / `oled_text`) :** affichez deux lignes d’état en direct (jusqu’à 21 caractères sur la ligne 2) sur l’écran SSD1306 intégré, ou lancez `dev.command('identify')` pour afficher `OPENBRIDGE / IDENTIFY` et allumer la LED.

```python
bridge.set_oled('OPENBRIDGE LIVE', 'v5 wifi 868MHz')
dev.command('oled_text', 'EU868 Ready')
```

- **LED blanche intégrée (`GPIO46`) avec relecture automatique et `Undo` :**

```python
dev.set_reversible('led', 'on')   # pilote GPIO46 et vérifie par relecture
dev.undo('led')                   # restaure l’état précédent exact
```

- **Émission de paquets LoRa 868 MHz et réglages RF réversibles :** OpenBridge applique la bande EU868 (`863–870 MHz`) et borne la puissance d’attaque du SX1262 à `-9..18 dBm` avant qu’une trame ne quitte le PC.

```python
dev.set_reversible('sf', 10)                       # changement de SF vérifié
dev.undo('sf')                                     # restauration exacte
dev.command('send_text', 'OpenBridge-868-Hello')   # 1..200 octets UTF-8
```

- **Préréglage RF `meshtastic_eu868_longfast` en une étape :** basculez le SX1262 sur la couche physique Meshtastic EU868 LongFast (`869,525 MHz`, `SF11`, `BW250`, `CR 4/5`, mot de synchronisation `0x24B4` pour `0x2B` sur 8 bits), émettez un paquet, puis restaurez proprement `eu868_default` (`868,0 MHz`, `SF7`, `BW125`, `CR 4/5`, `private` `0x1424`) :

```python
bridge.lora_config(preset='meshtastic_eu868_longfast')
bridge.lora_send_text('Meshtastic-EU868-LongFast-Test')
bridge.lora_config(
    preset='eu868_default',
    freq_hz=868_000_000,
    sf=7,
    bw_khz=125,
    cr=5,
    sync_mode='private',
)
```

- **Refus par moindre privilège :** l’adaptateur hôte et le firmware imposent une liste blanche stricte de 12 méthodes (`HELTEC_METHODS`). L’exécution arbitraire (`exec.run` / `run_job`) et la modification distante du firmware sont refusées immédiatement (`BridgeUnavailable` / `HeltecLoraBlocked`) avant tout envoi sur la liaison.

## Partie 2 — Flux ingénierie et développeur

### 4. Compiler et flasher le firmware

L’agent natif ESP-IDF (`ob-heltec-0.1`) se trouve dans [`BridgeWindows-v4/agents/esp32-ob/heltec_v4/`](https://github.com/toskaman/BridgeWindows-v4/tree/main/agents/esp32-ob/heltec_v4) et cible **ESP-IDF 5.5.6** (`esp32s3`, Flash QIO 16 Mo, PSRAM OPI 8 Mo).

1. **Récupérer ou définir la clé pré-partagée (`OB_PSK`) :** OpenBridge lit le secret partagé depuis l’entrée `windows-bridge-psk` de son `Vault` local (ou la variable d’environnement `OPENBRIDGE_WINDOWS_PSK`). Exportez exactement la même valeur dans `OB_PSK` avant de compiler : elle est intégrée au binaire et jamais enregistrée dans Git.
2. **Option de révision matérielle (V4.2 uniquement) :** laissez `OB_HELTEC_GC1109` non définie sur les cartes V4R8 (FEM `KCT8103L`). Définissez `OB_HELTEC_GC1109=1` **uniquement** pour les cartes Heltec V4.2 équipées du FEM `GC1109` (qui réutilise `GPIO46`).
3. **Remarque sur les chemins réseau UNC sous Windows :** si votre dépôt `BridgeWindows-v4` se trouve sur un partage réseau (`\\serveur\partage\...`), CMake et Ninja peuvent échouer sur les chemins UNC. Passez toujours un répertoire de compilation local avec `-B %LOCALAPPDATA%\Temp\heltec_v4_build`.

**Windows (`cmd.exe` dans un terminal ESP-IDF 5.5.6) :**

```bat
cd /d <chemin-vers-BridgeWindows-v4>\agents\esp32-ob\heltec_v4
set OB_PSK=<valeur-du-coffre-windows-bridge-psk>
rem Optionnel uniquement pour le matériel V4.2 GC1109 :
rem set OB_HELTEC_GC1109=1
idf.py -B %LOCALAPPDATA%\Temp\heltec_v4_build set-target esp32s3
idf.py -B %LOCALAPPDATA%\Temp\heltec_v4_build build
idf.py -B %LOCALAPPDATA%\Temp\heltec_v4_build -p COM13 flash
```

**Linux / macOS :**

```bash
cd <chemin-vers-BridgeWindows-v4>/agents/esp32-ob/heltec_v4
export OB_PSK='<valeur-du-coffre-windows-bridge-psk>'
# Optionnel uniquement pour le matériel V4.2 GC1109 :
# export OB_HELTEC_GC1109=1
idf.py set-target esp32s3
idf.py build
idf.py -p /dev/ttyACM0 flash
```

### 5. Passerelle série USB ou Wi-Fi STA TCP direct

| Transport | Passerelle requise ? | Adresse d’écoute PC | Usage typique |
|---|---|---|---|
| **USB-Serial-JTAG (`COM13`)** | Oui (`serial_gateway.py`) | `127.0.0.1:9876` | Mise en route initiale, provisionnement Wi-Fi NVS, latence minimale (`p50 ~2,0 ms`) |
| **Wi-Fi STA TCP** | Non | `<LAN_IP>:9876` | Placement libre près d’une fenêtre/antenne sur n’importe quel chargeur USB-C 5 V (`p50 ~4,9 ms`) |

**Option A — Transport USB (`COM13`) + provisionnement Wi-Fi optionnel :**

Démarrez la passerelle série dans le terminal 1 :

```bash
python agents/esp32-ob/serial_gateway.py --serial-port COM13 --forever - 127.0.0.1:9876
```

Lancez le test de fumée sur matériel réel dans le terminal 2 (ajoutez `--wifi-ssid`, `--wifi-pass` et `--wifi-host <LAN_IP>` une fois pour enregistrer le Wi-Fi dans la NVS via la liaison USB scellée) :

```bash
python -m dev.heltec_live_smoke --bind-ip 127.0.0.1 --port 9876 \
  --wifi-ssid "YourSSID" --wifi-pass "YourWiFiPassword" --wifi-host <LAN_IP>
```

**Option B — Wi-Fi STA TCP direct (avec test RF Meshtastic EU868 LongFast) :**

Arrêtez `serial_gateway.py`, redémarrez ou réalimentez la carte (via n’importe quel adaptateur USB-C 5 V ou un port USB du PC), puis écoutez directement sur l’adresse IP LAN du PC :

```bash
python -m dev.heltec_live_smoke --bind-ip <LAN_IP> --port 9876 --meshtastic-test
```

Le test vérifie la négociation `v5 sealed`, 10 allers-retours `sys.ping`, `sys.diag`, `heltec.info`, `lora.status`, la réversibilité LED et `SF9 -> SF10 -> SF9` avec `Undo`, l’affichage OLED, l’émission 868 MHz par défaut, le préréglage RF `meshtastic_eu868_longfast` + émission + restauration propre vers `eu868_default`, `lora.poll`, et le refus côté client de `exec.run`.

### 6. Dépannage et notes matérielles

- **Décalage de broches lié à la PSRAM OPI (`Vext_Ctrl = GPIO40`) :** sur la Heltec V4R8, `GPIO33–GPIO37` sont mobilisées par les 8 Mo de PSRAM Octale (OPI). En conséquence, `Vext_Ctrl` passe sur **`GPIO40` (actif à l’état BAS)**, `VGNSS_Ctrl` sur `GPIO42`, la LED blanche sur `GPIO46`, l’ADC batterie (`VBAT`) sur `GPIO1`, l’OLED SSD1306 sur `GPIO17 / GPIO18 / GPIO21` et le SX1262 sur `GPIO8–GPIO14`. Sur les cartes V4.2, `GPIO46` est partagée avec le FEM `GC1109` : compilez avec `OB_HELTEC_GC1109=1` sur V4.2 afin que la LED ne perturbe pas le FEM.
- **Séquence d’initialisation du FEM `KCT8103L` :** le module frontal `KCT8103L` doit être alimenté et activé dans l’ordre : passer **`VFEM_Ctrl = GPIO7` à HAUT** et **`FEM_CSD = GPIO2` à HAUT** *avant* d’initialiser le `SX1262` (`PA_CTX = GPIO5`). Ne pas respecter cet ordre provoque des échecs d’initialisation radio (`sx1262_ok=False` ou `device_errors` non nul) ; une séquence correcte donne `sx1262_ok=True`, `device_errors=0` et `chip_status=82`.
- **Limites ERP et cycle de service EU868 :** la norme ETSI EN 300 220 fixe des plafonds différents selon la sous-bande — par exemple **14 dBm ERP / 1 % de cycle de service** dans `868,0–868,6 MHz` (`eu868_default`) et **27 dBm ERP / 10 % de cycle de service** dans `869,4–869,65 MHz` (`meshtastic_eu868_longfast` à `869,525 MHz`). Comme l’amplificateur `KCT8103L` ajoute du gain en aval du SX1262, OpenBridge borne `sx_power_dbm` à `-9..18 dBm` et bloque toute fréquence hors bande (`863–870 MHz`). Réglez `sx_power_dbm` de façon prudente selon votre sous-bande et le gain de votre antenne, et respectez les cycles de service.

| Symptôme | Cause probable et solution |
|---|---|
| `Timed out waiting for Heltec agent` en USB | Vérifiez le port COM (ex. `COM13`), assurez-vous que `serial_gateway.py` tourne et qu’aucun moniteur série (`idf.py monitor`) ne verrouille le port. |
| `Timed out waiting for Heltec agent` en Wi-Fi | Vérifiez que `--bind-ip` correspond au `host` enregistré via `heltec.set_wifi`, autorisez le port TCP `9876` entrant sur le pare-feu LAN et arrêtez `serial_gateway.py` pour laisser la carte basculer en Wi-Fi STA. |
| `No PSK in Vault("windows-bridge-psk")` ou échec de négociation scellée | Vérifiez que `OB_PSK` utilisé à la compilation correspond exactement à `Vault().get('windows-bridge-psk')` (ou `OPENBRIDGE_WINDOWS_PSK`). |
| Erreurs de chemin CMake/Ninja sous Windows | Ajoutez `-B %LOCALAPPDATA%\Temp\heltec_v4_build` à `idf.py` lorsque le dépôt réside sur un partage réseau UNC. |
| L’écran OLED reste éteint ou `sx1262_ok=False` | Vérifiez que le brochage V4R8 (`Vext=GPIO40` actif BAS, initialisation FEM `GPIO7`/`GPIO2` avant SX1262) est bien actif et que l’antenne 868 MHz est clipsée sur le connecteur IPEX supérieur près de l’OLED. |
| `BridgeUnavailable` sur `exec.run` | Comportement attendu : l’exécution shell arbitraire est volontairement bloquée par `HELTEC_METHODS`. |

## Preuves et références

- Journal de vérification sur matériel réel — Jour 1 (`2026-12-09`, USB `COM13` + Wi-Fi STA TCP + Meshtastic EU868 LongFast) : [heltec-v4r8-09dec.md](../evidence/heltec-v4r8-09dec.md)
- Fiche partenaire et matrice de capacités : [Heltec Automation × OpenBridge](../partners/HELTEC.fr.md)
- Retour d’ingénierie matériel et RF : [Engineering & R&D Technical Feedback](../partners/heltec/TECHNICAL_FEEDBACK.md)
