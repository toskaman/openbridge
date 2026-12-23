> **Français** · [English](SSK.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# SSK Technology × OpenBridge

<p align="center">
  <a href="https://www.ssk.cn/"><img src="../assets/readme/partner-ssk.svg" width="100%" alt="Partenaire matériel officiel : SSK Technology, station d’accueil et cloneur double baie M.2 NVMe / SATA SSK DK204 pour le banc de test OpenBridge"></a>
</p>

**[SSK Technology](https://www.ssk.cn/)** (SSK Corporation, Shenzhen) est spécialiste du stockage depuis plus de 24 ans. SSK a fourni à OpenBridge une **station d’accueil et cloneur double baie M.2 NVMe / SATA SSK DK204** (station seule, sans SSD inclus), reçue le 6 décembre 2026 et conservée sur le banc de test.

| Matériel | Rôle dans OpenBridge |
|---|---|
| **Station d’accueil et cloneur double baie M.2 NVMe / SATA SSK DK204** | Stockage du banc de test : permutation de disques M.2 NVMe et SATA (et clonage hors ligne) pour les modèles d’IA locaux, les jeux de données et les images de test utilisés par la CI et les benchmarks. |

Ce n’est pas un appareil connecté : elle n’apparaît donc pas dans les démonstrations d’appareils ; elle soutient les machines qui les exécutent.

## Résumé

Station d'accueil double baie NVMe/SATA SSK DK204 sur le banc OpenBridge. Benchmarks Windows UASP et WSL2 `usbip` BOT livrés déc. 2026 ; clonage hors ligne et Linux `uas` natif restent planifiés.

## État

| Étape | État |
|---|---|
| Partenariat confirmé par SSK | Fait, 2 décembre 2026 (expédié depuis la France) |
| Station d’accueil reçue | Fait, 6 décembre 2026 (SSK DK204) |
| Forensique d’identité USB et SCSI VPD double baie (Windows et Linux) | Fait, 6–7 décembre 2026 (`StorageDeviceUniqueIdProperty` Windows et collision VPD `0x80`/`0x83` `sg_vpd` Linux sur `012345678976` / NAA `0x32031301c8934f14`, `disk 158`, `Ntfs 140`, `VPD 0xB2 LBPU=1`, BOS `SuperSpeedPlus 10Gbps` — voir [retour technique](ssk/TECHNICAL_FEEDBACK.md)) |
| Benchmarks Windows UASP Pro, endurance SHA-256 et télémétrie thermique | Fait, 6–7 décembre 2026 (`446.42 / 446.37 MiB/s` lecture Q8 simple, `444.62 MiB/s` lecture double, `27,091.3` simple / `53,085.6` double IOPS 4K QD32, `45.25 GiB` vérifiés SHA-256 + étiquette de secteur 4K sur `300s` de stress, pics `39–41 °C`, `0` erreur et `0` erreur média SMART — [preuve](../evidence/ssk-dk204-06dec.md)) |
| Audit Linux `sg_vpd`, BOS, `raw_fio` BOT et SMART matériel | Fait, 6–7 décembre 2026 (via `usbipd` / `usb-storage` BOT à `5 Gbps` : `130.68 / 129.56 MiB/s` lecture Q8 brute, `1,636.66 / 1,513.62` IOPS 4K Q32, `lsblk -D` `disc-gran=0B` contre `VPD 0xB2 LBPU=1`, `smartctl -d sntrealtek` `30–40 °C` et audit matériel `Data Units`, `0` erreur `dmesg`/SMART — [preuve](../evidence/ssk-dk204-06dec.md)) |
| Linux xHCI `uas` natif, `10 Gbps` Gen 2 vérifié, M.2 SATA et clonage hors ligne | Prévu / prochaine étape (pas encore exécuté) |

Les vitesses de transfert Windows UASP Pro et Linux (`usbip` BOT), l’endurance cryptographique SHA-256 de `45.25 GiB`, les audits matériels SMART `Data Units`, la télémétrie thermique, les descripteurs BOS et la forensique d’identité SCSI VPD `0x80`/`0x83`/`0xB2` au niveau octet ont été mesurés sur la vraie DK204 (voir [preuve](../evidence/ssk-dk204-06dec.md)). Le Linux xHCI `uas` natif, les exécutions vérifiées sur port/câble USB 3.2 Gen 2 `10 Gbps`, les contrôles M.2 SATA et les exécutions de clonage hors ligne n’ont pas encore été exécutés et ne sont pas revendiqués.

## Actions en attente pour SSK

- **Message à envoyer à SSK Technology :** transmettre la preuve de collision d’identité SCSI VPD `0x80`/`0x83` double baie au niveau octet sous Windows et Linux (`P0`), l’écart thermique Windows `Get-StorageReliabilityCounter = 0 °C` (`P1`), la découverte Linux BOT `disc-gran=0B` contre `VPD 0xB2 LBPU=1` (`P2`) et la preuve de passthrough RTL9210 (`VID_0BDA&PID_9210&REV_22C8`, firmware `1.01`) dans [ssk/TECHNICAL_FEEDBACK.md](ssk/TECHNICAL_FEEDBACK.md), puis consigner la réponse des ingénieurs SSK.
- **Livrables matériels prévus (pas encore exécutés) :** benchmarks Linux xHCI `uas` natif, exécution vérifiée sur port/câble USB 3.2 Gen 2 `10 Gbps`, contrôles de disques M.2 SATA et clonage hors ligne avec des disques propres, en gardant les crédits SSK et les liens [ssk.cn](https://www.ssk.cn/) actifs.

## Ce à quoi OpenBridge s’est engagé

- Créditer SSK Technology comme partenaire matériel, avec un lien vers [ssk.cn](https://www.ssk.cn/), dans le README, le rapport de compatibilité matérielle et le site du projet (vérifié en CI, voir [COMMITMENTS.md](COMMITMENTS.fr.md)).
- Ne jamais publier de résultats qui n’ont pas été mesurés sur la vraie station.

## Contact

Partenariat matériel : [info@lepcpro.fr](mailto:info@lepcpro.fr).
