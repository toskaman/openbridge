# Pinouts & Optimizations (AirGradient ONE I-9PSL-DE)

> **Unité de référence :** AirGradient ONE Indoor Monitor (`I-9PSL-DE_kit`, PCB v9, commande `#AG-ENRWY`, Ticket `#1404`).
> **Portée :** cartographie matérielle ESP32-C3-MINI, protocole de stress-test promis à Altair et rapport d'améliorations/optimisations (côté AirGradient et côté OpenBridge).

---

## 1. Pinouts & architecture PCB v9 (ESP32-C3-MINI)

L'AirGradient ONE PCB v9 repose sur un module **ESP32-C3-MINI** (RISC-V monocœur, Wi-Fi 2,4 GHz, contrôleur USB-Serial/JTAG natif) doté de **2 UART matériels**, tous deux dédiés aux capteurs série (PMS5003 et Senseair S8/S88). Le debug série et le flash passent donc exclusivement par le port **USB-C natif** (`COMx` sous Windows, `/dev/ttyACM*` sous Linux).

### Tableau des broches (PCB v9)

| Sous-système | Composant / Protocole | Broches ESP32-C3 | Adresse / Paramètres | Statut de vérification |
|---|---|---|---|---|
| **Bus I2C principal** | I2C matériel (partagé) | `SDA` = **GPIO7**, `SCL` = **GPIO6** | 400 kHz recommandé | Vérifié (`airgradient-one` PCB v9) |
| **Écran OLED 1,3"** | SH1106 128×64 (I2C) | `GPIO7` / `GPIO6` | `0x3C` | Vérifié |
| **Température / Humidité** | Sensirion SHT40 (slot `SHT1`, I2C) | `GPIO7` / `GPIO6` | `0x44` | Vérifié |
| **TVOC / NOx** | Sensirion SGP41 (I2C) | `GPIO7` / `GPIO6` | `0x59` | Vérifié |
| **Particules fines (PM)** | Plantower PMS5003 (UART0) | `RX` = **GPIO20**, `TX` = **GPIO21** | 9600 bauds, 8N1 | Vérifié |
| **CO2 NDIR** | Senseair S8 / S88 (UART1) | `RX` = **GPIO0**, `TX` = **GPIO1** | 9600 bauds, 8N1 (Modbus RTU) | Vérifié |
| **Barre LED RGB** | 11 × WS2812B (RMT ch. 0) | `DATA` = **GPIO10** | Ordre `GRB`, 11 LEDs | Vérifié |
| **Watchdog matériel** | Texas Instruments TPL5010 | `DONE` = **GPIO2** | Impulsion périodique obligatoire | Vérifié |
| **USB-C natif** | ESP32-C3 USB-Serial/JTAG | `D-` = **GPIO18**, `D+` = **GPIO19** | 115200 bauds (CDC) | Vérifié (silicium ESP32-C3) |
| **Bouton utilisateur / BOOT** | Bouton poussoir PCB v9 | **GPIO9** *(strapping BOOT)* | Pull-up interne | **À confirmer à l'inspection physique** |
| **Bouton RESET** | Bouton poussoir PCB v9 | `CHIP_EN` | Reset matériel | **À confirmer à l'inspection physique** |
| **Connecteurs d'extension JST** | Bus I2C, 3 GPIO, 2 UART déportés | Pads/JST PCB v9 | — | **Numéros exacts des 3 GPIO libres à relever sur sérigraphie PCB v9** |

### Contraintes électriques & matérielles à retenir

* **Alimentation 5 V / 2 A obligatoire :** l'adaptateur secteur n'est pas fourni dans le kit `I-9PSL-DE_kit`. Une alimentation < 2 A provoque des chutes de tension (pic Wi-Fi TX + ventilateur PMS5003 + 11 LEDs WS2812B) entraînant des brown-outs ou des resets intempestifs du watchdog **TPL5010** (`GPIO2`).
* **Préchauffage et calibration CO2 :** au démarrage, le firmware renvoie des sentinelles négatives (`-1`, `-3`) sur PM/CO2/TVOC/NOx pendant le warm-up (filtrées par `parse_measures()` sans substituer `0`). Le Senseair S8/S88 utilise une calibration automatique de ligne de base (**ABC 7 jours**).
* **Capture USB-CDC sans reset :** ouvrir le port série (`COM15` / `/dev/ttyACM0`) impérativement avec `dtr=False` et `rts=False` avant `open()` afin de ne pas déclencher le reset matériel ou le mode bootloader de l'ESP32-C3.

