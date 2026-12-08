> **Français** · [English](README.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Routeur OpenWrt × OpenBridge

> **État de validation : émulateur uniquement.** Les tests matériels commenceront lorsqu’un exemplaire sera sur le banc.

Généré par `openbridge partner new openwrt_router`. Suivez [Intégrer votre appareil](../../INTEGRATE_YOUR_DEVICE.fr.md) pour les détails.

| Étape | Où | État |
|---|---|---|
| Adaptateur typé : faits uniquement, politique en lecture seule | `src/adapters/openwrt_router.py` | ✅ uptime, WAN, charge, baux DHCP ; toute écriture refusée |
| Émulateur fidèle à l’appareil réel | `src/adapters/openwrt_router_emulator.py` | ✅ lecture seule aussi ; particularités en attente du matériel |
| Transport réel (JSON-RPC LuCI local) | `OpenwrtRouterTransport` dans l’adaptateur | ✅ écrit, LAN uniquement, lectures autorisées par liste ; non validé sur matériel |
| Entrée du graphe, pseudonymisée | `src/fabric/openwrt_router_ingest.py` | ✅ générée |
| Tests (émulateur + faux RPC en loopback) | `tests/partners/test_openwrt_router.py` | ✅ 7 tests passent |
| Primitives (consentement, reçus, Undo) dans l’application | `src/runtime/primitives.py` | ⬜ voir le guide, étape 6 |
| Tests et benchmarks sur l’exemplaire réel | `tests/partners/test_openwrt_router.py` avec le transport réel | ⬜ |
| Preuve enregistrée | `docs/DEVICE_EVIDENCE.json` | ⬜ seules les exécutions sur matériel réel comptent |

Lancer les tests :

```sh
python -m unittest tests.partners.test_openwrt_router -v
```

Valider sur matériel (il faut un routeur OpenWrt avec `luci-mod-rpc` sur le même LAN ; utilisez HTTPS quand
le routeur le sert, `OpenwrtRouterTransport(host, password=..., use_https=True)`) :

```sh
POST http://<router>/cgi-bin/luci/rpc/auth     # {"method":"login","params":["root","..."]} -> token
POST http://<router>/cgi-bin/luci/rpc/sys      # {"method":"uptime","params":[token]}
POST http://<router>/cgi-bin/luci/rpc/network  # {"method":"get_wan_status","params":[token]}
POST http://<router>/cgi-bin/luci/rpc/dhcp     # {"method":"leases","params":[token]} (sinon fs.read /tmp/dhcp.leases)
```

Comparez chaque réponse avec `read()`, recopiez les particularités dans l’émulateur et enregistrez l’exécution dans
`docs/DEVICE_EVIDENCE.json`. WAN, charge et baux restent au mieux ; seul l’uptime est obligatoire.

---
<sub>Généré par le kit d’intégration OpenBridge, Apache License 2.0. Ce que vous ajoutez vous appartient ; OpenBridge lui-même est sous GNU AGPL-3.0 (voir docs/LICENSING.fr.md).</sub>
