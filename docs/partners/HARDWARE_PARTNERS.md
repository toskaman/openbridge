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
- ✅ **Verification status:** **`Verified by OpenBridge` badge earned 2026-12-21**: 4 runs on 9 December ([evidence](../evidence/heltec-v4r8-09dec.md)) and a second day on 21 December ([evidence and its limits](../evidence/heltec-v4r8-21dec.md)). Technical feedback [sent to Heltec](heltec/TECHNICAL_FEEDBACK.md) and acknowledged.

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

**[Elecrow](https://www.elecrow.com)** makes ESP32 displays, boards and modules. Elecrow gave OpenBridge a **[CrowPanel Advance 4.3-inch](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)** touch display (ESP32-S3) and an **ESP32-H2** module (Thread / Zigbee / Matter).

- **A touch control panel:** OpenBridge controls on a dedicated wall or desk screen, verified on the real board over USB and Wi-Fi (badge earned, [evidence](../evidence/crowpanel-43-wifi-06dec.md)).
- **Matter and Thread testing** with the ESP32-H2 ([notes](elecrow/ESP32-H2_MATTER_THREAD.md)): blocked by a switch fault on our first panel; a replacement was shipped, receipt not confirmed. No results claimed.

Details, commitments and media authorization: [Elecrow partner page](ELECROW.md).

## AirGradient

<p align="center">
  <a href="https://www.airgradient.com"><img src="../assets/readme/partner-airgradient.svg" width="100%" alt="Official hardware partner: AirGradient, AirGradient ONE Indoor Monitor I-9PSL kit"></a>
</p>

**[AirGradient](https://www.airgradient.com)** makes open-source air quality monitors: open hardware designs, open firmware and a documented local API. AirGradient gave OpenBridge, on a permanent loan, an **[AirGradient ONE Indoor Monitor I-9PSL (Kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501)**: PM1 / PM2.5 / PM10, CO₂, TVOC, NOx, temperature and humidity, on an ESP32-C3.

- 🌬️ **Air-aware automations:** air quality becomes something your other devices can react to, with your approval (a reminder on the watch when CO₂ climbs, the purifier or the vacuum timed around fine dust).
- ✅ **On the bench since 2026-12-10:** local API verified on the real monitor ([evidence](../evidence/airgradient-one-10dec.md)); live local MQTT observed 2026-12-22, evidence file pending. The temperature/humidity and TVOC/NOx modules were not in our kit.
- 🏠 **Local first:** readings come from the monitor's own local API on your network; no cloud account is needed.

<p align="center">
  <a href="https://www.airgradient.com"><img src="https://img.shields.io/badge/Discover_AirGradient-airgradient.com-1c75bc?style=for-the-badge" alt="Discover AirGradient"></a>
  <a href="https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501"><img src="https://img.shields.io/badge/The_monitor-AirGradient_ONE_I--9PSL-1f2a52?style=for-the-badge" alt="AirGradient ONE Indoor Monitor I-9PSL"></a>
</p>

Details and commitments: [AirGradient partner page](AIRGRADIENT.md).

## ChinaPC

<p align="center">
  <a href="https://szboxking.com"><img src="../assets/readme/partner-chinapc.svg" width="100%" alt="Official hardware partner: ChinaPC, W6 mini PC (Celeron N3450) with a Sonoff ZBDongle-E, a Zigbee door sensor and a smart plug"></a>
</p>

**[ChinaPC](https://szboxking.com)** sells mini PCs and Home Assistant hardware. ChinaPC provided OpenBridge with a **W6 mini PC** (Intel Celeron N3450), kept on the test bench, with a Sonoff ZBDongle-E, a Zigbee door sensor and a smart plug; the complete kit was received. On `2026-12-18`, the W6 and ZBDongle-E (`10C4:EA60`, `EmberZNet 7.4.4.0`) were audited and brought live as a permanent Windows 10 Pro OpenBridge host (`OpenBridge 0.7.0 [all]`, Mosquitto `2.1.4`, Zigbee2MQTT `2.14.4`, app-less `SNZB-03P` sensor, `263/263` loopback/emulated tests PASS on W6; [evidence](../evidence/chinapc-w6-18dec.md), [technical feedback](chinapc/TECHNICAL_FEEDBACK.md)). **Since 2026-12-30, Home Assistant OS runs in a virtual machine on the W6, linked to Zigbee2MQTT** ([record](../evidence/chinapc-haos-vm-30dec.md)). In the evaluation itself (`issue #243`), phase 2 (Zigbee2MQTT under Home Assistant, door sensor to smart plug) passed on `2026-12-30` ([record](../evidence/chinapc-phase2-30dec.md)); phase 1 (ZHA, same scenario) passed the same day ([record](../evidence/chinapc-phase1-30dec.md)); phase 3 (three real power cuts, Home Assistant OS on a USB drive) passed on `2026-12-31` ([record](../evidence/chinapc-phase3-31dec.md)).

- **A Home Assistant host tested in the open:** ZHA and Zigbee2MQTT on the same dongle, then three real power cuts. The W6 and the automation came back without its button being pressed, in 11 to 13 minutes from a USB drive; one start needed a second plug-in ([record](../evidence/chinapc-phase3-31dec.md), [plan, issue #243](https://github.com/toskaman/openbridge/issues/243)).
- **Then OpenBridge on top:** consent, independent read-back, exact Undo and safety refusals. These checks passed twice on the W6 on 2026-12-21 with the AirGradient ONE ([evidence](../evidence/airgradient-phase4-21dec.md)), then on the real plug through Home Assistant on 2026-12-30 ([evidence](../evidence/chinapc-phase4-30dec.md)). Day 14 report written, Day 30 report in progress.

Details and commitments: [ChinaPC partner page](CHINAPC.md).

## SSK Technology

<p align="center">
  <a href="https://www.ssk.cn/"><img src="../assets/readme/partner-ssk.svg" width="100%" alt="Official hardware partner: SSK Technology, SSK DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station for the OpenBridge test bench"></a>
</p>

**[SSK Technology](https://www.ssk.cn/)** has specialised in storage for over 24 years. SSK provided OpenBridge with an **SSK DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station** (received 6 Dec 2026, no SSDs included), kept on the test bench for swapping the drives that hold the local AI models, datasets and test images used by CI and the benchmarks. On 6–7 Dec 2026, real-hardware benchmarks were measured on Windows UASP (`446.42 MiB/s` single-bay read, `444.62 MiB/s` dual-bay read, `39–41 °C` peak, `0` errors in 300 s of stress) and Linux via `usbip` BOT (`130.68 / 129.56 MiB/s` raw read, `0` errors), alongside dual-bay USB identity checks ([evidence](../evidence/ssk-dk204-06dec.md)). The [technical feedback](ssk/TECHNICAL_FEEDBACK.md) was sent to SSK on 7 December. A much slower run on 21 December is still unexplained ([evidence](../evidence/ssk-dk204-21dec-bounded.md)). Offline-clone runs and bare-metal Linux `uas` tests are still planned and have not been run yet. It is not a connected device, so it stays behind the scenes.

Details and commitments: [SSK Technology partner page](SSK.md).

## Sawatell

<p align="center">
  <a href="https://sawatell.shop/"><img src="../assets/readme/partner-sawatell.svg" width="100%" alt="Official hardware partner: Sawatell, Shelly H&amp;T Gen3 temperature and humidity sensor on the OpenBridge test bench"></a>
</p>

**[Sawatell](https://sawatell.shop/)** (Poitiers, France) designs and installs home automation, connected security and IoT solutions. Sawatell gave OpenBridge a **Shelly H&T Gen3** (Wi-Fi temperature and humidity, e-paper display). It is on the bench and **verified on real hardware**: 18.6 °C / 58.6 % RH over Bluetooth LE, 20.8 °C / 52.5 % RH over local HTTP with mDNS discovery. The next target, one report every 5 minutes for an hour on USB-C power, is not run yet. The test plan also covers two Zigbee sensors, SONOFF SNZB-02LD and SNZB-06P; they were not supplied by Sawatell and are not on the bench.

Details, guide and commitments: [Sawatell partner page](SAWATELL.md) · [complete Shelly H&T Gen3 guide](shelly_ht_g3/README.md) · [test bench plan](sawatell/BENCH_PLAN.md) · [improvement backlog](shelly_ht_g3/IMPROVEMENTS.md).

## Kalea Informatique

<p align="center">
  <a href="https://www.kalea-informatique.com/"><img src="../assets/readme/partner-kalea.svg" width="100%" alt="Official hardware partner: Kalea Informatique, 7-port USB hub with an on/off button per port for the OpenBridge test bench"></a>
</p>

**[Kalea Informatique](https://www.kalea-informatique.com/)** is a French brand of computer components, connectivity and electronic interfaces, designed and selected since 2006. Kalea Informatique gave OpenBridge a **7-port USB hub with an on/off button per port**, kept on the test bench: every USB device of the bench (ESP32 boards, Zigbee dongle, Android phones over ADB) stays plugged in, and each one can be powered off and restarted on its own. Received 2026-12-12 and tested on two days on real hardware; `Verified by OpenBridge` badge earned 2026-12-21 ([evidence](../evidence/kalea-hub-21dec.md)). Bare-metal Linux, macOS and `10 Gbps` storage runs are not done.

Details and commitments: [Kalea Informatique partner page](KALEA.md).

## RetroGear

<p align="center">
  <a href="https://retrogear.gg/?ref=openbridge-github"><img src="../assets/readme/partner-retrogear.svg" width="100%" alt="Official hardware partner: RetroGear, returned Anbernic emulation handhelds for the OpenBridge test bench"></a>
</p>

**[RetroGear](https://retrogear.gg/?ref=openbridge-github)** is a Netherlands-based specialist in retro gaming and emulation handhelds (Anbernic, Miyoo, TrimUI and modded Game Boys). Through a circular-tech approach that keeps good hardware in active use, RetroGear is sending returned **Anbernic emulation handheld units** to stay on the OpenBridge test bench for Linux and Android handheld interoperability, controller input and display testing. A tracked shipment was created in December 2026; the hardware has not been received, and no test results are claimed before arrival.

Details and commitments: [RetroGear partner page](RETROGEAR.md).

## ThermoCeram

<p align="center">
  <a href="https://thermoceram.fr/"><img src="../assets/readme/partner-thermoceram.svg" width="100%" alt="Official hardware partner: ThermoCeram, connected dry-inertia electric radiator for local thermal regulation testing on the OpenBridge test bench"></a>
</p>

**[ThermoCeram](https://thermoceram.fr/)** is a French brand of connected dry-inertia electric radiators (`radiateur électrique connecté à inertie sèche`). On a permanent R&D long-term evaluation loan, ThermoCeram provided an **Alice** radiator (white, 2,000 W, ref. `TC-AL2000H-W`) to test local thermal regulation over LAN/MQTT/Matter without cloud dependency. Received 2026-12-22; no test has been run yet and no results are claimed.

Details and commitments: [ThermoCeram partner page](THERMOCERAM.md).

## ELMICRO Computer

<p align="center">
  <a href="https://elmicro.com/"><img src="../assets/readme/partner-elmicro.svg" width="100%" alt="Official hardware partner: ELMICRO Computer, LAWICEL CANUSB USB-to-CAN adapter set with OBD-II cable for Listen-Only automotive telemetry on the OpenBridge test bench"></a>
</p>

**[ELMICRO Computer](https://elmicro.com/)** (Leipzig, Germany) is a hardware maker and distributor supporting OpenBridge through its Open-Source project support pool with a **[LAWICEL CANUSB](https://www.canusb.com/)** USB-to-CAN adapter set and OBD-II cable, accepted on 2026-12-15. On the test bench, it will be used for Listen-Only OBD-II telemetry over Linux `slcan` / SocketCAN and Windows VCP COM-port interfaces. No tracking information has been received yet and the hardware has not arrived; no test results are claimed.

Details and commitments: [ELMICRO Computer partner page](ELMICRO.md).

## Magedok

<p align="center">
  <a href="https://www.magedok.com/"><img src="../assets/readme/partner-magedok.svg" width="100%" alt="Official hardware partner: Magedok, 16-inch 2K industrial monitor donated permanently for the continuous Windows and Linux CI/CD testbed"></a>
</p>

**[Magedok](https://www.magedok.com/)** designs portable and industrial monitors for continuous workstation and embedded deployments. Magedok has permanently donated a **16-inch 2K industrial monitor** for the OpenBridge Windows and Linux CI/CD testbed. It was on the bench by 2026-12-21, attached to the W6, with its identity and display modes recorded ([evidence](../evidence/magedok-w6-21dec.md)). Resolution, portrait rotation and full-screen dashboard tested on the real monitor under Windows on 2026-12-30, with technical feedback written ([record](../evidence/magedok-linux-vm-30dec.md), [feedback](magedok/TECHNICAL_FEEDBACK.md)). On 2026-12-31, the real touch panel worked in a Linux virtual machine, with portrait, 120 Hz timing and suspend checked on a virtual screen ([record](../evidence/magedok-linux-vm-31dec.md)). The picture of the real panel under Linux, 120 Hz and sleep on it, and long-running stability not run yet.

Details and commitments: [Magedok partner page](MAGEDOK.md).

## Orange Pi

<p align="center">
  <a href="http://www.orangepi.org/"><img src="../assets/readme/partner-orangepi.svg" width="100%" alt="Official hardware partner: Orange Pi (Shenzhen Xunlong Software CO., Limited), Orange Pi 6 Plus single-board computer for Linux and Windows testing on the OpenBridge test bench"></a>
</p>

**[Orange Pi](http://www.orangepi.org/)** (**Shenzhen Xunlong Software CO., Limited**) designs open-source single-board computers and development hardware. Under an agreement reached on 2026-12-24, Orange Pi is providing an **[Orange Pi 6 Plus](http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html)** single-board computer supporting Linux and Windows for the OpenBridge test bench. The unit was shipped on 2026-12-31 and has not been received yet; no real-hardware test results are claimed before arrival.

Details and commitments: [Orange Pi partner page](ORANGEPI.md).

## Become the next partner

**ENGO, Heltec, Elecrow, AirGradient, ChinaPC, SSK, Sawatell, Kalea Informatique, RetroGear, ThermoCeram, ELMICRO Computer, Magedok and Orange Pi took the first step. Your devices could be next.**

<p align="center">
  <a href="README.md"><img src="../assets/readme/partner-value.svg" width="100%" alt="Partner with OpenBridge: new features, interoperability, tests and benchmarks, wider compatibility. ENGO case study: 38 HUD features in the emulator, 82 tests, a pro emulator and 19 technical documents, then two verified runs on the real pair."></a>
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

**[Elecrow](https://www.elecrow.com)** a rejoint le projet comme **partenaire matériel** : Elecrow nous a donné un écran tactile **[CrowPanel Advance 4,3 pouces](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)** (ESP32-S3) et un module **ESP32-H2** (Thread / Zigbee / Matter). L’écran de commande OpenBridge est vérifié sur la vraie carte ; les tests Matter / Thread sont bloqués par un défaut du premier écran, dont le remplacement a été expédié (réception non confirmée) ([page partenaire](ELECROW.md)).

**[AirGradient](https://www.airgradient.com)** a rejoint le projet comme **partenaire matériel** : AirGradient nous a confié un **[AirGradient ONE Indoor Monitor I-9PSL (kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501)**, un capteur de qualité de l’air open source, reçu le 10 décembre 2026 et vérifié sur matériel réel par son API locale, sans compte cloud. La qualité de l’air devient une information à laquelle vos autres appareils peuvent réagir, avec votre accord ([page partenaire](AIRGRADIENT.md)).

**[ChinaPC](https://szboxking.com)** a rejoint le projet comme **partenaire matériel** : ChinaPC a fourni un **mini-PC W6** (Intel Celeron N3450), conservé sur le banc de test, avec une clé Sonoff ZBDongle-E, un capteur d’ouverture Zigbee et une prise connectée ; le kit complet a été reçu. Le W6 est en service sous Windows 10 comme serveur OpenBridge et Zigbee2MQTT ([preuves](../evidence/chinapc-w6-18dec.md), [retour R&D](chinapc/TECHNICAL_FEEDBACK.md)). Depuis le 2026-12-30, Home Assistant OS y tourne dans une machine virtuelle ([relevé](../evidence/chinapc-haos-vm-30dec.md)) ; la phase 2 (Zigbee2MQTT, porte vers prise) a réussi le `2026-12-30` ([relevé](../evidence/chinapc-phase2-30dec.md)) ; la phase 1 (ZHA, même scénario) a réussi le même jour ([relevé](../evidence/chinapc-phase1-30dec.md)) ; la phase 3 (trois vraies coupures de courant, Home Assistant OS sur une clé USB) a réussi le `2026-12-31` ([relevé](../evidence/chinapc-phase3-31dec.md)) ([page partenaire](CHINAPC.md), [plan](https://github.com/toskaman/openbridge/issues/243)).

**[SSK Technology](https://www.ssk.cn/)** a rejoint le projet comme **partenaire matériel** : SSK, spécialiste du stockage depuis plus de 24 ans, a fourni une **station d’accueil et cloneur double baie M.2 NVMe / SATA SSK DK204** (reçue le 6 décembre 2026, sans SSD inclus), conservée sur le banc de test. Les 6–7 décembre 2026, elle a été mesurée sur matériel réel sous Windows UASP (`446,42 MiB/s` en lecture simple baie, `444,62 MiB/s` en double baie, `0` erreur) et sous Linux en BOT via `usbip` (`130,68 / 129,56 MiB/s`) ([rapport de preuve](../evidence/ssk-dk204-06dec.md)) ; le [retour technique](ssk/TECHNICAL_FEEDBACK.md) a été envoyé à SSK. Le clonage hors ligne et Linux `uas` natif restent prévus et n’ont pas été exécutés ([page partenaire](SSK.md)).

**[Sawatell](https://sawatell.shop/)** (Poitiers) a rejoint le projet comme **partenaire matériel** : Sawatell, spécialiste de la domotique, de la sécurité connectée et de l’IoT, nous a donné un **Shelly H&T Gen3** (température et humidité en Wi-Fi, écran e-paper), sur le banc et vérifié sur matériel réel en Bluetooth LE et en HTTP Wi-Fi ([page partenaire](SAWATELL.md)).

**[Kalea Informatique](https://www.kalea-informatique.com/)** a rejoint le projet comme **partenaire matériel** : marque française de composants informatiques, de connectivité et d’interfaces électroniques depuis 2006, Kalea Informatique nous a donné un **hub USB 7 ports avec un interrupteur par port**, qui reste sur le banc de test : chaque appareil USB du banc (cartes ESP32, clé Zigbee, téléphones Android en ADB) reste branché et peut être éteint et redémarré seul. Testé sur matériel réel, badge obtenu le 21 décembre 2026 ([page partenaire](KALEA.md)).

**[RetroGear](https://retrogear.gg/?ref=openbridge-github)** a rejoint le projet comme **partenaire matériel** : spécialiste basé aux Pays-Bas du rétrogaming et des consoles portables d’émulation (Anbernic, Miyoo, TrimUI et Game Boy modifiées), RetroGear s’inscrit dans une démarche de tech circulaire et nous envoie des **consoles portables Anbernic retournées** pour le banc de test OpenBridge. Un envoi suivi a été créé en décembre 2026 ; le matériel n’est pas encore reçu, aucun résultat n’est annoncé avant son arrivée ([page partenaire](RETROGEAR.md)).

**[ThermoCeram](https://thermoceram.fr/)** a rejoint le projet comme **partenaire matériel** : marque française de **radiateurs électriques connectés à inertie sèche**, ThermoCeram nous a confié un radiateur Alice (blanc, 2 000 W, réf. `TC-AL2000H-W`) en prêt permanent d’évaluation R&D longue durée, pour tester la régulation thermique locale en LAN/MQTT/Matter sans dépendance au cloud. Reçu le 22 décembre 2026 ; aucun test n’a encore été exécuté ([page partenaire](THERMOCERAM.md)).

**[ELMICRO Computer](https://elmicro.com/)** (Leipzig, Allemagne) a rejoint le projet comme **partenaire matériel** : fabricant et distributeur de matériel électronique, ELMICRO Computer soutient OpenBridge via son fonds de soutien aux projets open source avec un kit adaptateur USB vers CAN **[LAWICEL CANUSB](https://www.canusb.com/)** et son câble OBD-II (accepté le 15 décembre 2026) pour la télémétrie OBD-II en mode Listen-Only sous Linux `slcan` / SocketCAN et via port COM VCP sous Windows. Le matériel n’est pas encore arrivé, aucun résultat de test n’est revendiqué ([page partenaire ELMICRO Computer](ELMICRO.md)).

**[Magedok](https://www.magedok.com/)** a rejoint le projet comme **partenaire matériel** : spécialiste des écrans portables et industriels, Magedok a fait don de façon permanente d’un **moniteur industriel 16 pouces 2K** pour le banc de test CI/CD Windows et Linux d’OpenBridge. Il est sur le banc, branché au W6, identité et modes d’affichage relevés ([preuve](../evidence/magedok-w6-21dec.md)) ; résolution, portrait et tableau de bord plein écran testés sous Windows le 2026-12-30 ([relevé](../evidence/magedok-linux-vm-30dec.md)), vrai tactile testé dans une machine virtuelle Linux le 2026-12-31 ([relevé](../evidence/magedok-linux-vm-31dec.md)), image de la vraie dalle pas encore testée sous Linux ([page partenaire Magedok](MAGEDOK.md)).

**[Orange Pi](http://www.orangepi.org/)** (**Shenzhen Xunlong Software CO., Limited**) a rejoint le projet comme **partenaire matériel** : dans le cadre d’un accord conclu le 2026-12-24, Orange Pi fournit un ordinateur monocarte **[Orange Pi 6 Plus](http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html)** (prenant en charge Linux et Windows) pour le banc de test OpenBridge. Expédié le 2026-12-31, le matériel n’est pas encore reçu et aucun résultat sur matériel réel n’est revendiqué ([page partenaire Orange Pi](ORANGEPI.md)).

**ENGO** (Grenoble) a rejoint le projet comme **partenaire matériel** : ses lunettes à affichage tête haute, basées sur la plateforme ActiveLook de Microoled, affichent désormais l'état de vos appareils et les réponses de l'Oracle directement dans votre champ de vision (testé sur une vraie paire ENGO 3, via le Bluetooth du téléphone).

**[Heltec Automation](https://heltec.cn/)** a aussi rejoint le projet comme **partenaire matériel** : Heltec a fourni une carte de développement **Heltec WiFi LoRa 32 V4R8** (`ESP32-S3R8` + `SX1262` + `KCT8103L` FEM, Wi-Fi, Bluetooth LE, écran OLED), intégrée sur matériel réel en USB et Wi-Fi STA (`v5 sealed`) avec la radio EU868 868 MHz et le préréglage RF Meshtastic EU868 LongFast ; badge `Verified by OpenBridge` obtenu le 21 décembre 2026 ([page partenaire](HELTEC.md), [tutoriel](../tutorials/07-heltec-wifi-lora-v4.md), [rapport de preuve](../evidence/heltec-v4r8-09dec.md), [retour technique](heltec/TECHNICAL_FEEDBACK.md)). Merci Heltec !

**Vous fabriquez ou distribuez des appareils connectés ?** Rejoignez ENGO. Je cherche des partenaires pour du **matériel à conserver** (don ou prêt permanent, jamais de prêt limité dans le temps, pour que les tests et benchmarks tournent à chaque version) et un accès à vos **API / SDK**. En échange : une **intégration native** dans OpenBridge, des **scripts dédiés**, de **nouvelles fonctionnalités**, des **centaines voire milliers de tests et benchmarks sur le matériel réel**, un **rapport de compatibilité public et vérifié**, et un retour technique détaillé sur votre API.

🔐 **Votre code et vos données restent à vous** : le kit d'intégration est sous Apache 2.0 et votre code garde votre licence ; une licence commerciale est possible si vous ne pouvez pas suivre l'AGPL, et je travaille volontiers sous NDA ([conditions](PARTNER_LICENSE.md#version-française)). [Plaquette partenaire (PDF, en anglais)](../../site/OpenBridge-Partner-Brief.pdf) · [Site du projet](https://toskaman.github.io/openbridge/)

📩 **info@lepcpro.fr**
