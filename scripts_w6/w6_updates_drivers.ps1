#Requires -Version 5.1
[CmdletBinding()]
param(
    [string]$ReportPath = "$env:PUBLIC\w6_updates_log.json",
    [string]$BridgeClientDir = '',
    [switch]$SkipQuickScan,
    [switch]$SkipFeatureUpdate
)

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
$startedUtc = (Get-Date).ToUniversalTime()
$sw = [System.Diagnostics.Stopwatch]::StartNew()

function Invoke-Native {
    param([string]$FilePath, [string]$Arguments)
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
        $proc.WaitForExit()
        return [ordered]@{
            exit_code = $proc.ExitCode
            stdout    = ($outTask.Result -replace '[\r\n]+$', '')
            stderr    = ($errTask.Result -replace '[\r\n]+$', '')
        }
    } catch {
        return [ordered]@{ exit_code = -1; stdout = ''; stderr = $_.Exception.Message }
    }
}

function Format-HResult {
    param([object]$Code)
    if ($null -eq $Code) { return $null }
    try { return ('0x{0:X8}' -f ([int]$Code)) } catch { return [string]$Code }
}

function Get-WuResultName {
    param([int]$Code)
    switch ($Code) {
        0 { return 'NotStarted' }
        1 { return 'InProgress' }
        2 { return 'Succeeded' }
        3 { return 'SucceededWithErrors' }
        4 { return 'Failed' }
        5 { return 'Aborted' }
        default { return "Unknown($Code)" }
    }
}

function Get-UpdateInfo {
    param($Update)
    $kbs = @()
    try {
        for ($k = 0; $k -lt $Update.KBArticleIDs.Count; $k++) {
            $kbs += ('KB' + $Update.KBArticleIDs.Item($k))
        }
    } catch {}
    $sizeMb = 0.0
    try { $sizeMb = [math]::Round(([double]$Update.MaxDownloadSize / 1MB), 2) } catch {}
    return [ordered]@{
        title               = [string]$Update.Title
        update_id           = [string]$Update.Identity.UpdateID
        kbs                 = @($kbs)
        max_download_mb     = $sizeMb
        is_downloaded       = [bool]$Update.IsDownloaded
        reboot_required_est = [bool]$Update.InstallationBehavior.RebootBehavior
    }
}

