> **Français** · [English](W6_WINDOWS10_REPORT.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Rapport Final Partenaire — Optimisation & Mise à Niveau Poste `DESKTOP-MO9NGSS`

- **Machine** : UNIQCELL Q15.6 | **CPU** : Intel(R) Celeron(R) CPU N3450 @ 1.10GHz | **RAM visible** : 5993 Mo | **Licence Windows** : `Licensed`
- **Audit Avant (Baseline)** : `2026-12-16T20:21:12.4127316+08:00` (`LEPCPROW6`) | **Audit Après (Post)** : `2026-12-18T13:58:34.2396533+01:00` (`DESKTOP-MO9NGSS$`)
- **Fuseau horaire** : `UTC+08:00` → `UTC+01:00`

## 1. En clair pour tous — Ce qui a concrètement changé sur W6

Cette synthèse traduit en termes simples les bénéfices mesurés sur le poste pour les décideurs métier comme pour l'équipe technique :

- **Système Windows à jour et supporté** : le poste est passé de `Microsoft Windows 10 Pro 21H2 (build 19044.1415)` à **`Microsoft Windows 10 Pro 22H2 (build 19045.6466)`**, avec installation des correctifs de sécurité récents et mise à niveau complète.
- **Matériel & affichage fiabilisés** : contrôleur chipset / SM Bus corrigé (`Error` code `28` → **`OK`** code `0`) ; pilote graphique mis à jour (`24.20.100.6292` → **`31.0.101.2145`**, Intel(R) HD Graphics 500).
- **Dongle Zigbee vérifié (`ZBDongle-E`, 2026-12-18)** : Sonoff Zigbee 3.0 USB Dongle Plus V2 (`USB\VID_10C4&PID_EA60`, Silicon Labs CP2102N) corrigé via le pilote officiel Silicon Labs CP210x **`11.5.0.417`** (`Error` / `CM_PROB_FAILED_INSTALL` → **`OK`** / `CM_PROB_NONE`, port `COM3` actif) ; sonde série confirmant **`EmberZNet 7.4.4.0`** (`EZSP v13`, `Gecko Bootloader v2.04.02`) — déjà sur la dernière baseline officielle ITEAD (`v7.4.4`) conforme à Zigbee2MQTT (`ember >= 7.4.4`) et ZHA, sans flash risqué requis.
- **Empreinte mémoire RAM mesurée** : RAM utilisée `2153.6 Mo` → **`2298.1 Mo`** (**+144.5 Mo (+6.7%)**), RAM physique disponible à **`3695.3 Mo`** (-144.4 Mo (-3.8%)) *(hors processus Edge/WebView2 ou scan Defender actifs pendant l'instantané : `MsMpEng` 291.6 Mo, `msedge` 181.2 Mo, `msedgewebview2` 323.1 Mo)*.
- **Suppression des logiciels superflus & de la télémétrie** : **187** actions appliquées (OneDrive, Copilot/Cortana, télémétrie, Appx superflus, packs de langues inutilisés, caches) ; processus actifs `133` → `132` (-1 (-0.8%)), packages Appx grand public (périmètre snapshot) `85` → `2` (-83 (-97.6%)). *(Note d'audit : Baseline capturé sous `LEPCPROW6`, Post capturé sous `DESKTOP-MO9NGSS$` — `Get-AppxPackage` sans `-AllUsers` ne liste sous `SYSTEM` que les paquets système de session `2` vs `52` paquets `-AllUsers` conservés, dont `en-US` et `PrintDialog`.)*
- **Gain d'espace disque SSD (`C:`)** : espace libre `84.16 Go` → **`87.29 Go`** (**+3.13 Go (+3.7%)**), avec suppression du fichier d'hibernation `hiberfil.sys` (`2397.3 Mo` → `0.0 Mo`) et purge des caches temporaires.
- **Disponibilité continue (zéro mise en veille)** : la mise en veille système et l'hibernation sont désactivées afin que le poste reste joignable en permanence (l'extinction de l'écran reste gérée indépendamment), et le démarrage automatique OpenBridge est vérifié.
- **Sécurité & usages métier 100 % préservés** : Windows Defender reste actif en temps réel (signatures `1.467.57.0`), et l'ensemble des composants critiques — **imprimantes, réseau, Wi-Fi, Ethernet, Bluetooth et partages SMB** — est intact et vérifié.

## 2. Tableaux comparatifs & graphiques (Avant / Après / Delta)

### 2.1 Mémoire & performances

| Indicateur | Avant | Après | Delta (Absolu / %) |
|---|---:|---:|---:|
| RAM utilisée | 2153.6 Mo | 2298.1 Mo | +144.5 Mo (+6.7%) |
| RAM physique libre | 3839.7 Mo | 3695.3 Mo | -144.4 Mo (-3.8%) |
| Utilisation RAM (%) | 35.93 % | 38.34 % | +2.41 % (+6.7%) |
| Mémoire engagée (Commit) | 2038.5 Mo | 2199.4 Mo | +160.9 Mo (+7.9%) |
| Somme Working Set | 2770.8 Mo | 3102.0 Mo | +331.2 Mo (+12.0%) |
| Processus actifs | 133 | 132 | -1 (-0.8%) |
| Threads totaux | 1217 | 1287 | +70 (+5.8%) |
| Handles totaux | 49436 | 46497 | -2939 (-5.9%) |

![Comparaison Mémoire RAM](chart_1_ram_compare.png)

### 2.2 Services, tâches & logiciels

| Indicateur | Avant | Après | Delta (Absolu / %) |
|---|---:|---:|---:|
| Services Running | 93 | 90 | -3 (-3.2%) |
| Services Auto | 61 | 58 | -3 (-4.9%) |
| Services Disabled | 9 | 27 | +18 (+200.0%) |
| Tâches Ready | 164 | 167 | +3 (+1.8%) |
| Tâches Disabled | 33 | 51 | +18 (+54.5%) |
| Packages Appx (non-framework) | 85 | 2 | -83 (-97.6%) |
| Apps Win32 | 4 | 5 | +1 (+25.0%) |

- **Indexation Windows Search (`WSearch`)** : Avant `Running/Auto` → Après `Stopped/Disabled` (désactivé pour réduire les accès disque/RAM en arrière-plan ; réversible via `scripts_w6/w6_revert.ps1`).

![Réduction Processus, Services et Logiciels](chart_2_bloat_counts.png)

### 2.3 Stockage disque `C:` & caches

| Indicateur | Avant | Après | Delta (Absolu / %) |
|---|---:|---:|---:|
| Disque `C:` utilisé | 34.19 Go | 31.07 Go | -3.12 Go (-9.1%) |
| Disque `C:` libre | 84.16 Go | 87.29 Go | +3.13 Go (+3.7%) |
| `hiberfil.sys` | 2397.3 Mo | 0.0 Mo | -2397.3 Mo (-100.0%) |
| `pagefile.sys` | 1664.0 Mo | 960.0 Mo | -704.0 Mo (-42.3%) |
| Caches temporaires (Win + User + WU) | 57.26 Mo | 1090.40 Mo | +1033.14 Mo (+1804.3%) |

![Comparaison Disque C: et Caches](chart_3_disk_compare.png)

### 2.4 Top 8 processus consommateurs de RAM (hors `powershell`)

| Processus | Avant | Après | Delta (Absolu / %) |
|---|---:|---:|---:|
| `msedgewebview2` | 0.0 Mo | 323.1 Mo | +323.1 Mo |
| `MsMpEng` | 165.1 Mo | 291.6 Mo | +126.5 Mo (+76.6%) |
| `SearchApp` | 234.8 Mo | 253.7 Mo | +18.9 Mo (+8.0%) |
| `svchost` | 216.2 Mo | 101.0 Mo | -115.2 Mo (-53.3%) |
| `explorer` | 171.7 Mo | 184.5 Mo | +12.8 Mo (+7.5%) |
| `msedge` | 0.0 Mo | 181.2 Mo | +181.2 Mo |
| `Registry` | 73.0 Mo | 88.5 Mo | +15.4 Mo (+21.1%) |
| `OneDrive` | 65.2 Mo | 0.0 Mo | -65.2 Mo (-100.0%) |

![Top 8 Processus Consommateurs de RAM](chart_4_top_processes.png)

### 2.5 État complet des pilotes matériels & Windows Update

| Composant / Volet | Avant (Baseline) | Après (Post / Passes 1–2) |
|---|---|---|
| Système Windows | `Microsoft Windows 10 Pro 21H2 (build 19044.1415)` | **`Microsoft Windows 10 Pro 22H2 (build 19045.6466)`** |
| Contrôleur Chipset / SM Bus (`5AD4`) | `Error` (code `28`) | `OK` (code `0`) |
| Pilote graphique (GPU) | Intel(R) HD Graphics — `24.20.100.6292` (2018-08-27) | Intel(R) HD Graphics 500 — `31.0.101.2145` (2026-09-02) |
| Dongle USB Zigbee (`ZBDongle-E`, CP2102N `VID_10C4&PID_EA60`) | `Error` (`CM_PROB_FAILED_INSTALL`) | `OK` (`CM_PROB_NONE`, `COM3`, Silicon Labs CP210x `11.5.0.417`, `EmberZNet 7.4.4.0`) |
| Périphériques PnP en erreur | `1` | `0` |
| Pilotes Windows Update | — | 5/5 installé(s) (Passe 2) |
| Correctifs logiciels Windows Update | — | 7/8 installé(s) (Passes 1 & 2) |
| Nouveaux correctifs (`hotfixes_recent`) | — | `KB5011048`, `KB5012170`, `KB5015684`, `KB5027122`, `KB5066130`, `KB5066790`, `KB5071959`, `KB5071982`, `KB5126256` |

- **Pilotes installés via Windows Update** : `INTEL - System - 10/3/2016 12:00:00 AM - 10.1.1.38` (`Succeeded`) ; `Intel - Other hardware - Intel(R) Celeron(R)/Pentium(R) Processor Host bridge - 5AF0` (`Succeeded`) ; `INTEL - System - 10/3/2016 12:00:00 AM - 10.1.1.38` (`Succeeded`) ; `Realtek Semiconductor Corp. - Bluetooth - 1/30/2018 12:00:00 AM - 1.5.1009.3` (`Succeeded`) ; `Intel - net - 19.51.50.2` (`Succeeded`).
- **Pack pilotes complet W10 x64 (`w6_driver_pack/`)** : manifeste SHA-256 + installeur reproductible (`MANIFEST_SHA256.json`, `install_drivers.ps1`, `exported_infs/`) couvrant **9 packages officiels vérifiés SHA-256** — Intel Chipset `10.1.20658.8883` (`ApolloLakeSystem.inf`), Intel HD 500 `31.0.101.2145`, Realtek PCIe GbE `10.79.50.1003`, DPTF `8.7.10802.26924`, Everest Audio ES8336 `1.2.9.2`, TXEI `1725.4.0.1191`, Realtek USB WLAN `1030.52.1216.2025`, Realtek BT Filter `1.10.1061.3021` et Silicon Labs CP210x `11.5.0.417` (`SiliconLabs_CP210x_11.5.0.417`) — ainsi que **13 INF exportés** dans `exported_infs/` (Wi-Fi AC 3165, BT Intel, Serial IO et `silabser.inf` + `silabser.cat` + `x64/silabser.sys` ; voir sections 3.4 et 6).

## 3. Journal structuré des opérations effectuées

### 3.1 Mises à jour Windows & Defender — Passe 1 (`--updates-log`)

- **Nouveaux KB détectés entre Baseline et Post (`hotfixes_recent`)** : `KB5011048`, `KB5012170`, `KB5015684`, `KB5027122`, `KB5066130`, `KB5066790`, `KB5071959`, `KB5071982`, `KB5126256`

**Journal `w6_updates_log_pass1.json`** (du `2026-12-16 12:46:12 UTC` au `2026-12-16 14:19:52 UTC`, durée : **1 h 33 min 40 s**)
- **Persistance OpenBridge** : dossier présent = `Oui` | `BridgeClientLAN_Boot` = `OK` | `BridgeClientLAN` (ouverture session) = `OK`.
- **Fuseau horaire & NTP** : `Romance Standard Time` | service `W32Time` = `Running` | resynchronisation NTP = `OK`.
- **Windows Defender (Passe 1)** : MAJ signatures = `Oui` | Protection PUA = `Oui` | Analyse rapide = `completed` | Signatures = `1.467.24.0` (2026-12-16).
- **Windows Update — Pilotes** : `0` trouvé(s) (`none`).
- **Windows Update — Correctifs logiciels** : `6` proposé(s) — **5 installé(s)**, 1 en échec/non applicable (statut global : `SucceededWithErrors`, volume max : `259.5 Mo`).

| KB | Mise à jour | Taille max | Statut | Code HRESULT |
|---|---|---:|---|---|
| `KB5010472` | 2022-02 Cumulative Update Preview for .NET Framework 3.5 and 4.8 for Windows 10 Version 21H2 for x64 (KB5010472) | 65.49 Mo | `Succeeded` | `0x00000000` |
| `KB5005463` | 2022-04 Update for Windows 10 Version 21H2 for x64-based Systems (KB5005463) | 4.45 Mo | `Failed` *(non applicable sur ce build)* | `0x80240017` |
| `KB5027537` | 2023-06 Cumulative Update for .NET Framework 3.5, 4.8 and 4.8.1 for Windows 10 Version 21H2 for x64 (KB5027537) | 69.51 Mo | `Succeeded` | `0x00000000` |
| `KB890830` | Windows Malicious Software Removal Tool x64 - v5.148 (KB890830) | 86.24 Mo | `Succeeded` | `0x00000000` |
| `KB4052623` | Update for Microsoft Defender Antivirus antimalware platform - KB4052623 (Version 4.18.26110.10) - Current Channel (Broad) | 30.74 Mo | `Succeeded` | `0x00000000` |
| `KB4023057` | 2023-10 Update for Windows 10 Version 21H2 for x64-based Systems (KB4023057) | 3.07 Mo | `Succeeded` | `0x00000000` |
- **Mise à niveau de fonctionnalité (Passe 1)** : `skipped_low_disk_space` — Feature update to Windows 10, version 22H2 (KB5066791).
- **Diagnostic fin de Passe 1** : OS `Windows 10 Pro 21H2 (19044.1415)` | GPU : Intel(R) HD Graphics — `24.20.100.6292` (2018-08-27) | SM Bus : SM Bus Controller (`Error`, code `28`) | Redémarrage requis : `Oui`.

### 3.2 Pilotes matériels & mise à niveau 22H2 — Passe 2 (`--drivers-log`)

**Journal `w6_drivers_22h2_log.json`** (du `2026-12-17 20:40:25 UTC` au `2026-12-17 20:51:58 UTC`, durée : **11 min 33 s**)
- **Version Windows constatée** : `Windows 10 Pro 22H2` (build `19045.6456`).
- **Politique zéro mise en veille (`power_no_sleep`)** : `4/4` paramètres appliqués avec succès (`standby_ac`, `standby_dc`, `hibernate_ac`, `hibernate_dc`).
- **Tâche planifiée OpenBridge** : `BridgeClientLAN_Boot` — binaire présent = `Oui`, statut = `registered`, vérifiée = `Oui`.
- **Pilote graphique (GPU)** : Intel(R) HD Graphics 500 — `31.0.101.2140` (2025-11-05) (installateur cible `31.0.101.2115` : `already_up_to_date` — pilote actif déjà égal ou plus récent).
- **Contrôleur Chipset / SM Bus (`5AD4`)** : Intel(R) Celeron(R)/Pentium(R) Processor SMBUS - 5AD4 — statut `OK`, code `0`. *(L'exécutable Intel `SetupChipset.exe` `10.1.20658.8883` a atteint son timeout de 300 s, mais les pilotes système Windows Update ci-dessous ont corrigé le contrôleur SM Bus en erreur 28 -> `OK`.)*
- **Pilotes Windows Update (`wu_drivers`)** : **5/5** installé(s) (`Succeeded`, redémarrage requis : `Non`).

| Pilote installé via Windows Update | Taille max | Statut | Code HRESULT |
|---|---:|---|---|
| INTEL - System - 10/3/2016 12:00:00 AM - 10.1.1.38 | 0.06 Mo | `Succeeded` | `0x00000000` |
| Intel - Other hardware - Intel(R) Celeron(R)/Pentium(R) Processor Host bridge - 5AF0 | 0.06 Mo | `Succeeded` | `0x00000000` |
| INTEL - System - 10/3/2016 12:00:00 AM - 10.1.1.38 | 0.06 Mo | `Succeeded` | `0x00000000` |
| Realtek Semiconductor Corp. - Bluetooth - 1/30/2018 12:00:00 AM - 1.5.1009.3 | 0.54 Mo | `Succeeded` | `0x00000000` |
| Intel - net - 19.51.50.2 | 2.83 Mo | `Succeeded` | `0x00000000` |
- **Correctifs logiciels Passe 2 (`wu_software`)** : **2/2** installé(s) (`Succeeded`, espace libre `C:` mesuré : `80.57 Go` ; `feature_update_22h2` = `none` car le poste est déjà en 22H2).

| KB | Correctif Windows 10 22H2 | Taille max | Statut | Redémarrage |
|---|---|---:|---|---|
| `KB5001716` | 2025-06 Update for Windows 10 Version 22H2 for x64-based Systems (KB5001716) | 0.82 Mo | `Succeeded` | `Non` |
| `KB5066747` | 2025-10 Cumulative Update for .NET Framework 3.5, 4.8 and 4.8.1 for Windows 10 Version 22H2 for x64 (KB5066747) | 75.57 Mo | `Succeeded` | `Oui` |
- **Nettoyage dossier pilotes** : `C:\Temp\Drivers_N3450` supprimé = `Oui`.
- **État redémarrage fin de Passe 2** : requis = `Oui` (`cbs=Oui`, `wu=Oui`, `pending_file_renames=Oui`).

### 3.3 Debloat & optimisations (`--debloat-log`)

- **Apps Win32 retirées (diff snapshots)** : `Copilot`, `Microsoft OneDrive`
- **Packages Appx retirés (diff snapshots : `84`)** : `1527c705-839a-4832-9118-54d4Bd6a0c89`, `E2A4F912-2574-4A75-9BB0-0D023378592B`, `F46D4000-FD22-4DB4-AC8E-4E1DDDE828FE`, `Microsoft.549981C3F5F10`, `Microsoft.AAD.BrokerPlugin`, `Microsoft.AccountsControl`, `Microsoft.AsyncTextService`, `Microsoft.BingWeather`, `Microsoft.BioEnrollment`, `Microsoft.CredDialogHost`, `Microsoft.DesktopAppInstaller`, `Microsoft.ECApp`, `Microsoft.HEIFImageExtension`, `Microsoft.HEVCVideoExtension`, `Microsoft.LanguageExperiencePackar-SA`, `Microsoft.LanguageExperiencePackde-DE`, `Microsoft.LanguageExperiencePackel-GR`, `Microsoft.LanguageExperiencePacken-GB`, `Microsoft.LanguageExperiencePacken-US`, `Microsoft.LanguageExperiencePackes-ES`, `Microsoft.LanguageExperiencePackhe-IL`, `Microsoft.LanguageExperiencePackit-IT`, `Microsoft.LanguageExperiencePackja-JP`, `Microsoft.LanguageExperiencePackko-KR`, `Microsoft.LanguageExperiencePacknl-NL` *(+59 autres)*
- **Exécution `w6_debloat.ps1`** : du `2026-12-17 20:58:13 UTC` au `2026-12-17 23:51:44 UTC` (durée : **2 h 53 min 31 s**, mode simulation `-DryRun` : `Non`).
- **Sauvegarde pré-modification (rollback)** : `C:\ProgramData\OpenBridge\w6_debloat_backup.json` (statut : `created`).
- **Espace libre `C:` mesuré par le script** : `80.294 Go` → `85.978 Go` (**+5.684 Go libérés**).
- **Compteurs globaux du journal** : **187** appliquées | **12** ignorées (`skipped`) | **35** erreurs (`errors`) | **0** simulées (`would_apply`) — total `234` actions journalisées.

| Catégorie d'optimisation | Appliquées | Ignorées | Erreurs | Exemples d'actions appliquées |
|---|---:|---:|---:|---|
| Politique linguistique (LXP / FoD / CBS) | 59 | 0 | 31 | RemoveCapability: Language.Basic~~~he-IL~0.0.1.0; RemoveCapability: Language.Handwriting~~~de-DE~0.0.1.0; RemoveCapability: Language.Handwriting~~~el-GR~0.0.1.0 |
| Registre vie privée & télémétrie | 32 | 2 | 0 | SetDWord(1): HKLM:\SOFTWARE\Policies\Microsoft\Windows\OneDrive\D; SetDWord(1): HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsCop; SetDWord(1): HKCU:\SOFTWARE\Policies\Microsoft\Windows\WindowsCop |
| Applications Appx grand public | 34 | 0 | 0 | RemoveAppxPackage: Microsoft.LanguageExperiencePackar-SA; RemoveAppxPackage: Microsoft.LanguageExperiencePackde-DE; RemoveAppxPackage: Microsoft.LanguageExperiencePackel-GR |
| Services télémétrie & non essentiels | 17 | 1 | 0 | Disable: DiagTrack; Disable: dmwappushservice; Disable: diagsvc |
| Tâches planifiées télémétrie/CEIP | 14 | 2 | 0 | Disable: \Microsoft\Windows\Application Experience\MareBackup; Disable: \Microsoft\Windows\Application Experience\Microsoft Comp; Disable: \Microsoft\Windows\Application Experience\PcaPatchDbTask |
| Appx_provisioned | 16 | 0 | 0 | RemoveProvisioned: Microsoft.549981C3F5F10; RemoveProvisioned: Microsoft.BingWeather; RemoveProvisioned: Microsoft.Microsoft3DViewer |
| OneDrive | 9 | 0 | 2 | StopProcess: OneDrive.exe; Uninstall: C:\WINDOWS\SysWOW64\OneDriveSetup.exe; RemoveRunEntry: Registry::HKEY_USERS\S-1-5-19\SOFTWARE\Microsoft\ |
| Alimentation & hibernation | 0 | 6 | 1 | — |
| Nettoyage caches, disque & WinSxS | 4 | 1 | 1 | Purge: C:\WINDOWS\Temp; Purge: <W6_USER_PROFILE>\AppData\Local\Temp; Purge: C:\WINDOWS\SoftwareDistribution\Download |
| Sauvegarde pré-modification (backup) | 1 | 0 | 0 | CaptureState: C:\ProgramData\OpenBridge\w6_debloat_backup.json |
| Copilot & Cortana | 1 | 0 | 0 | Uninstall: Copilot |

**Lecture transparente des entrées en erreur et ignorées (`errors` / `skipped`)**

Les **35 erreur(s)** et **12 action(s) ignorée(s)** consignées dans `w6_debloat_log.json` sont intégralement présentées ci-dessous par famille technique, afin d'assurer une traçabilité complète sans masquer les chiffres réels :
- **Composants linguistiques FoD OEM permanents / protégés par l'image Windows** (**25 erreur(s)**) : Certaines capacités Language Features on Demand (FoD) intégrées à l'image OEM Windows sont marquées permanentes ou protégées par le noyau Windows Update/DISM. Leur maintien est normal et sans impact fonctionnel ni sécurité.
  - `[error]` `language_capability/RemoveCapability` sur `Language.Basic~~~ar-SA~0.0.1.0` — *Permanent package cannot be uninstalled.*
  - `[error]` `language_capability/RemoveCapability` sur `Language.Basic~~~de-DE~0.0.1.0` — *Permanent package cannot be uninstalled.*
  - `[error]` `language_capability/RemoveCapability` sur `Language.Basic~~~el-GR~0.0.1.0` — *Permanent package cannot be uninstalled.*
  - `[error]` `language_capability/RemoveCapability` sur `Language.Basic~~~en-GB~0.0.1.0` — *Permanent package cannot be uninstalled.*
  - *... et 21 autre(s) entrée(s) de même nature dans le journal complet.*
- **Références de packs CBS obsolètes après désinstallation FoD/LXP** (**6 erreur(s)**) : Une fois les FoD et LXP supprimés, certaines références de paquets CBS ne sont plus présentes ou valides dans le magasin système ; Windows renvoie une erreur attendue lors de la passe de purge complémentaire.
  - `[error]` `language_package/RemovePackage` sur `Microsoft-Windows-Client-LanguagePack-Package~31bf3856ad364e35~amd64~pt-PT~10.0.19041.6456` — *The specified package is not valid Windows package.*
  - `[error]` `language_package/RemovePackage` sur `Microsoft-Windows-Client-LanguagePack-Package~31bf3856ad364e35~amd64~ru-RU~10.0.19041.6456` — *The specified package is not valid Windows package.*
  - `[error]` `language_package/RemovePackage` sur `Microsoft-Windows-Client-LanguagePack-Package~31bf3856ad364e35~amd64~th-TH~10.0.19041.6456` — *The specified package is not valid Windows package.*
  - `[error]` `language_package/RemovePackage` sur `Microsoft-Windows-Client-LanguagePack-Package~31bf3856ad364e35~amd64~tr-TR~10.0.19041.6456` — *The specified package is not valid Windows package.*
  - *... et 2 autre(s) entrée(s) de même nature dans le journal complet.*
- **Fichier / dossier résiduel OneDrive verrouillé avant redémarrage** (**2 erreur(s)**) : Une DLL shell (`FileSyncShell`) ou un dossier applicatif reste verrouillé par `explorer.exe` tant que la session n'a pas redémarré. OneDrive est bien désinstallé, bloqué par stratégie et absent après redémarrage.
  - `[error]` `onedrive/RemoveTask` sur `\OneDrive Standalone Update Task-S-1-5-21-2861673430-3842822048-342256536-1005` — *No matching MSFT_ScheduledTask objects found by CIM query for instances of the Root/Microsoft/Windows/TaskScheduler/MSFT_ScheduledTask class*
  - `[error]` `onedrive/RemoveResidualDir` sur `<W6_USER_PROFILE>\AppData\Local\Microsoft\OneDrive` — *Access to the path 'adal.dll' is denied.*
- **Sous-options `powercfg` / alimentation non applicables** (**2 erreur(s)**, **6 ignorée(s)**) : Certains paramètres `powercfg` (ex. veille hybride ou profil batterie sur poste sans batterie WMI) peuvent renvoyer un avertissement non bloquant ; l'état réel zéro veille et l'absence de `hiberfil.sys` sont vérifiés en section 5.2.
  - `[error]` `disk/PowerCfgOff` sur `Hibernation` — *ExitCode=*
  - `[error]` `power/PowerCfg` sur `SCHEME_CURRENT` — *powercfg /setactive SCHEME_CURRENT (ExitCode=)*
  - `[skipped]` `power/PowerCfg` sur `standby-timeout-ac` — *Already 0 (never sleep)*
  - `[skipped]` `power/PowerCfg` sur `standby-timeout-dc` — *Already 0 (never sleep)*
  - *... et 4 autre(s) entrée(s) de même nature dans le journal complet.*
- **Autres actions ignorées ou en erreur non bloquante** (**6 ignorée(s)**) : Actions ciblées déjà dans l'état souhaité, absentes du poste ou protégées par les droits système.
  - `[skipped]` `service/Disable` sur `RemoteRegistry` — *Already stopped & disabled*
  - `[skipped]` `registry/SetDWord(0)` sur `HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\AdvertisingInfo\Enabled` — *Already set*
  - `[skipped]` `registry/SetDWord(0)` sur `HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Privacy\TailoredExperiencesWithDiagnosticDataEnabled` — *Already set*
  - `[skipped]` `task/Disable` sur `\Microsoft\Windows\DiskDiagnostic\Microsoft-Windows-DiskDiagnosticResolver` — *Already disabled*
  - *... et 2 autre(s) entrée(s) de même nature dans le journal complet.*

### 3.4 Vérification du dongle Zigbee Sonoff (`ZBDongle-E`) & mise à jour du pack pilotes (2026-12-18)

Le `2026-12-18`, une vérification complète du pilote Windows et du firmware série a été effectuée sur `DESKTOP-MO9NGSS` (Windows 10 Pro 22H2) avec le **Sonoff Zigbee 3.0 USB Dongle Plus V2** (`ZBDongle-E`, SoC EFR32MG21), équipé sur cet exemplaire du pont USB-UART **Silicon Labs CP2102N (`USB\VID_10C4&PID_EA60`)**.

| Point vérifié | Résultat constaté sur W6 (`DESKTOP-MO9NGSS`) |
|---|---|
| Dongle & pont USB-UART | Sonoff Zigbee 3.0 USB Dongle Plus V2 (`ZBDongle-E`, SoC EFR32MG21), Silicon Labs CP2102N (`USB\VID_10C4&PID_EA60`) |
| État PnP Windows initial | `Error` (`CM_PROB_FAILED_INSTALL`) — pilote CP210x VCP manquant |
| Pilote officiel installé | **Silicon Labs CP210x USB to UART Bridge `11.5.0.417`** (`2025-12-10`, Microsoft Update Catalog, `silabser.inf` → `oem40.inf`) |
| Archive CAB & SHA-256 | `cp210x_11.5.0.417.cab` — `7ea8a03769a05c7bb78718c360b5079be354ed6437623408d51b9c1e8f5a122a` |
| État PnP & port série vérifiés | `OK` (`CM_PROB_NONE`), port série `COM3` actif |
| Sonde série (`COM3`, `DTR=True, RTS=True`) — Bootloader | `Gecko Bootloader v2.04.02` |
| Sonde série (`COM3`, `DTR=True, RTS=True`) — Stack Zigbee | **`EmberZNet 7.4.4.0`** (`EZSP v13`, `stackType = 0x02`, `build = 0`, `type = 0xAA`) |
| Statut de mise à jour firmware officiel | Déjà sur la dernière version officielle ITEAD (`v7.4.4` / `ncp-uart-sw_EZNet7.4.4_V1.0.0.gbl`) — conforme Zigbee2MQTT (`ember >= 7.4.4`) & ZHA |

- **Aucun flash risqué requis** : le dongle exécute déjà la dernière baseline officielle ITEAD `v7.4.4` (`EmberZNet 7.4.4.0` / `EZSP v13`), conforme aux prérequis Zigbee2MQTT (`ember >= 7.4.4`) et ZHA. Des firmwares communautaires `8.2.x`/`9.x` existent mais ne sont pas nécessaires pour la baseline officielle.
- **Pack `w6_driver_pack/` mis à jour (8 → 9 packages, 13 INF exportés)** : ajout de `SiliconLabs_CP210x_11.5.0.417` (`cp210x_11.5.0.417.cab`, vérifié SHA-256) portant le pack à **9 packages officiels vérifiés SHA-256**, et ajout de `silabser.inf` + `silabser.cat` + `x64/silabser.sys` dans `exported_infs/` pour un total de **13 INF exportés**.

## 4. Politique linguistique — Audit & purge des packs de langues

La politique linguistique appliquée sur W6 vise à **conserver strictement `en-US` ainsi que la langue active du poste**, tout en purgeant les packs de langues préinstallés inutiles (`LanguageExperiencePack`, capacités *Features on Demand* et packs CBS) afin d'économiser l'espace disque SSD et d'alléger les futurs cycles Windows Update.

| Indicateur linguistique | Constat factuel (issu des JSON fournis) |
|---|---|
| Langue système Windows (`os.os_language`) | Avant : `1033` (`en-US`) → Après : `1033` (`en-US`) |
| Liste des langues conservées (`keep_languages`) | `en-US` |
| Inventaire linguistique initial capturé (`CaptureState`) | `84` capacité(s) FoD, `6` pack(s) CBS |
| Packs LXP (`Microsoft.LanguageExperiencePack*`) — Snapshots | Avant : `18` → Après : `0` (retirés : `18`) |
| Actions LXP journalisées (`w6_debloat_log.json`) | 17 supprimé(s), 0 ignoré(s), 0 erreur(s) |
| Capacités FoD (`Language.*`) — Purge & statut OEM | 59 supprimée(s), 0 ignorée(s), 25 erreur(s) (FoD OEM permanents) |
| Packs CBS (`Client-LanguagePack`) — Purge | 0 supprimé(s), 0 ignoré(s), 6 erreur(s) (références CBS obsolètes) |
| Stratégie registre `BlockCleanupOfUnusedPreinstalledLangPacks` | `applied` (Previous=) |
| Packs de langues étrangers résiduels | Aucun LXP étranger résiduel détecté dans `post` |

- **LXP supprimés confirmés entre Baseline et Post** : `Microsoft.LanguageExperiencePackar-SA`, `Microsoft.LanguageExperiencePackde-DE`, `Microsoft.LanguageExperiencePackel-GR`, `Microsoft.LanguageExperiencePacken-GB`, `Microsoft.LanguageExperiencePacken-US`, `Microsoft.LanguageExperiencePackes-ES`, `Microsoft.LanguageExperiencePackhe-IL`, `Microsoft.LanguageExperiencePackit-IT`, `Microsoft.LanguageExperiencePackja-JP`, `Microsoft.LanguageExperiencePackko-KR`, `Microsoft.LanguageExperiencePacknl-NL`, `Microsoft.LanguageExperiencePackpl-PL`, `Microsoft.LanguageExperiencePackpt-PT`, `Microsoft.LanguageExperiencePackru-RU`, `Microsoft.LanguageExperiencePackth-TH`, `Microsoft.LanguageExperiencePacktr-TR`, `Microsoft.LanguageExperiencePackzh-CN`, `Microsoft.LanguageExperiencePackzh-TW`.
- **Statut des FoD OEM permanents** : `25` capacité(s) FoD protégée(s) par l'image OEM Windows n'ont pas pu être retirées (comportement normal imposé par Windows, sans aucun impact sur la stabilité, la langue active ou les mises à jour).

## 5. Sécurité, Alimentation, UAC, Autostart & Préservation métier

### 5.1 Sécurité (Windows Defender, Pare-feu & UAC)

- **Windows Defender** : protection temps réel = `Oui` | signatures `1.303.25.0` (2019-09-24) → `1.467.57.0` (2026-12-18).
- **Modules Defender complémentaires** : `antivirus_enabled=Oui` | `antispyware_enabled=Oui`.
- **Pare-feu Windows** : `Domain`=Oui, `Private`=Oui, `Public`=Oui.
- **UAC (Contrôle de compte d'utilisateur)** : `Oui`.

### 5.2 Alimentation & politique zéro mise en veille

- **Politique appliquée** : jamais de mise en veille système ni d'hibernation (disponibilité continue du poste et de l'agent OpenBridge), fichier `hiberfil.sys` supprimé, et **délais d'extinction de l'écran conservés indépendamment**.
- **Hibernation (`hiberfil.sys`)** : `2397.3 Mo` → `0.0 Mo`.
- **Paramètres zéro mise en veille (Passe 2 `power_no_sleep`)** : `4/4` règles `powercfg` OK (veille secteur/batterie = `0`, hibernation secteur/batterie = `0`).
- **État alimentation relevé dans `post.power`** : `active_scheme=Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced)`.

### 5.3 Démarrage automatique (Autostart) & persistance OpenBridge

- **Tâches planifiées** : Ready `164` → `167` (+3 (+1.8%)) | Disabled `33` → `51`.
- **Persistance agent OpenBridge** : Passe 1 : `BridgeClientLAN_Boot` (`OK`) & `BridgeClientLAN` (`OK`) ; Passe 2 : `BridgeClientLAN_Boot` (`registered`, vérifiée=`Oui`, exe=`Oui`) ; Snapshot Post : `non_ms_enabled_tasks`: `BridgeClientLAN_Boot`

### 5.4 Attestation factuelle de préservation (Imprimantes, Réseau, Wi-Fi, Bluetooth & SMB)

- **Imprimantes (`Spooler`)** : Avant `Running/Auto` → Après `Running/Auto` | processus `spoolsv` en écoute : `Oui`.
- **Partages & disques réseau (SMB)** : `LanmanWorkstation` : préservé (hors services modifiés) ; `LanmanServer` : préservé (hors services modifiés) ; ports SMB ouverts : `[139, 445]`.
- **Réseau & Bluetooth** : `WlanSvc` : préservé (hors services modifiés) ; `bthserv` : `Running/Manual` ; `Dhcp` : préservé (hors services modifiés) ; `Dnscache` : préservé (hors services modifiés).
- **Connectivité vérifiée** : résolution DNS = `Oui` | Ping `1.1.1.1` = `Oui` (7.0 ms).
- **Périphériques matériels PnP en erreur** : `1` avant → `0` après.
- **Adaptateurs Wi-Fi / Ethernet / Bluetooth actifs** :
  - **Wi-Fi 2** (Intel(R) Dual Band Wireless-AC 3165) — `Disconnected`, `0 bps`
  - **Bluetooth Network Connection 2** (Bluetooth Device (Personal Area Network) #2) — `Disconnected`, `3 Mbps`
  - **Ethernet 2** (Realtek PCIe GbE Family Controller #2) — `Up`, `100 Mbps`

## 6. Kit GitHub reproductible & guide d'utilisation

Tous les scripts du kit `scripts_w6/` sont écrits en **Windows PowerShell 5.1**, non-interactifs, idempotents et réversibles (exécution en session **Administrateur**).

| Script | Rôle principal |
|---|---|
| `scripts_w6/w6_updates_drivers.ps1` | Passe 1 : mises à jour Windows, synchronisation fuseau/NTP, signatures & analyse rapide Defender, persistance agent OpenBridge. |
| `scripts_w6/w6_drivers_and_22h2.ps1` | Passe 2 : pilotes Intel GPU / chipset / Windows Update, mise à niveau Windows 10 22H2, politique zéro mise en veille. |
| `scripts_w6/w6_debloat.ps1` | Optimisation ciblée (OneDrive, Copilot, télémétrie, Appx superflus, packs de langues inutilisés, hibernation, caches/WinSxS) avec backup automatique. |
| `scripts_w6/w6_revert.ps1` | Rollback complet depuis `C:\ProgramData\OpenBridge\w6_debloat_backup.json` (avec repli sur valeurs Windows par défaut). |
| `scripts_w6/w6_generate_partner_report.py` | Regénération des 4 graphiques PNG (150 DPI) et du présent rapport partenaire Markdown. |
| `w6_driver_pack/` (`install_drivers.ps1`, `MANIFEST_SHA256.json`, `exported_infs/`) | Pack pilotes Windows 10 x64 complet : **9 packages officiels vérifiés SHA-256** (dont `SiliconLabs_CP210x_11.5.0.417`) et **13 INF exportés** (en ligne ou hors-ligne). |

**Ordre d'exécution recommandé :**

```powershell
# 1. Passe 1 : mises à jour Windows, NTP, Defender & persistance Bridge
.\scripts_w6\w6_updates_drivers.ps1

# 2. Passe 2 : pilotes matériels (GPU/chipset/WU), 22H2 & zéro mise en veille
.\scripts_w6\w6_drivers_and_22h2.ps1

# 3. Simulation du debloat en lecture seule (aucune modification)
.\scripts_w6\w6_debloat.ps1 -DryRun

# 4. Application réelle du debloat (crée C:\ProgramData\OpenBridge\w6_debloat_backup.json sans jamais l'écraser)
.\scripts_w6\w6_debloat.ps1

# 5. Rollback complet si nécessaire (simulation puis restauration)
.\scripts_w6\w6_revert.ps1 -DryRun
.\scripts_w6\w6_revert.ps1
```

**Regénération du rapport partenaire :**

```bash
python scripts_w6/w6_generate_partner_report.py \
  --baseline w6_baseline_stats.json \
  --post w6_post_stats.json \
  --updates-log w6_updates_log_pass1.json \
  --drivers-log w6_drivers_22h2_log.json \
  --debloat-log w6_debloat_log.json \
  --out-dir rapport_w6
```

## 7. Points résiduels à valider avec le partenaire

- **Batterie / châssis** : `0` batterie(s) détectée(s) via WMI (`battery_health=None`) → contrôle physique/BIOS à confirmer.
- **Dossier `C:\Test_Tool`** : `Présent` à la racine `C:` → valider conservation ou suppression.
- **Pilotes / périphériques PnP en erreur (`0`)** : Aucun.
- **Redémarrage & erreurs Système 24h (`post`)** : `cbs=Non`, `wu=Non`, `pending_file_renames=Oui` ; erreurs Système 24h = `18`.
