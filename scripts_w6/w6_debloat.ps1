#Requires -Version 5.1
<#
.SYNOPSIS
    Idempotent, reversible Windows 10/11 debloat script (Windows PowerShell 5.1).
.DESCRIPTION
    Backs up pre-modification state (services, registry, scheduled tasks, hibernation,
    Appx packages, OneDrive Run entries) for w6_revert.ps1, then removes OneDrive,
    Copilot/Cortana, telemetry/ads, unwanted Appx/language packs, and reclaims disk space
    while strictly preserving printing, networking, security, and core system components.
.PARAMETER DryRun
    Simulates all changes without modifying the system or writing the backup file.
.PARAMETER BackupPath
    Pre-modification state backup JSON path (never overwritten if it already exists).
.PARAMETER LogPath
    Execution log JSON path (UTF-8 without BOM).
.PARAMETER KeepLanguages
    Additional language locales to retain alongside en-US and auto-detected active Windows languages (default: en-US).
.PARAMETER DisableWindowsSearch
    Optional switch to stop and disable the Windows Search (WSearch) indexing service (backed up in services for w6_revert.ps1).
.EXAMPLE
    .\w6_debloat.ps1 -DryRun
.EXAMPLE
    .\w6_debloat.ps1 -KeepLanguages @('en-US','fr-FR')
.EXAMPLE
    .\w6_debloat.ps1 -DisableWindowsSearch
#>
[CmdletBinding()]
param(
    [switch]$DryRun,
    [string]$BackupPath      = 'C:\ProgramData\OpenBridge\w6_debloat_backup.json',
    [string]$LogPath         = "$env:PUBLIC\w6_debloat_log.json",
    [string[]]$KeepLanguages = @('en-US'),
    [switch]$DisableWindowsSearch
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
$ProgressPreference    = 'SilentlyContinue'
$Stopwatch             = [System.Diagnostics.Stopwatch]::StartNew()
$StartedAtUtc          = (Get-Date).ToUniversalTime().ToString('o')
$IsAdmin               = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if (-not $IsAdmin -and -not $DryRun) {
    throw 'Administrator privileges are required. Re-run in an elevated PowerShell 5.1 session or use -DryRun.'
}

# --- Imperative Preservation Guard Lists (NEVER TOUCH) ---
$ProtectedServices = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
@(
    'Spooler', 'PrintNotify', 'LanmanWorkstation', 'LanmanServer', 'Netlogon', 'Dnscache',
    'Dhcp', 'NlaSvc', 'netprofm', 'FDResPub', 'fdPHost', 'SSDPSRV', 'upnphost', 'WlanSvc',
    'dot3svc', 'lmhosts', 'WinHttpAutoProxySvc', 'iphlpsvc', 'bthserv', 'Audiosrv',
    'AudioEndpointBuilder', 'WinDefend', 'WdNisSvc', 'SecurityHealthService', 'mpssvc',
    'wuauserv', 'UsoSvc', 'BITS', 'TrustedInstaller'
) | ForEach-Object { [void]$ProtectedServices.Add($_) }

$ProtectedAppx = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
@(
    'Microsoft.WindowsStore', 'Microsoft.DesktopAppInstaller', 'Microsoft.WindowsCalculator',
    'Microsoft.ScreenSketch', 'Microsoft.Windows.SecHealthUI', 'Windows.PrintDialog'
) | ForEach-Object { [void]$ProtectedAppx.Add($_) }

# --- Target Configuration ---
$TargetServices = @(
    'DiagTrack', 'dmwappushservice', 'diagsvc', 'MapsBroker', 'RetailDemo', 'Fax', 'wisvc',
    'RemoteRegistry', 'WerSvc', 'SysMain', 'XblAuthManager', 'XblGameSave', 'XboxGipSvc',
    'XboxNetApiSvc', 'WMPNetworkSvc', 'lfsvc', 'OneSyncSvc'
)

$OneDriveRunKeys = @(
    'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run',
    'Registry::HKEY_USERS\S-1-5-19\SOFTWARE\Microsoft\Windows\CurrentVersion\Run',
    'Registry::HKEY_USERS\S-1-5-20\SOFTWARE\Microsoft\Windows\CurrentVersion\Run'
)

$TelemetryTaskPaths = @(
    '\Microsoft\Windows\Application Experience\',
    '\Microsoft\Windows\Customer Experience Improvement Program\',
    '\Microsoft\Windows\DiskDiagnostic\',
    '\Microsoft\Windows\Feedback\Siuf\',
    '\Microsoft\Windows\Maps\'
)
$TelemetryTaskExact = @(
    @{ Path = '\Microsoft\Windows\Autochk\'; Name = 'Proxy' },
    @{ Path = '\Microsoft\Windows\Windows Error Reporting\'; Name = 'QueueReporting' }
)

$BloatAppxList = @(
    'Microsoft.549981C3F5F10', 'Microsoft.BingSearch', 'Microsoft.BingWeather', 'Microsoft.Microsoft3DViewer',
    'Microsoft.MicrosoftOfficeHub', 'Microsoft.MixedReality.Portal', 'Microsoft.Office.OneNote',
    'Microsoft.OutlookForWindows', 'Microsoft.SkypeApp', 'Microsoft.Windows.DevHome', 'Microsoft.WindowsAlarms',
    'Microsoft.WindowsFeedbackHub', 'Microsoft.WindowsSoundRecorder', 'microsoft.windowscommunicationsapps',
    'Microsoft.YourPhone', 'Microsoft.ZuneMusic', 'Microsoft.ZuneVideo', 'Microsoft.XboxGameOverlay',
    'Microsoft.XboxGamingOverlay', 'Microsoft.XboxSpeechToTextOverlay', 'Microsoft.GetHelp',
    'Microsoft.Getstarted', 'Microsoft.People', 'Microsoft.Wallet', 'Microsoft.WindowsMaps',
    'MicrosoftWindows.CrossDevice'
)

$RegistryPolicies = @(
    # OneDrive
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\OneDrive'; Name = 'DisableFileSyncNGSC'; Value = 1 },
    # Copilot & Cortana
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsCopilot'; Name = 'TurnOffWindowsCopilot'; Value = 1 },
    @{ Path = 'HKCU:\SOFTWARE\Policies\Microsoft\Windows\WindowsCopilot'; Name = 'TurnOffWindowsCopilot'; Value = 1 },
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\Windows Search'; Name = 'AllowCortana'; Value = 0 },
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Edge'; Name = 'HubsSidebarEnabled'; Value = 0 },
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Edge'; Name = 'CopilotCDPActivityTracking'; Value = 0 },
    # Telemetry, Privacy & Ads
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\DataCollection'; Name = 'AllowTelemetry'; Value = 0 },
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\DataCollection'; Name = 'DoNotShowFeedbackNotifications'; Value = 1 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\AdvertisingInfo'; Name = 'Enabled'; Value = 0 },
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\AdvertisingInfo'; Name = 'DisabledByGroupPolicy'; Value = 1 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Privacy'; Name = 'TailoredExperiencesWithDiagnosticDataEnabled'; Value = 0 },
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\CloudContent'; Name = 'DisableWindowsConsumerFeatures'; Value = 1 },
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\System'; Name = 'EnableActivityFeed'; Value = 0 },
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\System'; Name = 'PublishUserActivities'; Value = 0 },
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\System'; Name = 'UploadUserActivities'; Value = 0 },
    # Edge Telemetry
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Edge'; Name = 'MetricsReportingEnabled'; Value = 0 },
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Edge'; Name = 'DiagnosticData'; Value = 0 },
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Edge'; Name = 'UserFeedbackAllowed'; Value = 0 },
    # ContentDeliveryManager (Suggestions, Silent Apps, Lockscreen Ads)
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'ContentDeliveryAllowed'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'OemPreInstalledAppsEnabled'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'PreInstalledAppsEnabled'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'PreInstalledAppsEverEnabled'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'SilentInstalledAppsEnabled'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'SoftLandingEnabled'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'SystemPaneSuggestionsEnabled'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'RotatingLockScreenEnabled'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'RotatingLockScreenOverlayEnabled'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'SubscribedContent-338387Enabled'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'SubscribedContent-338388Enabled'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'SubscribedContent-338389Enabled'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'SubscribedContent-338393Enabled'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'SubscribedContent-353694Enabled'; Value = 0 },
    @{ Path = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'SubscribedContent-353696Enabled'; Value = 0 },
    # Language Pack Cleanup
    @{ Path = 'HKLM:\SOFTWARE\Policies\Microsoft\Control Panel\International'; Name = 'BlockCleanupOfUnusedPreinstalledLangPacks'; Value = 0 }
)

