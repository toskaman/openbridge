> **Français** · [English](06-crowpanel-control-panel.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Transformer un Elecrow CrowPanel en panneau de contrôle OpenBridge

**Durée :** 20 min la première fois. **Il vous faut :** un
[Elecrow CrowPanel Advance 4.3-inch HMI](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)
(ESP32-S3), son câble USB-C, un PC Windows, Linux ou macOS avec OpenBridge, Python 3 avec `pyserial`, et
ESP-IDF 5.5.6 pour compiler le firmware.

Le panneau affiche jusqu’à 8 tuiles, une liste d’au plus 12 appareils et une boîte de dialogue Approve / Reject. OpenBridge sur le PC décide
de ce que fait chaque tuile ; le panneau se contente d’afficher et de signaler les appuis. Il parle au PC par son câble USB, rien ne passe
par le Wi-Fi.

## 1. Régler le sélecteur de fonction

À l’arrière du panneau, le sélecteur à deux positions doit être sur **`0 0`** (les deux désactivés, MIC&SPK). C’est aussi le mode utilisé par le
haut-parleur et le microphone.

## 2. Compiler le firmware

Le firmware se trouve dans [BridgeWindows-v4](https://github.com/toskaman/BridgeWindows-v4/tree/main/agents/esp32-ob/crowpanel).
Choisissez une longue clé pré-partagée aléatoire (PSK) ; la même valeur sera saisie dans OpenBridge à l’étape 5. Elle est compilée dans le
firmware, jamais stockée dans le dépôt.

```bash
cd agents/esp32-ob/crowpanel
export OB_PSK='<your PSK>'
idf.py set-target esp32s3
idf.py build
```

Sous Windows `cmd.exe`, utilisez `set OB_PSK=...`.

Le firmware garde `CONFIG_ESP_CONSOLE_NONE=y`, donc le démarrage est silencieux. Avec ce réglage,
ESP-IDF ne route pas l’UART0 vers ses broches : le log de la ROM apparaît encore, puis chaque
écriture de l’application est perdue. `board_uart_init()` appelle
`uart_set_pin(UART_NUM_0, 43, 44, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE)` pour mettre TX sur GPIO43
et RX sur GPIO44 (le pont USB-série CH340). Gardez cet appel. Sans lui, le panneau tourne mais reste
muet et ne se connecte jamais.

## 3. Le flasher

Branchez le panneau au PC. Il apparaît comme un port série USB (CH340) : `COM8` ou similaire sous Windows, `/dev/ttyUSB0` sous
Linux. Ensuite :

```bash
idf.py -p COM8 flash
```

Cela remplace la démo d’usine d’Elecrow. Elecrow publie l’image d’usine dans son
[dépôt CrowPanel Advance 4.3](https://github.com/Elecrow-RD/CrowPanel-Advance-4.3-HMI-ESP32-S3-AI-Powered-IPS-Touch-Screen-800x480)
(`factory_firmware/`) si vous voulez la restaurer.

Le panneau redémarre et affiche **waiting for bridge** dans la barre supérieure.

## 4. Démarrer la passerelle série

La passerelle relaie les octets du port série USB du panneau vers OpenBridge :

```bash
python agents/esp32-ob/serial_gateway.py --serial-port COM8 --forever - 127.0.0.1:9876
```

Elle peut être démarrée avant ou après le panneau. `--forever` la maintient en attente après un débranchement ou une réinitialisation.

## 5. Le connecter depuis OpenBridge

```python
from src.adapters.crowpanel import CrowPanel, PanelLoop

panel = CrowPanel('<your PSK>', '127.0.0.1', port=9876).start()
```

La barre supérieure devient verte (**connected**). La liaison est chiffrée (canal scellé v5, clé dérivée de la PSK) depuis
les firmwares compilés après le 6 déc. 2026 ; `panel.channel` indique `sealed`. Passez `require_sealed=True` pour refuser un panneau plus ancien
qui ne propose que la liaison v4 authentifiée. Compiler le firmware avec `OB_REQUIRE_SEALED=1` fait refuser au panneau un
maître qui n’accepte pas v5.

### Tuiles

Liez chaque tuile à une fonction qui lit un état et à une fonction exécutée lors d’un appui :

```python
loop = PanelLoop(panel, 'Living room', [
    {'id': 'lamp', 'label': 'Lamp', 'get_state': lamp_state, 'on_tap': toggle_lamp},
    {'id': 'pc', 'label': 'PC', 'get_state': pc_state, 'on_tap': wake_pc},
])
loop.run(stop_event)
```

### Liste des appareils

Appuyez sur **Devices** dans la barre supérieure, ou changez depuis OpenBridge :

```python
panel.set_devices([
    {'id': 'nas', 'name': 'NAS', 'kind': 'storage', 'state': 'online', 'detail': '42 ms'},
    {'id': 'tv', 'name': 'Living room TV', 'kind': 'tv', 'state': 'offline'},
], title='Home')
panel.set_view('devices')
```

Les états sont `online`, `offline`, `busy`, `error` et `unknown`, chacun avec sa propre couleur.

### Approuver sur l’écran

```python
if panel.approve('backup-1', 'Run the NAS backup?', 'Copies 120 GB to the USB disk', timeout_s=60):
    run_backup()
```

Le panneau affiche la question avec **Approve** et **Reject** et un compte à rebours. Seul un appui sur Approve renvoie `True` ;
Reject, le compte à rebours, une liaison perdue ou un panneau occupé renvoient tous `False`. Pour utiliser le panneau comme approbateur d’une étape
de workflow, appelez `approve_workflow_step(panel, workflow_id, step_id, router, store, title, text)`.

### Haut-parleur et microphone

```python
panel.tone(880, ms=200)          # beep
panel.mic_level(ms=1000)         # {'rms': ..., 'peak': ..., 'dbfs': ...}
pcm = panel.record(ms=3000)      # 16 kHz mono 16-bit PCM bytes, for speech-to-text on the PC
```

### Mode Wi-Fi (débranché du PC en USB)

Le firmware `ob-crowpanel-0.2` prend en charge le double transport (USB UART0 + Wi-Fi STA TCP). Provisionnez une fois les identifiants Wi-Fi dans la NVS via la liaison USB scellée v5 (`password` est stocké uniquement dans la NVS et n’est jamais renvoyé) :

```python
panel.set_wifi('YourSSID', 'YourWiFiPassword', host='<pc-lan-ip>', port=9876)
```

Débranchez ensuite l’USB du PC (alimentez le panneau avec n’importe quel chargeur USB-C) et démarrez `CrowPanel(psk, bind_ip='<pc-lan-ip>', port=9876, require_sealed=True)` directement sur l’adresse LAN du PC (aucun `serial_gateway.py` nécessaire). Quand le port série USB est silencieux au démarrage ou à la reconnexion, le panneau se connecte automatiquement à `<host>:<port>` en Wi-Fi via le même canal scellé v5 X25519 + XChaCha20-Poly1305.

## Dépannage

| Ce que vous voyez | Que faire |
|---|---|
| La barre supérieure affiche **PSK not set** | Le firmware a été compilé sans `OB_PSK`. Recompilez avec la variable définie. |
| **waiting for bridge** ne change jamais | Vérifiez que la passerelle tourne sur le bon port : le numéro COM peut changer si vous utilisez une autre prise USB. |
| Le port affiche seulement le log de démarrage de la ROM, puis rien | L’UART0 n’est pas routé. Avec `CONFIG_ESP_CONSOLE_NONE=y`, gardez l’appel `uart_set_pin(UART_NUM_0, 43, 44, ...)` dans `board_uart_init()`. |
| **Link lost** | La passerelle ou OpenBridge s’est arrêté. Avec `--forever`, la passerelle reprend le panneau d’elle-même. |
| Version ESPHome du panneau : il n’atteint plus OpenBridge (port 18799) et la console affiche `No LAN listener: no token configured` | Depuis le 6 déc. 2026, le PC a besoin du même jeton que le panneau : mettez la valeur de `ob_hub_token` dans `OPENBRIDGE_CROWPANEL_TOKEN` ou dans l’entrée de coffre `crowpanel-bridge-token`, puis redémarrez OpenBridge ([comment](../partners/ELECROW.fr.md#panneau-esphome--configurer-le-jeton-sur-le-pc-obligatoire-depuis-le-6-décembre-2026)). |
| L’écran et les LED restent éteints | Remettez le sélecteur de fonction sur `0 0`. Sur notre exemplaire de test, toute autre position laissait la carte éteinte ([détails](../partners/elecrow/TECHNICAL_FEEDBACK.md)). |

Ce qui a été vérifié sur la vraie carte se trouve dans les [preuves](../evidence/crowpanel-43-05dec.md). Merci à
[Elecrow](https://www.elecrow.com) pour le matériel ([page partenaire](../partners/ELECROW.fr.md)).
