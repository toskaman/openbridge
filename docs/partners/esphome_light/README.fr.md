> **Français** · [English](README.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# ESPHome Light × OpenBridge

> **État de validation : émulateur, plus une vraie lumière.** Marche, luminosité et Undo ont été vérifiés sur [le rétroéclairage d’un CrowPanel](../../evidence/crowpanel-43-esphome-undo-30dec.md). Le reste attend du matériel sur le banc.

Généré par `openbridge partner new esphome_light`. Suivez [Intégrer votre appareil](../../INTEGRATE_YOUR_DEVICE.fr.md) pour les détails.

| Étape | Où | État |
|---|---|---|
| Adaptateur typé : lumière + interrupteur + capteurs + lecture cover/climate | `src/adapters/esphome_light.py` | ✅ marche, luminosité, bascule ; interrupteur marche/arrêt ; cover ouvrir/fermer/arrêter ; lectures climate + capteurs ; OTA/redémarrage/configuration refusés |
| Émulateur fidèle à l’appareil réel | `src/adapters/esphome_light_emulator.py` | ✅ plages recopiées ; particularités en attente du matériel |
| Transport réel (REST local `web_server`) | `EsphomeLightTransport` dans l’adaptateur | ✅ écrit, LAN uniquement, analyse tolérante ; sur du matériel, seuls les appels de lumière ont servi |
| Entrée du graphe, pseudonymisée | `src/fabric/esphome_light_ingest.py` | ✅ générée |
| Tests (émulateur + faux REST en loopback) | `tests/partners/test_esphome_light.py` | ✅ 14 tests passent |
| Primitives (consentement, reçus, Undo) dans l’application | `src/runtime/primitives.py` | ⬜ voir le guide, étape 6 |
| Entrée de capacité (opérations, paramètres, limites) | `src/runtime/capabilities.py` | ✅ marche et luminosité ; Undo aussi pour une lumière connue par mDNS seul (dernier changement, jusqu’au redémarrage d’OpenBridge), vérifié sur [le rétroéclairage d’un CrowPanel](../../evidence/crowpanel-43-esphome-undo-30dec.md) ; avec un adaptateur configuré, Undo testé sur émulateur uniquement |
| Tests et benchmarks sur l’exemplaire réel | `tests/partners/test_esphome_light.py` avec le transport réel | ⬜ |
| Preuve enregistrée | `docs/DEVICE_EVIDENCE.json` | ⬜ seules les exécutions sur matériel réel comptent |

Lancer les tests :

```sh
python -m unittest tests.partners.test_esphome_light -v
```

Valider sur matériel (il faut un appareil ESPHome avec `web_server:` dans son YAML sur le même LAN) :

```sh
GET  http://<device>/light/<id>          # comparer avec _parse_power/_parse_brightness
GET  http://<device>/device-info         # comparer avec le fait firmware
POST http://<device>/light/<id>/turn_on  # {"brightness": 128}, puis relire
POST http://<device>/light/<id>/turn_off
POST http://<device>/light/<id>/toggle
```

Lancez ensuite la suite avec `EsphomeLightTransport('<device>', '<id>')`, recopiez toute particularité (plages,
délais, champs supplémentaires) dans l’émulateur, et enregistrez l’exécution dans `docs/DEVICE_EVIDENCE.json`.

---
<sub>Généré par le kit d’intégration OpenBridge, Apache License 2.0. Ce que vous ajoutez vous appartient ; OpenBridge lui-même est sous GNU AGPL-3.0 (voir docs/LICENSING.fr.md).</sub>