---

## 2. Protocole de stress-test promis à Altair

Le banc `scripts/verify/airgradient_bench.py` automatise les quatre axes de validation avant passage du statut `SIMULATED_VERIFIED` à `HARDWARE_VERIFIED` (enregistrement final dans `docs/DEVICE_EVIDENCE.json`).

### 2.1 Validation bout-en-bout sur émulateur (pré-vol sans matériel)

~~~sh
python scripts/verify/airgradient_bench.py --emulated --iterations 50 --out /tmp/ag_emulated.jsonl
~~~

* Démarre `AirgradientOneEmulator().serve_http()` en loopback.
* Vérifie `GET /measures/current`, `GET /config`, le filtrage des sentinelles `-1`/`-3` et la non-exposition stricte de `serialno` dans `facts()`.
* Code retour attendu : `0` (`total_errors == 0`).

### 2.2 Stress-test HTTP REST local sur matériel réel

~~~sh
python scripts/verify/airgradient_bench.py \
  --host airgradient_<serialno>.local \
  --iterations 100 \
  --interval 1.0 \
  --out logs/ag_rest_bench.jsonl
~~~

* Mesure les latences **min / p50 / p95 / max** (ms) sur `/measures/current` et `/config`.
* Calcule le taux d'erreur HTTP/JSON, recense les sentinelles `-1`/`-3` observées au boot et vérifie l'absence totale de `serialno` dans `facts()`.
* Vérifie le respect de `configurationControl` (`local` vs `cloud`) en lecture seule par défaut (`allow_writes=False`).

### 2.3 Validation MQTT hors ligne (`PUT /config` `mqttBrokerUrl`)

* Configuration locale du broker MQTT LAN sur le moniteur (hors OpenBridge, `mqttBrokerUrl` étant volontairement bloqué dans `POLICY` côté OpenBridge pour prévenir toute redirection silencieuse).
* Capture d'un payload réel publié sur `airgradient/readings/<serialno>` et validation hors ligne du parseur pur `parse_mqtt_payload(...)` :

~~~sh
python scripts/verify/airgradient_bench.py --mqtt-payload logs/sample_mqtt_reading.json
~~~

* Confirme le rejet des payloads surdimensionnés (`> 65536` octets), le filtrage des sentinelles `-1`/`-3` et la suppression systématique de `serialno`.

### 2.4 Capture UART / USB-CDC passive (`COM15`, PMS5003 & Senseair S8/S88)

~~~sh
python scripts/verify/airgradient_bench.py \
  --serial COM15 \
  --baud 115200 \
  --serial-seconds 60 \
  --out logs/ag_uart_capture.jsonl
~~~

* Ouvre le port USB-CDC avec `dtr=False, rts=False` (zéro reset ESP32-C3).
* Vérifie l'absence de erreurs de framing/décodage, de resets watchdog TPL5010 inattendus et la cohérence des logs PMS5003 / Senseair S8 pendant le stress-test HTTP concurrent.

### 2.5 Test de fiabilité longue durée (soak test)

~~~sh
python scripts/verify/airgradient_bench.py \
  --host airgradient_<serialno>.local \
  --soak-seconds 3600 \
  --interval 30 \
  --out logs/ag_soak_1h.jsonl
~~~

* Cible : ≥ 1 h (puis 24 h en polling adaptatif 30–60 s) avec `error_rate == 0`, compteur `boot` stable (aucun redémarrage imprévu) et latence p95 maîtrisée.

---

## 3. Rapport d'améliorations possibles & optimisations

### 3.1 Côté AirGradient (feedback constructif pour Altair)

1. **Authentification LAN optionnelle (HMAC ou mTLS léger) sur `PUT /config` :**
   Actuellement, l'API REST locale en HTTP clair permet à tout hôte du sous-réseau d'écrire sur `/config` (ex. modifier `mqttBrokerUrl`, `httpDomain` ou déclencher une calibration CO2). Un jeton pré-partagé optionnel (`X-AG-Signature` HMAC-SHA256 sur le corps + timestamp) ou un mode TLS/mTLS léger sécuriserait les environnements partagés (bureaux, écoles) sans alourdir la RAM de l'ESP32-C3.
