# Sawatell × OpenBridge

> 🇫🇷 [Lire en français](SAWATELL.fr.md)

<p align="center">
  <a href="https://sawatell.shop/"><img src="../assets/readme/partner-sawatell.svg" width="100%" alt="Official hardware partner: Sawatell, Shelly H&amp;T Gen3, SONOFF SNZB-02LD and SNZB-06P sensors for the OpenBridge test bench"></a>
</p>

**[Sawatell](https://sawatell.shop/)** (Poitiers, France) designs and installs home automation, connected security and IoT
solutions for homes and businesses, with certified, interoperable brands. Sawatell is sending OpenBridge three sensors
for the test bench.

| Hardware | Role in OpenBridge |
|---|---|
| **[Shelly H&T Gen3](https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite)** | Wi-Fi temperature and humidity sensor with an e-paper display. A Wi-Fi sensor with no hub, read locally ([integration guide](shelly_ht_g3/README.md)). |
| **SONOFF SNZB-02LD** | Zigbee waterproof temperature probe with an LCD screen (fridge, aquarium, pipes). Joins the Zigbee bench (ChinaPC W6 + Sonoff ZBDongle-E). |
| **SONOFF SNZB-06P** | Zigbee human presence sensor (5.8 GHz radar). Presence becomes information other devices can react to, with your consent. |

## Status

| Step | Status |
|---|---|
| Partnership confirmed by Sawatell | Done, 2 Dec 2026 |
| Shelly H&T Gen3 software integration (HTTP RPC, BLE BTHome v2, MQTT Gen3, mDNS, runtime primitive) | `SIMULATED_VERIFIED` — see [shelly_ht_g3/README.md](shelly_ht_g3/README.md) |
| Sensors received | Shelly H&T Gen3 on the bench; SONOFF sensors pending delivery |
| Integration tests on the real sensors | Pending real-hardware capture and independent oracle verification |

## What OpenBridge committed to

- Credit Sawatell as a hardware partner, with a link to [sawatell.shop](https://sawatell.shop/), in the README, the
  hardware compatibility report and the project website (checked in CI, see [COMMITMENTS.md](COMMITMENTS.md)).
- Never publish results that were not measured on the real sensors.

## Contact

Hardware partnership: [info@lepcpro.fr](mailto:info@lepcpro.fr).
