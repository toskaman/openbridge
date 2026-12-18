#Requires -Version 5.1
<#
.SYNOPSIS
    Idempotent, non-interactive rollback script for w6_debloat.ps1 (Windows PowerShell 5.1).
.DESCRIPTION
    Restores services, registry values/policies, scheduled tasks (including OneDrive XML tasks),
    OneDrive Run entries, OneDrive/Copilot installation state, hibernation, and Appx packages
    from the backup JSON created by w6_debloat.ps1, falling back to Windows defaults when entries
    are missing. Writes an UTF-8 (no BOM) execution report to LogPath.
.PARAMETER BackupPath
    Path to the pre-debloat state backup JSON (default: C:\ProgramData\OpenBridge\w6_debloat_backup.json).
.PARAMETER LogPath
    Path to the revert JSON log file (default: %PUBLIC%\w6_revert_log.json).
.PARAMETER DryRun
    Simulates all restoration actions without modifying the system.
.PARAMETER SkipAppxRestore
    Skips attempting to re-register removed Appx packages from WindowsApps.
.EXAMPLE
    .\w6_revert.ps1 -DryRun
.EXAMPLE
    .\w6_revert.ps1 -SkipAppxRestore
#>
[CmdletBinding()]
param(
    [string]$BackupPath = 'C:\ProgramData\OpenBridge\w6_debloat_backup.json',
    [string]$LogPath    = "$env:PUBLIC\w6_revert_log.json",
    [switch]$DryRun,
    [switch]$SkipAppxRestore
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

# --- Windows Default Fallbacks (used if backup or individual entries are missing) ---
# Format: ServiceName = @(StartDWord, DelayedAutostart, DefaultShouldStart)
$DefaultServices = [ordered]@{
    'DiagTrack'        = @(2, 0, $true)
    'dmwappushservice' = @(3, 0, $false)
    'diagsvc'          = @(3, 0, $false)
    'MapsBroker'       = @(2, 1, $false)
    'RetailDemo'       = @(3, 0, $false)
    'Fax'              = @(3, 0, $false)
    'wisvc'            = @(3, 0, $false)
    'RemoteRegistry'   = @(4, 0, $false)
    'WerSvc'           = @(3, 0, $false)
    'SysMain'          = @(2, 0, $true)
    'XblAuthManager'   = @(3, 0, $false)
    'XblGameSave'      = @(3, 0, $false)
    'XboxGipSvc'       = @(3, 0, $false)
    'XboxNetApiSvc'    = @(3, 0, $false)
    'WMPNetworkSvc'    = @(3, 0, $false)
    'lfsvc'            = @(3, 0, $false)
    'OneSyncSvc'       = @(2, 1, $true)
    'WSearch'          = @(2, 1, $true)
}

$DefaultRegistryEntries = New-Object 'System.Collections.Generic.List[object]'
@(
    @('HKLM:\SOFTWARE\Policies\Microsoft\Windows\OneDrive', 'DisableFileSyncNGSC'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsCopilot', 'TurnOffWindowsCopilot'),
    @('HKCU:\SOFTWARE\Policies\Microsoft\Windows\WindowsCopilot', 'TurnOffWindowsCopilot'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Windows\Windows Search', 'AllowCortana'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Edge', 'HubsSidebarEnabled'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Edge', 'CopilotCDPActivityTracking'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Edge', 'MetricsReportingEnabled'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Edge', 'DiagnosticData'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Edge', 'UserFeedbackAllowed'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Windows\DataCollection', 'AllowTelemetry'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Windows\DataCollection', 'DoNotShowFeedbackNotifications'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Windows\AdvertisingInfo', 'DisabledByGroupPolicy'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Windows\CloudContent', 'DisableWindowsConsumerFeatures'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Windows\System', 'EnableActivityFeed'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Windows\System', 'PublishUserActivities'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Windows\System', 'UploadUserActivities'),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Control Panel\International', 'BlockCleanupOfUnusedPreinstalledLangPacks')
) | ForEach-Object {
    $DefaultRegistryEntries.Add([ordered]@{ path = $_[0]; name = $_[1]; existed = $false; value = $null; type = $null })
}
@(
    @('HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\AdvertisingInfo', 'Enabled'),
    @('HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Privacy', 'TailoredExperiencesWithDiagnosticDataEnabled')
) | ForEach-Object {
    $DefaultRegistryEntries.Add([ordered]@{ path = $_[0]; name = $_[1]; existed = $true; value = 1; type = 'DWord' })
}
$CdmPath = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'
@(
    'ContentDeliveryAllowed', 'OemPreInstalledAppsEnabled', 'PreInstalledAppsEnabled',
    'PreInstalledAppsEverEnabled', 'SilentInstalledAppsEnabled', 'SoftLandingEnabled',
    'SystemPaneSuggestionsEnabled', 'RotatingLockScreenEnabled', 'RotatingLockScreenOverlayEnabled',
    'SubscribedContent-338387Enabled', 'SubscribedContent-338388Enabled', 'SubscribedContent-338389Enabled',
    'SubscribedContent-338393Enabled', 'SubscribedContent-353694Enabled', 'SubscribedContent-353696Enabled'
) | ForEach-Object {
    $DefaultRegistryEntries.Add([ordered]@{ path = $CdmPath; name = $_; existed = $true; value = 1; type = 'DWord' })
}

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

function Get-ObjProp {
    param($Obj, [string]$Name, $Default = $null)
    if ($null -eq $Obj) { return $Default }
    if ($Obj -is [System.Collections.IDictionary]) {
        if ($Obj.Contains($Name)) { return $Obj[$Name] }
        return $Default
    }
    $p = $Obj.PSObject.Properties[$Name]
    if ($null -ne $p) { return $p.Value }
    return $Default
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

function Convert-RegValue {
    param($Value, [string]$Type)
    switch ($Type) {
        'DWord'        { return [int]$Value }
        'QWord'        { return [long]$Value }
        'Binary'       { if ($null -eq $Value) { return [byte[]]@() }; return [byte[]]@($Value | ForEach-Object { [byte]$_ }) }
        'MultiString'  { if ($null -eq $Value) { return [string[]]@() }; return [string[]]@($Value | ForEach-Object { [string]$_ }) }
        'ExpandString' { return [string]$Value }
        default        { return [string]$Value }
    }
}

function Test-RegValueEqual {
    param($CurValue, [string]$CurType, $TargetValue, [string]$TargetType)
    if ($CurType -ne $TargetType) { return $false }
    if ($TargetType -eq 'Binary' -or $TargetType -eq 'MultiString') {
        $a = @($CurValue); $b = @($TargetValue)
        if ($a.Count -ne $b.Count) { return $false }
        for ($i = 0; $i -lt $a.Count; $i++) { if ($a[$i] -ne $b[$i]) { return $false } }
        return $true
    }
    return ($CurValue -eq $TargetValue)
}

function Restore-RegValueEntry {
    param($Entry, [string]$Category = 'registry', [string]$Source = 'backup')
    $path    = [string](Get-ObjProp $Entry 'path')
    $name    = [string](Get-ObjProp $Entry 'name')
    $existed = [bool](Get-ObjProp $Entry 'existed' $false)
    $cur     = Get-RegValueState -Path $path -Name $name
    if (-not $existed) {
        if (-not $cur.existed) {
            Add-ActionLog $Category "$path\$name" 'RemoveValue' 'skipped' "Already absent ($Source)"
            return
        }
        if ($DryRun) {
            Add-ActionLog $Category "$path\$name" 'RemoveValue' 'would_apply' "Current=$($cur.value) ($Source)"
            return
        }
        try {
            Remove-ItemProperty -LiteralPath $path -Name $name -Force -ErrorAction Stop
            Add-ActionLog $Category "$path\$name" 'RemoveValue' 'applied' "Removed ($Source)"
        } catch { Add-ActionLog $Category "$path\$name" 'RemoveValue' 'error' $_.Exception.Message }
        return
    }
    $type   = [string](Get-ObjProp $Entry 'type' 'DWord')
    if (-not $type) { $type = 'DWord' }
    $rawVal = Get-ObjProp $Entry 'value'
    $val    = Convert-RegValue -Value $rawVal -Type $type
    if ($cur.existed -and (Test-RegValueEqual -CurValue $cur.value -CurType $cur.type -TargetValue $val -TargetType $type)) {
        Add-ActionLog $Category "$path\$name" "Restore($type)" 'skipped' "Already matches ($Source)"
        return
    }
    if ($DryRun) {
        Add-ActionLog $Category "$path\$name" "Restore($type=$val)" 'would_apply' "Current=$($cur.value) ($Source)"
        return
    }
    try {
        if (-not (Test-Path -LiteralPath $path)) { New-Item -Path $path -Force | Out-Null }
        New-ItemProperty -LiteralPath $path -Name $name -Value $val -PropertyType $type -Force | Out-Null
        Add-ActionLog $Category "$path\$name" "Restore($type=$val)" 'applied' "Previous=$($cur.value) ($Source)"
    } catch { Add-ActionLog $Category "$path\$name" "Restore($type)" 'error' $_.Exception.Message }
}

# --- Step 1: Services Restoration ---
function Restore-Services {
    param($Backup)
    $byName = New-Object 'System.Collections.Generic.Dictionary[string,object]' ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($s in @(Get-ObjProp $Backup 'services' @())) {
        $sn = [string](Get-ObjProp $s 'name' '')
        if ($s -and $sn) { $byName[$sn] = [ordered]@{ entry = $s; source = 'backup' } }
    }
    $fallbackNames = New-Object 'System.Collections.Generic.List[string]'
    foreach ($k in $DefaultServices.Keys) { $fallbackNames.Add($k) }
    Get-Service -Name 'OneSyncSvc*' -ErrorAction SilentlyContinue | ForEach-Object { $fallbackNames.Add($_.Name) }
    foreach ($n in $fallbackNames) {
        if ($byName.ContainsKey($n)) { continue }
        $defKey = if ($n -like 'OneSyncSvc*') { 'OneSyncSvc' } else { $n }
        $def = $DefaultServices[$defKey]
        $byName[$n] = [ordered]@{
            source = 'default'
            entry  = [ordered]@{
                name = $n; exists = $true
                status = if ($def[2]) { 'Running' } else { 'Stopped' }
                start_type = $null; registry_start = $def[0]; delayed_autostart = $def[1]
            }
        }
    }
    $startNameMap = @{ 'Boot' = 0; 'System' = 1; 'Automatic' = 2; 'Manual' = 3; 'Disabled' = 4 }
    $typeCmdMap   = @{ 2 = 'Automatic'; 3 = 'Manual'; 4 = 'Disabled' }
    foreach ($kv in $byName.GetEnumerator()) {
        $name   = $kv.Key
        $item   = $kv.Value.entry
        $src    = $kv.Value.source
        $regKey = "HKLM:\SYSTEM\CurrentControlSet\Services\$name"
        $svc    = Get-Service -Name $name -ErrorAction SilentlyContinue
        $curSt  = Get-RegValueState -Path $regKey -Name 'Start'
        $curDel = Get-RegValueState -Path $regKey -Name 'DelayedAutostart'
        if (-not [bool](Get-ObjProp $item 'exists' $true) -or (-not $svc -and -not $curSt.existed)) {
            Add-ActionLog 'service' $name 'Restore' 'skipped' "Service absent ($src)"
            continue
        }
        $targetStart = Get-ObjProp $item 'registry_start'
        if ($null -eq $targetStart) {
            $stStr = [string](Get-ObjProp $item 'start_type' '')
            if ($startNameMap.ContainsKey($stStr)) { $targetStart = $startNameMap[$stStr] }
        }
        if ($null -eq $targetStart) {
            $defKey = if ($name -like 'OneSyncSvc*') { 'OneSyncSvc' } else { $name }
            $targetStart = if ($DefaultServices.Contains($defKey)) { $DefaultServices[$defKey][0] } else { 3 }
        }
        $targetStart   = [int]$targetStart
        $targetDelay   = Get-ObjProp $item 'delayed_autostart'
        $wantRunning   = ([string](Get-ObjProp $item 'status' '') -eq 'Running') -and ($targetStart -ne 4)
        $startMatches  = $curSt.existed -and (($curSt.value -as [int]) -eq $targetStart)
        $delayMatches  = ($null -eq $targetDelay) -or ($curDel.existed -and (($curDel.value -as [int]) -eq [int]$targetDelay))
        $runMatches    = (-not $wantRunning) -or ($svc -and $svc.Status -eq 'Running')
        if ($startMatches -and $delayMatches -and $runMatches) {
            Add-ActionLog 'service' $name 'Restore' 'skipped' "Already restored (Start=$targetStart, $src)"
            continue
        }
        if ($DryRun) {
            Add-ActionLog 'service' $name 'Restore' 'would_apply' "Start=$targetStart, Delay=$targetDelay, StartSvc=$wantRunning ($src)"
            continue
        }
        try {
            $notes = New-Object 'System.Collections.Generic.List[string]'
            if (-not $startMatches) {
                if ($svc -and $typeCmdMap.ContainsKey($targetStart)) {
                    try { Set-Service -Name $name -StartupType $typeCmdMap[$targetStart] -ErrorAction Stop; $notes.Add("Set-Service($($typeCmdMap[$targetStart]))") }
                    catch { New-ItemProperty -LiteralPath $regKey -Name 'Start' -Value $targetStart -PropertyType DWord -Force | Out-Null; $notes.Add("RegStart=$targetStart") }
                } else {
                    New-ItemProperty -LiteralPath $regKey -Name 'Start' -Value $targetStart -PropertyType DWord -Force | Out-Null; $notes.Add("RegStart=$targetStart")
                }
            }
            if (-not $delayMatches -and $null -ne $targetDelay) {
                New-ItemProperty -LiteralPath $regKey -Name 'DelayedAutostart' -Value ([int]$targetDelay) -PropertyType DWord -Force | Out-Null
                $notes.Add("Delayed=$targetDelay")
            }
            if ($wantRunning -and $svc -and $svc.Status -ne 'Running') {
                try { Start-Service -Name $name -ErrorAction Stop; $notes.Add('Started') }
                catch { $notes.Add("StartDeferred($($_.Exception.Message))") }
            }
            Add-ActionLog 'service' $name 'Restore' 'applied' (($notes -join '; ') + " [$src]")
        } catch { Add-ActionLog 'service' $name 'Restore' 'error' $_.Exception.Message }
    }
}

# --- Step 2: Registry Policies Restoration ---
function Restore-RegistryPolicies {
    param($Backup)
    $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($r in @(Get-ObjProp $Backup 'registry' @())) {
        if (-not $r -or -not (Get-ObjProp $r 'path') -or -not (Get-ObjProp $r 'name')) { continue }
        [void]$seen.Add("$($r.path)\$($r.name)")
        Restore-RegValueEntry -Entry $r -Category 'registry' -Source 'backup'
    }
    foreach ($d in $DefaultRegistryEntries) {
        $key = "$($d.path)\$($d.name)"
        if (-not $seen.Contains($key)) {
            Restore-RegValueEntry -Entry $d -Category 'registry' -Source 'default'
        }
    }
}

# --- Step 3: Scheduled Tasks Restoration ---
function Restore-ScheduledTasks {
    param($Backup)
    $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($item in @(Get-ObjProp $Backup 'scheduled_tasks' @())) {
        if (-not $item) { continue }
        $tp    = [string](Get-ObjProp $item 'task_path')
        $tn    = [string](Get-ObjProp $item 'task_name')
        $kind  = [string](Get-ObjProp $item 'kind')
        $state = [string](Get-ObjProp $item 'state')
        $xml   = Get-ObjProp $item 'xml'
        $id    = "$tp$tn"
        [void]$seen.Add($id)
        $cur   = Get-ScheduledTask -TaskPath $tp -TaskName $tn -ErrorAction SilentlyContinue
        if ($kind -eq 'onedrive' -and -not $cur) {
            if ([string]::IsNullOrWhiteSpace([string]$xml)) {
                Add-ActionLog 'task' $id 'RegisterOneDriveTask' 'manual_required' 'No XML in backup; recreated when OneDrive is reinstalled'
                continue
            }
            if ($DryRun) {
                Add-ActionLog 'task' $id 'RegisterOneDriveTask' 'would_apply' "From backup XML (State=$state)"
                continue
            }
            try {
                Register-ScheduledTask -Xml ([string]$xml) -TaskName $tn -TaskPath $tp -Force -ErrorAction Stop | Out-Null
                if ($state -eq 'Disabled') { Disable-ScheduledTask -TaskName $tn -TaskPath $tp -ErrorAction SilentlyContinue | Out-Null }
                Add-ActionLog 'task' $id 'RegisterOneDriveTask' 'applied' "Registered from backup XML (State=$state)"
            } catch { Add-ActionLog 'task' $id 'RegisterOneDriveTask' 'error' $_.Exception.Message }
            continue
        }
        if (-not $cur) {
            Add-ActionLog 'task' $id 'Enable' 'skipped' 'Task not present on system'
            continue
        }
        if ($state -eq 'Disabled' -or $cur.State -ne 'Disabled') {
            Add-ActionLog 'task' $id 'Enable' 'skipped' "Current=$($cur.State), Backup=$state"
            continue
        }
        if ($DryRun) {
            Add-ActionLog 'task' $id 'Enable' 'would_apply' "BackupState=$state"
        } else {
            try {
                Enable-ScheduledTask -TaskName $tn -TaskPath $tp -ErrorAction Stop | Out-Null
                Add-ActionLog 'task' $id 'Enable' 'applied' "Restored from Disabled (backup)"
            } catch { Add-ActionLog 'task' $id 'Enable' 'error' $_.Exception.Message }
        }
    }
    # Fallback: re-enable any known telemetry task missing from backup
    foreach ($t in @(Get-ScheduledTask -ErrorAction SilentlyContinue)) {
        $id = "$($t.TaskPath)$($t.TaskName)"
        if ($seen.Contains($id)) { continue }
        $match = $false
        foreach ($p in $TelemetryTaskPaths) { if ($t.TaskPath.Equals($p, [System.StringComparison]::OrdinalIgnoreCase)) { $match = $true; break } }
        if (-not $match) {
            foreach ($ex in $TelemetryTaskExact) {
                if ($t.TaskPath.Equals($ex.Path, [System.StringComparison]::OrdinalIgnoreCase) -and $t.TaskName.Equals($ex.Name, [System.StringComparison]::OrdinalIgnoreCase)) { $match = $true; break }
            }
        }
        if (-not $match) { continue }
        if ($t.State -ne 'Disabled') { Add-ActionLog 'task' $id 'Enable' 'skipped' 'Already enabled (default)'; continue }
        if ($DryRun) { Add-ActionLog 'task' $id 'Enable' 'would_apply' 'Default telemetry task' }
        else {
            try { Enable-ScheduledTask -TaskName $t.TaskName -TaskPath $t.TaskPath -ErrorAction Stop | Out-Null; Add-ActionLog 'task' $id 'Enable' 'applied' 'Enabled (default)' }
            catch { Add-ActionLog 'task' $id 'Enable' 'error' $_.Exception.Message }
        }
    }
}

# --- Step 4: OneDrive Run Entries, OneDrive Reinstall & Copilot Status ---
function Restore-OneDriveAndCopilot {
    param($Backup)
    foreach ($entry in @(Get-ObjProp $Backup 'onedrive_run_entries' @())) {
        if ($entry) { Restore-RegValueEntry -Entry $entry -Category 'onedrive_run' -Source 'backup' }
    }
    $odWasInstalled = Get-ObjProp $Backup 'onedrive_installed' $null
    $odExe = Join-Path $env:LOCALAPPDATA 'Microsoft\OneDrive\OneDrive.exe'
    $odInstalled = (Test-Path -LiteralPath $odExe) -or
                   ($null -ne (Get-ItemProperty -Path 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object { $_.PSObject.Properties['DisplayName'] -and $_.DisplayName -like '*OneDrive*' }))
    if ($odInstalled) {
        Add-ActionLog 'onedrive' 'OneDrive' 'Reinstall' 'skipped' 'Already installed'
    } elseif ($null -ne $odWasInstalled -and -not [bool]$odWasInstalled) {
        Add-ActionLog 'onedrive' 'OneDrive' 'Reinstall' 'skipped' 'OneDrive was not installed prior to debloat (backup)'
    } else {
        $setup = @(
            (Join-Path $env:SystemRoot 'SysWOW64\OneDriveSetup.exe'),
            (Join-Path $env:SystemRoot 'System32\OneDriveSetup.exe')
        ) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
        $winget = Get-Command -Name 'winget.exe' -ErrorAction SilentlyContinue
        if ($setup) {
            if ($DryRun) { Add-ActionLog 'onedrive' $setup 'Reinstall' 'would_apply' '/silent' }
            else {
                try {
                    $p = Start-Process -FilePath $setup -ArgumentList '/silent' -PassThru -NoNewWindow
                    if ($p.WaitForExit(180000)) {
                        $st = if ($p.ExitCode -eq 0) { 'applied' } else { 'error' }
                        Add-ActionLog 'onedrive' $setup 'Reinstall' $st "ExitCode=$($p.ExitCode)"
                    } else {
                        Add-ActionLog 'onedrive' $setup 'Reinstall' 'error' 'Timed out after 180s'
                    }
                } catch { Add-ActionLog 'onedrive' $setup 'Reinstall' 'error' $_.Exception.Message }
            }
        } elseif ($winget) {
            $wgArgs = 'install --id Microsoft.OneDrive --silent --accept-package-agreements --accept-source-agreements --disable-interactivity'
            if ($DryRun) { Add-ActionLog 'onedrive' 'winget:Microsoft.OneDrive' 'Reinstall' 'would_apply' $wgArgs }
            else {
                try {
                    $p = Start-Process -FilePath $winget.Source -ArgumentList $wgArgs -PassThru -NoNewWindow
                    if ($p.WaitForExit(180000)) {
                        $st = if ($p.ExitCode -eq 0) { 'applied' } else { 'error' }
                        Add-ActionLog 'onedrive' 'winget:Microsoft.OneDrive' 'Reinstall' $st "ExitCode=$($p.ExitCode)"
                    } else {
                        Add-ActionLog 'onedrive' 'winget:Microsoft.OneDrive' 'Reinstall' 'error' 'Timed out after 180s'
                    }
                } catch { Add-ActionLog 'onedrive' 'winget:Microsoft.OneDrive' 'Reinstall' 'error' $_.Exception.Message }
            }
        } else {
            Add-ActionLog 'onedrive' 'OneDrive' 'Reinstall' 'manual_required' 'OneDriveSetup.exe absent in SysWOW64/System32 and winget unavailable; download installer from Microsoft'
        }
    }
    $copAppx = @(Get-AppxPackage -Name 'Microsoft.Copilot*' -ErrorAction SilentlyContinue)
    if ($copAppx.Count -gt 0) {
        Add-ActionLog 'copilot' 'Microsoft.Copilot' 'CheckState' 'skipped' 'Policies reverted; Copilot package present'
    } else {
        Add-ActionLog 'copilot' 'Microsoft.Copilot' 'CheckState' 'manual_required' 'Policies reverted; if removed, reinstall Copilot via Microsoft Store or winget (Microsoft.Copilot)'
    }
}

function Get-SleepTimeoutsState {
    $res = [ordered]@{
        standby_ac_sec   = $null
        standby_dc_sec   = $null
        hibernate_ac_sec = $null
        hibernate_dc_sec = $null
    }
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = 'powercfg.exe'
        $psi.Arguments = '/query SCHEME_CURRENT SUB_SLEEP'
        $psi.UseShellExecute = $false
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.CreateNoWindow = $true
        $proc = New-Object System.Diagnostics.Process
        $proc.StartInfo = $psi
        [void]$proc.Start()
        $outTask = $proc.StandardOutput.ReadToEndAsync()
        $errTask = $proc.StandardError.ReadToEndAsync()
        if (-not $proc.WaitForExit(30000)) {
            try { $proc.Kill() } catch { }
            return $res
        }
        [void]$outTask.Wait(5000)
        [void]$errTask.Wait(5000)
        if ($proc.ExitCode -ne 0) { return $res }
        $lines = @($outTask.Result -split "`r?`n") + @('00000000-0000-0000-0000-000000000000')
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

function Convert-SecToMinutes {
    param($SecValue, [int]$DefaultMinutes)
    if ($null -eq $SecValue) { return $DefaultMinutes }
    try {
        $sec = [double]$SecValue
        if ($sec -le 0) { return 0 }
        $mins = [int][math]::Round($sec / 60.0)
        if ($mins -lt 1) { return 1 }
        return $mins
    } catch {
        return $DefaultMinutes
    }
}

# --- Step 5: Hibernation & Sleep Power Restoration ---
function Restore-Hibernation {
    param($Backup)
    $hib = Get-ObjProp $Backup 'hibernation'
    $shouldEnable = $true
    $src = 'default'
    if ($null -ne $hib) {
        $src = 'backup'
        $hp  = [bool](Get-ObjProp $hib 'hiberfil_present' $false)
        $re  = [bool](Get-ObjProp $hib 'registry_existed' $false)
        $rv  = Get-ObjProp $hib 'registry_hibernate_enabled'
        $shouldEnable = $hp -or ($re -and $null -ne $rv -and (($rv -as [int]) -ne 0))
    }
    if (-not $shouldEnable) {
        Add-ActionLog 'disk' 'Hibernation' 'PowerCfgOn' 'skipped' "Hibernation was disabled prior to debloat ($src)"
    } else {
        $curReg = Get-RegValueState -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Power' -Name 'HibernateEnabled'
        if ([System.IO.File]::Exists('C:\hiberfil.sys') -and $curReg.existed -and (($curReg.value -as [int]) -eq 1)) {
            Add-ActionLog 'disk' 'Hibernation' 'PowerCfgOn' 'skipped' "Already enabled ($src)"
        } elseif ($DryRun) {
            Add-ActionLog 'disk' 'Hibernation' 'PowerCfgOn' 'would_apply' "powercfg /hibernate on ($src)"
        } else {
            try {
                $p = Start-Process -FilePath 'powercfg.exe' -ArgumentList '/hibernate on' -PassThru -NoNewWindow
                if ($p.WaitForExit(30000)) {
                    $st = if ($p.ExitCode -eq 0) { 'applied' } else { 'error' }
                    Add-ActionLog 'disk' 'Hibernation' 'PowerCfgOn' $st "ExitCode=$($p.ExitCode) ($src)"
                } else {
                    Add-ActionLog 'disk' 'Hibernation' 'PowerCfgOn' 'error' "Timed out after 30s ($src)"
                }
            } catch { Add-ActionLog 'disk' 'Hibernation' 'PowerCfgOn' 'error' $_.Exception.Message }
        }
    }

    # Restore standby & hibernate timeouts in minutes (defaults: 30/15/0/0 min); monitor timeouts untouched
    $powerSleep = Get-ObjProp $Backup 'power_sleep'
    $curSleep   = Get-SleepTimeoutsState
    $sleepSpecs = @(
        @{ Setting = 'standby-timeout-ac';   Key = 'standby_ac_sec';   DefaultMin = 30 },
        @{ Setting = 'standby-timeout-dc';   Key = 'standby_dc_sec';   DefaultMin = 15 },
        @{ Setting = 'hibernate-timeout-ac'; Key = 'hibernate_ac_sec'; DefaultMin = 0  },
        @{ Setting = 'hibernate-timeout-dc'; Key = 'hibernate_dc_sec'; DefaultMin = 0  }
    )
    foreach ($spec in $sleepSpecs) {
        $savedSec = Get-ObjProp $powerSleep $spec.Key $null
        if ($null -eq $savedSec) { $savedSec = Get-ObjProp $hib $spec.Key $null }
        if ($null -eq $savedSec) { $savedSec = Get-ObjProp $Backup $spec.Key $null }
        $valSrc    = if ($null -ne $savedSec) { 'backup' } else { 'default' }
        $targetMin = Convert-SecToMinutes -SecValue $savedSec -DefaultMinutes $spec.DefaultMin
        $curSec    = $curSleep[$spec.Key]
        if ($null -ne $curSec -and ([int]$curSec) -eq ($targetMin * 60)) {
            Add-ActionLog 'power' $spec.Setting 'RestoreTimeout' 'skipped' "Already $targetMin min ($valSrc)"
            continue
        }
        $cmdArgs = "/change $($spec.Setting) $targetMin"
        if ($DryRun) {
            Add-ActionLog 'power' $spec.Setting 'RestoreTimeout' 'would_apply' "powercfg $cmdArgs ($valSrc)"
            continue
        }
        try {
            $p = Start-Process -FilePath 'powercfg.exe' -ArgumentList $cmdArgs -PassThru -NoNewWindow
            if ($p.WaitForExit(30000)) {
                $st = if ($p.ExitCode -eq 0) { 'applied' } else { 'error' }
                Add-ActionLog 'power' $spec.Setting 'RestoreTimeout' $st "powercfg $cmdArgs ExitCode=$($p.ExitCode) ($valSrc)"
            } else {
                Add-ActionLog 'power' $spec.Setting 'RestoreTimeout' 'error' "Timed out after 30s ($valSrc)"
            }
        } catch { Add-ActionLog 'power' $spec.Setting 'RestoreTimeout' 'error' $_.Exception.Message }
    }
    if ($DryRun) {
        Add-ActionLog 'power' 'SCHEME_CURRENT' 'SetActive' 'would_apply' 'powercfg /setactive SCHEME_CURRENT'
    } else {
        try {
            $p = Start-Process -FilePath 'powercfg.exe' -ArgumentList '/setactive SCHEME_CURRENT' -PassThru -NoNewWindow
            if ($p.WaitForExit(30000)) {
                $st = if ($p.ExitCode -eq 0) { 'applied' } else { 'error' }
                Add-ActionLog 'power' 'SCHEME_CURRENT' 'SetActive' $st "ExitCode=$($p.ExitCode)"
            } else {
                Add-ActionLog 'power' 'SCHEME_CURRENT' 'SetActive' 'error' 'Timed out after 30s'
            }
        } catch { Add-ActionLog 'power' 'SCHEME_CURRENT' 'SetActive' 'error' $_.Exception.Message }
    }
}

# --- Step 6: Appx Packages Restoration ---
function Restore-AppxPackages {
    param($Backup)
    if ($SkipAppxRestore) {
        Add-ActionLog 'appx' 'All' 'Register' 'skipped' 'Skipped via -SkipAppxRestore'
        return
    }
    $entries = @(Get-ObjProp $Backup 'appx_present' @())
    if ($entries.Count -eq 0) {
        Add-ActionLog 'appx' 'All' 'Register' 'skipped' 'No removed Appx entries recorded in backup'
        return
    }
    $pkgs = New-Object 'System.Collections.Generic.Dictionary[string,string]' ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($e in $entries) {
        $n = [string](Get-ObjProp $e 'name')
        if (-not $n) { continue }
        $fn = [string](Get-ObjProp $e 'package_full_name')
        if (-not $pkgs.ContainsKey($n) -or ($fn -and -not $pkgs[$n])) { $pkgs[$n] = $fn }
    }
    $winApps = Join-Path $env:ProgramFiles 'WindowsApps'
    foreach ($kv in $pkgs.GetEnumerator()) {
        $name = $kv.Key; $fullName = $kv.Value
        if (Get-AppxPackage -Name $name -ErrorAction SilentlyContinue) {
            Add-ActionLog 'appx' $name 'Register' 'skipped' 'Already installed for current user'
            continue
        }
        $manifest = $null
        $staged = Get-AppxPackage -AllUsers -Name $name -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($staged -and $staged.PSObject.Properties['InstallLocation'] -and $staged.InstallLocation) {
            $cand = Join-Path $staged.InstallLocation 'AppxManifest.xml'
            if (Test-Path -LiteralPath $cand) { $manifest = $cand }
        }
        if (-not $manifest -and $fullName) {
            $cand = Join-Path (Join-Path $winApps $fullName) 'AppxManifest.xml'
            if (Test-Path -LiteralPath $cand) { $manifest = $cand }
        }
        if (-not $manifest) {
            $dirs = @(Get-ChildItem -Path (Join-Path $winApps "${name}_*") -Directory -ErrorAction SilentlyContinue)
            if ($dirs.Count -eq 0) {
                $dirs = @(Get-ChildItem -Path (Join-Path $winApps "$name*") -Directory -ErrorAction SilentlyContinue)
            }
            $preferred = @($dirs | Where-Object { $_.Name -notlike '*_neutral_~_*' -and $_.Name -notlike '*_neutral_split.*' })
            foreach ($dir in (@($preferred) + @($dirs))) {
                if ($null -eq $dir) { continue }
                $cand = Join-Path $dir.FullName 'AppxManifest.xml'
                if (Test-Path -LiteralPath $cand) { $manifest = $cand; break }
            }
        }
        if (-not $manifest) {
            $hint = if ($name -like 'Microsoft.LanguageExperiencePack*') { 'Manifest absent; reinstall via Windows Settings > Time & Language or Microsoft Store' }
                    else { 'Manifest absent on disk; reinstall via Microsoft Store or winget' }
            Add-ActionLog 'appx' $name 'Register' 'manual_required' $hint
            continue
        }
        if ($DryRun) { Add-ActionLog 'appx' $name 'Register' 'would_apply' $manifest; continue }
        try {
            Add-AppxPackage -DisableDevelopmentMode -Register $manifest -ErrorAction Stop
            Add-ActionLog 'appx' $name 'Register' 'applied' $manifest
        } catch { Add-ActionLog 'appx' $name 'Register' 'error' $_.Exception.Message }
    }
}

# --- Step 7: Language Components Restoration Hints (Non-Fatal) ---
function Restore-LanguageComponents {
    param($Backup)
    $keptLangs   = @((Get-ObjProp $Backup 'keep_languages' @()) | Where-Object { $null -ne $_ })
    $appxEntries = @((Get-ObjProp $Backup 'appx_present' @()) | Where-Object { $null -ne $_ })
    $langCaps    = @((Get-ObjProp $Backup 'unused_lang_caps' @()) | Where-Object { $null -ne $_ })
    $langPkgs    = @((Get-ObjProp $Backup 'unused_lang_pkgs' @()) | Where-Object { $null -ne $_ })

    $lxpNames = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($e in $appxEntries) {
        $n = [string](Get-ObjProp $e 'name' '')
        if ($n -and $n -like 'Microsoft.LanguageExperiencePack*') {
            [void]$lxpNames.Add($n)
        }
    }

    if ($lxpNames.Count -eq 0 -and $langCaps.Count -eq 0 -and $langPkgs.Count -eq 0) {
        $detail = if ($keptLangs.Count -gt 0) {
            "No removed language components recorded in backup (Kept=$($keptLangs -join ', '))"
        } else {
            'No removed language components recorded in backup'
        }
        Add-ActionLog 'language' 'LanguageComponents' 'ReinstallHint' 'skipped' $detail
        return
    }

    foreach ($lxp in $lxpNames) {
        $installed = $false
        try {
            $installed = ($null -ne (Get-AppxPackage -Name $lxp -ErrorAction SilentlyContinue))
        } catch { }
        if (-not $installed) {
            try {
                $installed = ($null -ne (Get-AppxPackage -AllUsers -Name $lxp -ErrorAction SilentlyContinue))
            } catch { }
        }
        if ($installed) {
            Add-ActionLog 'language_lxp' $lxp 'ReinstallHint' 'skipped' 'Already installed'
        } else {
            Add-ActionLog 'language_lxp' $lxp 'ReinstallHint' 'manual_required' 'Removed LXP; reinstall via Windows Settings > Time & Language or Microsoft Store'
        }
    }

    if ($langCaps.Count -gt 0) {
        $installedCaps = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
        try {
            foreach ($c in @(Get-WindowsCapability -Online -ErrorAction Stop)) {
                if ($c -and $c.PSObject.Properties['Name'] -and $c.PSObject.Properties['State'] -and [string]$c.State -eq 'Installed') {
                    [void]$installedCaps.Add([string]$c.Name)
                }
            }
        } catch { }
        foreach ($cap in $langCaps) {
            $capName = if ($cap -is [string]) { $cap } else { [string](Get-ObjProp $cap 'name' '') }
            if (-not $capName) { continue }
            $locale = if ($cap -is [string]) { '' } else { [string](Get-ObjProp $cap 'locale' '') }
            if ($installedCaps.Contains($capName)) {
                Add-ActionLog 'language_capability' $capName 'ReinstallHint' 'skipped' "Already installed (Locale=$locale)"
            } else {
                Add-ActionLog 'language_capability' $capName 'ReinstallHint' 'manual_required' "Removed Language FoD (Locale=$locale); reinstall via: Add-WindowsCapability -Online -Name '$capName'"
            }
        }
    }

    if ($langPkgs.Count -gt 0) {
        $installedPkgs = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
        try {
            foreach ($p in @(Get-WindowsPackage -Online -ErrorAction Stop)) {
                if ($p -and $p.PSObject.Properties['PackageName'] -and $p.PSObject.Properties['PackageState'] -and [string]$p.PackageState -eq 'Installed') {
                    [void]$installedPkgs.Add([string]$p.PackageName)
                }
            }
        } catch { }
        foreach ($pkg in $langPkgs) {
            $pkgName = if ($pkg -is [string]) { $pkg } else { [string](Get-ObjProp $pkg 'package_name' '') }
            if (-not $pkgName) { continue }
            $locale = if ($pkg -is [string]) { '' } else { [string](Get-ObjProp $pkg 'locale' '') }
            if ($installedPkgs.Contains($pkgName)) {
                Add-ActionLog 'language_package' $pkgName 'ReinstallHint' 'skipped' "Already installed (Locale=$locale)"
            } else {
                Add-ActionLog 'language_package' $pkgName 'ReinstallHint' 'manual_required' "Removed CBS language pack (Locale=$locale); reinstall via Add-WindowsPackage -Online -PackagePath <cab> or Windows Settings > Time & Language"
            }
        }
    }
}

# --- Main Execution ---
$Backup       = $null
$BackupLoaded = $false
$BackupSchema = $null
if (Test-Path -LiteralPath $BackupPath) {
    try {
        $raw          = [System.IO.File]::ReadAllText($BackupPath, [System.Text.Encoding]::UTF8)
        $Backup       = $raw | ConvertFrom-Json
        $BackupLoaded = ($null -ne $Backup)
        $BackupSchema = [string](Get-ObjProp $Backup 'schema_version' '')
        Add-ActionLog 'backup' $BackupPath 'LoadState' 'applied' "Schema=$BackupSchema"
    } catch { Add-ActionLog 'backup' $BackupPath 'LoadState' 'error' "Fallback to defaults: $($_.Exception.Message)" }
} else {
    Add-ActionLog 'backup' $BackupPath 'LoadState' 'skipped' 'Backup file absent; applying Windows defaults'
}

Restore-Services -Backup $Backup
Restore-RegistryPolicies -Backup $Backup
Restore-ScheduledTasks -Backup $Backup
Restore-OneDriveAndCopilot -Backup $Backup
Restore-Hibernation -Backup $Backup
Restore-AppxPackages -Backup $Backup
Restore-LanguageComponents -Backup $Backup

$Stopwatch.Stop()
$LogObj = [ordered]@{
    schema_version        = 'w6-revert-log-v1'
    started_at_utc        = $StartedAtUtc
    finished_at_utc       = (Get-Date).ToUniversalTime().ToString('o')
    duration_ms           = [math]::Round($Stopwatch.Elapsed.TotalMilliseconds, 1)
    dry_run               = [bool]$DryRun
    skip_appx_restore     = [bool]$SkipAppxRestore
    hostname              = $env:COMPUTERNAME
    username              = $env:USERNAME
    os_version            = [System.Environment]::OSVersion.Version.ToString()
    ps_version            = $PSVersionTable.PSVersion.ToString()
    is_admin              = $IsAdmin
    backup_path           = $BackupPath
    backup_loaded         = $BackupLoaded
    backup_schema_version = $BackupSchema
    summary               = [ordered]@{
        applied         = @($Actions | Where-Object { $_.status -eq 'applied' }).Count
        skipped         = @($Actions | Where-Object { $_.status -eq 'skipped' }).Count
        would_apply     = @($Actions | Where-Object { $_.status -eq 'would_apply' }).Count
        manual_required = @($Actions | Where-Object { $_.status -eq 'manual_required' }).Count
        errors          = @($Actions | Where-Object { $_.status -eq 'error' }).Count
    }
    actions               = $Actions
}

Write-Utf8NoBom -Path $LogPath -Content ($LogObj | ConvertTo-Json -Depth 10)
Write-Output ("w6_revert completed (DryRun={0}, BackupLoaded={1}) | Applied={2} Skipped={3} WouldApply={4} Manual={5} Errors={6} | Log={7}" -f [bool]$DryRun, $BackupLoaded, $LogObj.summary.applied, $LogObj.summary.skipped, $LogObj.summary.would_apply, $LogObj.summary.manual_required, $LogObj.summary.errors, $LogPath)
