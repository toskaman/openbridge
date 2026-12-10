> **Français** · [English](SAWATELL.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Sawatell × OpenBridge

<p align="center">
  <a href="https://sawatell.shop/"><img src="../assets/readme/partner-sawatell.svg" width="100%" alt="Partenaire matériel officiel : Sawatell, capteurs Shelly H&amp;T Gen3, SONOFF SNZB-02LD et SNZB-06P pour le banc de test OpenBridge"></a>
</p>

**[Sawatell](https://sawatell.shop/)** (Poitiers, France) conçoit et installe des solutions de domotique, de sécurité connectée et d’IoT pour les logements et les entreprises, avec des marques certifiées et interopérables. Sawatell envoie à OpenBridge trois capteurs pour le banc de test.

| Matériel | Rôle dans OpenBridge |
|---|---|
| **[Shelly H&T Gen3](https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite)** | Capteur de température et d’humidité Wi-Fi avec écran e-paper. Un capteur Wi-Fi sans hub, lu localement ([guide d’intégration](shelly_ht_g3/README.fr.md)). |
| **SONOFF SNZB-02LD** | Sonde de température Zigbee étanche avec écran LCD (frigo, aquarium, tuyaux). Rejoint le banc Zigbee (ChinaPC W6 + Sonoff ZBDongle-E). |
| **SONOFF SNZB-06P** | Capteur de présence humaine Zigbee (radar 5,8 GHz). La présence devient une information à laquelle d’autres appareils peuvent réagir, avec votre consentement. |

## Statut

| Étape | Statut |
|---|---|
| Partenariat confirmé par Sawatell | Terminé, 2 déc. 2026 |
| Intégration logicielle Shelly H&T Gen3 (HTTP RPC, BLE BTHome v2, MQTT Gen3, mDNS, primitive runtime) | `SIMULATED_VERIFIED` — voir [shelly_ht_g3/README.fr.md](shelly_ht_g3/README.fr.md) |
| Capteurs reçus | Shelly H&T Gen3 sur le banc ; capteurs SONOFF en attente de livraison |
| Tests d’intégration sur les vrais capteurs | En attente de capture sur matériel réel et vérification par oracle indépendant |

## Ce à quoi OpenBridge s’est engagé

- Créditer Sawatell comme partenaire matériel, avec un lien vers [sawatell.shop](https://sawatell.shop/), dans le README, le rapport de compatibilité matérielle et le site du projet (vérifié en CI, voir [COMMITMENTS.md](COMMITMENTS.fr.md)).
- Ne jamais publier de résultats qui n’ont pas été mesurés sur les vrais capteurs.

## Contact

Partenariat matériel : [info@lepcpro.fr](mailto:info@lepcpro.fr).
