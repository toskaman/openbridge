> **Français** · [English](README.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Routeur FritzBox × OpenBridge

> **État de validation : émulateur uniquement.** Les tests matériels commenceront lorsqu’un exemplaire sera sur le banc.

Généré par `openbridge partner new fritzbox_router`. Suivez [Intégrer votre appareil](../../INTEGRATE_YOUR_DEVICE.fr.md) pour les détails.

| Étape | Où | État |
|---|---|---|
| Adaptateur typé : faits uniquement, politique en lecture seule | `src/adapters/fritzbox_router.py` | ✅ uptime, WAN, hôtes, Wi-Fi, modèle, firmware ; toute écriture refusée |
| Émulateur fidèle à l’appareil réel | `src/adapters/fritzbox_router_emulator.py` | ✅ lecture seule aussi ; particularités en attente du matériel |
| Transport réel (SOAP TR-064 local, authentification digest) | `FritzboxRouterTransport` dans l’adaptateur | ✅ écrit, LAN uniquement, actions Get seulement ; non validé sur matériel |
| Entrée du graphe, pseudonymisée | `src/fabric/fritzbox_router_ingest.py` | ✅ générée |
| Tests (émulateur + faux TR-064 en loopback) | `tests/partners/test_fritzbox_router.py` | ✅ 8 tests passent |
| Primitives (consentement, reçus, Undo) dans l’application | `src/runtime/primitives.py` | ⬜ voir le guide, étape 6 |
| Tests et benchmarks sur l’exemplaire réel | `tests/partners/test_fritzbox_router.py` avec le transport réel | ⬜ |
| Preuve enregistrée | `docs/DEVICE_EVIDENCE.json` | ⬜ seules les exécutions sur matériel réel comptent |

Lancer les tests :

```sh
python -m unittest tests.partners.test_fritzbox_router -v
```

Valider sur matériel (il faut une FRITZ!Box avec un utilisateur de box sur le même LAN ; TR-064 écoute sur le port 49000) :

```sh
POST http://fritz.box:49000/upnp/control/deviceinfo      # DeviceInfo.GetInfo -> uptime, modèle, firmware
POST http://fritz.box:49000/upnp/control/wanipconnection1 # WANIPConnection.GetStatusInfo
POST http://fritz.box:49000/upnp/control/hosts            # Hosts.GetHostNumberOfEntries
POST http://fritz.box:49000/upnp/control/wlanconfig1      # WLANConfiguration.GetTotalAssociations
```

Comparez chaque réponse avec `read()`, recopiez les particularités dans l’émulateur et enregistrez l’exécution dans
`docs/DEVICE_EVIDENCE.json`. WAN, hôtes et Wi-Fi restent au mieux ; seul l’uptime est obligatoire.

---
<sub>Généré par le kit d’intégration OpenBridge, Apache License 2.0. Ce que vous ajoutez vous appartient ; OpenBridge lui-même est sous GNU AGPL-3.0 (voir docs/LICENSING.fr.md).</sub>