2. **Exposition `GET /metrics` Prometheus documentée et stable :**
   Fournir un contrat figé pour l'endpoint Prometheus (noms de séries stables entre firmwares 3.x, unités explicitement suffixées `_ugm3` / `_ppm` / `_celsius`, omission propre des séries en préchauffage plutôt que d'exposer `-1`/`-3` comme mesures valides).
3. **Backoff exponentiel & jitter NTP/cloud quand `postDataToAirGradient=false` :**
   En fonctionnement 100 % local (VLAN isolé sans sortie Internet), réduire les tentatives réseau synchrones vers le cloud et appliquer un backoff avec jitter sur NTP afin d'éliminer les pics de latence sur le serveur HTTP local et de limiter l'échauffement Wi-Fi (qui influe aussi sur le SHT40).
4. **Découplage / batching lecture capteurs & barre LED WS2812B :**
   Les transactions I2C (OLED SH1106 + SHT40 + SGP41), UART (PMS5003/S8) et RMT (11 × WS2812B) peuvent introduire de la gigue sur les requêtes HTTP simultanées. Servir `/measures/current` depuis un snapshot double-bufferisé en RAM mis à jour de façon asynchrone réduirait la latence p95 et stabiliserait la boucle principale.
5. **Alerte alimentation < 2 A sur l'écran OLED :**
   Sur détection de brown-out (`ESP_RST_BROWNOUT`) ou de resets répétés du watchdog TPL5010 au démarrage, afficher brièvement un avertissement explicite sur l'OLED (`POWER < 5V/2A?`) pour diagnostiquer immédiatement un câble ou chargeur USB sous-dimensionné.
6. **Option QR Code Wi-Fi également sur la variante `_kit` (`I-9PSL-DE_kit`) :**
   Proposer le QR Code d'onboarding Wi-Fi local (ou l'affichage du SSID AP + IP locale sur l'OLED dès le premier boot) aussi sur les kits DIY facilite la mise en service 100 % hors-cloud.

### 3.2 Côté OpenBridge (optimisations produit & UX)

1. **Agrégation & adaptive polling 30–60 s (zéro saturation ESP32-C3) :**
   Cadencer les lectures `GET /measures/current` entre 30 s et 60 s avec un cache partagé multi-clients côté OpenBridge (un seul poll alimente tous les écrans), plus un backoff automatique si la latence p95 dépasse un seuil défini.
2. **Affichage multi-écrans temps réel :**
   Diffuser les métriques normalisées (`pm02Compensated`, `rco2`, `tvocIndex`, `noxIndex`, `atmpCompensated`, `rhumCompensated`) vers tous les afficheurs de l'écosystème OpenBridge :
   * **Lunettes ENGO 3 (HUD)** : alerte discrète CO2/PM2.5 en champ de vision.
   * **Android TV** : bandeau qualité d'air salon non intrusif.
   * **Galaxy Watch7** : tuile/complication temps réel + notification haptique.
   * **CrowPanel** : tableau de bord mural dédié à rafraîchissement basse consommation.
3. **Automatisations domotiques avec consentement explicite (`primitives.py`) :**
   Déclencher la **VMC** ou un **purificateur d'air** uniquement via le flux de consentement OpenBridge (reçus vérifiables + bouton **Undo** réversible) avec seuils configurables et hystérésis anti-battement (ex. activation si `rco2 > 1000 ppm` ou `pm02 > 25 µg/m³`, retour nominal sous `800 ppm` / `15 µg/m³`).
4. **Cache ring-buffer local, filtrage préchauffage & détection de dérive :**
   Conserver un ring-buffer local (ex. 24 h / 7 j) pour lisser les micro-coupures Wi-Fi, distinguer explicitement l'état *warm-up* (sentinelles `-1`/`-3` filtrées sans afficher `0`) d'une panne capteur, et suivre la convergence ABC 7 jours du Senseair S8/S88 ainsi que les dérives SHT40/SGP41.