function Invoke-WuBatch {
    param($Session, [object[]]$Updates, [string]$Label, [switch]$CheckDisk)
    $res = [ordered]@{
        label            = $Label
        found_count      = @($Updates).Count
        status           = 'none'
        download_result  = $null
        install_result   = $null
        reboot_required  = $false
        total_max_mb     = 0.0
        items            = @()
        error            = $null
    }
    if (@($Updates).Count -eq 0) { return $res }

    $totalBytes = 0.0
    foreach ($u in $Updates) {
        try { $totalBytes += [double]$u.MaxDownloadSize } catch {}
    }
    $res.total_max_mb = [math]::Round(($totalBytes / 1MB), 2)

    $installer = $Session.CreateUpdateInstaller()
    if ($installer.IsBusy) {
        $res.status = 'deferred_installer_busy'
        $res.items = @($Updates | ForEach-Object { Get-UpdateInfo $_ })
        return $res
    }
    if ($installer.RebootRequiredBeforeInstallation) {
        $res.status = 'deferred_reboot_required'
        $res.reboot_required = $true
        $res.items = @($Updates | ForEach-Object { Get-UpdateInfo $_ })
        return $res
    }

    if ($CheckDisk -and $totalBytes -gt 0) {
        try {
            $freeBytes = [double](Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='C:'").FreeSpace
            if ($freeBytes -gt 0 -and $totalBytes -gt ($freeBytes * 0.85)) {
                $res.status = 'skipped_low_disk_space'
                $res.items = @($Updates | ForEach-Object { Get-UpdateInfo $_ })
                return $res
            }
        } catch {}
    }

    $toDownload = New-Object -ComObject 'Microsoft.Update.UpdateColl'
    foreach ($u in $Updates) {
        try { if (-not $u.EulaAccepted) { $u.AcceptEula() } } catch {}
        if (-not $u.IsDownloaded) { [void]$toDownload.Add($u) }
    }

    if ($toDownload.Count -gt 0) {
        try {
            $dl = $Session.CreateUpdateDownloader()
            $dl.Updates = $toDownload
            $dlRes = $dl.Download()
            $res.download_result = [ordered]@{
                result_code = Get-WuResultName ([int]$dlRes.ResultCode)
                hresult     = Format-HResult $dlRes.HResult
            }
        } catch {
            $res.status = 'download_exception'
            $res.error = $_.Exception.Message
            $res.items = @($Updates | ForEach-Object { Get-UpdateInfo $_ })
            return $res
        }
    } else {
        $res.download_result = [ordered]@{ result_code = 'AlreadyDownloaded'; hresult = '0x00000000' }
    }

    $toInstall = New-Object -ComObject 'Microsoft.Update.UpdateColl'
    foreach ($u in $Updates) {
        if ($u.IsDownloaded) { [void]$toInstall.Add($u) }
    }
    if ($toInstall.Count -eq 0) {
        $res.status = 'nothing_downloaded'
        $res.items = @($Updates | ForEach-Object { Get-UpdateInfo $_ })
        return $res
    }

    try {
        $installer.ForceQuiet = $true
        $installer.Updates = $toInstall
        $instRes = $installer.Install()
        $res.status = Get-WuResultName ([int]$instRes.ResultCode)
        $res.reboot_required = [bool]$instRes.RebootRequired
        $res.install_result = [ordered]@{
            result_code     = Get-WuResultName ([int]$instRes.ResultCode)
            hresult         = Format-HResult $instRes.HResult
            reboot_required = [bool]$instRes.RebootRequired
        }
        $items = @()
        for ($i = 0; $i -lt $toInstall.Count; $i++) {
            $info = Get-UpdateInfo ($toInstall.Item($i))
            $ur = $instRes.GetUpdateResult($i)
            $info.install_result  = Get-WuResultName ([int]$ur.ResultCode)
            $info.install_hresult = Format-HResult $ur.HResult
            $info.reboot_required = [bool]$ur.RebootRequired
            $items += $info
        }
        $res.items = @($items)
    } catch {
        $res.status = 'install_exception'
        $res.error = ('{0} (HResult={1})' -f $_.Exception.Message, (Format-HResult $_.Exception.HResult))
        $res.items = @($Updates | ForEach-Object { Get-UpdateInfo $_ })
    }
    return $res
}

$report = [ordered]@{
    schema_version    = 'w6-updates-drivers-v1'
    hostname          = $env:COMPUTERNAME
    username          = $env:USERNAME
    started_utc       = $startedUtc.ToString('o')
    finished_utc      = $null
    duration_seconds  = $null
    options           = [ordered]@{
        report_path         = $ReportPath
        skip_quick_scan     = [bool]$SkipQuickScan
        skip_feature_update = [bool]$SkipFeatureUpdate
    }
    power_no_sleep     = $null
    bridge_persistence = $null
    timezone_ntp       = $null
    defender           = $null
    windows_update     = $null
    final_diagnostic   = $null
}

# 0. Garantie JAMAIS de mise en veille systeme (sans toucher au delai d'extinction d'ecran)
$report.power_no_sleep = [ordered]@{
    standby_timeout_ac   = Invoke-Native 'powercfg.exe' '/change standby-timeout-ac 0'
    standby_timeout_dc   = Invoke-Native 'powercfg.exe' '/change standby-timeout-dc 0'
    hibernate_timeout_ac = Invoke-Native 'powercfg.exe' '/change hibernate-timeout-ac 0'
    hibernate_timeout_dc = Invoke-Native 'powercfg.exe' '/change hibernate-timeout-dc 0'
    allow_standby_ac     = Invoke-Native 'powercfg.exe' '/setacvalueindex SCHEME_CURRENT SUB_SLEEP ALLOWSTANDBY 0'
    set_active_scheme    = Invoke-Native 'powercfg.exe' '/setactive SCHEME_CURRENT'
}

# 1. Persistance BridgeClient-LAN avant reboot
$bridgeDir = $BridgeClientDir
if (-not $bridgeDir) {
    # Run by a user: that user's Desktop. Run as SYSTEM: the only profile that has the folder, never a guess.
    $candidates = @("$env:USERPROFILE\Desktop\BridgeClient-LAN") + @(Get-ChildItem -Path "$env:SystemDrive\Users\*\Desktop\BridgeClient-LAN" -Directory -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
    if (-not (Test-Path -LiteralPath $candidates[0]) -and $candidates.Count -eq 2) { $bridgeDir = $candidates[1] } else { $bridgeDir = $candidates[0] }
}
$bridgeExe = Join-Path $bridgeDir 'agent_x64.exe'
$bridgeReport = [ordered]@{ dir_exists = (Test-Path -LiteralPath $bridgeDir); boot_task = $null; logon_task = $null }
if ($bridgeReport.dir_exists) {
    $bootTr = 'cmd.exe /c \"cd /d ' + $bridgeDir + ' && start \"\" /min agent_x64.exe --require-sealed\"'
    $bridgeReport.boot_task = Invoke-Native 'schtasks.exe' ('/Create /TN "BridgeClientLAN_Boot" /SC ONSTART /RU SYSTEM /RL HIGHEST /F /TR "' + $bootTr + '"')

    $isSystem = ([Security.Principal.WindowsIdentity]::GetCurrent().Name -match 'SYSTEM$')
    if ($isSystem) {
        try {
            $act = New-ScheduledTaskAction -Execute $bridgeExe -Argument '--require-sealed' -WorkingDirectory $bridgeDir
            $trg = New-ScheduledTaskTrigger -AtLogOn -User 'LEPCPROW6'
            $prn = New-ScheduledTaskPrincipal -UserId 'LEPCPROW6' -LogonType Interactive -RunLevel Highest
            Register-ScheduledTask -TaskName 'BridgeClientLAN' -Action $act -Trigger $trg -Principal $prn -Force | Out-Null
            $bridgeReport.logon_task = [ordered]@{ exit_code = 0; stdout = 'Registered via ScheduledTasks (SYSTEM fallback)'; stderr = '' }
        } catch {
            $bridgeReport.logon_task = [ordered]@{ exit_code = -1; stdout = ''; stderr = $_.Exception.Message }
        }
    } else {
        $logonTr = '\"' + $bridgeExe + '\" --require-sealed'
        $bridgeReport.logon_task = Invoke-Native 'schtasks.exe' ('/Create /TN "BridgeClientLAN" /SC ONLOGON /RL HIGHEST /F /TR "' + $logonTr + '"')
    }
}
$report.bridge_persistence = $bridgeReport

# 2. Fuseau horaire & NTP
$tzRes = Invoke-Native 'tzutil.exe' '/s "Romance Standard Time"'
$w32Status = 'unknown'
try {
    $svc = Get-Service -Name 'w32time' -ErrorAction Stop
    if ($svc.StartType -eq 'Disabled') { Set-Service -Name 'w32time' -StartupType Automatic -ErrorAction SilentlyContinue }
    if ($svc.Status -ne 'Running') { Start-Service -Name 'w32time' -ErrorAction Stop }
    $w32Status = (Get-Service -Name 'w32time').Status.ToString()
} catch {
    $w32Status = "error: $($_.Exception.Message)"
}
$ntpRes = Invoke-Native 'w32tm.exe' '/resync /force'
$report.timezone_ntp = [ordered]@{
    tzutil         = $tzRes
    active_tz      = (Get-TimeZone).Id
    w32time_status = $w32Status
    w32tm_resync   = $ntpRes
}

# 3. Windows Defender
$defReport = [ordered]@{ signature_update = $null; pua_protection = $null; quick_scan = $null }
try {
    Update-MpSignature -ErrorAction Stop
    $defReport.signature_update = [ordered]@{ ok = $true; error = $null }
} catch {
    $defReport.signature_update = [ordered]@{ ok = $false; error = $_.Exception.Message }
}
try {
    Set-MpPreference -PUAProtection Enabled -ErrorAction Stop
    $defReport.pua_protection = [ordered]@{ ok = $true; error = $null }
} catch {
    $defReport.pua_protection = [ordered]@{ ok = $false; error = $_.Exception.Message }
}
if ($SkipQuickScan) {
    $defReport.quick_scan = [ordered]@{ status = 'skipped'; error = $null }
} else {
    try {
        Start-MpScan -ScanType QuickScan -ErrorAction Stop
        $defReport.quick_scan = [ordered]@{ status = 'completed'; error = $null }
    } catch {
        $defReport.quick_scan = [ordered]@{ status = 'failed'; error = $_.Exception.Message }
    }
}
$report.defender = $defReport

# 4. Pilotes & Windows Update via COM Microsoft.Update.Session
$wuReport = [ordered]@{ drivers = $null; software_regular = $null; feature_update = $null; error = $null }
$wuInstallerReboot = $false
try {
    $wuSvc = Get-Service -Name 'wuauserv' -ErrorAction SilentlyContinue
    if ($wuSvc -and $wuSvc.Status -ne 'Running') { Start-Service -Name 'wuauserv' -ErrorAction SilentlyContinue }

    $session = New-Object -ComObject 'Microsoft.Update.Session'
    $session.ClientApplicationID = 'OpenBridge-W6-Updates'
    $searcher = $session.CreateUpdateSearcher()
    $searcher.Online = $true

    # Etape A : Pilotes
    $drvSearch = $searcher.Search("IsInstalled=0 and IsHidden=0 and Type='Driver'")
    $drvList = @()
    for ($i = 0; $i -lt $drvSearch.Updates.Count; $i++) { $drvList += $drvSearch.Updates.Item($i) }
    $wuReport.drivers = Invoke-WuBatch -Session $session -Updates $drvList -Label 'drivers'
    if ($wuReport.drivers.reboot_required) { $wuInstallerReboot = $true }

    # Etape B : Mises a jour logicielles (hors Feature Update d'abord)
    $swSearch = $searcher.Search("IsInstalled=0 and IsHidden=0 and Type='Software'")
    $regularList = @()
    $feature22h2List = @()
    $otherFeatureSkipped = @()
    for ($i = 0; $i -lt $swSearch.Updates.Count; $i++) {
        $u = $swSearch.Updates.Item($i)
        if ($u.Title -notmatch 'Feature update') {
            $regularList += $u
        } elseif ($u.Title -match 'Feature update to Windows 10.*22H2') {
            $feature22h2List += $u
        } else {
            $otherFeatureSkipped += (Get-UpdateInfo $u)
        }
    }

    $wuReport.software_regular = Invoke-WuBatch -Session $session -Updates $regularList -Label 'software_regular'
    if ($wuReport.software_regular.reboot_required) { $wuInstallerReboot = $true }

    if ($SkipFeatureUpdate) {
        $wuReport.feature_update = [ordered]@{
            label       = 'feature_update_22h2'
            found_count = $feature22h2List.Count
            status      = 'skipped_by_switch'
            items       = @($feature22h2List | ForEach-Object { Get-UpdateInfo $_ })
            other_skipped = @($otherFeatureSkipped)
        }
    } else {
        $wuReport.feature_update = Invoke-WuBatch -Session $session -Updates $feature22h2List -Label 'feature_update_22h2' -CheckDisk
        $wuReport.feature_update.other_skipped = @($otherFeatureSkipped)
        if ($wuReport.feature_update.reboot_required) { $wuInstallerReboot = $true }
    }
} catch {
    $wuReport.error = ('{0} (HResult={1})' -f $_.Exception.Message, (Format-HResult $_.Exception.HResult))
}
$report.windows_update = $wuReport

# 5. Diagnostic final & export JSON UTF-8 sans BOM
$smBus = @()
try {
    $smBus = @(Get-CimInstance Win32_PnPEntity -ErrorAction Stop |
        Where-Object { $_.DeviceID -like 'PCI\VEN_8086&DEV_5AD4*' } |
        ForEach-Object {
            [ordered]@{
                friendly_name = $_.Name
                device_id     = $_.DeviceID
                status        = $_.Status
                error_code    = $_.ConfigManagerErrorCode
                ok            = ($_.ConfigManagerErrorCode -eq 0)
            }
        })
} catch {}

$gpus = @()
try {
    $gpus = @(Get-CimInstance Win32_VideoController -ErrorAction Stop | ForEach-Object {
        [ordered]@{
            name           = $_.Name
            status         = $_.Status
            driver_version = $_.DriverVersion
            driver_date    = if ($_.DriverDate) { ([datetime]$_.DriverDate).ToString('yyyy-MM-dd') } else { $null }
        }
    })
} catch {}

$cv = Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction SilentlyContinue
$mp = $null; $mpPref = $null
try { $mp = Get-MpComputerStatus -ErrorAction Stop } catch {}
try { $mpPref = Get-MpPreference -ErrorAction Stop } catch {}

$cbsReboot = Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending'
$wuRegReboot = Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired'
$pfroVal = $null
try { $pfroVal = (Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager' -Name 'PendingFileRenameOperations' -ErrorAction Stop).PendingFileRenameOperations } catch {}
$pfroPending = ($null -ne $pfroVal -and @($pfroVal).Count -gt 0)
$wuComSysReboot = $false
try { $wuComSysReboot = [bool](New-Object -ComObject 'Microsoft.Update.SystemInfo').RebootRequired } catch {}

$report.final_diagnostic = [ordered]@{
    sm_bus_controller = @($smBus)
    gpu_drivers       = @($gpus)
    windows_build     = [ordered]@{
        product_name    = if ($cv) { $cv.ProductName } else { $null }
        display_version = if ($cv) { $cv.DisplayVersion } else { $null }
        release_id      = if ($cv) { $cv.ReleaseId } else { $null }
        build_number    = if ($cv) { $cv.CurrentBuildNumber } else { $null }
        ubr             = if ($cv) { $cv.UBR } else { $null }
        full_build      = if ($cv) { "$($cv.CurrentBuildNumber).$($cv.UBR)" } else { $null }
    }
    defender_status   = [ordered]@{
        signature_version      = if ($mp) { $mp.AntivirusSignatureVersion } else { $null }
        signature_last_updated = if ($mp -and $mp.AntivirusSignatureLastUpdated) { ([datetime]$mp.AntivirusSignatureLastUpdated).ToUniversalTime().ToString('o') } else { $null }
        quick_scan_age_days    = if ($mp) { $mp.QuickScanAge } else { $null }
        realtime_enabled       = if ($mp) { [bool]$mp.RealTimeProtectionEnabled } else { $null }
        pua_protection         = if ($mpPref) { $mpPref.PUAProtection } else { $null }
    }
    reboot_required   = [ordered]@{
        cbs_reboot_pending     = [bool]$cbsReboot
        wu_reg_reboot_required = [bool]$wuRegReboot
        pending_file_renames   = [bool]$pfroPending
        wu_installer_reboot    = [bool]($wuInstallerReboot -or $wuComSysReboot)
        any                    = [bool]($cbsReboot -or $wuRegReboot -or $pfroPending -or $wuInstallerReboot -or $wuComSysReboot)
    }
}

$sw.Stop()
$report.finished_utc = (Get-Date).ToUniversalTime().ToString('o')
$report.duration_seconds = [math]::Round($sw.Elapsed.TotalSeconds, 2)

$parentDir = Split-Path -Parent $ReportPath
if ($parentDir -and -not (Test-Path -LiteralPath $parentDir)) {
    New-Item -ItemType Directory -Path $parentDir -Force | Out-Null
}
$json = $report | ConvertTo-Json -Depth 8
[System.IO.File]::WriteAllText($ReportPath, $json, (New-Object System.Text.UTF8Encoding($false)))
Write-Output ("W6 updates/drivers complete -> {0} (reboot_required={1})" -f $ReportPath, $report.final_diagnostic.reboot_required.any)