$Actions = New-Object 'System.Collections.Generic.List[object]'

# --- Helpers ---
function Write-Utf8NoBom {
    param([string]$Path, [string]$Content)
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
    $enc = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Path, $Content, $enc)
}

function Add-ActionLog {
    param([string]$Category, [string]$Target, [string]$Action, [string]$Status, [string]$Detail = '')
    $Actions.Add([ordered]@{
        category = $Category
        target   = $Target
        action   = $Action
        status   = $Status
        detail   = $Detail
    })
}

function Get-RegValueState {
    param([string]$Path, [string]$Name)
    $res = [ordered]@{ path = $Path; name = $Name; existed = $false; value = $null; type = $null }
    try {
        if (Test-Path -LiteralPath $Path) {
            $key = Get-Item -LiteralPath $Path -ErrorAction Stop
            if ($key.GetValueNames() -contains $Name) {
                $res.existed = $true
                $res.value   = $key.GetValue($Name, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
                $res.type    = $key.GetValueKind($Name).ToString()
            }
        }
    } catch { }
    return $res
}

function Set-RegDWordValue {
    param([string]$Path, [string]$Name, [int]$Value, [string]$Category = 'registry')
    $cur = Get-RegValueState -Path $Path -Name $Name
    if ($cur.existed -and ($cur.value -as [int]) -eq $Value -and $cur.type -eq 'DWord') {
        Add-ActionLog $Category "$Path\$Name" "SetDWord($Value)" 'skipped' 'Already set'
        return
    }
    if ($DryRun) {
        Add-ActionLog $Category "$Path\$Name" "SetDWord($Value)" 'would_apply' "Current=$($cur.value)"
        return
    }
    try {
        if (-not (Test-Path -LiteralPath $Path)) { New-Item -Path $Path -Force | Out-Null }
        New-ItemProperty -LiteralPath $Path -Name $Name -Value $Value -PropertyType DWord -Force | Out-Null
        Add-ActionLog $Category "$Path\$Name" "SetDWord($Value)" 'applied' "Previous=$($cur.value)"
    } catch {
        Add-ActionLog $Category "$Path\$Name" "SetDWord($Value)" 'error' $_.Exception.Message
    }
}

function Get-FreeSpaceGB {
    try {
        $drv = Get-CimInstance -ClassName Win32_LogicalDisk -Filter "DeviceID='C:'" -ErrorAction Stop
        return [math]::Round(($drv.FreeSpace / 1GB), 3)
    } catch { return $null }
}

function Invoke-NativeExe {
    param(
        [string]$FilePath,
        [string]$Arguments = '',
        [int]$TimeoutMs = 30000
    )
    $res = [ordered]@{
        exit_code = $null
        stdout    = ''
        stderr    = ''
        timed_out = $false
        error     = $null
    }
    $proc = $null
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $FilePath
        $psi.Arguments = $Arguments
        $psi.UseShellExecute = $false
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.CreateNoWindow = $true
        $proc = New-Object System.Diagnostics.Process
        $proc.StartInfo = $psi
        [void]$proc.Start()
        $outTask = $proc.StandardOutput.ReadToEndAsync()
        $errTask = $proc.StandardError.ReadToEndAsync()
        if (-not $proc.WaitForExit($TimeoutMs)) {
            $res.timed_out = $true
            try { $proc.Kill() } catch { }
            return $res
        }
        [void]$outTask.Wait(5000)
        [void]$errTask.Wait(5000)
        if ($outTask.Status -eq [System.Threading.Tasks.TaskStatus]::RanToCompletion) { $res.stdout = [string]$outTask.Result }
        if ($errTask.Status -eq [System.Threading.Tasks.TaskStatus]::RanToCompletion) { $res.stderr = [string]$errTask.Result }
        $res.exit_code = [int]$proc.ExitCode
    } catch {
        $res.error = $_.Exception.Message
    } finally {
        if ($null -ne $proc) {
            try { $proc.Dispose() } catch { }
        }
    }
    return $res
}

function Get-SleepTimeoutsState {
    $res = [ordered]@{
        standby_ac_sec   = $null
        standby_dc_sec   = $null
        hibernate_ac_sec = $null
        hibernate_dc_sec = $null
    }
    try {
        $r = Invoke-NativeExe -FilePath 'powercfg.exe' -Arguments '/query SCHEME_CURRENT SUB_SLEEP' -TimeoutMs 30000
        if ($null -ne $r.error -or $r.timed_out -or $r.exit_code -ne 0) { return $res }
        $lines = @($r.stdout -split "`r?`n") + @('00000000-0000-0000-0000-000000000000')
        $guidMap = @{
            '29f6c1db-86da-48c5-9fdb-f2b67b1f44da' = 'standby'
            '9d7815a6-7ee4-497e-8888-515a05f02364' = 'hibernate'
        }
        $currentKey = $null
        $hexValues = New-Object 'System.Collections.Generic.List[long]'
        foreach ($line in $lines) {
            if ($line -match '([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})') {
                if ($currentKey -and $hexValues.Count -ge 2) {
                    $acVal = $hexValues[$hexValues.Count - 2]
                    $dcVal = $hexValues[$hexValues.Count - 1]
                    if ($acVal -ge 0 -and $acVal -le [int]::MaxValue) { $res["${currentKey}_ac_sec"] = [int]$acVal }
                    if ($dcVal -ge 0 -and $dcVal -le [int]::MaxValue) { $res["${currentKey}_dc_sec"] = [int]$dcVal }
                }
                $guid = $Matches[1].ToLowerInvariant()
                $hexValues.Clear()
                if ($guidMap.ContainsKey($guid)) { $currentKey = $guidMap[$guid] } else { $currentKey = $null }
                continue
            }
            if ($currentKey -and $line -match ':\s*0x([0-9a-fA-F]+)\s*$') {
                $hexValues.Add([System.Convert]::ToInt64($Matches[1], 16))
            }
        }
    } catch { }
    return $res
}

function Invoke-PowerCfgStep {
    param([string]$Target, [string]$Arguments, [switch]$NonFatal)
    if ($DryRun) {
        Add-ActionLog 'power' $Target 'PowerCfg' 'would_apply' "powercfg $Arguments"
        return $true
    }
    $r = Invoke-NativeExe -FilePath 'powercfg.exe' -Arguments $Arguments -TimeoutMs 30000
    if ($null -ne $r.error) {
        $st = if ($NonFatal) { 'skipped' } else { 'error' }
        Add-ActionLog 'power' $Target 'PowerCfg' $st $r.error
        return $false
    }
    if ($r.timed_out) {
        $st = if ($NonFatal) { 'skipped' } else { 'error' }
        Add-ActionLog 'power' $Target 'PowerCfg' $st "powercfg $Arguments (Timed out after 30s)"
        return $false
    }
    if ($r.exit_code -eq 0) {
        Add-ActionLog 'power' $Target 'PowerCfg' 'applied' "powercfg $Arguments (ExitCode=0)"
        return $true
    }
    $st = if ($NonFatal) { 'skipped' } else { 'error' }
    Add-ActionLog 'power' $Target 'PowerCfg' $st "powercfg $Arguments (ExitCode=$($r.exit_code))"
    return $false
}

