# Hardware partners

> 🇫🇷 [Lire en français](HARDWARE_PARTNERS.fr.md)

[← Back to the README](../../README.md) · [Version française](#version-française)

## ENGO × ActiveLook

<p align="center">
  <a href="https://www.engoeyewear.com"><img src="../assets/readme/partner-engo.svg" width="100%" alt="Official hardware partner: ENGO smart glasses, powered by ActiveLook by Microoled"></a>
</p>

**[ENGO](https://www.engoeyewear.com)** designs heads-up display smart glasses in Grenoble, France, built on **[ActiveLook](https://www.activelook.net)**, Microoled's ultra-light micro-OLED display platform. ENGO sent OpenBridge an ENGO 3 pair, and OpenBridge now runs on it, through the phone's Bluetooth ([what works](ENGO.md), [what we'd like from ENGO next](engo/ENGO_FEATURE_REQUESTS.md)):

- 👀 **Glanceable status:** see what your devices are doing without reaching for your phone.
- 🔔 **Alerts that find you:** a refused action, a device going offline, a long job finished.
- ✅ **Confirmations in sight:** “Done, verified” appears right where you're already looking.

<p align="center">
  <a href="https://www.engoeyewear.com"><img src="https://img.shields.io/badge/Discover_the_glasses-engoeyewear.com-111111?style=for-the-badge" alt="Discover ENGO glasses"></a>
  <a href="ENGO.md"><img src="https://img.shields.io/badge/Integration_plan-ENGO_×_OpenBridge-e7f11f?style=for-the-badge&labelColor=1a1a1a" alt="Integration plan"></a>
</p>

## Heltec × ESP32

<p align="center">
  <a href="https://heltec.cn/"><img src="../assets/readme/partner-heltec.svg" width="100%" alt="Official hardware partner: Heltec Automation, WiFi LoRa 32 V4 development board"></a>
</p>

**[Heltec Automation](https://heltec.cn/)** makes IoT and LoRa hardware: ESP32 development boards, LoRa / LoRaWAN modules and nodes. Heltec provided OpenBridge with a **Heltec WiFi LoRa 32 V4R8** development board (`ESP32-S3R8` + `SX1262` + `KCT8103L` FEM, Wi-Fi, Bluetooth LE, OLED screen). Thank you, Heltec!

- 🔧 **Real-hardware ESP32-S3R8 integration:** running over **USB** and **Wi-Fi STA (`v5 sealed`)**, moving OpenBridge's ESP32 agent from QEMU onto physical hardware ([tutorial](../tutorials/07-heltec-wifi-lora-v4.md)).
- 📶 **Sub-GHz LoRa RF (`SX1262` + `KCT8103L` FEM):** configured for **EU868 (868 MHz)** with the **Meshtastic EU868 LongFast** RF preset.
- ✅ **Verification status:** **4 runs on Day 1 verified** on real hardware ([evidence](../evidence/heltec-v4r8-09dec.md), [technical feedback](heltec/TECHNICAL_FEEDBACK.md)); the **11 Dec second-day session is not badge-qualifying** (same-channel Wi-Fi read-back, no independent observation); **badge pending** ([second-day evidence](../evidence/heltec-v4r8-wifi-11dec.md)).

<p align="center">
  <a href="https://heltec.cn/"><img src="https://img.shields.io/badge/Discover_Heltec-heltec.cn-0b5fa5?style=for-the-badge" alt="Discover Heltec Automation"></a>
  <a href="https://heltec.org/project/wifi-lora-32-v4/"><img src="https://img.shields.io/badge/The_board-WiFi_LoRa_32_V4-1f2a52?style=for-the-badge" alt="Heltec WiFi LoRa 32 V4"></a>
  <a href="HELTEC.md"><img src="https://img.shields.io/badge/Partner_page-Heltec_×_OpenBridge-0b5fa5?style=for-the-badge" alt="Heltec partner page"></a>
</p>

Details, setup and verification: [Heltec partner page](HELTEC.md) · [tutorial](../tutorials/07-heltec-wifi-lora-v4.md) · [evidence](../evidence/heltec-v4r8-09dec.md) · [technical feedback](heltec/TECHNICAL_FEEDBACK.md).

## Elecrow

<p align="center">
  <a href="https://www.elecrow.com"><img src="../assets/readme/partner-elecrow.svg" width="100%" alt="Official hardware partner: Elecrow"></a>
</p>

**[Elecrow](https://www.elecrow.com)** makes ESP32 displays, boards and modules. Elecrow is sending OpenBridge a **[CrowPanel Advance 4.3-inch](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)** touch display (ESP32-S3) and an **ESP32-H2** module (Thread / Zigbee / Matter).

- **A touch control panel:** OpenBridge controls on a dedicated wall or desk screen.
- **Matter and Thread testing** with the ESP32-H2 ([planned notes](elecrow/ESP32-H2_MATTER_THREAD.md), no results claimed yet).

Details, commitments and media authorization: [Elecrow partner page](ELECROW.md).

## AirGradient

<p align="center">
  <a href="https://www.airgradient.com"><img src="../assets/readme/partner-airgradient.svg" width="100%" alt="Official hardware partner: AirGradient, AirGradient ONE Indoor Monitor I-9PSL kit"></a>
</p>

**[AirGradient](https://www.airgradient.com)** makes open-source air quality monitors: open hardware designs, open firmware and a documented local API. AirGradient is sending OpenBridge an **[AirGradient ONE Indoor Monitor I-9PSL (Kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501)**: PM1 / PM2.5 / PM10, CO₂, TVOC, NOx, temperature and humidity, on an ESP32-C3.

- 🌬️ **Air-aware automations:** air quality becomes something your other devices can react to, with your approval (a reminder on the watch when CO₂ climbs, the purifier or the vacuum timed around fine dust).
- 🏠 **Local first:** readings come from the monitor's own local API on your network; no cloud account is needed.

<p align="center">
  <a href="https://www.airgradient.com"><img src="https://img.shields.io/badge/Discover_AirGradient-airgradient.com-1c75bc?style=for-the-badge" alt="Discover AirGradient"></a>
  <a href="https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501"><img src="https://img.shields.io/badge/The_monitor-AirGradient_ONE_I--9PSL-1f2a52?style=for-the-badge" alt="AirGradient ONE Indoor Monitor I-9PSL"></a>
</p>

Details and commitments: [AirGradient partner page](AIRGRADIENT.md).

## ChinaPC

<p align="center">
  <a href="https://szboxking.com"><img src="../assets/readme/partner-chinapc.svg" width="100%" alt="Official hardware partner: ChinaPC, W6 mini PC (Celeron N3450) with a Sonoff ZBDongle-E for Home Assistant and Zigbee"></a>
</p>

**[ChinaPC](https://szboxking.com)** sells mini PCs and Home Assistant hardware. ChinaPC provided OpenBridge with a **W6 mini PC** (Intel Celeron N3450), kept on the test bench, with a Sonoff ZBDongle-E. On `2026-12-18`, the W6 and ZBDongle-E (`10C4:EA60`, `EmberZNet 7.4.4.0`) were audited and brought live as a permanent Windows 10 Pro OpenBridge host (`OpenBridge 0.7.0 [all]`, Mosquitto `2.1.4`, Zigbee2MQTT `2.14.4`, app-less `SNZB-03P` sensor, `263/263` loopback/emulated tests PASS on W6; [evidence](../evidence/chinapc-w6-18dec.md), [technical feedback](chinapc/TECHNICAL_FEEDBACK.md)). The Home Assistant OS bare-metal evaluation (`issue #243`, door sensor & smart plug, Day 14 / Day 30 reports) remains planned and `not run`.

- **Home Assistant host, tested in the open:** ZHA, then Zigbee2MQTT on the same dongle, compared; then a power cut to check the W6 boots and the automation comes back on its own ([plan, issue #243](https://github.com/toskaman/openbridge/issues/243)).
- **Then OpenBridge on top:** consent, independent read-back, exact Undo and safety refusals on a real Home Assistant with real Zigbee devices. Day 14 and Day 30 reports; HA OS bare-metal results stay `not run` until the remaining devices and HA OS bench run.

Details and commitments: [ChinaPC partner page](CHINAPC.md).

## SSK Technology

<p align="center">
  <a href="https://www.ssk.cn/"><img src="../assets/readme/partner-ssk.svg" width="100%" alt="Official hardware partner: SSK Technology, SSK DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station for the OpenBridge test bench"></a>
</p>

**[SSK Technology](https://www.ssk.cn/)** has specialised in storage for over 24 years. SSK provided OpenBridge with an **SSK DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station** (received 6 Dec 2026, no SSDs included), kept on the test bench for swapping the drives that hold the local AI models, datasets and test images used by CI and the benchmarks. On 6 Dec 2026, real-hardware benchmarks and thermal telemetry were measured on Windows UASP (up to `413.87 MiB/s` single-bay read, `446.79 MiB/s` dual-bay read, `35 °C / 41 °C` peak, `0` errors in 120s stress) and Linux via `usbip` BOT (`134.21 / 133.47 MiB/s` raw read, `33 °C / 40 °C` peak, `0` errors), alongside dual-bay USB identity checks ([evidence](../evidence/ssk-dk204-06dec.md), [technical feedback](ssk/TECHNICAL_FEEDBACK.md)). Offline-clone runs and bare-metal Linux `uas` tests are still planned and have not been run yet. It is not a connected device, so it stays behind the scenes.

Details and commitments: [SSK Technology partner page](SSK.md).

## Sawatell

<p align="center">
  <a href="https://sawatell.shop/"><img src="../assets/readme/partner-sawatell.svg" width="100%" alt="Official hardware partner: Sawatell, Shelly H&amp;T Gen3, SONOFF SNZB-02LD and SNZB-06P sensors for the OpenBridge test bench"></a>
</p>

**[Sawatell](https://sawatell.shop/)** (Poitiers, France) designs and installs home automation, connected security and IoT solutions. Sawatell sent OpenBridge a **Shelly H&T Gen3** (Wi-Fi temperature and humidity, e-paper display), a **SONOFF SNZB-02LD** (Zigbee waterproof temperature probe with LCD) and a **SONOFF SNZB-06P** (Zigbee human presence sensor, 5.8 GHz radar). The Shelly is on the bench and **verified on real hardware**: 18.6 °C / 58.6 % RH over Bluetooth LE, 20.8 °C / 52.5 % RH over local HTTP with mDNS discovery. The bench target is one report every 5 minutes on USB-C power, plus change-triggered reports. The SONOFF sensors wait for a Zigbee 3.0 coordinator: if the expected shipment does not arrive by 18 Dec 2026, OpenBridge buys one at its own cost.

Details, guide and commitments: [Sawatell partner page](SAWATELL.md) · [complete Shelly H&T Gen3 guide](shelly_ht_g3/README.md) · [test bench plan](sawatell/BENCH_PLAN.md) · [improvement backlog](shelly_ht_g3/IMPROVEMENTS.md).

## Kalea Informatique

<p align="center">
  <a href="https://www.kalea-informatique.com/"><img src="../assets/readme/partner-kalea.svg" width="100%" alt="Official hardware partner: Kalea Informatique, 7-port USB hub with an on/off button per port for the OpenBridge test bench"></a>
</p>

**[Kalea Informatique](https://www.kalea-informatique.com/)** is a French brand of computer components, connectivity and electronic interfaces, designed and selected since 2006. Kalea Informatique is sending OpenBridge a **7-port USB hub with an on/off button per port**, to keep on the test bench: every USB device of the bench (ESP32 boards, Zigbee dongle, Android phones over ADB) stays plugged in, and each one can be powered off and restarted on its own. No results claimed before the hardware arrives.

Details and commitments: [Kalea Informatique partner page](KALEA.md).

## RetroGear

<p align="center">
  <a href="https://retrogear.gg/?ref=openbridge-github"><img src="../assets/readme/partner-retrogear.svg" width="100%" alt="Official hardware partner: RetroGear, returned Anbernic emulation handhelds for the OpenBridge test bench"></a>
</p>

**[RetroGear](https://retrogear.gg/?ref=openbridge-github)** is a Netherlands-based specialist in retro gaming and [emulation handhelds](https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-github) (Anbernic, Miyoo, TrimUI and modded Game Boys). Through a circular-tech approach that keeps good hardware in active use, RetroGear is sending returned **Anbernic emulation handheld units** to stay on the OpenBridge test bench for Linux and Android handheld interoperability, controller input and display testing. The hardware is on its way; no test results are claimed before arrival.

Details and commitments: [RetroGear partner page](RETROGEAR.md).

## ThermoCeram

<p align="center">
  <a href="https://thermoceram.fr/"><img src="../assets/readme/partner-thermoceram.svg" width="100%" alt="Official hardware partner: ThermoCeram, connected dry-inertia electric radiator for local thermal regulation testing on the OpenBridge test bench"></a>
</p>

**[ThermoCeram](https://thermoceram.fr/)** is a French brand of connected dry-inertia electric radiators (`radiateur électrique connecté à inertie sèche`). ThermoCeram is joining OpenBridge on a permanent R&D long-term evaluation loan (unit shipping Dec 16, 2026) to test local thermal regulation over LAN/MQTT/Matter without cloud dependency. Hardware is pending arrival; no results are claimed before arrival.

Details and commitments: [ThermoCeram partner page](THERMOCERAM.md).

## ELMICRO Computer

<p align="center">
  <a href="https://elmicro.com/"><img src="../assets/readme/partner-elmicro.svg" width="100%" alt="Official hardware partner: ELMICRO Computer, LAWICEL CANUSB USB-to-CAN adapter set with OBD-II cable for Listen-Only automotive telemetry on the OpenBridge test bench"></a>
</p>

**[ELMICRO Computer](https://elmicro.com/)** (Leipzig, Germany) is a hardware maker and distributor supporting OpenBridge through its Open-Source project support pool with a **[LAWICEL CANUSB](https://www.canusb.com/)** USB-to-CAN adapter set and OBD-II cable (DHL shipping pending). On the test bench, it will be used for Listen-Only OBD-II telemetry over Linux `slcan` / SocketCAN and Windows VCP COM-port interfaces. Hardware is pending arrival; no test results are claimed before arrival.

Details and commitments: [ELMICRO Computer partner page](ELMICRO.md).

## Magedok

<p align="center">
  <a href="https://www.magedok.com/"><img src="../assets/readme/partner-magedok.svg" width="100%" alt="Official hardware partner: Magedok, 16-inch 2K industrial monitor donated permanently for the continuous Windows and Linux CI/CD testbed"></a>
</p>

**[Magedok](https://www.magedok.com/)** designs portable and industrial monitors for continuous workstation and embedded deployments. Magedok has permanently donated a **16-inch 2K industrial monitor** (dispatched 2026-12-17 via Amazon Logistics, tracking `FR3310287056`, estimated ~3 days) for the continuous OpenBridge Windows and Linux CI/CD testbed, where it will support multi-OS display automation, local cross-device dashboard/HUD projection, and continuous CI stability and telemetry. Hardware is in transit / pending arrival; no test results are claimed before arrival.

Details and commitments: [Magedok partner page](MAGEDOK.md).

## Become the next partner

**ENGO, Heltec, Elecrow, AirGradient, ChinaPC, SSK, Sawatell, Kalea Informatique, RetroGear, ThermoCeram, ELMICRO Computer and Magedok took the first step. Your devices could be next.**

<p align="center">
  <a href="README.md"><img src="../assets/readme/partner-value.svg" width="100%" alt="Partner with OpenBridge: new features, interoperability, tests and benchmarks, wider compatibility. ENGO case study: 38 HUD features, 82 tests, a pro emulator and 19 technical documents, then verified on the real pair."></a>
</p>

If you build or sell connected devices (smart-home products, robot vacuums, TVs and set-top boxes, wearables, routers and ISP boxes, IoT / maker boards, automotive or industrial equipment), OpenBridge turns your product into a citizen of every home it enters:

- ✨ **New features** your device never shipped: AI-made controls, alerts, voice, cross-device flows.
- 🔌 **Interoperability** with TVs, watches, phones, routers, robots and PCs from other brands.
- 🧪 **Complete test suites and benchmarks** written for your product and run on the real hardware, in CI on three operating systems.
- 📈 **Wider compatibility:** USB, Wi-Fi, BLE or relay, on 6 platforms, even legacy Windows.
- 🖥️ **An emulator of your device**, an expert review of your API / SDK, a **public verified compatibility report**, and your brand featured here like ENGO.

**Your engineers can start today, for free:** OpenBridge is open source under the [AGPL-3.0](../../LICENSE), so your company can test it with your products internally, with no signature and no time limit. `python -m src.cli partner new "Your Device"` scaffolds an adapter, an emulator and tests that pass on day one ([guide](../INTEGRATE_YOUR_DEVICE.md)). Community, Partner and OEM side by side: **[Plans](PLANS.md)**.

**What I ask in return:** 📦 **hardware to keep** (donated units or a permanent loan, never a time-limited one, so tests and benchmarks keep running on every release), API / SDK documentation, and a technical contact.

🔐 **Your code and data stay yours.** The integration kit is Apache 2.0 and your own code keeps your licence; a commercial licence is available if you cannot follow the AGPL, and I gladly work under your NDA: confidential material never reaches this repository. [Licensing](../LICENSING.md#commercial-licensing) · [Security](../../.github/SECURITY.md) · [Privacy](../PRIVACY.md)

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/📘_Partner_program-What_you_gain-1f2a52?style=for-the-badge" alt="Partner program"></a>
  <a href="PLANS.md"><img src="https://img.shields.io/badge/📋_Plans-Community_free_(AGPL)-2dd4bf?style=for-the-badge" alt="Plans"></a>
  <a href="mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Hardware%20partnership"><img src="https://img.shields.io/badge/📩_info@lepcpro.fr-Let's_talk-2dd4bf?style=for-the-badge" alt="Email me"></a>
  <a href="../../site/OpenBridge-Partner-Brief.pdf"><img src="https://img.shields.io/badge/📄_Partner_brief-PDF,_1_page-1f2a52?style=for-the-badge" alt="Partner brief (PDF)"></a>
  <a href="https://github.com/toskaman/openbridge/discussions/categories/partner-requests"><img src="https://img.shields.io/badge/💬_Partner_requests-Discussions-1f2a52?style=for-the-badge" alt="Partner requests on Discussions"></a>
</p>
<p align="center"><sub>I reply in English and French. Commercial licensing and integration partnerships are available on request.</sub></p>

## Version française

**[Elecrow](https://www.elecrow.com)** a rejoint le projet comme **partenaire matériel** : Elecrow nous envoie un écran tactile **[CrowPanel Advance 4,3 pouces](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)** (ESP32-S3) et un module **ESP32-H2** (Thread / Zigbee / Matter), pour un écran de commande OpenBridge et des tests Matter / Thread ([page partenaire](ELECROW.md)).

**[AirGradient](https://www.airgradient.com)** a rejoint le projet comme **partenaire matériel** : AirGradient nous envoie un **[AirGradient ONE Indoor Monitor I-9PSL (kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501)**, un capteur de qualité de l'air open source (particules fines PM1 / PM2,5 / PM10, CO₂, COV, NOx, température, humidité). La qualité de l'air devient une information à laquelle vos autres appareils peuvent réagir, avec votre accord, et tout passe par l'API locale du capteur, sans compte cloud ([page partenaire](AIRGRADIENT.md)).

**[ChinaPC](https://szboxking.com)** a rejoint le projet comme **partenaire matériel** : ChinaPC a fourni un **mini-PC W6** (Intel Celeron N3450), conservé sur le banc de test, avec une clé Sonoff ZBDongle-E. Le `2026-12-18`, le W6 et le ZBDongle-E (`10C4:EA60`, `EmberZNet 7.4.4.0`) ont été audités et mis en service sous Windows 10 Pro comme hôte OpenBridge permanent (`OpenBridge 0.7.0 [all]`, Mosquitto `2.1.4`, Zigbee2MQTT `2.14.4`, capteur `SNZB-03P` sans app Android, `263/263` tests loopback/émulés PASS sur W6 ; [preuves](../evidence/chinapc-w6-18dec.md), [retour R&D](chinapc/TECHNICAL_FEEDBACK.md)). Le banc Home Assistant OS bare-metal (`issue #243`, capteur d'ouverture, prise connectée, bilans J14/J30) reste planifié et non exécuté ([page partenaire](CHINAPC.md), [plan](https://github.com/toskaman/openbridge/issues/243)).

**[SSK Technology](https://www.ssk.cn/)** a rejoint le projet comme **partenaire matériel** : SSK, spécialiste du stockage depuis plus de 24 ans, a fourni une **station d'accueil et cloneur double baie M.2 NVMe / SATA SSK DK204** (reçue le 6 décembre 2026, sans SSD inclus), conservée sur le banc de test pour les disques des modèles d'IA locaux, des jeux de données et des images de test. Le 6 décembre 2026, les benchmarks et relevés thermiques sur matériel réel ont été mesurés sous Windows UASP (jusqu'à `413,87 MiB/s` en lecture simple baie, `446,79 MiB/s` en lecture double baie, pics à `35 °C / 41 °C`, `0` erreur sur 120 s de charge) et sous Linux en BOT via `usbip` (`134,21 / 133,47 MiB/s` en lecture brute, pics à `33 °C / 40 °C`, `0` erreur), ainsi que la vérification d'identité USB double baie ([rapport de preuve](../evidence/ssk-dk204-06dec.md), [retour technique](ssk/TECHNICAL_FEEDBACK.md)). Les tests de clonage hors ligne et Linux `uas` sur matériel natif restent prévus et n'ont pas encore été exécutés ([page partenaire](SSK.md)).

**[Sawatell](https://sawatell.shop/)** (Poitiers) a rejoint le projet comme **partenaire matériel** : Sawatell, spécialiste de la domotique, de la sécurité connectée et de l'IoT, nous envoie un **Shelly H&T Gen3** (température et humidité en Wi-Fi, écran e-paper), un **SONOFF SNZB-02LD** (sonde de température Zigbee étanche avec écran LCD) et un **SONOFF SNZB-06P** (capteur de présence humaine Zigbee, radar 5,8 GHz) pour le banc de test. Aucun résultat annoncé avant l'arrivée du matériel ([page partenaire](SAWATELL.md)).

**[Kalea Informatique](https://www.kalea-informatique.com/)** a rejoint le projet comme **partenaire matériel** : marque française de composants informatiques, de connectivité et d'interfaces électroniques depuis 2006, Kalea Informatique nous envoie un **hub USB 7 ports avec un interrupteur par port**, qui restera sur le banc de test : chaque appareil USB du banc (cartes ESP32, clé Zigbee, téléphones Android en ADB) reste branché et peut être éteint et redémarré seul. Aucun résultat annoncé avant l'arrivée du matériel.

**[RetroGear](https://retrogear.gg/?ref=openbridge-github)** a rejoint le projet comme **partenaire matériel** : spécialiste basé aux Pays-Bas du rétrogaming et des [consoles portables d'émulation](https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-github) (Anbernic, Miyoo, TrimUI et Game Boy modifiées), RetroGear s'inscrit dans une démarche de tech circulaire et nous envoie des **consoles portables Anbernic retournées** pour le banc de test OpenBridge. Le matériel est en route, aucun résultat annoncé avant l'arrivée du matériel ([page partenaire](RETROGEAR.md)).

**[ThermoCeram](https://thermoceram.fr/)** a rejoint le projet comme **partenaire matériel** : marque française de **radiateurs électriques connectés à inertie sèche**, ThermoCeram rejoint OpenBridge via un prêt permanent d'évaluation R&D longue durée (expédition prévue le 16 décembre 2026) pour tester la régulation thermique locale en LAN/MQTT/Matter sans dépendance au cloud. Le matériel est en attente de livraison, aucun résultat annoncé avant son arrivée ([page partenaire](THERMOCERAM.md)).

**[ELMICRO Computer](https://elmicro.com/)** (Leipzig, Allemagne) a rejoint le projet comme **partenaire matériel** : fabricant et distributeur de matériel électronique, ELMICRO Computer soutient OpenBridge via son fonds de soutien aux projets open source avec un kit adaptateur USB vers CAN **[LAWICEL CANUSB](https://www.canusb.com/)** et son câble OBD-II (expédition DHL en attente) pour la télémétrie OBD-II en mode Listen-Only sous Linux `slcan` / SocketCAN et via port COM VCP sous Windows. Le matériel est en attente de livraison, aucun résultat de test n'est annoncé avant son arrivée ([page partenaire ELMICRO Computer](ELMICRO.md)).

**[Magedok](https://www.magedok.com/)** a rejoint le projet comme **partenaire matériel** : spécialiste des écrans portables et industriels, Magedok a fait don de façon permanente d'un **moniteur industriel 16 pouces 2K** (expédié le 2026-12-17 via Amazon Logistics, suivi `FR3310287056`, délai estimé ~3 jours) pour le banc de test CI/CD continu Windows et Linux d'OpenBridge (automatisation d'affichage multi-OS, projection locale de tableaux de bord et HUD inter-appareils, stabilité et télémétrie CI). Le matériel est en transit / en attente de livraison, aucun résultat de test n'est annoncé avant son arrivée ([page partenaire Magedok](MAGEDOK.md)).

**ENGO** (Grenoble) a rejoint le projet comme **partenaire matériel** : ses lunettes à affichage tête haute, basées sur la plateforme ActiveLook de Microoled, affichent désormais l'état de vos appareils et les réponses de l'Oracle directement dans votre champ de vision (testé sur une vraie paire ENGO 3, via le Bluetooth du téléphone).

**[Heltec Automation](https://heltec.cn/)** a aussi rejoint le projet comme **partenaire matériel** : Heltec a fourni une carte de développement **Heltec WiFi LoRa 32 V4R8** (`ESP32-S3R8` + `SX1262` + `KCT8103L` FEM, Wi-Fi, Bluetooth LE, écran OLED), intégrée sur matériel réel en USB et Wi-Fi STA (`v5 sealed`) avec la radio EU868 868 MHz et le préréglage RF Meshtastic EU868 LongFast — Jour 1 vérifié ; la session du 11 déc. sur un 2e jour UTC n’est pas qualifiante (oracle Wi-Fi de même canal, aucune observation indépendante) ; badge en attente ([page partenaire](HELTEC.md), [tutoriel](../tutorials/07-heltec-wifi-lora-v4.md), [rapport de preuve](../evidence/heltec-v4r8-09dec.md), [retour technique](heltec/TECHNICAL_FEEDBACK.md)). Merci Heltec !

**Vous fabriquez ou distribuez des appareils connectés ?** Rejoignez ENGO. Je cherche des partenaires pour du **matériel à conserver** (don ou prêt permanent, jamais de prêt limité dans le temps, pour que les tests et benchmarks tournent à chaque version) et un accès à vos **API / SDK**. En échange : une **intégration native** dans OpenBridge, des **scripts dédiés**, de **nouvelles fonctionnalités**, des **centaines voire milliers de tests et benchmarks sur le matériel réel**, un **rapport de compatibilité public et vérifié**, et un retour technique détaillé sur votre API.

🔐 **Votre code et vos données restent à vous** : le kit d'intégration est sous Apache 2.0 et votre code garde votre licence ; une licence commerciale est possible si vous ne pouvez pas suivre l'AGPL, et je travaille volontiers sous NDA ([conditions](PARTNER_LICENSE.md#version-française)). [Plaquette partenaire (PDF, en anglais)](../../site/OpenBridge-Partner-Brief.pdf) · [Site du projet](https://toskaman.github.io/openbridge/)

📩 **info@lepcpro.fr**
