# OpenBridge `scripts_w6` — Windows 10/11 Maintenance, Debloat & Rollback

Scripts PowerShell 5.1 idempotents, non-interactifs et réversibles pour préparer, alléger et restaurer un poste Windows 10/11 sans casser les composants critiques (impression, réseau, partages SMB, sécurité, Windows Update).

*Idempotent, non-interactive, and reversible Windows PowerShell 5.1 scripts to update, debloat, and roll back Windows 10/11 workstations without breaking critical components (printing, networking, SMB shares, security, Windows Update).*

---

## Prérequis / Prerequisites

- **OS :** Windows 10 ou Windows 11.
- **Shell :** **Windows PowerShell 5.1** (`powershell.exe`, `#Requires -Version 5.1`).
- **Privilèges :** Session **Administrateur** requise pour toute exécution réelle (le mode `-DryRun` peut être lancé sans élévation pour inspecter les actions prévues).
- **Execution Policy :** Si nécessaire sur la session courante uniquement :

~~~powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
~~~

---

## Ordre d'utilisation recommandé / Recommended Execution Order

1. **Mises à jour système & pilotes / System updates & drivers**

~~~powershell
.\w6_updates_drivers.ps1
~~~

2. **Simulation du debloat (sans modification) / Dry-run simulation (read-only)**

~~~powershell
.\w6_debloat.ps1 -DryRun
~~~

3. **Application du debloat (crée automatiquement le backup avant modification) / Apply debloat (auto-captures pre-state backup)**

~~~powershell
# Rétention automatique : en-US + langues Windows/utilisateur actives détectées au runtime
.\w6_debloat.ps1

# Ou en conservant explicitement des langues supplémentaires / Or retaining additional locales
.\w6_debloat.ps1 -KeepLanguages @('en-US', 'fr-FR')
~~~

> Le fichier de sauvegarde (`C:\ProgramData\OpenBridge\w6_debloat_backup.json`) n'est **jamais écrasé** s'il existe déjà, garantissant la préservation de l'état d'origine même après plusieurs exécutions.

4. **Rollback complet (restauration) / Full rollback**

~~~powershell
# Simulation du rollback / Dry-run rollback
.\w6_revert.ps1 -DryRun

# Rollback complet / Full restore
.\w6_revert.ps1

# Rollback sans ré-enregistrement des packages Appx / Restore without Appx re-registration
.\w6_revert.ps1 -SkipAppxRestore
~~~

---

## Ce qui est volontairement préservé / Intentionally Preserved

Les listes de protection internes de `w6_debloat.ps1` interdisent toute modification sur :

| Domaine / Domain | Composants protégés / Protected Components |
| --- | --- |
| **Imprimantes / Printing** | `Spooler`, `PrintNotify`, `Windows.PrintDialog` |
| **Réseau, Wi-Fi, Ethernet, Bluetooth** | `WlanSvc`, `dot3svc`, `Dhcp`, `Dnscache`, `NlaSvc`, `netprofm`, `lmhosts`, `WinHttpAutoProxySvc`, `iphlpsvc`, `bthserv` |
| **Disques & partages SMB / Shares** | `LanmanWorkstation`, `LanmanServer`, `Netlogon`, `FDResPub`, `fdPHost`, `SSDPSRV`, `upnphost` |
| **Sécurité / Security** | Windows Defender (`WinDefend`, `WdNisSvc`, `SecurityHealthService`, `Microsoft.Windows.SecHealthUI`), Pare-feu Windows (`mpssvc`) |
| **Windows Update** | `wuauserv`, `UsoSvc`, `BITS`, `TrustedInstaller` |
| **Audio & outils essentiels / Essentials** | `Audiosrv`, `AudioEndpointBuilder`, `Microsoft.WindowsStore`, `Microsoft.DesktopAppInstaller`, `Microsoft.WindowsCalculator`, `Microsoft.ScreenSketch` |
| **Agent OpenBridge** | Services `BridgeClient*` et fichiers temporaires `BridgeClient*` / `agent_x64*` |

---

## Ce qui est supprimé ou désactivé / Removed or Disabled

- **OneDrive :** Arrêt du processus, désinstallation via `OneDriveSetup.exe /uninstall`, suppression des entrées registre `Run`, désinscription des tâches planifiées (exportées en XML dans le backup), nettoyage des dossiers applicatifs résiduels (tout dossier contenant des fichiers utilisateur dans `%LOCALAPPDATA%\OneDrive` est préservé), stratégie `DisableFileSyncNGSC=1`.
- **Copilot & Cortana :** Désinstallation des binaires Win32/Appx Copilot (`Microsoft.Copilot*`), stratégies `TurnOffWindowsCopilot`, `AllowCortana`, `HubsSidebarEnabled`, `CopilotCDPActivityTracking`.
- **Télémétrie, analytics & publicités / Telemetry & Ads :**
  - Services non essentiels désactivés (`DiagTrack`, `dmwappushservice`, `diagsvc`, `MapsBroker`, `RetailDemo`, `Fax`, `wisvc`, `RemoteRegistry`, `WerSvc`, `SysMain`, services Xbox, `WMPNetworkSvc`, `lfsvc`, `OneSyncSvc*`).
  - Tâches planifiées de télémétrie/CEIP/Feedback/Maps/WER désactivées.
  - Stratégies registre `DataCollection`, `AdvertisingInfo`, `Privacy`, `CloudContent`, `System` (Activity Feed), télémétrie Edge et `ContentDeliveryManager`.