function Split-UninstallCmd {
    param([string]$Cmd)
    $c = $Cmd.Trim()
    if ($c -match '^"([^"]+)"\s*(.*)$')   { return @{ File = $Matches[1]; Args = $Matches[2].Trim() } }
    if ($c -match '^(.+?\.exe)\s*(.*)$') { return @{ File = $Matches[1]; Args = $Matches[2].Trim() } }
    return @{ File = $c; Args = '' }
}

function Get-ResolvedTargetServices {
    $names = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($s in $TargetServices) { [void]$names.Add($s) }
    if ($DisableWindowsSearch) { [void]$names.Add('WSearch') }
    Get-Service -Name 'OneSyncSvc*' -ErrorAction SilentlyContinue | ForEach-Object { [void]$names.Add($_.Name) }
    $list = New-Object 'System.Collections.Generic.List[string]'
    foreach ($n in $names) {
        if (-not $ProtectedServices.Contains($n) -and $n -notlike 'BridgeClient*') { $list.Add($n) }
    }
    return $list
}

function Resolve-KeptLanguages {
    $kept = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    [void]$kept.Add('en-US')
    foreach ($lang in @($KeepLanguages)) {
        if ($lang -and $lang.Trim()) { [void]$kept.Add($lang.Trim()) }
    }
    try {
        $ui = Get-UICulture -ErrorAction Stop
        if ($ui -and $ui.PSObject.Properties['Name'] -and $ui.Name) { [void]$kept.Add(([string]$ui.Name).Trim()) }
    } catch { }
    try {
        $sysLoc = Get-WinSystemLocale -ErrorAction Stop
        if ($sysLoc -and $sysLoc.PSObject.Properties['Name'] -and $sysLoc.Name) { [void]$kept.Add(([string]$sysLoc.Name).Trim()) }
    } catch { }
    try {
        $uiOv = Get-WinUILanguageOverride -ErrorAction Stop
        if ($null -ne $uiOv) {
            $ovName = if ($uiOv -is [string]) { $uiOv } elseif ($uiOv.PSObject.Properties['Name']) { [string]$uiOv.Name } else { '' }
            if ($ovName -and $ovName.Trim()) { [void]$kept.Add($ovName.Trim()) }
        }
    } catch { }
    try {
        foreach ($entry in @(Get-WinUserLanguageList -ErrorAction Stop)) {
            if ($entry -and $entry.PSObject.Properties['LanguageTag'] -and $entry.LanguageTag) {
                [void]$kept.Add(([string]$entry.LanguageTag).Trim())
            }
        }
    } catch { }
    return @($kept | Sort-Object)
}

