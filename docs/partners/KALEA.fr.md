> **Français** · [English](KALEA.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Kalea Informatique × OpenBridge

<p align="center">
  <a href="https://www.kalea-informatique.com/"><img src="../assets/readme/partner-kalea.svg" width="100%" alt="Partenaire matériel officiel : Kalea Informatique, hub USB 7 ports avec un interrupteur par port pour le banc de test OpenBridge"></a>
</p>

**[Kalea Informatique](https://www.kalea-informatique.com/)** est une marque française qui conçoit, sélectionne et distribue des composants informatiques et électroniques depuis 2006 : cartes réseau, contrôleurs et boîtiers de stockage, interfaces USB et série, commutateurs KVM et câbles. Kalea Informatique a fourni à OpenBridge un hub **USB DATA3.2 GEN2 HUB 7 Data Ports** (`HUB USB 3.2 10G x7 on-off`, chipset VIA Labs VL822) pour le banc de test matériel.

| Matériel | Rôle dans OpenBridge |
|---|---|
| **USB DATA3.2 GEN2 HUB 7 Data Ports** (`HUB USB 3.2 10G x7 on-off`, chipset VIA Labs VL822, alimentation externe `12V 2A`) | Garde les appareils USB du banc (cartes ESP32, capteurs, écrans HMI, clés Zigbee, téléphones Android via ADB) branchés en même temps, et permet d’éteindre puis de redémarrer chaque port individuellement, sans débrancher les autres. |

## Résumé

Hub USB 3.2 Gen2 7 ports français (VIA Labs VL822, interrupteur par port) conservé sur le banc OpenBridge. Reçu et testé le 2026-12-12, deuxième jour de tests le 2026-12-21, badge `Verified by OpenBridge` obtenu. Linux natif, macOS et stockage `10 Gbps` restent planifiés.

## Statut

| Étape | Statut |
|---|---|
| Partenariat confirmé par Kalea Informatique | Terminé, 4 déc. 2026 |
| Hub reçu et testé sur banc (Jour 1) | Terminé, 12 déc. 2026 (Windows 10 hôte réel + passthrough aval WSL2 `usbipd`) |
| Rapport du Jour 1 envoyé à Kalea Informatique | Terminé, 12 déc. 2026 ([retour technique](kalea/TECHNICAL_FEEDBACK.md)) |
| Badge `Verified by OpenBridge` (Jour 2 UTC) | **Gagné le 2026-12-21** (run Jour 2 [preuve](../evidence/kalea-hub-21dec.md), valide jusqu'au 2027-06-19) ; tests Linux bare-metal, macOS et stockage `10 Gbps` toujours planifiés |

**Suivi, 2027-01-01.** Nouvelle exécution sur banc : `SS_5G`, `4` nœuds VL822, `0` anomalie, `0` erreur/reset USB en `30 min`, `COM13`/`COM15` conservés avec `767 B` lus sur `COM15` ; `storage_readonly` ignoré, écriture/`10G`/clonage hors ligne non exécutés ([preuve](../evidence/kalea-vl822-2027-01-01.md)).

## Résultats clés du banc — Jour 1 (12 déc. 2026)

En clair, le hub a fonctionné de manière fiable dès sa mise en service sur notre vrai banc Windows 10 (`AMD USB 3.10 eXtensible 1.10`) et a relayé proprement les périphériques aval vers Linux WSL2 :

- **Cascade VL822 7 ports entièrement active :** les 4 nœuds internes VIA Labs VL822 (`PID_0822` USB 3.x à `SS 5G` et `PID_2822` USB 2.0 à `HS 480M`) ont énuméré en mode auto-alimenté avec commutation d’alimentation individuelle par port (`PPPS`) et protection surintensité individuelle (`wHubCharacteristics` `0x00E9` / `0x0009`).
- **Deux appareils réels actifs simultanément :** un capteur de qualité d’air **AirGradient ONE I-9PSL** (`COM15`, `500 mA` déclarés) a transmis `501 B` / `15` lignes de télémétrie réelle (`CO2`, `PM 1.0`/`2.5`/`10`) en parallèle d’un écran **Elecrow CrowPanel Advance 4.3"** (`COM18`, `98 mA`) en transport chiffré **OpenBridge `v5 sealed`** (`sys.ping` `p50 = 31.28 ms`, `exec.run` bloqué) avec routage inter-appareils de 6 appareils réels (`panel.set_devices` en `93.6 ms`).
- **Zéro erreur système et passthrough WSL2 propre :** rétention à `100 %` des ports COM (`COM15`, `COM18`), `0` erreur, avertissement ou reset inopiné dans le journal d’événements Windows, et attachement/détachement WSL2 `usbipd` sans erreur USB dans `dmesg`.
- **Encore planifié (non revendiqué) :** Linux/Ubuntu bare-metal (`lsusb -t` et `uhubctl`), test macOS sur machine physique, débit stockage USB 3.2 Gen 2 `10 Gbps` (le badge `Verified by OpenBridge` a été gagné le 2026-12-21, voir le tableau ci-dessus).

**Rapports techniques et scripts reproductibles :**

- [Retour d’ingénierie et pistes d’optimisation pour Kalea Informatique (EN)](kalea/TECHNICAL_FEEDBACK.md) (forces vérifiées + 6 axes d’amélioration priorisés)
- [Rapport complet de preuves matérielles Jour 1 (EN)](../evidence/kalea-hub-12dec.md)
- [Script reproductible de banc Windows](../../dev/kalea_hub_bench.py)

## Ce à quoi OpenBridge s’est engagé

- Créditer Kalea Informatique comme partenaire matériel, avec un lien vers [kalea-informatique.com](https://www.kalea-informatique.com/), dans le README, le rapport de compatibilité matérielle et le site du projet (vérifié en CI, voir [COMMITMENTS.md](COMMITMENTS.fr.md)).
- Ne jamais publier de résultats qui n’ont pas été mesurés sur le vrai matériel.