- **Applications grand public / Consumer Appx :** Suppression des apps préinstallées superflues (Bing Weather, 3D Viewer, Office Hub, Mixed Reality, OneNote UWP, Skype, Alarms, Feedback Hub, Sound Recorder, Mail/Calendar, YourPhone, Groove/Movies, overlays Xbox, GetHelp, GetStarted, People, Wallet, Maps).
- **Rétention automatique des langues & nettoyage complet / Automatic Language Retention & Full Language Cleanup :**
  - **Langues préservées automatiquement au runtime :** `en-US` + langues Windows et utilisateur actives détectées dynamiquement (`Get-UICulture`, `Get-WinSystemLocale`, `Get-WinUILanguageOverride`, `Get-WinUserLanguageList`) + langues additionnelles passées via `-KeepLanguages`.
  - **Suppression complète des composants linguistiques inutilisés :** packs OEM LXP (`Microsoft.LanguageExperiencePack*` installés et provisionnés), capacités Language Features on Demand (FoD : `Language.Basic`, `Language.Handwriting`, `Language.OCR`, `Language.Speech`, `Language.TextToSpeech` via `Remove-WindowsCapability -Online`), packs CBS (`Microsoft-Windows-Client-LanguagePack-Package*` via `Remove-WindowsPackage -Online`), et stratégie registre `BlockCleanupOfUnusedPreinstalledLangPacks=0` sous `HKLM:\SOFTWARE\Policies\Microsoft\Control Panel\International`.
- **Espace disque & WinSxS / Disk Space & Component Store :** Désactivation de l'hibernation (`powercfg /hibernate off`) et mise à `0` des délais de mise en veille système/hibernation (délais écran intacts), purge de `Windows\Temp`, `%TEMP%`, `SoftwareDistribution\Download`, vidage de la corbeille, et nettoyage du magasin de composants via `dism.exe /Online /Cleanup-Image /StartComponentCleanup`.

---

## Fichiers de sauvegarde & journaux / Backup & Log Files

| Fichier / File | Rôle / Purpose |
| --- | --- |
| `C:\ProgramData\OpenBridge\w6_debloat_backup.json` | Instantané pré-modification (`w6-debloat-backup-v1`) : services, registre, tâches (avec XML OneDrive), hibernation/veille (`power_sleep`), Appx, langues conservées (`keep_languages`), capacités FoD (`unused_lang_caps`), packs CBS (`unused_lang_pkgs`), entrées `Run`. |
| `%PUBLIC%\w6_debloat_log.json` | Rapport JSON UTF-8 sans BOM de `w6_debloat.ps1` (actions, erreurs, espace libéré en Go). |
| `%PUBLIC%\w6_revert_log.json` | Rapport JSON UTF-8 sans BOM de `w6_revert.ps1` (actions restaurées, ignorées, `manual_required`, erreurs). |

### Notes de rollback / Rollback Notes

- **Appx supprimés :** `w6_revert.ps1` tente `Add-AppxPackage -Register` si le manifeste `AppxManifest.xml` existe encore dans `C:\Program Files\WindowsApps`. Si les fichiers provisionnés ont été purgés du disque, le paquet est consigné avec le statut `manual_required` (réinstallation via Microsoft Store, `winget` ou *Paramètres > Heure et langue*).
- **Composants linguistiques supprimés :** `w6_revert.ps1` restaure la valeur registre `BlockCleanupOfUnusedPreinstalledLangPacks` et exécute `Restore-LanguageComponents` pour journaliser (sans erreur bloquante) des indications `manual_required` pour chaque LXP (`Microsoft.LanguageExperiencePack*`), capacité FoD (`Add-WindowsCapability -Online -Name ...`) ou pack CBS (`Add-WindowsPackage` / *Paramètres > Heure et langue*) absent du système.
- **OneDrive :** Réinstallé automatiquement via `OneDriveSetup.exe /silent` (`SysWOW64` ou `System32`), avec repli sur `winget` (`Microsoft.OneDrive`) si disponible, ou consigné en `manual_required`.
- **Fallback par défaut :** Si `w6_debloat_backup.json` est absent ou incomplet, `w6_revert.ps1` applique automatiquement les valeurs Windows par défaut pour les services, clés de registre, tâches télémétrie et hibernation.