function Test-IsKeptLanguage {
    param([string]$Locale)
    if (-not $Locale) { return $false }
    $norm = $Locale.Trim()
    foreach ($keep in @($ResolvedKeepLanguages)) {
        if ($norm.Equals($keep, [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
    }
    return $false
}

function Get-UnusedLanguageCapabilities {
    $result = New-Object 'System.Collections.Generic.List[object]'
    $caps = try { @(Get-WindowsCapability -Online -ErrorAction Stop) } catch { @() }
    foreach ($c in $caps) {
        if (-not $c -or -not $c.PSObject.Properties['Name'] -or -not $c.PSObject.Properties['State']) { continue }
        if ([string]$c.State -ne 'Installed') { continue }
        if ([string]$c.Name -match '^Language\.(Basic|Handwriting|OCR|Speech|TextToSpeech)~~~([A-Za-z0-9-]+)~') {
            $locale = $Matches[2]
            if (-not (Test-IsKeptLanguage -Locale $locale)) {
                $result.Add([ordered]@{ name = [string]$c.Name; locale = $locale; state = [string]$c.State })
            }
        }
    }
    return $result
}

function Get-UnusedLanguagePackages {
    $result = New-Object 'System.Collections.Generic.List[object]'
    $pkgs = try { @(Get-WindowsPackage -Online -ErrorAction Stop) } catch { @() }
    foreach ($p in $pkgs) {
        if (-not $p -or -not $p.PSObject.Properties['PackageName'] -or -not $p.PSObject.Properties['PackageState']) { continue }
        if ([string]$p.PackageState -ne 'Installed') { continue }
        if ([string]$p.PackageName -match 'Microsoft-Windows-Client-LanguagePack-Package~.*~([A-Za-z]{2,3}-[A-Za-z0-9-]+)~') {
            $locale = $Matches[1]
            if (-not (Test-IsKeptLanguage -Locale $locale)) {
                $result.Add([ordered]@{ package_name = [string]$p.PackageName; locale = $locale; state = [string]$p.PackageState })
            }
        }
    }
    return $result
}

function Test-IsTargetAppx {
    param([string]$Name)
    if ($ProtectedAppx.Contains($Name)) { return $false }
    if ($Name -like 'Microsoft.Copilot*') { return $true }
    if ($Name -like 'Microsoft.LanguageExperiencePack*') {
        $locale = $Name.Substring('Microsoft.LanguageExperiencePack'.Length)
        return (-not (Test-IsKeptLanguage -Locale $locale))
    }
    foreach ($b in $BloatAppxList) {
        if ($Name.Equals($b, [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
    }
    return $false
}

function Get-ResolvedTasks {
    $result = New-Object 'System.Collections.Generic.List[object]'
    $allTasks = @(Get-ScheduledTask -ErrorAction SilentlyContinue)
    foreach ($t in $allTasks) {
        if ($t.TaskName -like 'OneDrive*') {
            $result.Add([ordered]@{ task = $t; kind = 'onedrive' }); continue
        }
        $matched = $false
        foreach ($p in $TelemetryTaskPaths) {
            if ($t.TaskPath.Equals($p, [System.StringComparison]::OrdinalIgnoreCase)) { $matched = $true; break }
        }
        if (-not $matched) {
            foreach ($ex in $TelemetryTaskExact) {
                if ($t.TaskPath.Equals($ex.Path, [System.StringComparison]::OrdinalIgnoreCase) -and
                    $t.TaskName.Equals($ex.Name, [System.StringComparison]::OrdinalIgnoreCase)) { $matched = $true; break }
            }
        }
        if ($matched) { $result.Add([ordered]@{ task = $t; kind = 'telemetry' }) }
    }
    return $result
}

# --- Step 1: Pre-Modification State Backup ---
function Invoke-PreStateBackup {
    param($ResolvedServices, $ResolvedTasks, [object[]]$UnusedLangCaps = @(), [object[]]$UnusedLangPkgs = @())
    if (Test-Path -LiteralPath $BackupPath) {
        try {
            $rawExisting = [System.IO.File]::ReadAllText($BackupPath, [System.Text.Encoding]::UTF8)
            $existing = $rawExisting | ConvertFrom-Json
            if ($null -ne $existing) {
                $existingSvcSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
                $existingSvcs = @()
                if ($existing.PSObject.Properties['services'] -and $null -ne $existing.services) {
                    $existingSvcs = @($existing.services)
                    foreach ($es in $existingSvcs) {
                        if ($null -ne $es -and $es.PSObject.Properties['name'] -and $es.name) {
                            [void]$existingSvcSet.Add([string]$es.name)
                        }
                    }
                }
                $newSvcs = New-Object 'System.Collections.Generic.List[object]'
                foreach ($svcName in $ResolvedServices) {
                    if ($existingSvcSet.Contains($svcName)) { continue }
                    $svc = Get-Service -Name $svcName -ErrorAction SilentlyContinue
                    $regStart = Get-RegValueState -Path "HKLM:\SYSTEM\CurrentControlSet\Services\$svcName" -Name 'Start'
                    $regDelay = Get-RegValueState -Path "HKLM:\SYSTEM\CurrentControlSet\Services\$svcName" -Name 'DelayedAutostart'
                    $newSvcs.Add([ordered]@{
                        name              = $svcName
                        exists            = ($null -ne $svc) -or $regStart.existed
                        status            = if ($svc) { $svc.Status.ToString() } else { $null }
                        start_type        = if ($svc) { $svc.StartType.ToString() } else { $null }
                        registry_start    = $regStart.value
                        delayed_autostart = $regDelay.value
                    })
                }

                $existingAppxSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
                $existingAppx = @()
                if ($existing.PSObject.Properties['appx_present'] -and $null -ne $existing.appx_present) {
                    $existingAppx = @($existing.appx_present)
                    foreach ($ea in $existingAppx) {
                        if ($null -ne $ea -and $ea.PSObject.Properties['name'] -and $ea.name) {
                            $sc = if ($ea.PSObject.Properties['scope'] -and $ea.scope) { [string]$ea.scope } else { '' }
                            [void]$existingAppxSet.Add("$($ea.name)|$sc")
                        }
                    }
                }
                $newAppx = New-Object 'System.Collections.Generic.List[object]'
                $instPkgs = try { @(Get-AppxPackage -AllUsers -ErrorAction Stop) } catch { @(Get-AppxPackage -ErrorAction SilentlyContinue) }
                foreach ($p in $instPkgs) {
                    if ((Test-IsTargetAppx -Name $p.Name) -and -not $existingAppxSet.Contains("$($p.Name)|installed")) {
                        $newAppx.Add([ordered]@{ name = $p.Name; package_full_name = $p.PackageFullName; version = [string]$p.Version; scope = 'installed' })
                        [void]$existingAppxSet.Add("$($p.Name)|installed")
                    }
                }
                $provPkgs = try { @(Get-AppxProvisionedPackage -Online -ErrorAction Stop) } catch { @() }
                foreach ($p in $provPkgs) {
                    if ((Test-IsTargetAppx -Name $p.DisplayName) -and -not $existingAppxSet.Contains("$($p.DisplayName)|provisioned")) {
                        $newAppx.Add([ordered]@{ name = $p.DisplayName; package_full_name = $p.PackageName; version = [string]$p.Version; scope = 'provisioned' })
                        [void]$existingAppxSet.Add("$($p.DisplayName)|provisioned")
                    }
                }

                if ($newSvcs.Count -gt 0 -or $newAppx.Count -gt 0) {
                    if ($DryRun) {
                        Add-ActionLog 'backup' $BackupPath 'MergeNewTargets' 'would_apply' "NewServices=$($newSvcs.Count), NewAppx=$($newAppx.Count)"
                        return 'dry_run_merge_existing'
                    }
                    $mergedSvcs = @($existingSvcs) + @($newSvcs.ToArray())
                    $mergedAppx = @($existingAppx) + @($newAppx.ToArray())
                    if ($existing.PSObject.Properties['services']) { $existing.services = $mergedSvcs }
                    else { $existing | Add-Member -NotePropertyName 'services' -NotePropertyValue $mergedSvcs }
                    if ($existing.PSObject.Properties['appx_present']) { $existing.appx_present = $mergedAppx }
                    else { $existing | Add-Member -NotePropertyName 'appx_present' -NotePropertyValue $mergedAppx }
                    Write-Utf8NoBom -Path $BackupPath -Content ($existing | ConvertTo-Json -Depth 10)
                    Add-ActionLog 'backup' $BackupPath 'MergeNewTargets' 'applied' "Preserved existing entries; added NewServices=$($newSvcs.Count), NewAppx=$($newAppx.Count)"
                    return 'merged_existing'
                }
            }
        } catch {
            Add-ActionLog 'backup' $BackupPath 'MergeNewTargets' 'skipped' "Existing backup preserved (merge skipped: $($_.Exception.Message))"
            return 'preserved_existing'
        }
        Add-ActionLog 'backup' $BackupPath 'CaptureState' 'skipped' 'Existing backup preserved (never overwritten)'
        return 'preserved_existing'
    }
    $svcSnap = New-Object 'System.Collections.Generic.List[object]'
    foreach ($svcName in $ResolvedServices) {
        $svc = Get-Service -Name $svcName -ErrorAction SilentlyContinue
        $regStart = Get-RegValueState -Path "HKLM:\SYSTEM\CurrentControlSet\Services\$svcName" -Name 'Start'
        $regDelay = Get-RegValueState -Path "HKLM:\SYSTEM\CurrentControlSet\Services\$svcName" -Name 'DelayedAutostart'
        $svcSnap.Add([ordered]@{
            name              = $svcName
            exists            = ($null -ne $svc) -or $regStart.existed
            status            = if ($svc) { $svc.Status.ToString() } else { $null }
            start_type        = if ($svc) { $svc.StartType.ToString() } else { $null }
            registry_start    = $regStart.value
            delayed_autostart = $regDelay.value
        })
    }

    $regSnap = New-Object 'System.Collections.Generic.List[object]'
    foreach ($r in $RegistryPolicies) { $regSnap.Add((Get-RegValueState -Path $r.Path -Name $r.Name)) }

    $taskSnap = New-Object 'System.Collections.Generic.List[object]'
    foreach ($item in $ResolvedTasks) {
        $t = $item.task
        $xml = $null
        if ($item.kind -eq 'onedrive') {
            try { $xml = Export-ScheduledTask -TaskName $t.TaskName -TaskPath $t.TaskPath -ErrorAction SilentlyContinue } catch { }
        }
        $taskSnap.Add([ordered]@{
            task_path = $t.TaskPath
            task_name = $t.TaskName
            kind      = $item.kind
            state     = $t.State.ToString()
            xml       = $xml
        })
    }

    $hiberReg = Get-RegValueState -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Power' -Name 'HibernateEnabled'
    $hiberExists = [System.IO.File]::Exists('C:\hiberfil.sys')
    $hiberMb = 0
    if ($hiberExists) {
        $fi = Get-Item -LiteralPath 'C:\hiberfil.sys' -Force -ErrorAction SilentlyContinue
        if ($fi) { $hiberMb = [math]::Round(($fi.Length / 1MB), 2) }
    }
    $sleepTimeouts = Get-SleepTimeoutsState

    $appxSnap = New-Object 'System.Collections.Generic.List[object]'
    $instPkgs = try { @(Get-AppxPackage -AllUsers -ErrorAction Stop) } catch { @(Get-AppxPackage -ErrorAction SilentlyContinue) }
    foreach ($p in $instPkgs) {
        if (Test-IsTargetAppx -Name $p.Name) {
            $appxSnap.Add([ordered]@{ name = $p.Name; package_full_name = $p.PackageFullName; version = [string]$p.Version; scope = 'installed' })
        }
    }
    $provPkgs = try { @(Get-AppxProvisionedPackage -Online -ErrorAction Stop) } catch { @() }
    foreach ($p in $provPkgs) {
        if (Test-IsTargetAppx -Name $p.DisplayName) {
            $appxSnap.Add([ordered]@{ name = $p.DisplayName; package_full_name = $p.PackageName; version = [string]$p.Version; scope = 'provisioned' })
        }
    }

    $odInstalledBefore = (Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA 'Microsoft\OneDrive\OneDrive.exe')) -or
                         ($null -ne (Get-ItemProperty -Path 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object { $_.PSObject.Properties['DisplayName'] -and $_.DisplayName -like '*OneDrive*' }))

    $odRunSnap = New-Object 'System.Collections.Generic.List[object]'
    foreach ($rk in $OneDriveRunKeys) {
        if (Test-Path -LiteralPath $rk) {
            try {
                $keyObj = Get-Item -LiteralPath $rk -ErrorAction Stop
                foreach ($vn in $keyObj.GetValueNames()) {
                    if ($vn -like '*OneDrive*') { $odRunSnap.Add((Get-RegValueState -Path $rk -Name $vn)) }
                }
            } catch { }
        }
    }

    $backupObj = [ordered]@{
        schema_version       = 'w6-debloat-backup-v1'
        captured_at_utc      = (Get-Date).ToUniversalTime().ToString('o')
        hostname             = $env:COMPUTERNAME
        os_version           = [System.Environment]::OSVersion.Version.ToString()
        ps_version           = $PSVersionTable.PSVersion.ToString()
        keep_languages       = @($ResolvedKeepLanguages)
        onedrive_installed   = [bool]$odInstalledBefore
        services             = $svcSnap
        registry             = $regSnap
        scheduled_tasks      = $taskSnap
        hibernation          = [ordered]@{
            hiberfil_present           = $hiberExists
            hiberfil_size_mb           = $hiberMb
            registry_existed           = $hiberReg.existed
            registry_hibernate_enabled = $hiberReg.value
        }
        power_sleep          = $sleepTimeouts
        appx_present         = $appxSnap
        unused_lang_caps     = @($UnusedLangCaps)
        unused_lang_pkgs     = @($UnusedLangPkgs)
        onedrive_run_entries = $odRunSnap
    }

    if ($DryRun) {
        Add-ActionLog 'backup' $BackupPath 'CaptureState' 'would_apply' "Services=$($svcSnap.Count), Reg=$($regSnap.Count), Tasks=$($taskSnap.Count), Appx=$($appxSnap.Count), LangCaps=$($UnusedLangCaps.Count), LangPkgs=$($UnusedLangPkgs.Count)"
        return 'dry_run_simulated'
    }
    Write-Utf8NoBom -Path $BackupPath -Content ($backupObj | ConvertTo-Json -Depth 10)
    Add-ActionLog 'backup' $BackupPath 'CaptureState' 'applied' "Services=$($svcSnap.Count), Reg=$($regSnap.Count), Tasks=$($taskSnap.Count), Appx=$($appxSnap.Count), LangCaps=$($UnusedLangCaps.Count), LangPkgs=$($UnusedLangPkgs.Count)"
    return 'created'
}

# --- Step 2: OneDrive Removal ---
function Remove-OneDriveFull {
    param($ResolvedTasks)
    $odProcs = @(Get-Process -Name 'OneDrive' -ErrorAction SilentlyContinue)
    if ($odProcs.Count -gt 0) {
        if ($DryRun) {
            $pids = @($odProcs | ForEach-Object { $_.Id }) -join ','
            Add-ActionLog 'onedrive' 'OneDrive.exe' 'StopProcess' 'would_apply' "PIDs=$pids"
        } else {
            try { $odProcs | Stop-Process -Force -ErrorAction Stop; Add-ActionLog 'onedrive' 'OneDrive.exe' 'StopProcess' 'applied' "Stopped $($odProcs.Count)" }
            catch { Add-ActionLog 'onedrive' 'OneDrive.exe' 'StopProcess' 'error' $_.Exception.Message }
        }
    } else {
        Add-ActionLog 'onedrive' 'OneDrive.exe' 'StopProcess' 'skipped' 'Not running'
    }

    $odInstalled = (Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA 'Microsoft\OneDrive\OneDrive.exe')) -or
                   ($null -ne (Get-ItemProperty -Path 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object { $_.PSObject.Properties['DisplayName'] -and $_.DisplayName -like '*OneDrive*' }))
    $setups = @(@(
        (Join-Path $env:SystemRoot 'SysWOW64\OneDriveSetup.exe'),
        (Join-Path $env:SystemRoot 'System32\OneDriveSetup.exe')
    ) | Where-Object { Test-Path -LiteralPath $_ })

    if ($odInstalled -and $setups.Count -gt 0) {
        foreach ($setup in $setups) {
            if ($DryRun) {
                Add-ActionLog 'onedrive' $setup 'Uninstall' 'would_apply' '/uninstall'
            } else {
                try {
                    $p = Start-Process -FilePath $setup -ArgumentList '/uninstall' -PassThru -NoNewWindow
                    if ($p.WaitForExit(120000)) {
                        Add-ActionLog 'onedrive' $setup 'Uninstall' 'applied' "ExitCode=$($p.ExitCode)"
                    } else {
                        Add-ActionLog 'onedrive' $setup 'Uninstall' 'error' 'Timed out after 120s'
                    }
                } catch { Add-ActionLog 'onedrive' $setup 'Uninstall' 'error' $_.Exception.Message }
            }
        }
    } else {
        Add-ActionLog 'onedrive' 'OneDriveSetup.exe' 'Uninstall' 'skipped' 'Already uninstalled or setup binary absent'
    }

    foreach ($rk in $OneDriveRunKeys) {
        if (-not (Test-Path -LiteralPath $rk)) { continue }
        try {
            $keyObj = Get-Item -LiteralPath $rk -ErrorAction Stop
            foreach ($vn in @($keyObj.GetValueNames() | Where-Object { $_ -like '*OneDrive*' })) {
                if ($DryRun) {
                    Add-ActionLog 'onedrive' "$rk\$vn" 'RemoveRunEntry' 'would_apply' ''
                } else {
                    Remove-ItemProperty -LiteralPath $rk -Name $vn -Force -ErrorAction Stop
                    Add-ActionLog 'onedrive' "$rk\$vn" 'RemoveRunEntry' 'applied' ''
                }
            }
        } catch { Add-ActionLog 'onedrive' $rk 'RemoveRunEntry' 'error' $_.Exception.Message }
    }

    foreach ($item in @($ResolvedTasks | Where-Object { $_.kind -eq 'onedrive' })) {
        $t = $item.task
        $id = "$($t.TaskPath)$($t.TaskName)"
        if ($DryRun) {
            Add-ActionLog 'onedrive' $id 'RemoveTask' 'would_apply' "State=$($t.State)"
        } else {
            $liveTasks = @()
            try {
                $liveTasks = @(Get-ScheduledTask -TaskName $t.TaskName -TaskPath $t.TaskPath -ErrorAction SilentlyContinue | Where-Object { $null -ne $_ })
            } catch {
                $liveTasks = @()
            }
            if ($liveTasks.Count -eq 0) {
                Add-ActionLog 'onedrive' $id 'RemoveTask' 'skipped' 'Task already removed or not matched'
                continue
            }
            try {
                try { Disable-ScheduledTask -InputObject $liveTasks -ErrorAction SilentlyContinue | Out-Null } catch { }
                Unregister-ScheduledTask -InputObject $liveTasks -Confirm:$false -ErrorAction Stop
                Add-ActionLog 'onedrive' $id 'RemoveTask' 'applied' 'Disabled & unregistered'
            } catch {
                $errMsg = $_.Exception.Message
                if ($errMsg -match '(?i)(No MSFT_ScheduledTask objects found|cannot find the file|not found|does not exist)') {
                    Add-ActionLog 'onedrive' $id 'RemoveTask' 'skipped' 'Task already removed or not matched'
                } else {
                    Add-ActionLog 'onedrive' $id 'RemoveTask' 'error' $errMsg
                }
            }
        }
    }

    $odAppDir = Join-Path $env:LOCALAPPDATA 'Microsoft\OneDrive'
    if (Test-Path -LiteralPath $odAppDir) {
        if ($DryRun) { Add-ActionLog 'onedrive' $odAppDir 'RemoveResidualDir' 'would_apply' 'App directory' }
        else {
            $removedFiles = 0
            $lockedFiles = New-Object 'System.Collections.Generic.List[string]'
            $allFiles = @(Get-ChildItem -LiteralPath $odAppDir -Recurse -File -Force -ErrorAction SilentlyContinue)
            foreach ($f in $allFiles) {
                try {
                    Remove-Item -LiteralPath $f.FullName -Force -ErrorAction Stop
                    $removedFiles++
                } catch {
                    $lockedFiles.Add($f.Name)
                }
            }
            $allDirs = @(Get-ChildItem -LiteralPath $odAppDir -Recurse -Directory -Force -ErrorAction SilentlyContinue |
                Sort-Object { $_.FullName.Length } -Descending)
            foreach ($d in $allDirs) {
                $remEntries = @(Get-ChildItem -LiteralPath $d.FullName -Force -ErrorAction SilentlyContinue)
                if ($remEntries.Count -eq 0) {
                    try { Remove-Item -LiteralPath $d.FullName -Force -ErrorAction Stop } catch { }
                }
            }
            $stillExists = Test-Path -LiteralPath $odAppDir
            if ($stillExists) {
                $topRem = @(Get-ChildItem -LiteralPath $odAppDir -Force -ErrorAction SilentlyContinue)
                if ($topRem.Count -eq 0) {
                    try {
                        Remove-Item -LiteralPath $odAppDir -Force -ErrorAction Stop
                        $stillExists = $false
                    } catch { }
                }
            }
            if (-not $stillExists) {
                Add-ActionLog 'onedrive' $odAppDir 'RemoveResidualDir' 'applied' "App directory removed ($removedFiles file(s))"
            } elseif ($lockedFiles.Count -gt 0) {
                $lockedList = @($lockedFiles | Select-Object -Unique) -join ', '
                Add-ActionLog 'onedrive' $odAppDir 'RemoveResidualDir' 'skipped' "Locked until reboot (removed $removedFiles unlocked file(s); locked: $lockedList)"
            } else {
                Add-ActionLog 'onedrive' $odAppDir 'RemoveResidualDir' 'skipped' "Locked until reboot (removed $removedFiles unlocked file(s); directory handle in use)"
            }
        }
    }
    $odLocalDir = Join-Path $env:LOCALAPPDATA 'OneDrive'
    if (Test-Path -LiteralPath $odLocalDir) {
        $children = @(Get-ChildItem -LiteralPath $odLocalDir -Recurse -File -ErrorAction SilentlyContinue)
        if ($children.Count -eq 0) {
            if ($DryRun) { Add-ActionLog 'onedrive' $odLocalDir 'RemoveResidualDir' 'would_apply' 'Empty directory' }
            else {
                try { Remove-Item -LiteralPath $odLocalDir -Recurse -Force -ErrorAction Stop; Add-ActionLog 'onedrive' $odLocalDir 'RemoveResidualDir' 'applied' 'Empty directory removed' }
                catch { Add-ActionLog 'onedrive' $odLocalDir 'RemoveResidualDir' 'error' $_.Exception.Message }
            }
        } else {
            Add-ActionLog 'onedrive' $odLocalDir 'RemoveResidualDir' 'skipped' "Contains $($children.Count) file(s); preserved"
        }
    }
}

# --- Step 3: Win32 Copilot / Edge Copilot Uninstall ---
function Remove-Win32Copilot {
    $uninstallRoots = @(
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'
    )
    $entries = @(Get-ItemProperty -Path $uninstallRoots -ErrorAction SilentlyContinue | Where-Object {
        $dn = if ($_.PSObject.Properties['DisplayName']) { [string]$_.DisplayName } else { '' }
        $dn -and ($dn -eq 'Copilot' -or $dn -like '*Windows Copilot*' -or $dn -like '*Microsoft Copilot*') -and
        ($dn -notlike '*Edge*' -or $dn -like '*Copilot*') -and ($dn -notlike '*WebView2*')
    })
    if ($entries.Count -eq 0) {
        Add-ActionLog 'copilot' 'Win32Copilot' 'Uninstall' 'skipped' 'Not installed'
        return
    }
    foreach ($app in $entries) {
        $raw = if ($app.PSObject.Properties['QuietUninstallString'] -and $app.QuietUninstallString) { $app.QuietUninstallString }
               elseif ($app.PSObject.Properties['UninstallString'] -and $app.UninstallString) { $app.UninstallString } else { $null }
        if (-not $raw) {
            Add-ActionLog 'copilot' $app.DisplayName 'Uninstall' 'skipped' 'No UninstallString'
            continue
        }
        if ($raw -match 'msiexec' -and $raw -match '(\{[0-9A-Fa-f\-]+\})') {
            $exe = 'msiexec.exe'; $cmdArgs = "/x $($Matches[1]) /qn /norestart"
        } else {
            $parts = Split-UninstallCmd -Cmd $raw
            $exe = $parts.File; $cmdArgs = $parts.Args
            if ($exe -match '(msedge|setup)\.exe$' -and $cmdArgs -match '--uninstall' -and $cmdArgs -notmatch '--force-uninstall') {
                $cmdArgs = "$cmdArgs --force-uninstall".Trim()
            } elseif ($exe -notmatch 'msedge' -and $cmdArgs -notmatch '(?i)(/S|/quiet|/qn|--silent|--force-uninstall)') {
                $cmdArgs = "$cmdArgs /S".Trim()
            }
        }
        if ($DryRun) {
            Add-ActionLog 'copilot' $app.DisplayName 'Uninstall' 'would_apply' "$exe $cmdArgs"
        } else {
            try {
                $spParams = @{ FilePath = $exe; PassThru = $true; NoNewWindow = $true }
                if ($cmdArgs) { $spParams['ArgumentList'] = $cmdArgs }
                $proc = Start-Process @spParams
                if ($proc.WaitForExit(120000)) {
                    Add-ActionLog 'copilot' $app.DisplayName 'Uninstall' 'applied' "ExitCode=$($proc.ExitCode)"
                } else {
                    Add-ActionLog 'copilot' $app.DisplayName 'Uninstall' 'error' 'Timed out after 120s'
                }
            } catch { Add-ActionLog 'copilot' $app.DisplayName 'Uninstall' 'error' $_.Exception.Message }
        }
    }
}

# --- Step 4: Services Disable ---
function Disable-TargetServices {
    param($ResolvedServices)
    foreach ($svcName in $ResolvedServices) {
        if ($ProtectedServices.Contains($svcName)) { continue }
        $svc = Get-Service -Name $svcName -ErrorAction SilentlyContinue
        $regPath = "HKLM:\SYSTEM\CurrentControlSet\Services\$svcName"
        $regStart = Get-RegValueState -Path $regPath -Name 'Start'
        if (-not $svc -and -not $regStart.existed) {
            Add-ActionLog 'service' $svcName 'Disable' 'skipped' 'Service not present'
            continue
        }
        if ((-not $svc -and $regStart.existed -and ($regStart.value -as [int]) -eq 4) -or
            ($svc -and $svc.Status -eq 'Stopped' -and ($svc.StartType -eq 'Disabled' -or ($regStart.existed -and ($regStart.value -as [int]) -eq 4)))) {
            Add-ActionLog 'service' $svcName 'Disable' 'skipped' 'Already stopped & disabled'
            continue
        }
        if ($DryRun) {
            Add-ActionLog 'service' $svcName 'Disable' 'would_apply' "Status=$(if($svc){$svc.Status}else{'N/A'}), Start=$($regStart.value)"
            continue
        }
        try {
            if ($svc -and $svc.Status -ne 'Stopped') {
                Stop-Service -Name $svcName -Force -ErrorAction SilentlyContinue
            }
            $method = 'Set-Service'
            try {
                Set-Service -Name $svcName -StartupType Disabled -ErrorAction Stop
            } catch {
                $method = 'RegistryFallback(Start=4)'
                New-ItemProperty -LiteralPath $regPath -Name 'Start' -Value 4 -PropertyType DWord -Force | Out-Null
            }
            Add-ActionLog 'service' $svcName 'Disable' 'applied' $method
        } catch { Add-ActionLog 'service' $svcName 'Disable' 'error' $_.Exception.Message }
    }
}

# --- Step 5: Telemetry Scheduled Tasks ---
function Disable-TelemetryTasks {
    param($ResolvedTasks)
    foreach ($item in @($ResolvedTasks | Where-Object { $_.kind -eq 'telemetry' })) {
        $t = $item.task
        $id = "$($t.TaskPath)$($t.TaskName)"
        if ($t.State -eq 'Disabled') {
            Add-ActionLog 'task' $id 'Disable' 'skipped' 'Already disabled'
            continue
        }
        if ($DryRun) {
            Add-ActionLog 'task' $id 'Disable' 'would_apply' "State=$($t.State)"
        } else {
            try {
                Disable-ScheduledTask -TaskName $t.TaskName -TaskPath $t.TaskPath -ErrorAction Stop | Out-Null
                Add-ActionLog 'task' $id 'Disable' 'applied' "Previous=$($t.State)"
            } catch { Add-ActionLog 'task' $id 'Disable' 'error' $_.Exception.Message }
        }
    }
}

# --- Step 6: Appx Bloat & Language Packs ---
function Remove-BloatAppx {
    $instPkgs = try { @(Get-AppxPackage -AllUsers -ErrorAction Stop) } catch { @(Get-AppxPackage -ErrorAction SilentlyContinue) }
    foreach ($p in $instPkgs) {
        $nonRemovable = ($p.PSObject.Properties['NonRemovable'] -and [bool]$p.NonRemovable)
        if ($nonRemovable -or -not (Test-IsTargetAppx -Name $p.Name)) { continue }
        if ($DryRun) {
            Add-ActionLog 'appx' $p.Name 'RemoveAppxPackage' 'would_apply' $p.PackageFullName
        } else {
            try {
                try { Remove-AppxPackage -Package $p.PackageFullName -AllUsers -ErrorAction Stop }
                catch { Remove-AppxPackage -Package $p.PackageFullName -ErrorAction Stop }
                Add-ActionLog 'appx' $p.Name 'RemoveAppxPackage' 'applied' $p.PackageFullName
            } catch { Add-ActionLog 'appx' $p.Name 'RemoveAppxPackage' 'error' $_.Exception.Message }
        }
    }
    $provPkgs = try { @(Get-AppxProvisionedPackage -Online -ErrorAction Stop) } catch { @() }
    foreach ($p in $provPkgs) {
        if (-not (Test-IsTargetAppx -Name $p.DisplayName)) { continue }
        if ($DryRun) {
            Add-ActionLog 'appx_provisioned' $p.DisplayName 'RemoveProvisioned' 'would_apply' $p.PackageName
        } else {
            try {
                Remove-AppxProvisionedPackage -Online -PackageName $p.PackageName -ErrorAction Stop | Out-Null
                Add-ActionLog 'appx_provisioned' $p.DisplayName 'RemoveProvisioned' 'applied' $p.PackageName
            } catch { Add-ActionLog 'appx_provisioned' $p.DisplayName 'RemoveProvisioned' 'error' $_.Exception.Message }
        }
    }
}

function Remove-UnusedLanguageComponents {
    param([object[]]$UnusedLangCaps = @(), [object[]]$UnusedLangPkgs = @())
    foreach ($cap in $UnusedLangCaps) {
        if ($DryRun) {
            Add-ActionLog 'language_capability' $cap.name 'RemoveCapability' 'would_apply' "Locale=$($cap.locale)"
        } else {
            try {
                Remove-WindowsCapability -Online -Name $cap.name -ErrorAction Stop | Out-Null
                Add-ActionLog 'language_capability' $cap.name 'RemoveCapability' 'applied' "Locale=$($cap.locale)"
            } catch {
                Add-ActionLog 'language_capability' $cap.name 'RemoveCapability' 'error' $_.Exception.Message
            }
        }
    }
    $liveInstalledPkgs = $null
    if (-not $DryRun -and $null -ne $UnusedLangPkgs -and $UnusedLangPkgs.Count -gt 0) {
        try {
            $liveInstalledPkgs = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
            foreach ($lp in @(Get-WindowsPackage -Online -ErrorAction Stop)) {
                if ($lp -and $lp.PSObject.Properties['PackageName'] -and $lp.PSObject.Properties['PackageState'] -and ([string]$lp.PackageState -eq 'Installed')) {
                    [void]$liveInstalledPkgs.Add([string]$lp.PackageName)
                }
            }
        } catch {
            $liveInstalledPkgs = $null
        }
    }
    foreach ($pkg in $UnusedLangPkgs) {
        if ($DryRun) {
            Add-ActionLog 'language_package' $pkg.package_name 'RemovePackage' 'would_apply' "Locale=$($pkg.locale)"
        } else {
            if ($null -ne $liveInstalledPkgs -and -not $liveInstalledPkgs.Contains([string]$pkg.package_name)) {
                Add-ActionLog 'language_package' $pkg.package_name 'RemovePackage' 'skipped' "OEM permanent or already superseded (no longer Installed in CBS; Locale=$($pkg.locale))"
                continue
            }
            try {
                Remove-WindowsPackage -Online -PackageName $pkg.package_name -NoRestart -ErrorAction Stop | Out-Null
                Add-ActionLog 'language_package' $pkg.package_name 'RemovePackage' 'applied' "Locale=$($pkg.locale)"
            } catch {
                $errMsg = $_.Exception.Message
                if ($errMsg -match '(?i)(cannot be uninstalled|Permanent package|not (a )?valid Windows package|0x800f0825|0x800f081e)') {
                    Add-ActionLog 'language_package' $pkg.package_name 'RemovePackage' 'skipped' "OEM permanent or already superseded ($errMsg)"
                } else {
                    Add-ActionLog 'language_package' $pkg.package_name 'RemovePackage' 'error' $errMsg
                }
            }
        }
    }
}

# --- Step 7: Disk Optimization ---
function Optimize-DiskSpace {
    $hiberReg = Get-RegValueState -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Power' -Name 'HibernateEnabled'
    $hiberOn  = [System.IO.File]::Exists('C:\hiberfil.sys') -or ($hiberReg.existed -and $null -ne $hiberReg.value -and (($hiberReg.value -as [int]) -ne 0))
    if (-not $hiberOn) {
        Add-ActionLog 'disk' 'Hibernation' 'PowerCfgOff' 'skipped' 'Already disabled'
    } elseif ($DryRun) {
        Add-ActionLog 'disk' 'Hibernation' 'PowerCfgOff' 'would_apply' 'powercfg /hibernate off'
    } else {
        $r = Invoke-NativeExe -FilePath 'powercfg.exe' -Arguments '/hibernate off' -TimeoutMs 30000
        if ($null -ne $r.error) {
            Add-ActionLog 'disk' 'Hibernation' 'PowerCfgOff' 'error' $r.error
        } elseif ($r.timed_out) {
            Add-ActionLog 'disk' 'Hibernation' 'PowerCfgOff' 'error' 'Timed out after 30s'
        } else {
            $st = if ($r.exit_code -eq 0) { 'applied' } else { 'error' }
            Add-ActionLog 'disk' 'Hibernation' 'PowerCfgOff' $st "ExitCode=$($r.exit_code)"
        }
    }

    # Guarantee NEVER system sleep/hibernate (leave monitor-timeout-ac/dc untouched)
    $curSleep = Get-SleepTimeoutsState
    $sleepZeroTargets = @(
        @{ Setting = 'standby-timeout-ac';   Key = 'standby_ac_sec' },
        @{ Setting = 'standby-timeout-dc';   Key = 'standby_dc_sec' },
        @{ Setting = 'hibernate-timeout-ac'; Key = 'hibernate_ac_sec' },
        @{ Setting = 'hibernate-timeout-dc'; Key = 'hibernate_dc_sec' }
    )
    foreach ($stItem in $sleepZeroTargets) {
        $curVal = $curSleep[$stItem.Key]
        if ($null -ne $curVal -and ([int]$curVal) -eq 0) {
            Add-ActionLog 'power' $stItem.Setting 'PowerCfg' 'skipped' 'Already 0 (never sleep)'
        } else {
            [void](Invoke-PowerCfgStep -Target $stItem.Setting -Arguments "/change $($stItem.Setting) 0")
        }
    }
    [void](Invoke-PowerCfgStep -Target 'HYBRIDSLEEP(AC)' -Arguments '/setacvalueindex SCHEME_CURRENT SUB_SLEEP HYBRIDSLEEP 0' -NonFatal)
    [void](Invoke-PowerCfgStep -Target 'HYBRIDSLEEP(DC)' -Arguments '/setdcvalueindex SCHEME_CURRENT SUB_SLEEP HYBRIDSLEEP 0' -NonFatal)
    [void](Invoke-PowerCfgStep -Target 'SCHEME_CURRENT' -Arguments '/setactive SCHEME_CURRENT')

    $purgeDirs = @(@(
        (Join-Path $env:SystemRoot 'Temp'),
        $env:TEMP,
        (Join-Path $env:SystemRoot 'SoftwareDistribution\Download')
    ) | Select-Object -Unique)
    foreach ($dir in $purgeDirs) {
        if (-not $dir -or -not (Test-Path -LiteralPath $dir)) { continue }
        $items = @(Get-ChildItem -LiteralPath $dir -Force -ErrorAction SilentlyContinue | Where-Object {
            $_.Name -notlike 'BridgeClient*' -and $_.Name -notlike 'agent_x64*'
        })
        if ($items.Count -eq 0) {
            Add-ActionLog 'disk' $dir 'Purge' 'skipped' 'Already empty'
            continue
        }
        if ($DryRun) {
            Add-ActionLog 'disk' $dir 'Purge' 'would_apply' "$($items.Count) top-level item(s)"
        } else {
            $removed = 0
            foreach ($it in $items) {
                try { Remove-Item -LiteralPath $it.FullName -Recurse -Force -ErrorAction Stop; $removed++ } catch { }
            }
            Add-ActionLog 'disk' $dir 'Purge' 'applied' "Removed $removed/$($items.Count) item(s) (locked files skipped)"
        }
    }

    if ($DryRun) {
        Add-ActionLog 'disk' 'RecycleBin' 'Clear' 'would_apply' 'Clear-RecycleBin -Force'
    } else {
        try {
            Clear-RecycleBin -Force -Confirm:$false -ErrorAction SilentlyContinue
            Add-ActionLog 'disk' 'RecycleBin' 'Clear' 'applied' ''
        } catch { Add-ActionLog 'disk' 'RecycleBin' 'Clear' 'error' $_.Exception.Message }
    }

    if ($DryRun) {
        Add-ActionLog 'disk' 'WinSxS' 'DismComponentCleanup' 'would_apply' 'dism.exe /Online /Cleanup-Image /StartComponentCleanup'
    } else {
        $r = Invoke-NativeExe -FilePath 'dism.exe' -Arguments '/Online /Cleanup-Image /StartComponentCleanup' -TimeoutMs 600000
        if ($null -ne $r.error) {
            Add-ActionLog 'disk' 'WinSxS' 'DismComponentCleanup' 'skipped' "Non-fatal: $($r.error)"
        } elseif ($r.timed_out) {
            Add-ActionLog 'disk' 'WinSxS' 'DismComponentCleanup' 'skipped' 'Timed out after 600s'
        } elseif ($r.exit_code -eq 0 -or $r.exit_code -eq 3010) {
            Add-ActionLog 'disk' 'WinSxS' 'DismComponentCleanup' 'applied' "ExitCode=$($r.exit_code)"
        } else {
            Add-ActionLog 'disk' 'WinSxS' 'DismComponentCleanup' 'skipped' "Non-fatal ExitCode=$($r.exit_code)"
        }
    }
}

# --- Main Execution ---
$ResolvedKeepLanguages = @(Resolve-KeptLanguages)
$FreeBeforeGB          = Get-FreeSpaceGB
$ResolvedServices      = @(Get-ResolvedTargetServices)
$ResolvedTasks         = @(Get-ResolvedTasks)
$UnusedLangCaps        = @(Get-UnusedLanguageCapabilities)
$UnusedLangPkgs        = @(Get-UnusedLanguagePackages)

$BackupStatus = Invoke-PreStateBackup -ResolvedServices $ResolvedServices -ResolvedTasks $ResolvedTasks -UnusedLangCaps $UnusedLangCaps -UnusedLangPkgs $UnusedLangPkgs
Remove-OneDriveFull -ResolvedTasks $ResolvedTasks
Remove-Win32Copilot
Disable-TargetServices -ResolvedServices $ResolvedServices
foreach ($pol in $RegistryPolicies) { Set-RegDWordValue -Path $pol.Path -Name $pol.Name -Value $pol.Value }
Disable-TelemetryTasks -ResolvedTasks $ResolvedTasks
Remove-BloatAppx
Remove-UnusedLanguageComponents -UnusedLangCaps $UnusedLangCaps -UnusedLangPkgs $UnusedLangPkgs
Optimize-DiskSpace

$FreeAfterGB = Get-FreeSpaceGB
$FreedGB     = if ($null -ne $FreeBeforeGB -and $null -ne $FreeAfterGB) { [math]::Round(($FreeAfterGB - $FreeBeforeGB), 3) } else { $null }
$Stopwatch.Stop()

$LogObj = [ordered]@{
    schema_version    = 'w6-debloat-log-v1'
    started_at_utc    = $StartedAtUtc
    finished_at_utc   = (Get-Date).ToUniversalTime().ToString('o')
    duration_ms       = [math]::Round($Stopwatch.Elapsed.TotalMilliseconds, 1)
    dry_run           = [bool]$DryRun
    hostname          = $env:COMPUTERNAME
    username          = $env:USERNAME
    os_version        = [System.Environment]::OSVersion.Version.ToString()
    ps_version        = $PSVersionTable.PSVersion.ToString()
    is_admin          = $IsAdmin
    backup_path            = $BackupPath
    backup_status          = $BackupStatus
    disable_windows_search = [bool]$DisableWindowsSearch
    keep_languages         = @($ResolvedKeepLanguages)
    disk_before_gb    = $FreeBeforeGB
    disk_after_gb     = $FreeAfterGB
    disk_freed_gb     = $FreedGB
    summary           = [ordered]@{
        applied     = @($Actions | Where-Object { $_.status -eq 'applied' }).Count
        skipped     = @($Actions | Where-Object { $_.status -eq 'skipped' }).Count
        would_apply = @($Actions | Where-Object { $_.status -eq 'would_apply' }).Count
        errors      = @($Actions | Where-Object { $_.status -eq 'error' }).Count
    }
    actions           = $Actions
}

Write-Utf8NoBom -Path $LogPath -Content ($LogObj | ConvertTo-Json -Depth 10)
Write-Output ("w6_debloat completed (DryRun={0}) | Applied={1} Skipped={2} WouldApply={3} Errors={4} | Freed={5} GB | Log={6}" -f `
    [bool]$DryRun, $LogObj.summary.applied, $LogObj.summary.skipped, $LogObj.summary.would_apply, $LogObj.summary.errors, $FreedGB, $LogPath)
